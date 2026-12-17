"""Writer agent (Fase 2): draft ONE chapter from the outline + Story Bible
+ summaries of approved chapters.

Output: a chapter draft (text + summary) and a SEPARATE proposed canon
update (Story Bible diff: character state, timeline). The canon proposal is
never applied here — it becomes a CanonProposal for the Owner to approve.
"""

from __future__ import annotations

import json
import logging

log = logging.getLogger(__name__)

# 1 Dec 2026 (Bab 1 job 11): the 3rd Writer call came back as valid JSON
# with "text" empty, and the job died even though a good 1,182-word draft
# was already stored. Retry empty-text returns instead of failing outright.
_MAX_ATTEMPTS = 3

from novelos.rooms.novel.texting import complete_novel_json

_CANON_FIELDS = ("lore", "style", "world_rules", "timeline")

SYSTEM = (
    "You are the Writer Agent of an autonomous novel studio. "
    "Draft ONE chapter from the chapter outline, the Story Bible and the "
    "summaries of approved chapters. Keep every character and location "
    "consistent with the Story Bible; never invent a new named character or "
    "location. Write in the Story Bible's style and aim for the target word "
    "count. Return ONLY JSON: "
    "'{\"text\": str, \"summary\": str, \"canon_proposal\": "
    "{\"lore\": str, \"timeline\": [str], \"world_rules\": [str], \"style\": str}}'. "
    "The canon_proposal is a SEPARATE diff (character state, timeline) — "
    "only include fields that actually change in this chapter."
)

REVISE_SYSTEM = (
    "You are the Writer Agent revising a chapter draft. The Editor found "
    "issues (listed below). Fix every issue and keep everything else: same "
    "characters, same locations, same Story Bible style, same target word "
    "count. Return ONLY JSON in the same shape as a draft: "
    "'{\"text\": str, \"summary\": str, \"canon_proposal\": {...}}'."
)


def _payload(chapter: dict, bible_ctx: dict, summaries: list,
             target_words: int) -> dict:
    return {
        "chapter": chapter,
        "bible": bible_ctx,
        "summaries": summaries,
        "target_words": int(target_words),
    }


def _validate_draft(raw: dict) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("text"), str) or not raw["text"].strip():
        raise ValueError("writer returned no chapter text")
    proposal = raw.get("canon_proposal") or {}
    if not isinstance(proposal, dict):
        raise ValueError("writer canon_proposal must be an object")
    clean = {k: v for k, v in proposal.items() if k in _CANON_FIELDS}
    return {
        "text": raw["text"],
        "summary": str(raw.get("summary") or ""),
        "canon_proposal": clean,
    }


def _complete_with_retry(text, task: str, system: str, user: str, payload: dict) -> dict:
    """One model call with retries on empty chapter text. Logs the raw reply
    (truncated) on each empty return so the failure can be proven instead
    of guessed."""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        raw = complete_novel_json(text, task, system, user, payload)
        try:
            return _validate_draft(raw)
        except ValueError as e:
            if str(e) != "writer returned no chapter text":
                raise
            log.warning(
                "writer %s attempt %d/%d empty text; raw=%s",
                task, attempt, _MAX_ATTEMPTS,
                json.dumps(raw, ensure_ascii=False)[:500])
            if attempt >= _MAX_ATTEMPTS:
                raise
    raise ValueError("writer returned no chapter text")  # unreachable


def draft_chapter(text, chapter: dict, bible_ctx: dict, summaries: list,
                  target_words: int) -> dict:
    """Draft one chapter. Returns {"text", "summary", "canon_proposal"}."""
    payload = _payload(chapter, bible_ctx, summaries, target_words)
    return _complete_with_retry(
        text, "chapter_draft", SYSTEM,
        "Draft the chapter.\n" + json.dumps(payload, ensure_ascii=False), payload)


def revise_chapter(text, draft: dict, issues: list, chapter: dict,
                   bible_ctx: dict, summaries: list, target_words: int) -> dict:
    """Revise a draft against the Editor's issues. Same return shape."""
    payload = _payload(chapter, bible_ctx, summaries, target_words)
    payload["draft"] = draft
    payload["issues"] = issues
    return _complete_with_retry(
        text, "chapter_revise", REVISE_SYSTEM,
        "Revise the chapter.\n" + json.dumps(payload, ensure_ascii=False), payload)
