"""BudgetGuard: per-chapter and per-day caps, enforced before spending."""

import pytest

from novelos.autonom import budget_ledger, jobs as jobs_mod
from novelos.autonom.worker import run_one
from novelos.core.budget import BudgetExceeded
from novelos.db import session_scope


def test_reserve_enforces_chapter_cap(fase1):
    f = fase1["factory"]
    jid = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    assert budget_ledger.reserve(f, jid, 0.30, "call",
                                 cap_chapter=1.0, cap_day=5.0) == pytest.approx(0.30)
    with pytest.raises(BudgetExceeded):
        budget_ledger.reserve(f, jid, 0.80, "call", cap_chapter=1.0, cap_day=5.0)
    # The rejected reservation recorded nothing.
    assert budget_ledger.job_spent(f, jid) == pytest.approx(0.30)


def test_reserve_enforces_day_cap(fase1):
    f = fase1["factory"]
    j1 = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    budget_ledger.reserve(f, j1, 4.0, "call", cap_chapter=10.0, cap_day=5.0)
    j2 = jobs_mod.create_job(f, "novel-a", "selftest", payload={})
    with pytest.raises(BudgetExceeded):
        budget_ledger.reserve(f, j2, 2.0, "call", cap_chapter=10.0, cap_day=5.0)
    assert budget_ledger.day_spent(f) == pytest.approx(4.0)


def test_worker_pauses_on_budget_and_resumes_without_redo(fase1):
    """selftest charges $0.60/step with a $1.00 chapter cap: step_a ok
    ($0.60), step_b would exceed ($1.20) -> paused_budget, spent stays
    $0.60. After raising the cap and resuming, step_a is NOT re-charged."""
    f = fase1["factory"]
    s = fase1["settings"]
    jid = jobs_mod.create_job(
        f, "novel-a", "selftest",
        payload={"cost_per_step": 0.60, "cap_chapter_usd": 1.00, "cap_day_usd": 5.00})
    assert run_one(f, s) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "paused_budget"
    assert budget_ledger.job_spent(f, jid) == pytest.approx(0.60)
    # Raise the cap, re-queue, run again.
    with session_scope(f) as sess:
        from novelos.db import Job
        j = sess.get(Job, jid)
        j.payload = {"cost_per_step": 0.60, "cap_chapter_usd": 5.00, "cap_day_usd": 5.00}
    jobs_mod.set_status(f, jid, "queued")
    assert run_one(f, s) == jid
    job = jobs_mod.get_job(f, jid)
    assert job.status == "done"
    # step_a was skipped (not re-charged): 0.60 + 0.60 + 0.60 = 1.80, not 2.40.
    assert budget_ledger.job_spent(f, jid) == pytest.approx(1.80)
