"""Novel pipeline tests (fake text only): bounded loop, canon gate,
Architect-once, per-project target length."""

import pytest
from sqlalchemy import select

from novelos.autonom import owner as owner_mod
from novelos.db import (ArcOutline, CanonProposal, Episode, Project,
                        StoryBible, session_scope)


def _episode(novel, number):
    with session_scope(novel["factory"]) as s:
        return s.scalar(select(Episode).where(
            Episode.project_id == novel["project_id"],
            Episode.number == number))


def _bible(novel):
    with session_scope(novel["factory"]) as s:
        return s.scalar(select(StoryBible).where(
            StoryBible.project_id == novel["project_id"]))


def test_full_run_parks_at_awaiting_approval(novel):
    pipe = novel["pipeline"]
    out = pipe.run_chapter("novel-test", 1, premise="Rehan kabur dari lapas.")
    assert out["status"] == "awaiting_approval"
    assert out["regen"] == 0
    assert out["issues"] == []
    assert out["proposal_id"]
    ep = _episode(novel, 1)
    assert ep.status == "awaiting_approval"
    assert len(ep.script["text"].split()) == 1500
    assert ep.script["editor"]["passed"] is True


def test_canon_unchanged_without_approval(novel):
    pipe = novel["pipeline"]
    before = _bible(novel)
    before_timeline = list(before.timeline)
    out = pipe.run_chapter("novel-test", 1, premise="Rehan kabur dari lapas.")
    # The proposal exists but the Story Bible is untouched.
    after = _bible(novel)
    assert list(after.timeline) == before_timeline
    assert after.lore == before.lore
    with session_scope(novel["factory"]) as s:
        proposal = s.get(CanonProposal, out["proposal_id"])
        assert proposal.status == "proposed"
    # Approving the proposal DOES change the bible.
    owner_mod.decide_canon(novel["factory"], out["proposal_id"], approve=True)
    changed = _bible(novel)
    assert list(changed.timeline) != before_timeline


def test_architect_runs_once_per_arc(novel):
    pipe = novel["pipeline"]
    pipe.run_chapter("novel-test", 1, premise="Rehan kabur dari lapas.")
    pipe.run_chapter("novel-test", 2, premise="Rehan kabur dari lapas.")
    with session_scope(novel["factory"]) as s:
        outlines = list(s.scalars(select(ArcOutline)).all())
    assert len(outlines) == 1
    assert len(outlines[0].chapters) == 3


def test_bounded_loop_stops_at_max_regen(novel):
    pipe = novel["pipeline"]
    novel["text"].unknown_name = "Zork"
    novel["text"].revise_fixes = False
    out = pipe.run_chapter(
        "novel-test", 1, premise="Rehan kabur dari lapas.")
    assert out["status"] == "needs_attention"
    assert out["regen"] == 2  # max_regen default
    assert any(i["kind"] == "unknown_character" for i in out["issues"])
    ep = _episode(novel, 1)
    assert ep.status == "needs_attention"
    # The bad name is still in the draft — it was not silently fixed.
    assert "Zork" in ep.script["text"]
    # No canon proposal for a failed chapter.
    assert out["proposal_id"] is None


def test_revision_fixes_and_passes(novel):
    pipe = novel["pipeline"]
    novel["text"].unknown_name = "Zork"
    novel["text"].revise_fixes = True
    out = pipe.run_chapter(
        "novel-test", 1, premise="Rehan kabur dari lapas.")
    assert out["status"] == "awaiting_approval"
    assert out["regen"] == 1  # one revision fixed it
    ep = _episode(novel, 1)
    assert "Zork" not in ep.script["text"]


def test_per_project_target_words(novel):
    with session_scope(novel["factory"]) as s:
        project = s.get(Project, novel["project_id"])
        project.chapter_target_words = 100
    out = novel["pipeline"].run_chapter(
        "novel-test", 1, premise="Rehan kabur dari lapas.")
    assert out["status"] == "awaiting_approval"
    ep = _episode(novel, 1)
    assert len(ep.script["text"].split()) == 100


def test_empty_bible_fails_loudly(novel):
    # A project with no characters must not get an invented Story Bible.
    with session_scope(novel["factory"]) as s:
        s.add(Project(slug="empty-bible", name="Empty", genre="fantasy",
                      project_type="novel"))
    with pytest.raises(ValueError, match="no characters"):
        novel["pipeline"].run_chapter("empty-bible", 1, premise="X.")


def test_chapter_beyond_outline_fails(novel):
    pipe = novel["pipeline"]
    pipe.run_chapter("novel-test", 1, premise="Rehan kabur dari lapas.")
    with pytest.raises(ValueError, match="not in the arc outline"):
        pipe.run_chapter("novel-test", 99, premise="Rehan kabur dari lapas.")
