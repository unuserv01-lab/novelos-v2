"""Novel pipeline (Fase 2): Architect -> Writer -> Editor -> Owner gate.

One production run for a single chapter:

1. ensure the project + draft episode exist (idempotent);
2. Architect outlines the arc — ONLY when the project has no arc outline
   yet (later chapters in the same arc reuse it);
3. Writer drafts the chapter from the outline + Story Bible + summaries of
   approved chapters (target length = per-project setting);
4. Editor reviews (deterministic checks + LLM critique); on fail the Writer
   revises, at most `max_regen` times (default 2). Beyond that the run
   stops at needs_attention — it never loops forever and never silently
   ships a failed draft;
5. the Writer's canon update becomes a CanonProposal (a separate proposal —
   the Story Bible is NOT changed here);
6. on pass the episode goes to awaiting_approval for the Owner.

Each method is idempotent (it re-reads the stored state first), so the
Fase 1 worker can run it as a recorded step and resume after a restart
without redoing finished work. The pipeline never calls a live paid API in
tests: `text` is a fake provider (see tests/fakes.py) and every text
call goes through the room's texting bridge.
"""

from __future__ import annotations

import json

from sqlalchemy import select

from novelos.autonom import owner as owner_mod
from novelos.core.budget import BudgetExceeded
from novelos.db import ArcOutline, CanonProposal, Episode, Project, StoryBible, session_scope

from novelos.rooms.novel import bible as bible_mod
from novelos.rooms.novel.agents import architect as architect_mod
from novelos.rooms.novel.agents import editor as editor_mod
from novelos.rooms.novel.agents import writer as writer_mod

DEFAULT_TARGET_WORDS = 1500


class NovelPipeline:
    def __init__(self, factory, settings, text, max_regen: int = 2,
                 charge=None):
        self.factory = factory
        self.settings = settings
        self.text = text
        self.max_regen = int(max_regen)
        # charge(amount, what): reserve the cost of a text call against the
        # job/day caps (raises BudgetExceeded). None = no charging (tests
        # that drive the pipeline directly; the worker always passes one).
        self.charge = charge

    # ------------------------------------------------------------------ steps
    def ensure_project(self, project_slug: str, chapter: int, premise: str = "",
                       create_project: bool = True) -> int:
        """Create the project + Story Bible + draft episode if missing.
        Idempotent. Returns the episode id.

        When ``create_project`` is False and the project does not exist,
        raise instead of creating a bare shell: a produce job must NEVER
        resurrect a project that was deleted (resurrection race, v3 — a
        duplicate start re-ran production after cleanup and the bare shell
        came back as an empty project). Only explicit project creation
        (bridge ``buat_proyek``, ``/projects``, direct ``run_chapter``)
        may create a project shell."""
        with session_scope(self.factory) as s:
            project = s.scalar(select(Project).where(Project.slug == project_slug))
            if project is None:
                if not create_project:
                    raise ValueError(
                        f"unknown project {project_slug} — refusing to resurrect "
                        "a deleted project (produce jobs never create projects)")
                project = Project(slug=project_slug, name=project_slug,
                                  genre="novel", project_type="novel")
                s.add(project)
                s.flush()
                s.add(StoryBible(project_id=project.id))
            ep = s.scalar(select(Episode).where(
                Episode.project_id == project.id, Episode.number == chapter))
            if ep is None:
                ep = Episode(project_id=project.id, number=chapter,
                             premise=premise or f"Bab {chapter} — {project_slug}",
                             status="draft")
                s.add(ep)
                s.flush()
            return ep.id

    def _target_words(self, project_id: int) -> int:
        with session_scope(self.factory) as s:
            project = s.get(Project, project_id)
            return int(getattr(project, "chapter_target_words", 0) or DEFAULT_TARGET_WORDS)

    def _project_id(self, project_slug: str) -> int:
        with session_scope(self.factory) as s:
            project = s.scalar(select(Project).where(Project.slug == project_slug))
            if project is None:
                raise ValueError(f"unknown project {project_slug}")
            return project.id

    def ensure_arc(self, project_slug: str, premise: str,
                   chapter_count: int = 3) -> dict:
        """Return the project's arc outline, running the Architect only when
        none exists yet. Idempotent: a stored outline is reused as-is."""
        project_id = self._project_id(project_slug)
        with session_scope(self.factory) as s:
            existing = list(s.scalars(select(ArcOutline).where(
                ArcOutline.project_id == project_id
            ).order_by(ArcOutline.arc_number)).all())
            if existing:
                # v3: the outline spans several arcs (one row per arc).
                # Return the merged chapter list so any chapter is found.
                chapters: list[dict] = []
                for row in existing:
                    chapters.extend(list(row.chapters or []))
                return {"arc_title": existing[0].title,
                        "chapters": chapters}
        bible_ctx = bible_mod.load_bible_context(self.factory, project_id)
        if not bible_mod.has_usable_bible(bible_ctx):
            raise ValueError(
                "Story Bible has no characters yet — the Architect cannot outline "
                "an arc from an empty bible (Fase 3 asks Tuan for the real Story Bible)")
        if "OUTLINE PER BAB" in (bible_ctx.get("lore") or "").upper():
            # v3 production doc with zero parseable chapters: the project is
            # already needs_attention — NEVER invent an outline for it.
            raise ValueError(
                "production doc has no parseable chapters in OUTLINE PER BAB — "
                "fix the Bible document instead of inventing an outline")
        self._pay("architect")
        outline = architect_mod.outline_arc(
            self.text, premise, bible_ctx.get("genre") or "novel", bible_ctx,
            chapter_count)
        with session_scope(self.factory) as s:
            s.add(ArcOutline(project_id=project_id, arc_number=1,
                             title=outline.get("arc_title") or "",
                             chapters=outline["chapters"]))
        return outline

    def _chapter_outline(self, project_slug: str, chapter: int) -> dict:
        project_id = self._project_id(project_slug)
        with session_scope(self.factory) as s:
            outlines = list(s.scalars(select(ArcOutline).where(
                ArcOutline.project_id == project_id
            ).order_by(ArcOutline.arc_number)).all())
            if not outlines:
                raise ValueError("no arc outline yet — run the Architect first")
            for outline in outlines:
                for ch in outline.chapters or []:
                    if int(ch.get("number") or 0) == int(chapter):
                        return dict(ch)
        raise ValueError(f"chapter {chapter} is not in the arc outline")

    def write_draft(self, episode_id: int) -> dict:
        """Draft the chapter (Writer). Idempotent: a stored draft is reused."""
        with session_scope(self.factory) as s:
            ep = s.get(Episode, episode_id)
            if ep is None:
                raise ValueError(f"unknown episode {episode_id}")
            script = dict(ep.script or {})
            if isinstance(script.get("text"), str) and script["text"].strip():
                return script
            project_id, chapter = ep.project_id, ep.number
        chapter_outline = self._chapter_outline_by_project(project_id, chapter)
        bible_ctx = bible_mod.load_bible_context(self.factory, project_id)
        target_words = self._target_words(project_id)
        self._pay("writer draft")
        draft = writer_mod.draft_chapter(
            self.text, chapter_outline, bible_ctx,
            bible_ctx["approved_summaries"], target_words)
        script = {"text": draft["text"], "summary": draft["summary"],
                  "canon_proposal": draft["canon_proposal"], "regen": 0,
                  "editor": None, "outline_chapter": chapter_outline}
        with session_scope(self.factory) as s:
            ep = s.get(Episode, episode_id)
            ep.script = script
        return script

    def _chapter_outline_by_project(self, project_id: int, chapter: int) -> dict:
        with session_scope(self.factory) as s:
            project = s.get(Project, project_id)
            return self._chapter_outline(project.slug, chapter)

    def edit_loop(self, episode_id: int) -> dict:
        """Writer-Editor loop (bounded by max_regen). Reads the stored draft
        and regen count, so a resume continues instead of restarting. On
        pass the episode goes to awaiting_approval; on exhaustion it goes to
        needs_attention and the run stops. Returns
        {"passed", "regen", "issues", "episode_status"}."""
        with session_scope(self.factory) as s:
            ep = s.get(Episode, episode_id)
            if ep is None:
                raise ValueError(f"unknown episode {episode_id}")
            script = dict(ep.script or {})
            if ep.status == "awaiting_approval" and script.get("editor", {}).get("passed"):
                return {"passed": True, "regen": int(script.get("regen") or 0),
                        "issues": [], "episode_status": ep.status}
            if not isinstance(script.get("text"), str) or not script["text"].strip():
                raise ValueError("no draft to edit — run the Writer first")
            project_id, chapter = ep.project_id, ep.number
            text = script["text"]
            regen = int(script.get("regen") or 0)
        chapter_outline = self._chapter_outline_by_project(project_id, chapter)
        bible_ctx = bible_mod.load_bible_context(self.factory, project_id)
        target_words = self._target_words(project_id)
        summaries = bible_ctx["approved_summaries"]
        while True:
            self._pay("editor review")
            result = editor_mod.review(
                self.text, text, chapter_outline, bible_ctx, summaries,
                target_words)
            if result["passed"]:
                script["editor"] = result
                script["regen"] = regen
                with session_scope(self.factory) as s:
                    ep = s.get(Episode, episode_id)
                    ep.script = script
                    ep.status = "awaiting_approval"
                return {"passed": True, "regen": regen, "issues": [],
                        "episode_status": "awaiting_approval"}
            if regen >= self.max_regen:
                script["editor"] = result
                script["regen"] = regen
                with session_scope(self.factory) as s:
                    ep = s.get(Episode, episode_id)
                    ep.script = script
                    ep.status = "needs_attention"
                return {"passed": False, "regen": regen,
                        "issues": result["issues"],
                        "episode_status": "needs_attention"}
            # Revise and try again (bounded by max_regen).
            self._pay("writer revise")
            revised = writer_mod.revise_chapter(
                self.text, {"text": text, "summary": script.get("summary", ""),
                            "canon_proposal": script.get("canon_proposal") or {}},
                result["issues"], chapter_outline, bible_ctx, summaries,
                target_words)
            regen += 1
            text = revised["text"]
            script = {"text": text, "summary": revised["summary"],
                      "canon_proposal": revised["canon_proposal"], "regen": regen,
                      "editor": result, "outline_chapter": chapter_outline}
            with session_scope(self.factory) as s:
                ep = s.get(Episode, episode_id)
                ep.script = script

    def propose_canon(self, episode_id: int, project_slug: str) -> dict | None:
        """Turn the draft's canon proposal into a CanonProposal for the
        Owner. Idempotent: an existing 'proposed' proposal for this episode
        is returned instead of duplicated. Returns None when the draft has
        no canon proposal."""
        with session_scope(self.factory) as s:
            ep = s.get(Episode, episode_id)
            if ep is None:
                raise ValueError(f"unknown episode {episode_id}")
            script = dict(ep.script or {})
            diff = script.get("canon_proposal") or {}
            if not diff:
                return None
            note = f"episode:{episode_id} chapter:{ep.number}"
            existing = s.scalar(select(CanonProposal).where(
                CanonProposal.project_id == ep.project_id,
                CanonProposal.note == note,
                CanonProposal.status == "proposed"))
            if existing is not None:
                return {"proposal_id": existing.id, "project": project_slug,
                        "status": existing.status}
        return owner_mod.propose_canon(self.factory, project_slug, diff, note=note)

    # ------------------------------------------------------------------ whole run
    def run_chapter(self, project_slug: str, chapter: int, premise: str = "") -> dict:
        """Run the full flow for one chapter. Returns an outcome dict with
        status 'awaiting_approval' (draft passed, Owner gate next),
        'needs_attention' (loop exhausted) or raises BudgetExceeded."""
        ep_id = self.ensure_project(project_slug, chapter, premise)
        outline = self.ensure_arc(project_slug, premise)
        chapter_outline = None
        for ch in outline.get("chapters") or []:
            if int(ch.get("number") or 0) == int(chapter):
                chapter_outline = ch
        if chapter_outline is None:
            raise ValueError(f"chapter {chapter} is not in the arc outline")
        self.write_draft(ep_id)
        edit = self.edit_loop(ep_id)
        proposal = None
        if edit["passed"]:
            proposal = self.propose_canon(ep_id, project_slug)
        return {"status": edit["episode_status"], "episode_id": ep_id,
                "chapter": chapter, "regen": edit["regen"],
                "issues": edit["issues"],
                "proposal_id": (proposal or {}).get("proposal_id")}

    # ------------------------------------------------------------------ helpers
    def _pay(self, what: str) -> None:
        """Reserve the cost of one text call. Raises
        BudgetExceeded when a cap would be exceeded."""
        if self.charge is None:
            return
        self.charge(float(getattr(self.settings, "est_cost_text", 0.0) or 0.0), what)
