"""Story Bible context for the novel room (Fase 2).

The Story Bible is the project's memory: lore, style, world rules,
timeline, characters and locations. It is read-only here — the room never
writes to it. Canon ONLY changes through an Owner-approved CanonProposal
(see novelos/autonom/owner.py). Approved chapter summaries are read from
approved episodes so the Writer keeps continuity without a vector DB.
"""

from __future__ import annotations

from sqlalchemy import select

from novelos.db import Character, Episode, Location, Project, StoryBible, session_scope


def load_bible_context(factory, project_id: int) -> dict:
    """Assemble the full context the agents need: bible fields + the
    project's characters and locations + summaries of approved chapters."""
    with session_scope(factory) as s:
        project = s.get(Project, project_id)
        bible = s.scalar(select(StoryBible).where(StoryBible.project_id == project_id))
        characters = list(s.scalars(select(Character).where(
            Character.project_id == project_id).order_by(Character.id)).all())
        locations = list(s.scalars(select(Location).where(
            Location.project_id == project_id).order_by(Location.id)).all())
        approved = list(s.scalars(select(Episode).where(
            Episode.project_id == project_id,
            Episode.status.in_(("approved", "exported"))).order_by(Episode.number)).all())
        summaries = []
        for ep in approved:
            summary = ""
            if isinstance(ep.script, dict):
                summary = str(ep.script.get("summary") or "")
            if not summary and isinstance(ep.script, dict) and ep.script.get("text"):
                summary = str(ep.script["text"])[:400]
            elif not summary and isinstance(ep.script, str):
                summary = ep.script[:400]
            summaries.append({"chapter": ep.number, "summary": summary})
        return {
            "project_slug": project.slug if project else "",
            "project_name": project.name if project else "",
            "genre": project.genre if project else "",
            "lore": bible.lore if bible else "",
            "style": bible.style if bible else "",
            "world_rules": list(bible.world_rules) if bible and bible.world_rules else [],
            "timeline": list(bible.timeline) if bible and bible.timeline else [],
            "characters": [
                {"code": c.code, "name": c.name, "state": dict(c.state or {}),
                 "identity": dict(c.identity or {})}
                for c in characters
            ],
            "locations": [
                {"code": l.code, "name": l.name, "description": l.description or ""}
                for l in locations
            ],
            "approved_summaries": summaries,
        }


def character_names(bible_ctx: dict) -> list[str]:
    return [c["name"] for c in bible_ctx.get("characters", [])]


def location_names(bible_ctx: dict) -> list[str]:
    return [loc["name"] for loc in bible_ctx.get("locations", [])]


def has_usable_bible(bible_ctx: dict) -> bool:
    """A bible is usable for production when it names at least one
    character. A project with an empty bible must NOT be invented here —
    Fase 3 asks Tuan for the real Story Bible first."""
    return bool(bible_ctx.get("characters"))
