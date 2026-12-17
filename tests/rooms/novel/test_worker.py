"""Novel room through the Fase 1 worker (fake text only): produce_chapter
runs the full pipeline, resume skips finished steps, budget parks the job,
export needs approval."""

from pathlib import Path

import pytest
from sqlalchemy import delete, func, select

from novelos.autonom import jobs as jobs_mod
from novelos.autonom import owner as owner_mod
from novelos.autonom.mailbox import Mailbox
from novelos.autonom.worker import run_one
from novelos.core.approval import ApprovalError
from novelos.db import (Character, Episode, Location, Project, StoryBible,
                        session_scope)


def _episode(novel, number):
    with session_scope(novel["factory"]) as s:
        return s.scalar(select(Episode).where(
            Episode.project_id == novel["project_id"],
            Episode.number == number))


def _produce(novel, chapter=1, payload=None):
    f = novel["factory"]
    p = {"chapter": chapter, "premise": "Rehan kabur dari lapas."}
    if payload:
        p.update(payload)
    jid = jobs_mod.create_job(f, "novel-test", "produce_chapter",
                              target=f"chapter:{chapter}", payload=p)
    assert run_one(f, novel["settings"], text=novel["text"]) == jid
    return jid


def test_worker_produce_chapter_to_awaiting_approval(novel):
    f = novel["factory"]
    jid = _produce(novel, 1)
    job = jobs_mod.get_job(f, jid)
    assert job.status == "awaiting_approval"
    assert job.result["episode_id"]
    assert job.result["chapter"] == 1
    steps = [st.name for st in jobs_mod.job_steps(f, jid)]
    assert steps == ["prepare", "budget_check", "architect", "write",
                     "edit", "propose_canon"]
    ep = _episode(novel, 1)
    assert ep.status == "awaiting_approval"
    assert len(ep.script["text"].split()) == 1500


def test_worker_resume_skips_finished_steps(novel):
    """Simulate a crash after prepare/budget_check/architect: on restart
    the worker must NOT redo those steps (their original records are kept)
    and must still finish the chapter."""
    f = novel["factory"]
    s = novel["settings"]
    pipe = novel["pipeline"]
    # Real state for the pre-recorded steps.
    pipe.ensure_project("novel-test", 1, "Rehan kabur dari lapas.")
    pipe.ensure_arc("novel-test", "Rehan kabur dari lapas.")
    jid = jobs_mod.create_job(
        f, "novel-test", "produce_chapter", target="chapter:1",
        payload={"chapter": 1, "premise": "Rehan kabur dari lapas."})
    jobs_mod.set_status(f, jid, "running")
    assert jobs_mod.record_step(f, jid, "prepare", "ok", "episode ready (pre-crash)")
    assert jobs_mod.record_step(f, jid, "budget_check", "ok", "within caps (pre-crash)")
    assert jobs_mod.record_step(f, jid, "architect", "ok", "outline ready (pre-crash)")
    assert jobs_mod.requeue_interrupted(f) == 1
    assert run_one(f, s, text=novel["text"]) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "awaiting_approval"
    steps = jobs_mod.job_steps(f, jid)
    assert [st.name for st in steps] == ["prepare", "budget_check", "architect",
                                         "write", "edit", "propose_canon"]
    assert steps[0].detail == "episode ready (pre-crash)"
    assert steps[2].detail == "outline ready (pre-crash)"
    ep = _episode(novel, 1)
    assert ep.status == "awaiting_approval"


def test_worker_budget_stops_production(novel):
    f = novel["factory"]
    jid = jobs_mod.create_job(
        f, "novel-test", "produce_chapter", target="chapter:1",
        payload={"chapter": 1, "premise": "Rehan kabur dari lapas.",
                 "cap_chapter_usd": 1.00, "cap_day_usd": 5.00},
        cost_estimate=10.00)
    assert run_one(f, novel["settings"], text=novel["text"]) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "paused_budget"
    ep = _episode(novel, 1)
    assert not (ep.script or {}).get("text")  # no draft was written


def test_worker_loop_exhaustion_parks_needs_attention(novel):
    f = novel["factory"]
    novel["text"].unknown_name = "Zork"
    novel["text"].revise_fixes = False
    jid = _produce(novel, 1)
    job = jobs_mod.get_job(f, jid)
    assert job.status == "needs_attention"
    ep = _episode(novel, 1)
    assert ep.status == "needs_attention"
    # No canon proposal step ran for a failed chapter.
    steps = [st.name for st in jobs_mod.job_steps(f, jid)]
    assert "propose_canon" not in steps


def test_export_rejected_without_approval_then_ok(novel):
    f = novel["factory"]
    s = novel["settings"]
    jid = _produce(novel, 1)
    ep = _episode(novel, 1)
    assert ep.status == "awaiting_approval"
    with pytest.raises(ApprovalError, match="requires human approval"):
        owner_mod.export_chapter(f, ep.id, s.storage_dir)
    owner_mod.approve_chapter(f, ep.id)
    record = owner_mod.export_chapter(f, ep.id, s.storage_dir)
    assert record["status"] == "exported"
    path = Path(record["path"])
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "Bab 1" in content
    assert "Rehan" in content


def _delete_project_rows(factory, project_id: int) -> None:
    """Simulate v3 cleanup: delete the project and all its rows. The job
    queue is NOT part of the project — a queued produce job survives the
    cleanup, which is exactly the race setup."""
    with session_scope(factory) as s:
        s.execute(delete(Episode).where(Episode.project_id == project_id))
        s.execute(delete(StoryBible).where(StoryBible.project_id == project_id))
        s.execute(delete(Character).where(Character.project_id == project_id))
        s.execute(delete(Location).where(Location.project_id == project_id))
        s.execute(delete(Project).where(Project.id == project_id))


def test_produce_job_never_resurrects_deleted_project(novel):
    """Resurrection race (v3): a produce job queued for a project that was
    deleted must FAIL loudly — it must not re-create a bare project shell
    via ensure_project."""
    f = novel["factory"]
    pipe = novel["pipeline"]
    pipe.ensure_project("novel-test", 1, "Rehan kabur dari lapas.")
    _delete_project_rows(f, novel["project_id"])
    with session_scope(f) as s:
        assert s.scalar(select(func.count()).select_from(Project)) == 0
    jid = jobs_mod.create_job(
        f, "novel-test", "produce_chapter", target="chapter:1",
        payload={"chapter": 1, "premise": "Rehan kabur dari lapas."})
    assert run_one(f, novel["settings"], text=novel["text"]) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "failed"
    assert "resurrect" in (job.error or "")
    # No bare shell came back: still 0 projects / 0 episodes.
    with session_scope(f) as s:
        assert s.scalar(select(func.count()).select_from(Project)) == 0
        assert s.scalar(select(func.count()).select_from(Episode)) == 0


def test_duplicate_start_is_ignored_while_job_in_flight(novel):
    """A duplicate `start` for the same (project, chapter) must not create
    a second produce job while the first is still queued — but a fresh
    start IS allowed once the first job reached a terminal state, so a
    retry after failure still works."""
    f = novel["factory"]
    mb = Mailbox(novel["settings"])
    payload = {"project": "novel-test", "chapter": 1}
    mb._execute(f, "cmd-1", "start", dict(payload))
    mb._execute(f, "cmd-2", "start", dict(payload))

    def _produce_jobs():
        return [j for j in jobs_mod.list_jobs(f, limit=10)
                if j.kind == "produce_chapter" and j.target == "chapter:1"]

    jobs = _produce_jobs()
    assert len(jobs) == 1
    assert jobs[0].command_id == "cmd-1"
    jobs_mod.set_status(f, jobs[0].id, "failed", error="boom")
    mb._execute(f, "cmd-3", "start", dict(payload))
    assert len(_produce_jobs()) == 2
