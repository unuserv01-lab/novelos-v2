"""Owner gates (Fase 1): the single place that changes approval state.

Nothing here writes to Firebase or Drive — callers (API, mailbox, worker)
trigger the mirror / Drive save after these return, so the gate logic stays
pure and testable. Canon ONLY changes after the Owner approves a proposal;
export ONLY happens after a chapter is approved. Both rules live in
core/approval.py and are reused here, not re-implemented.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from novelos.core.approval import ApprovalError, check_approvable, check_exportable, mark_approved
from novelos.db import CanonProposal, Episode, Project, StoryBible, session_scope

from novelos.autonom import export as export_mod

__all__ = ["ApprovalError", "approve_chapter", "reject_chapter",
           "propose_canon", "decide_canon", "export_chapter"]

_CANON_FIELDS = ("lore", "style", "world_rules", "timeline")


def approve_chapter(factory, episode_id: int) -> dict:
    """Approve a chapter. Only an episode awaiting approval can be approved."""
    with session_scope(factory) as s:
        ep = s.get(Episode, episode_id)
        check_approvable(ep)
        mark_approved(ep)
        return {"episode_id": ep.id, "project_id": ep.project_id,
                "number": ep.number, "status": ep.status}


def reject_chapter(factory, episode_id: int, note: str = "") -> dict:
    """Reject a chapter: it goes back to needs_attention for revision.
    Rejection never deletes the draft."""
    with session_scope(factory) as s:
        ep = s.get(Episode, episode_id)
        if ep is None:
            raise ValueError(f"unknown episode {episode_id}")
        ep.status = "needs_attention"
        return {"episode_id": ep.id, "project_id": ep.project_id,
                "number": ep.number, "status": ep.status, "note": note}


def propose_canon(factory, project_slug: str, diff: dict, note: str = "") -> dict:
    """Propose a Story Bible change. Nothing changes until it is approved."""
    if not isinstance(diff, dict) or not diff:
        raise ValueError("diff must be a non-empty object")
    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == project_slug))
        if project is None:
            raise ValueError(f"unknown project {project_slug}")
        proposal = CanonProposal(project_id=project.id, diff=dict(diff), note=note)
        s.add(proposal)
        s.flush()
        return {"proposal_id": proposal.id, "project": project_slug,
                "status": proposal.status}


def decide_canon(factory, proposal_id: int, approve: bool) -> dict:
    """Approve (apply the diff to the Story Bible) or reject (leave it
    untouched) a canon proposal. A decided proposal cannot be decided again."""
    with session_scope(factory) as s:
        proposal = s.get(CanonProposal, proposal_id)
        if proposal is None:
            raise ValueError(f"unknown canon proposal {proposal_id}")
        if proposal.status != "proposed":
            raise ValueError(f"proposal {proposal_id} already {proposal.status}")
        applied: dict = {}
        ignored: list = []
        if approve:
            bible = s.scalar(select(StoryBible).where(
                StoryBible.project_id == proposal.project_id))
            if bible is None:
                bible = StoryBible(project_id=proposal.project_id)
                s.add(bible)
            for key, value in (proposal.diff or {}).items():
                if key in _CANON_FIELDS:
                    setattr(bible, key, value)
                    applied[key] = value
                else:
                    ignored.append(key)
        proposal.status = "approved" if approve else "rejected"
        proposal.decided_at = datetime.now(timezone.utc)
        return {"proposal_id": proposal.id, "status": proposal.status,
                "applied": applied, "ignored": ignored}


def export_chapter(factory, episode_id: int, storage_dir) -> dict:
    """Export an approved chapter to a text file. Rejected without approval."""
    with session_scope(factory) as s:
        ep = s.get(Episode, episode_id)
        check_exportable(ep)
        project = s.get(Project, ep.project_id)
        slug = project.slug if project else "project"
    filename, content = export_mod.chapter_text(factory, episode_id)
    path = export_mod.write_export(storage_dir, slug, filename, content)
    return {"episode_id": episode_id, "status": "exported", "path": str(path)}
