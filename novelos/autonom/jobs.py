"""Job queue in SQLite (Fase 1).

One row in `jobs` = one unit of work. The worker claims the oldest queued
job, runs its handler step by step, and records every step in `job_steps`.
The (job_id, name) uniqueness on job_steps is the idempotent guard: a
restart re-runs the job but skips every step that already has a row.
A job carrying a `command_id` (from the Firebase mailbox) is created at
most once: creating the same command_id again returns the existing job.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from novelos.db import Job, JobStep, session_scope

log = logging.getLogger("novelos.autonom.jobs")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_job(factory, project_slug: str, kind: str, target: str = "",
               payload: dict | None = None, cost_estimate: float = 0.0,
               command_id: str | None = None) -> int:
    """Create a job. Idempotent on command_id: returns the existing job id
    when a job with that command_id already exists."""
    if command_id:
        with session_scope(factory) as s:
            existing = s.scalar(select(Job).where(Job.command_id == command_id))
            if existing is not None:
                return existing.id
    with session_scope(factory) as s:
        job = Job(project_slug=project_slug, kind=kind, target=target,
                  status="queued", cost_estimate=cost_estimate,
                  payload=dict(payload or {}), command_id=command_id)
        s.add(job)
        s.flush()
        return job.id


def get_job(factory, job_id: int) -> Job | None:
    with session_scope(factory) as s:
        return s.get(Job, job_id)


# Job statuses that are still in flight (or paused and resumable). A
# duplicate start for the same (project, chapter) must not create a second
# produce job while one of these is open. Terminal statuses (done /
# awaiting_approval / needs_attention / failed) do NOT block a fresh start:
# a retry after failure must still be possible.
ACTIVE_JOB_STATUSES = ("queued", "running", "paused", "paused_budget")


def active_produce_job(factory, project_slug: str, target: str) -> Job | None:
    """An in-flight produce_chapter job for this (project, target), if any.
    Guards the `start` race (v3): a duplicate start for the same chapter
    returns the existing job instead of queueing a second production run."""
    with session_scope(factory) as s:
        return s.scalar(select(Job).where(
            Job.project_slug == project_slug,
            Job.kind == "produce_chapter",
            Job.target == target,
            Job.status.in_(ACTIVE_JOB_STATUSES)).order_by(Job.id))


def list_jobs(factory, limit: int = 50) -> list[Job]:
    with session_scope(factory) as s:
        return list(s.scalars(select(Job).order_by(Job.id.desc()).limit(limit)).all())


def claim_job(factory) -> Job | None:
    """Atomically claim the oldest queued job (queued -> running). Returns
    None when the queue is empty or another worker claimed it first."""
    with session_scope(factory) as s:
        row_id = s.execute(
            select(Job.id).where(Job.status == "queued").order_by(Job.id).limit(1)
        ).scalar_one_or_none()
        if row_id is None:
            return None
        n = s.execute(
            update(Job).where(Job.id == row_id, Job.status == "queued").values(
                status="running", updated_at=_now())
        ).rowcount
        if n != 1:
            return None
        return s.get(Job, row_id)


def requeue_interrupted(factory) -> int:
    """Auto-resume: jobs left 'running' by a crashed/killed worker go back
    to 'queued'. Their finished steps stay recorded, so the handler skips
    them instead of redoing them."""
    with session_scope(factory) as s:
        n = s.execute(
            update(Job).where(Job.status == "running").values(
                status="queued", updated_at=_now())
        ).rowcount
    if n:
        log.warning("requeued %d interrupted job(s) (status was 'running')", n)
    return n


def set_status(factory, job_id: int, status: str, error: str = "",
               result: dict | None = None) -> None:
    with session_scope(factory) as s:
        job = s.get(Job, job_id)
        if job is None:
            return
        job.status = status
        job.updated_at = _now()
        if error:
            job.error = error
        if result is not None:
            job.result = result


def record_step(factory, job_id: int, name: str, status: str, detail: str = "",
                cost: float = 0.0, seconds: float = 0.0) -> bool:
    """Record a finished step. Returns False when the step was already
    recorded (the idempotent guard: do not run it again)."""
    try:
        with session_scope(factory) as s:
            s.add(JobStep(job_id=job_id, name=name, status=status,
                          detail=detail, cost=cost, seconds=seconds))
        return True
    except IntegrityError:
        return False


def step_done(factory, job_id: int, name: str) -> JobStep | None:
    with session_scope(factory) as s:
        return s.scalar(select(JobStep).where(
            JobStep.job_id == job_id, JobStep.name == name))


def job_steps(factory, job_id: int) -> list[JobStep]:
    with session_scope(factory) as s:
        return list(s.scalars(select(JobStep).where(
            JobStep.job_id == job_id).order_by(JobStep.id)).all())


def pause_requested(factory, job_id: int) -> bool:
    """True when the Owner paused this job while it was running."""
    with session_scope(factory) as s:
        job = s.get(Job, job_id)
        return bool(job is not None and job.status == "paused")
