"""Owner gates: chapter approve/reject/export + canon propose/decide."""

from pathlib import Path

import pytest
from sqlalchemy import select

from novelos.autonom import owner as owner_mod
from novelos.autonom.owner import ApprovalError
from novelos.db import Episode, Project, StoryBible, session_scope


def _make_episode(fase1, status, number=1):
    f = fase1["factory"]
    with session_scope(f) as s:
        p = Project(slug="novel-a", name="Novel A", genre="novel", project_type="novel")
        s.add(p)
        s.flush()
        s.add(StoryBible(project_id=p.id, lore="old lore"))
        ep = Episode(project_id=p.id, number=number, premise="premis", status=status)
        s.add(ep)
        s.flush()
        return ep.id


def test_export_rejected_without_approval(fase1):
    eid = _make_episode(fase1, "awaiting_approval")
    with pytest.raises(ApprovalError):
        owner_mod.export_chapter(fase1["factory"], eid, fase1["settings"].storage_dir)


def test_approve_then_export(fase1):
    f = fase1["factory"]
    s = fase1["settings"]
    eid = _make_episode(fase1, "awaiting_approval")
    out = owner_mod.approve_chapter(f, eid)
    assert out["status"] == "approved"
    res = owner_mod.export_chapter(f, eid, s.storage_dir)
    assert res["status"] == "exported"
    path = Path(res["path"])
    assert path.exists()
    assert "premis" in path.read_text(encoding="utf-8")


def test_approve_requires_awaiting(fase1):
    eid = _make_episode(fase1, "draft")
    with pytest.raises(ApprovalError):
        owner_mod.approve_chapter(fase1["factory"], eid)


def test_reject_sets_needs_attention(fase1):
    f = fase1["factory"]
    eid = _make_episode(fase1, "awaiting_approval")
    out = owner_mod.reject_chapter(f, eid, note="kurang tegang")
    assert out["status"] == "needs_attention"


def test_canon_only_changes_on_approve(fase1):
    f = fase1["factory"]
    _make_episode(fase1, "draft")
    p = owner_mod.propose_canon(f, "novel-a", {"lore": "new lore", "bogus": 1}, note="x")
    pid = p["proposal_id"]
    p2 = owner_mod.propose_canon(f, "novel-a", {"lore": "rejected lore"})
    out = owner_mod.decide_canon(f, p2["proposal_id"], approve=False)
    assert out["status"] == "rejected"
    out = owner_mod.decide_canon(f, pid, approve=True)
    assert out["status"] == "approved"
    assert out["applied"] == {"lore": "new lore"}
    assert out["ignored"] == ["bogus"]
    with session_scope(f) as s:
        bible = s.scalar(select(StoryBible))
        assert bible.lore == "new lore"
    with pytest.raises(ValueError):
        owner_mod.decide_canon(f, pid, approve=True)
