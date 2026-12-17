"""Architect agent (Fase 2): outline one arc into chapters, ONCE per arc.

Input: premise + genre + Story Bible context. Output: an arc outline
(arc title + chapter list; each chapter has a goal, beats, characters and
locations). The outline is stored in the DB (arc_outlines) and reused by
later chapters in the same arc — the Architect never re-runs for a chapter
whose arc already has an outline.
"""

from __future__ import annotations

import json

from novelos.rooms.novel.texting import complete_novel_json

SYSTEM = (
    "You are the Architect Agent of an autonomous novel studio. "
    "Given a premise, a genre and a Story Bible, outline ONE story arc as a "
    "list of chapters. Return ONLY JSON: "
    "'{\"arc_title\": str, \"chapters\": [{\"number\": int, \"title\": str, "
    "\"goal\": str, \"beats\": [str], \"characters\": [str], \"locations\": [str]}]}'. "
    "Every chapter's characters and locations must come from the Story Bible. "
    "Each chapter needs a clear goal and 3-5 beats that move the arc forward."
)


def outline_arc(text, premise: str, genre: str, bible_ctx: dict,
                chapter_count: int = 3) -> dict:
    """Outline an arc. Raises ValueError when the outline is malformed or
    names characters/locations outside the Story Bible."""
    payload = {
        "premise": premise,
        "genre": genre,
        "bible": bible_ctx,
        "chapter_count": int(chapter_count),
    }
    raw = complete_novel_json(
        text, "arc_outline", SYSTEM,
        "Outline the arc.\n" + json.dumps(payload, ensure_ascii=False), payload)
    return _validate_outline(raw, bible_ctx)


def _validate_outline(raw: dict, bible_ctx: dict) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("chapters"), list) or not raw["chapters"]:
        raise ValueError("architect returned no chapters")
    known_chars = {c["name"] for c in bible_ctx.get("characters", [])}
    known_locs = {loc["name"] for loc in bible_ctx.get("locations", [])}
    chapters = []
    for i, ch in enumerate(raw["chapters"], start=1):
        if not isinstance(ch, dict):
            raise ValueError(f"architect chapter {i} is not an object")
        number = int(ch.get("number") or i)
        title = str(ch.get("title") or f"Bab {number}")
        goal = str(ch.get("goal") or "")
        beats = [str(b) for b in (ch.get("beats") or [])]
        chars = [str(c) for c in (ch.get("characters") or [])]
        locs = [str(loc) for loc in (ch.get("locations") or [])]
        if not goal or not beats:
            raise ValueError(f"architect chapter {number} has no goal/beats")
        for name in chars:
            if name not in known_chars:
                raise ValueError(f"architect chapter {number} names unknown character {name!r}")
        for name in locs:
            if name not in known_locs:
                raise ValueError(f"architect chapter {number} names unknown location {name!r}")
        chapters.append({"number": number, "title": title, "goal": goal,
                         "beats": beats, "characters": chars, "locations": locs})
    return {"arc_title": str(raw.get("arc_title") or ""), "chapters": chapters}
