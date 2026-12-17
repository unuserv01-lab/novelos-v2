"""Text-provider bridge for the novel room (Fase 2, v3).

The text provider (Lebrel — the only provider in v3) answers the
system+user prompt as JSON via its generic
``complete_json(task, system, user, payload)``. There is no offline
fallback here: if the provider fails, the call raises and the chapter
goes to needs_attention — production never invents chapter text.
"""

from __future__ import annotations


def complete_novel_json(text, task: str, system: str, user: str, payload: dict) -> dict:
    """One JSON call for a novel-room task, delegated to the text provider."""
    return text.complete_json(task, system, user, payload)


def word_count(text: str) -> int:
    return len(text.split())
