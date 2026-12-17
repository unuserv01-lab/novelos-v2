"""Bridge (SPEC v2 §4): app commands, scheduler, CRON_HARD_EXPIRY.

All tests use a fake Firestore client (zero Lebrel calls) and a fake
Firestore client — nothing here touches the network or the real mailbox.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from novelos.autonom import bridge as bridge_mod
from novelos.autonom import budget_ledger
from novelos.autonom import jobs as jobs_mod
from novelos.autonom.mailbox import ACTIONS, Mailbox
from novelos.core.budget import BudgetExceeded
from novelos.db import Character, Episode, Job, Project, session_scope

WIB = bridge_mod.WIB


def _payload(**over):
    base = {
        "slug": "nos-003",
        "title": "NOS-003",
        "genre": "misteri",
        "premise": "Penjaga malam menemukan pintu yang hanya muncul saat hujan.",
        "bible_text": "Dunia: kota hujan. Aturan: pintu hanya muncul saat hujan.",
        "template": "Bab 1: perkenalan + pintu pertama muncul.",
        "characters": [{"name": "Raka", "description": "28, penjaga malam"},
                       {"name": "Mira", "description": "35, arsiparis"}],
        "schedule": {"publish_hour_wib": 9, "episodes_per_day": 1, "max_ahead": 10},
    }
    base.update(over)
    return base


def _project(fase1, slug="nos-003"):
    with session_scope(fase1["factory"]) as s:
        from sqlalchemy import select
        return s.scalar(select(Project).where(Project.slug == slug))


# ------------------------------------------------------------------ schedule
def test_parse_schedule_defaults_and_clamps():
    assert bridge_mod.parse_schedule(None) == {
        "publish_hour_wib": 9, "episodes_per_day": 1, "max_ahead": 10}
    assert bridge_mod.parse_schedule({"publish_hour_wib": 99, "episodes_per_day": 0,
                                      "max_ahead": 999}) == {
        "publish_hour_wib": 23, "episodes_per_day": 1, "max_ahead": 50}


# ------------------------------------------------------------------ buat_proyek
def test_buat_proyek_creates_everything(fase1):
    res = bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                           _payload(), "cmd-1")
    assert res["created"] is True
    assert res["project"] == "nos-003"
    proj = _project(fase1)
    assert proj is not None
    assert proj.name == "NOS-003" and proj.genre == "misteri"
    assert proj.premise.startswith("Penjaga malam")
    assert proj.template.startswith("Bab 1")
    assert proj.bridge_status == "aktif"
    assert proj.next_due_at is not None
    with session_scope(fase1["factory"]) as s:
        from sqlalchemy import select
        from novelos.db import StoryBible
        bible = s.scalar(select(StoryBible).where(StoryBible.project_id == proj.id))
        assert bible is not None and "kota hujan" in bible.lore
        chars = list(s.scalars(select(Character).where(
            Character.project_id == proj.id)).all())
        assert {c.name for c in chars} == {"Raka", "Mira"}


def test_buat_proyek_idempotent_and_conflict(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    again = bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                             _payload(), "cmd-1")
    assert again["created"] is False
    with session_scope(fase1["factory"]) as s:
        from sqlalchemy import select
        chars = list(s.scalars(select(Character)).all())
        assert len(chars) == 2  # no duplicated characters
    with pytest.raises(ValueError, match="different Story Bible"):
        bridge_mod.create_bridge_project(
            fase1["factory"], fase1["settings"],
            _payload(bible_text="Bible yang sama sekali lain"), "cmd-2")


def test_buat_proyek_rejects_missing_bible_or_characters(fase1):
    with pytest.raises(ValueError, match="Story Bible"):
        bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                         _payload(bible_text="  "), "cmd-x")
    with pytest.raises(ValueError, match="character"):
        bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                         _payload(characters=[]), "cmd-y")


# ------------------------------------------------------------------ jeda/lanjut
def test_jeda_lanjut_pause_and_requeue_jobs(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    job_id = jobs_mod.create_job(fase1["factory"], "nos-003", "produce_chapter",
                                 target="chapter:1", payload={"chapter": 1})
    res = bridge_mod.pause_project(fase1["factory"], fase1["settings"], "nos-003")
    assert res["status"] == "jeda" and res["paused_jobs"] == 1
    assert jobs_mod.get_job(fase1["factory"], job_id).status == "paused"
    res = bridge_mod.resume_project(fase1["factory"], fase1["settings"], "nos-003")
    assert res["status"] == "aktif"
    assert jobs_mod.get_job(fase1["factory"], job_id).status == "queued"
    assert _project(fase1).next_due_at is not None


def test_jeda_unknown_project(fase1):
    with pytest.raises(ValueError, match="unknown project"):
        bridge_mod.pause_project(fase1["factory"], fase1["settings"], "nope")


# ------------------------------------------------------------------ revisi
def test_revisi_episode_resets_draft_and_enqueues(fase1):
    from novelos.rooms.novel.pipeline import NovelPipeline

    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    pipe = NovelPipeline(fase1["factory"], fase1["settings"], None)
    ep_id = pipe.ensure_project("nos-003", 1, "premise")
    with session_scope(fase1["factory"]) as s:
        ep = s.get(Episode, ep_id)
        ep.script = {"text": "draf lama sekali", "summary": "lama"}
        ep.status = "awaiting_approval"
    res = bridge_mod.revise_episode(
        fase1["factory"], fase1["settings"],
        {"project": "nos-003", "chapter": 1, "note": "Raka harus lebih pendiam"},
        "cmd-rev-1")
    assert res["job_id"]
    with session_scope(fase1["factory"]) as s:
        ep = s.get(Episode, ep_id)
        assert ep.status == "draft"
        assert ep.script.get("previous_text") == "draf lama sekali"
        assert ep.script.get("revision_note") == "Raka harus lebih pendiam"
        assert "Revisi: Raka harus lebih pendiam" in ep.premise
    # Same note again: idempotent, no second job.
    again = bridge_mod.revise_episode(
        fase1["factory"], fase1["settings"],
        {"project": "nos-003", "chapter": 1, "note": "Raka harus lebih pendiam"},
        "cmd-rev-2")
    assert again.get("already") is True


# ------------------------------------------------------------------ kill switch
def test_kill_switch_and_resume_all(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    bridge_mod.create_bridge_project(
        fase1["factory"], fase1["settings"],
        _payload(slug="nos-004", title="NOS-004"), "cmd-2")
    jobs_mod.create_job(fase1["factory"], "nos-003", "produce_chapter",
                        target="chapter:1", payload={"chapter": 1})
    res = bridge_mod.kill_switch(fase1["factory"], fase1["settings"])
    assert res["kill_switch"] is True
    assert set(res["projects"]) == {"nos-003", "nos-004"}
    assert _project(fase1).bridge_status == "dijeda"
    assert _project(fase1, "nos-004").bridge_status == "dijeda"
    res = bridge_mod.resume_project(fase1["factory"], fase1["settings"], "*")
    assert set(res["resumed"]) == {"nos-003", "nos-004"}
    assert _project(fase1).bridge_status == "aktif"


# ------------------------------------------------------------------ expiry
def test_cron_hard_expiry_expires_projects(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    # Before the deadline: scheduler runs normally.
    res = bridge_mod.schedule_due_projects(fase1["factory"], fase1["settings"])
    assert res["status"] == "ok"
    # After the deadline (settings with a past expiry): everything dijeda.
    past_settings = replace(
        fase1["settings"],
        cron_hard_expiry=datetime(2026, 11, 1, tzinfo=timezone.utc))
    res = bridge_mod.schedule_due_projects(fase1["factory"], past_settings)
    assert res["status"] == "expired"
    assert _project(fase1).bridge_status == "dijeda"
    assert _project(fase1).bridge_reason == "cron_expired"


def test_expiry_default_is_3_dec_22_wib(fase1):
    expiry = fase1["settings"].cron_hard_expiry
    assert expiry == datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)  # 22:00 WIB
    assert fase1["settings"].cap_stream_c_usd == 15.0


# ------------------------------------------------------------------ scheduler
def test_scheduler_enqueues_due_chapter_once(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(), "cmd-1")
    # Force the project due now.
    with session_scope(fase1["factory"]) as s:
        proj = s.scalar(select(Project).where(Project.slug == "nos-003"))
        proj.next_due_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    res = bridge_mod.schedule_due_projects(fase1["factory"], fase1["settings"])
    assert len(res["enqueued"]) == 1
    assert res["enqueued"][0]["chapter"] == 1
    # A second pass while the job is queued: no duplicate.
    res = bridge_mod.schedule_due_projects(fase1["factory"], fase1["settings"])
    assert res["enqueued"] == []
    with session_scope(fase1["factory"]) as s:
        proj = s.scalar(select(Project).where(Project.slug == "nos-003"))
        # Stored values are naive UTC (SQLite drops tzinfo) — compare naive.
        assert proj.next_due_at > datetime.now(timezone.utc).replace(tzinfo=None)


def test_scheduler_respects_max_ahead(fase1):
    bridge_mod.create_bridge_project(fase1["factory"], fase1["settings"],
                                     _payload(schedule={"publish_hour_wib": 9,
                                                       "episodes_per_day": 1,
                                                       "max_ahead": 1}), "cmd-1")
    with session_scope(fase1["factory"]) as s:
        proj = s.scalar(select(Project).where(Project.slug == "nos-003"))
        proj.next_due_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.add(Episode(project_id=proj.id, number=1, premise="x",
                      status="awaiting_approval"))
    res = bridge_mod.schedule_due_projects(fase1["factory"], fase1["settings"])
    assert res["enqueued"] == []


def test_stream_c_total_cap_blocks_at_90_percent(fase1):
    job_id = jobs_mod.create_job(fase1["factory"], "nos-003", "selftest",
                                 payload={"cost_per_step": 0.0})
    # Ledger total cap: 90% of $15 = $13.50. A $13.60 charge must be refused.
    with pytest.raises(BudgetExceeded):
        budget_ledger.reserve(fase1["factory"], job_id, 13.60, "big call",
                              cap_chapter=100.0, cap_day=100.0,
                              cap_total=15.0 * 0.90)
    # A $13.00 charge fits under the 90% line.
    assert budget_ledger.reserve(fase1["factory"], job_id, 13.00, "ok call",
                                 cap_chapter=100.0, cap_day=100.0,
                                 cap_total=15.0 * 0.90) == 13.00
    assert budget_ledger.total_spent(fase1["factory"]) == 13.00


# ------------------------------------------------------------------ mailbox wiring
def test_mailbox_actions_include_bridge_commands():
    for action in ("buat_proyek", "jeda", "lanjut", "revisi_episode",
                   "kill_switch_global"):
        assert action in ACTIONS


class _FakeDoc:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.marks = {}

    def to_dict(self):
        # A re-read reflects the marks (like Firestore's set(merge=True)).
        merged = dict(self._data)
        merged.update(self.marks)
        return merged

    @property
    def reference(self):
        doc = self

        class _Ref:
            def set(self, fields, merge=False):
                doc.marks.update(fields)
        return _Ref()


class _FakeCollection:
    def __init__(self, docs):
        self.docs = docs
        self.written = {}

    def limit(self, n):
        return self

    def stream(self):
        return list(self.docs)

    def document(self, doc_id):
        coll = self

        class _Doc:
            def set(self, data, merge=False):
                coll.written[doc_id] = data
        return _Doc()


class _FakeFirestore:
    def __init__(self, docs):
        self._docs = docs
        self.collections = {}

    def collection(self, name):
        if name not in self.collections:
            self.collections[name] = _FakeCollection(
                self._docs if name == "novelos_mailbox" else [])
        return self.collections[name]


@pytest.fixture(autouse=True)
def fake_mailbox(monkeypatch):
    """Mirror writes go to a fake Firestore (the real lib IS installed and
    the real key file exists — without this, tests would hit the network)."""
    fake = _FakeFirestore([])
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    return fake


def test_mailbox_poll_executes_buat_proyek_end_to_end(fase1, monkeypatch):
    """Full path with a fake Firestore: command doc -> project in DB,
    doc marked processed, mirror write recorded."""
    doc = _FakeDoc("cmd-e2e-1", {
        "command_id": "cmd-e2e-1", "action": "buat_proyek",
        "payload": _payload(), "processed": False})
    fake = _FakeFirestore([doc])
    mb = Mailbox(fase1["settings"])
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    res = mb.poll_once(fase1["factory"])
    assert res == {"status": "ok", "executed": 1, "skipped": 0, "failed": 0}
    assert doc.marks.get("processed") is True
    assert _project(fase1) is not None
    mirror = fake.collection("novelos_mirror")
    assert "project-nos-003" in mirror.written
    assert mirror.written["project-nos-003"]["bridge_status"] == "aktif"
    # Same doc again: skipped (idempotent).
    res = mb.poll_once(fase1["factory"])
    assert res["executed"] == 0 and res["skipped"] == 1
