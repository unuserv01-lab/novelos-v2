"""BudgetGuard, per-chapter and per-day, backed by a persistent ledger.

Reuses core.BudgetGuard (the in-memory check-then-charge guard) and adds
persistence: every reservation is a row in `budget_charges`, so the per-day
total survives a restart and the per-chapter total is the job's own rows.
`reserve()` is the single enforcement point: it checks BOTH caps and only
then records the charge, so a cap is never overshot.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select

from novelos.core.budget import BudgetExceeded, BudgetGuard
from novelos.db import BudgetCharge, Job, session_scope

__all__ = ["BudgetExceeded", "reserve", "day_spent", "job_spent", "today_str",
           "total_spent"]


def total_spent(factory) -> float:
    """Sum of every ledger charge. This worker's only paid work is novel
    production, so the ledger total IS the Stream C total (SPEC v2 §4.5)."""
    with session_scope(factory) as s:
        total = s.scalar(select(func.coalesce(func.sum(BudgetCharge.amount), 0.0)))
        return float(total or 0.0)


def today_str(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")


def day_spent(factory, day: str | None = None) -> float:
    day = day or today_str()
    with session_scope(factory) as s:
        total = s.scalar(select(func.coalesce(func.sum(BudgetCharge.amount), 0.0)).where(
            BudgetCharge.day == day))
        return float(total or 0.0)


def job_spent(factory, job_id: int) -> float:
    with session_scope(factory) as s:
        total = s.scalar(select(func.coalesce(func.sum(BudgetCharge.amount), 0.0)).where(
            BudgetCharge.job_id == job_id))
        return float(total or 0.0)


def reserve(factory, job_id: int, amount: float, what: str,
            cap_chapter: float, cap_day: float,
            cap_total: float | None = None) -> float:
    """Reserve `amount` for a call: check the per-chapter cap AND the
    per-day cap first, then record the charge. Raises BudgetExceeded (and
    records nothing) when either cap would be exceeded. Returns the new
    per-chapter spent total.

    cap_total (optional): a hard total cap for the whole ledger — the
    caller passes the Stream C budget already reduced to its 90%
    self-stop level (SPEC v2 §4.5)."""
    if amount < 0:
        raise ValueError("cannot reserve a negative amount")
    with session_scope(factory) as s:
        job = s.get(Job, job_id)
        if job is None:
            raise ValueError(f"unknown job {job_id}")
        spent_chapter = float(s.scalar(select(
            func.coalesce(func.sum(BudgetCharge.amount), 0.0)).where(
            BudgetCharge.job_id == job_id)) or 0.0)
        spent_day = float(s.scalar(select(
            func.coalesce(func.sum(BudgetCharge.amount), 0.0)).where(
            BudgetCharge.day == today_str())) or 0.0)
        BudgetGuard(cap_chapter, spent_chapter).check(amount, f"{what} (chapter cap ${cap_chapter:.2f})")
        BudgetGuard(cap_day, spent_day).check(amount, f"{what} (day cap ${cap_day:.2f})")
        if cap_total is not None:
            spent_total = float(s.scalar(select(
                func.coalesce(func.sum(BudgetCharge.amount), 0.0))) or 0.0)
            BudgetGuard(cap_total, spent_total).check(
                amount, f"{what} (Stream C total cap ${cap_total:.2f})")
        s.add(BudgetCharge(job_id=job_id, day=today_str(), amount=amount, what=what))
        job.cost_spent = spent_chapter + amount
        job.updated_at = datetime.now(timezone.utc)
        return spent_chapter + amount
