"""Novel room (Fase 2): the autonomous novel production room (key 'novel').

Wraps the NovelPipeline (Architect -> Writer -> Editor -> Owner gate)
behind the room contract. The Fase 1 worker drives production directly
through the pipeline; this room exposes the same flow to the core Runner
so the room is a first-class project type. Steps are the pipeline's own
step methods; estimates return 0 for work that is already finished, so a
resumed run is never blocked by a step that would charge nothing. The
human gate sits on propose_canon: after it the episode awaits the Owner,
and export is a separate call that requires human approval.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from novelos.core.contract import StepSpec
from novelos.db import ArcOutline, Episode, Project

if TYPE_CHECKING:
    from novelos.rooms.novel.pipeline import NovelPipeline


class NovelRoom:
    key = "novel"

    def __init__(self, pipeline: "NovelPipeline"):
        self.pipeline = pipeline

    def steps(self) -> list[StepSpec]:
        p = self.pipeline
        s = p.settings
        return [
            StepSpec(name="architect", est_cost=s.est_cost_text,
                     estimate=lambda ses, ep: self._estimate_architect(ses, ep),
                     run=lambda ses, ep, g: self._run(ses, ep, lambda: p.ensure_arc(
                         self._slug(ses, ep), ep.premise or ""))),
            StepSpec(name="write", est_cost=s.est_cost_text,
                     estimate=lambda ses, ep: 0.0 if self._has_draft(ep) else s.est_cost_text,
                     run=lambda ses, ep, g: self._run(ses, ep, lambda: p.write_draft(ep.id))),
            StepSpec(name="edit", est_cost=s.est_cost_text * (p.max_regen + 2),
                     estimate=lambda ses, ep: 0.0 if ep.status == "awaiting_approval" else s.est_cost_text * (p.max_regen + 2),
                     run=lambda ses, ep, g: self._run(ses, ep, lambda: self._run_edit(ep))),
            StepSpec(name="propose_canon", est_cost=0.0, human_gate=True,
                     run=lambda ses, ep, g: self._run(
                         ses, ep, lambda: p.propose_canon(ep.id, self._slug(ses, ep)))),
        ]

    def _run(self, session, episode, fn):
        """Run a pipeline step, then expire the episode in the caller's
        session: the pipeline writes through its own sessions, so the
        long-lived session (e.g. the CLI's produce) would otherwise keep
        reading the stale in-memory status."""
        result = fn()
        session.expire(episode)
        return result

    def _slug(self, session, episode) -> str:
        project = session.get(Project, episode.project_id)
        return project.slug if project else ""

    def _has_draft(self, episode) -> bool:
        script = episode.script or {}
        return isinstance(script.get("text"), str) and bool(script["text"].strip())

    def _estimate_architect(self, session, episode) -> float:
        s = self.pipeline.settings
        outline = session.scalar(select(ArcOutline).where(
            ArcOutline.project_id == episode.project_id, ArcOutline.arc_number == 1))
        return 0.0 if outline is not None else s.est_cost_text

    def _run_edit(self, episode) -> bool:
        """Run the Writer-Editor loop. True = passed (continue to the Owner
        gate); False = loop exhausted (Runner stops -> needs_attention)."""
        result = self.pipeline.edit_loop(episode.id)
        return bool(result["passed"])

    def export(self, episode_id: int) -> dict:
        from novelos.autonom import owner as owner_mod
        return owner_mod.export_chapter(
            self.pipeline.factory, episode_id, self.pipeline.settings.storage_dir)


def create_room(pipeline: "NovelPipeline") -> NovelRoom:
    """Build the room around a NovelPipeline — or around any engine that
    carries factory/settings/text (the manhwa Pipeline passes itself via
    get_room, and it has all three)."""
    from novelos.rooms.novel.pipeline import NovelPipeline

    if isinstance(pipeline, NovelPipeline):
        return NovelRoom(pipeline)
    return NovelRoom(NovelPipeline(pipeline.factory, pipeline.settings,
                                   pipeline.text))
