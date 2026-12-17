"""Job queue: create / claim / idempotent steps / auto-resume."""

from novelos.autonom import jobs as jobs_mod
from novelos.autonom.worker import run_one


def test_create_claim_and_step_guard(fase1):
    f = fase1["factory"]
    jid = jobs_mod.create_job(f, "novel-a", "selftest", target="t", payload={})
    job = jobs_mod.get_job(f, jid)
    assert job.status == "queued"
    # Idempotent create on command_id (mailbox dedup).
    jid2 = jobs_mod.create_job(f, "novel-a", "selftest", target="t", command_id="cmd-1")
    jid3 = jobs_mod.create_job(f, "novel-a", "selftest", target="t", command_id="cmd-1")
    assert jid2 == jid3
    # Atomic claim: oldest queued first.
    claimed = jobs_mod.claim_job(f)
    assert claimed.id == jid and claimed.status == "running"
    assert jobs_mod.claim_job(f).id == jid2
    # Step guard: recording the same step twice keeps the first row.
    assert jobs_mod.record_step(f, jid, "step_a", "ok", "done") is True
    assert jobs_mod.record_step(f, jid, "step_a", "ok", "done") is False
    assert jobs_mod.step_done(f, jid, "step_a") is not None
    assert jobs_mod.step_done(f, jid, "nope") is None


def test_worker_runs_selftest_to_done(fase1):
    f = fase1["factory"]
    s = fase1["settings"]
    jid = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    assert run_one(f, s) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "done"
    assert job.result["markers"] == ["step_a", "step_b", "step_c"]
    assert run_one(f, s) is None  # queue empty


def test_worker_resume_skips_finished_steps(fase1):
    """Simulate a crash: step_a recorded, job left 'running'. On restart
    the worker re-queues it and must NOT redo step_a."""
    f = fase1["factory"]
    s = fase1["settings"]
    jid = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    jobs_mod.set_status(f, jid, "running")
    assert jobs_mod.record_step(f, jid, "step_a", "ok", "done before crash")
    assert jobs_mod.requeue_interrupted(f) == 1
    assert run_one(f, s) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "done"
    steps = jobs_mod.job_steps(f, jid)
    assert [st.name for st in steps] == ["step_a", "step_b", "step_c"]
    assert steps[0].detail == "done before crash"  # the original record is kept


def test_unknown_kind_fails_job(fase1):
    f = fase1["factory"]
    s = fase1["settings"]
    jid = jobs_mod.create_job(f, "novel-a", "nope", payload={})
    assert run_one(f, s) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "failed"
    assert "unknown job kind" in job.error


def test_pause_and_resume(fase1):
    f = fase1["factory"]
    jid = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    jobs_mod.set_status(f, jid, "paused")
    assert jobs_mod.pause_requested(f, jid) is True
    jobs_mod.set_status(f, jid, "queued")
    assert jobs_mod.pause_requested(f, jid) is False
