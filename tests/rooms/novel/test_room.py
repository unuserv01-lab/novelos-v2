"""Novel room contract: registry entry + the core Runner path (how the CLI
produces a novel episode: manhwa Pipeline -> get_room('novel') -> Runner)."""

import pytest
from sqlalchemy import select

from novelos.core.registry import available_keys, get_room
from novelos.core.runner import Runner
from novelos.core.budget import BudgetGuard
from novelos.db import Episode, Project, session_scope
from novelos.rooms.novel.room import NovelRoom

from tests.rooms.novel.conftest import make_fixture_bible


def test_registry_has_novel(novel):
    assert "novel" in available_keys()
    room = get_room("novel", novel["pipeline"])
    assert isinstance(room, NovelRoom)
    assert room.key == "novel"
    assert [s.name for s in room.steps()] == [
        "architect", "write", "edit", "propose_canon"]


def test_room_steps_run_via_runner(make_studio):
    """The CLI path: a studio Pipeline produces a novel episode through the
    registry + Runner, and it parks at awaiting_approval."""
    studio = make_studio()
    make_fixture_bible(studio.factory, slug="novel-cli")
    ep_id = studio.create_episode("novel-cli", "Rehan kabur dari lapas.")
    summary = studio.produce(ep_id)
    assert summary["status"] == "awaiting_approval"
    with session_scope(studio.factory) as s:
        ep = s.get(Episode, ep_id)
        assert ep.status == "awaiting_approval"
        assert len(ep.script["text"].split()) == 1500


def test_room_export_needs_approval(make_studio):
    studio = make_studio()
    make_fixture_bible(studio.factory, slug="novel-cli")
    ep_id = studio.create_episode("novel-cli", "Rehan kabur dari lapas.")
    studio.produce(ep_id)
    room = get_room("novel", studio)
    from novelos.core.approval import ApprovalError
    with pytest.raises(ApprovalError):
        room.export(ep_id)
    # Approve, then export works and returns a file.
    from novelos.core import approval as approval_mod
    with session_scope(studio.factory) as s:
        ep = s.get(Episode, ep_id)
        approval_mod.mark_approved(ep)
    record = room.export(ep_id)
    assert record["status"] == "exported"
    from pathlib import Path
    assert Path(record["path"]).exists()
