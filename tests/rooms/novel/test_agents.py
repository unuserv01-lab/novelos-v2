"""Architect / Writer / Editor unit tests (fake text only)."""

import pytest

from novelos.rooms.novel.agents import architect as architect_mod
from novelos.rooms.novel.agents import editor as editor_mod
from novelos.rooms.novel.agents import writer as writer_mod


class FakeText:
    """A controllable text provider: returns canned JSON per task."""

    name = "fake-text"

    def __init__(self, by_task=None):
        self.by_task = dict(by_task or {})
        self.calls = []

    def complete_json(self, task, system, user, payload):
        self.calls.append(task)
        if task not in self.by_task:
            raise ValueError(f"fake: no canned response for {task}")
        return self.by_task[task]


def _outline(chapter=1):
    return {"number": chapter, "title": f"Bab {chapter}", "goal": "Rehan kabur",
            "beats": ["Rehan memulai dari Lapas.", "Rehan bertemu Santoso."],
            "characters": ["Rehan", "Santoso"], "locations": ["Lapas"]}


# ------------------------------------------------------------------ Architect
def test_architect_outline_uses_bible(novel, bible_ctx):
    outline = architect_mod.outline_arc(
        novel["text"], "Rehan kabur dari lapas.", "fantasy", bible_ctx)
    assert outline["arc_title"]
    assert len(outline["chapters"]) == 3
    for ch in outline["chapters"]:
        assert ch["goal"] and len(ch["beats"]) >= 3
        assert set(ch["characters"]) <= {"Rehan", "Santoso"}
        assert set(ch["locations"]) <= {"Lapas", "Jakarta"}


def test_architect_rejects_unknown_character(bible_ctx):
    bad = {"arc_title": "X", "chapters": [dict(_outline(), characters=["Kapten Zork"])]}
    fake = FakeText({"arc_outline": bad})
    with pytest.raises(ValueError, match="unknown character"):
        architect_mod.outline_arc(fake, "premise", "fantasy", bible_ctx)


def test_architect_rejects_empty_chapters(bible_ctx):
    fake = FakeText({"arc_outline": {"arc_title": "X", "chapters": []}})
    with pytest.raises(ValueError, match="no chapters"):
        architect_mod.outline_arc(fake, "premise", "fantasy", bible_ctx)


# --------------------------------------------------------------------- Writer
def test_writer_draft_shape(novel, bible_ctx):
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 1500)
    assert len(draft["text"].split()) == 1500
    assert draft["summary"]
    assert isinstance(draft["canon_proposal"], dict)
    assert set(draft["canon_proposal"]) <= {"lore", "style", "world_rules", "timeline"}


def test_writer_draft_respects_target_words(novel, bible_ctx):
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 100)
    assert len(draft["text"].split()) == 100


def test_writer_revise_returns_same_shape(novel, bible_ctx):
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 100)
    revised = writer_mod.revise_chapter(
        novel["text"], draft, [{"kind": "length", "detail": "too short"}],
        _outline(), bible_ctx, [], 100)
    assert revised["text"] and revised["summary"]
    assert isinstance(revised["canon_proposal"], dict)


# --------------------------------------------------------------------- Editor
def test_editor_clean_draft_passes(novel, bible_ctx):
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 1500)
    issues = editor_mod.check_draft(draft["text"], bible_ctx, 1500)
    assert issues == []


def test_editor_unknown_character(novel, bible_ctx):
    text = "Rehan berdiri di Lapas. Tiba-tiba Zork muncul dari kegelapan."
    issues = editor_mod.check_draft(text, bible_ctx, 1500)
    kinds = [i["kind"] for i in issues]
    assert "unknown_character" in kinds
    assert any("Zork" in i["detail"] for i in issues)


def test_editor_unknown_location(novel, bible_ctx):
    text = "Rehan berjalan ke Xylo yang tidak dikenal siapa pun."
    issues = editor_mod.check_draft(text, bible_ctx, 1500)
    assert any(i["kind"] == "unknown_location" and "Xylo" in i["detail"]
               for i in issues)


def test_editor_name_change(novel, bible_ctx):
    text = "Rihan berdiri di Lapas dan menatap Santoso."
    issues = editor_mod.check_draft(text, bible_ctx, 1500)
    assert any(i["kind"] == "name_change" and "Rihan" in i["detail"]
               for i in issues)


def test_editor_length_too_short_and_too_long(novel, bible_ctx):
    short = "Rehan berdiri di Lapas."
    issues = editor_mod.check_draft(short, bible_ctx, 1500)
    assert any(i["kind"] == "length" for i in issues)
    long_text = " ".join(["Rehan berdiri di Lapas."] * 2000)
    issues = editor_mod.check_draft(long_text, bible_ctx, 1500)
    assert any(i["kind"] == "length" for i in issues)


def test_editor_review_combines_deterministic_and_critique(novel, bible_ctx):
    fake = FakeText({"editor_critique": {
        "passed": False,
        "issues": [{"kind": "continuity", "detail": "Alur melompat."}]}})
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 1500)
    result = editor_mod.review(fake, draft["text"], _outline(), bible_ctx,
                               [], 1500)
    assert result["passed"] is False
    assert any(i["kind"] == "continuity" for i in result["issues"])


def test_editor_review_passes_clean_draft(novel, bible_ctx):
    draft = writer_mod.draft_chapter(
        novel["text"], _outline(), bible_ctx, [], 1500)
    result = editor_mod.review(novel["text"], draft["text"], _outline(),
                               bible_ctx, [], 1500)
    assert result["passed"] is True
    assert result["issues"] == []
