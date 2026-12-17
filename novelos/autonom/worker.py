"""Background worker (Fase 1): polls the job queue, runs jobs idempotently.

Lifecycle:
- On start it re-queues jobs left 'running' by a crashed worker
  (auto-resume). Finished steps stay recorded, so the handler skips them.
- Each iteration it claims one queued job (oldest first, atomic claim),
  runs its handler step by step, and mirrors the result to Firebase.
- Between steps it checks whether the Owner paused the job; if so it
  stops cleanly and leaves the job 'paused' (resumable, nothing redone).
- A BudgetExceeded anywhere parks the job as 'paused_budget' (never a
  silent overspend); any other exception marks it 'failed' with the
  (redacted) error.
- It also polls the Firebase mailbox (at most every 30 s) for commands.

Job handlers live in HANDLERS (kind -> function). Fase 1 has two:
- selftest: three deterministic steps; the resume/budget test vehicle.
- produce_chapter: the full novel pipeline (Fase 2) — Architect (once per
  arc) -> Writer -> Editor (bounded loop) -> canon proposal -> Owner gate.
"""

from __future__ import annotations

import logging
import signal
import time
from dataclasses import replace

from sqlalchemy import select

from novelos.core.budget import BudgetExceeded
from novelos.db import Episode, Project, session_scope

from novelos.autonom import budget_ledger, jobs as jobs_mod
from novelos.autonom import bridge as bridge_mod
from novelos.autonom import notify as notify_mod
from novelos.autonom.drive_export import DriveExport
from novelos.autonom.mailbox import Mailbox
from novelos.autonom.secrets import redact

log = logging.getLogger("novelos.autonom.worker")

MAILBOX_POLL_SECONDS = 30.0
STREAM_C_STOP_RATIO = bridge_mod.STREAM_C_STOP_RATIO  # spec §4.5: self-stop at 90%


class _Paused(Exception):
    """Raised inside a handler when the Owner paused the job mid-run."""


class JobContext:
    """Per-job helper: idempotent steps + budget + pause checks."""

    def __init__(self, factory, settings, job, text=None):
        self.factory = factory
        self.settings = settings
        self.job = job
        # `text` is a test-only seam: tests inject a fake provider so the
        # worker stays offline. Production always passes None -> Lebrel.
        self.text = text

    def run_step(self, name: str, fn):
        """Run one step, or skip it when its row already exists (resume).
        `fn` returns (detail, cost). A step that raises is recorded as
        'failed' (visible in the job log) but NOT treated as done: on a
        retry the failed row is deleted and the step re-runs. Only an 'ok'
        (or 'skipped') row is skipped."""
        if jobs_mod.pause_requested(self.factory, self.job.id):
            raise _Paused()
        done = jobs_mod.step_done(self.factory, self.job.id, name)
        if done is not None and done.status in ("ok", "skipped"):
            log.info("job %s: step %s already %s — skip", self.job.id, name, done.status)
            return done.detail
        if done is not None:  # a failed step: clear it so the retry can record fresh
            from sqlalchemy import delete

            from novelos.db import JobStep
            with session_scope(self.factory) as s:
                s.execute(delete(JobStep).where(
                    JobStep.job_id == self.job.id, JobStep.name == name))
        started = time.monotonic()
        try:
            detail, cost = fn()
        except _Paused:
            raise
        except Exception:
            jobs_mod.record_step(self.factory, self.job.id, name, "failed",
                                 detail="step raised", cost=0.0,
                                 seconds=time.monotonic() - started)
            raise
        jobs_mod.record_step(self.factory, self.job.id, name, "ok", detail=detail,
                             cost=cost, seconds=time.monotonic() - started)
        return detail


# ---------------------------------------------------------------- handlers
def _chapter_from_target(target: str) -> int:
    try:
        return int(str(target).split(":", 1)[1])
    except (IndexError, ValueError):
        return 1


def _handle_selftest(ctx: JobContext, job) -> tuple[str, str, dict]:
    """Three deterministic steps. The resume/budget test vehicle."""
    payload = dict(job.payload or {})
    cost_per_step = float(payload.get("cost_per_step") or 0.0)
    sleep_s = float(payload.get("sleep") or 0.0)
    fail_at = payload.get("fail_at")
    cap_chapter = float(payload.get("cap_chapter_usd") or ctx.settings.cap_chapter_usd)
    cap_day = float(payload.get("cap_day_usd") or ctx.settings.cap_day_usd)
    markers = list((job.result or {}).get("markers", []))
    for name in ("step_a", "step_b", "step_c"):
        def _run(name=name):
            if fail_at == name:
                raise RuntimeError(f"selftest forced failure at {name}")
            if sleep_s:
                time.sleep(sleep_s)
            if cost_per_step:
                budget_ledger.reserve(ctx.factory, job.id, cost_per_step,
                                      f"selftest {name}", cap_chapter, cap_day)
            return f"{name} done", cost_per_step
        ctx.run_step(name, _run)
        if name not in markers:
            markers.append(name)
        jobs_mod.set_status(ctx.factory, job.id, "running", result={"markers": markers})
    return "done", "selftest complete", {"markers": markers}


def _handle_produce_chapter(ctx: JobContext, job) -> tuple[str, str, dict]:
    """Run the full novel pipeline (Fase 2): Architect (once per arc) ->
    Writer -> Editor (bounded loop, max_regen) -> canon proposal -> Owner
    gate. The job parks at awaiting_approval when the draft passes (the
    Owner must approve it) or needs_attention when the Writer-Editor loop
    exhausts. It is never silently 'done' — a chapter is not finished until
    the Owner approves it."""
    from novelos.libs.models.adapters import make_text

    from novelos.rooms.novel.pipeline import NovelPipeline

    payload = dict(job.payload or {})
    chapter = int(payload.get("chapter") or _chapter_from_target(job.target) or 1)
    premise = str(payload.get("premise") or "")
    estimate = float(payload.get("cost_estimate") or job.cost_estimate or 0.0)
    cap_chapter = float(payload.get("cap_chapter_usd") or ctx.settings.cap_chapter_usd)
    cap_day = float(payload.get("cap_day_usd") or ctx.settings.cap_day_usd)
    max_regen = int(payload.get("max_regen", 2))

    def _charge(amount: float, what: str) -> None:
        if amount:
            budget_ledger.reserve(
                ctx.factory, job.id, amount, what, cap_chapter, cap_day,
                cap_total=ctx.settings.cap_stream_c_usd * STREAM_C_STOP_RATIO)

    text = ctx.text if ctx.text is not None else make_text(ctx.settings)
    pipeline = NovelPipeline(ctx.factory, ctx.settings, text,
                             max_regen=max_regen, charge=_charge)

    def _prepare():
        # A produce job never creates a project: if the project was deleted
        # after the job was queued, fail loudly instead of resurrecting a
        # bare shell (resurrection race, v3).
        ep_id = pipeline.ensure_project(job.project_slug, chapter, premise,
                                        create_project=False)
        return f"episode {ep_id} ready (chapter {chapter})", 0.0

    ctx.run_step("prepare", _prepare)

    def _budget_check():
        from novelos.core.budget import BudgetGuard
        BudgetGuard(cap_chapter, budget_ledger.job_spent(ctx.factory, job.id)).check(
            estimate, f"chapter estimate (cap ${cap_chapter:.2f})")
        BudgetGuard(cap_day, budget_ledger.day_spent(ctx.factory)).check(
            estimate, f"day estimate (cap ${cap_day:.2f})")
        return (f"estimate ${estimate:.2f} within caps "
                f"(chapter ${cap_chapter:.2f}, day ${cap_day:.2f})", 0.0)

    ctx.run_step("budget_check", _budget_check)

    def _architect():
        outline = pipeline.ensure_arc(job.project_slug, premise)
        return f"arc outline ready ({len(outline.get('chapters') or [])} chapters)", 0.0

    ctx.run_step("architect", _architect)

    def _write():
        with session_scope(ctx.factory) as s:
            ep_id = s.scalar(select(Episode.id).join(Project).where(
                Project.slug == job.project_slug, Episode.number == chapter))
        draft = pipeline.write_draft(ep_id)
        return f"draft written ({len(draft['text'].split())} words)", 0.0

    ctx.run_step("write", _write)

    def _edit():
        with session_scope(ctx.factory) as s:
            ep_id = s.scalar(select(Episode.id).join(Project).where(
                Project.slug == job.project_slug, Episode.number == chapter))
        result = pipeline.edit_loop(ep_id)
        if result["passed"]:
            return f"editor passed (regen {result['regen']})", 0.0
        return (f"editor failed after {result['regen']} regen(s): "
                f"{len(result['issues'])} issue(s)", 0.0)

    edit_detail = ctx.run_step("edit", _edit)

    def _propose_canon():
        with session_scope(ctx.factory) as s:
            ep_id = s.scalar(select(Episode.id).join(Project).where(
                Project.slug == job.project_slug, Episode.number == chapter))
        proposal = pipeline.propose_canon(ep_id, job.project_slug)
        if proposal is None:
            return "no canon proposal in this draft", 0.0
        return f"canon proposal {proposal['proposal_id']} created", 0.0

    # Only propose canon when the draft passed the Editor.
    with session_scope(ctx.factory) as s:
        ep = s.scalar(select(Episode).join(Project).where(
            Project.slug == job.project_slug, Episode.number == chapter))
        passed = ep is not None and ep.status == "awaiting_approval"
        ep_id = ep.id if ep is not None else None
    if passed:
        ctx.run_step("propose_canon", _propose_canon)
        return ("awaiting_approval",
                "draft passed the Editor — awaiting Owner approval",
                {"episode_id": ep_id, "chapter": chapter,
                 "edit": edit_detail})
    return ("needs_attention",
            "Writer-Editor loop exhausted — draft needs attention",
            {"episode_id": ep_id, "chapter": chapter, "edit": edit_detail})


HANDLERS = {
    "selftest": _handle_selftest,
    "produce_chapter": _handle_produce_chapter,
}


# ------------------------------------------------------------------- runner
def run_one(factory, settings, mailbox: Mailbox | None = None,
            text=None) -> int | None:
    """Claim and run one job. Returns the job id, or None if the queue is empty.
    `text` is a test-only provider override (tests inject a fake); production
    always leaves it None so the worker uses Lebrel."""
    job = jobs_mod.claim_job(factory)
    if job is None:
        return None
    log.info("job %s (%s %s) started", job.id, job.kind, job.target)
    handler = HANDLERS.get(job.kind)
    if handler is None:
        jobs_mod.set_status(factory, job.id, "failed",
                            error=f"unknown job kind: {job.kind}")
        return job.id
    ctx = JobContext(factory, settings, job, text=text)
    try:
        status, detail, result = handler(ctx, job)
        jobs_mod.set_status(factory, job.id, status, result=result)
        log.info("job %s -> %s (%s)", job.id, status, detail)
    except BudgetExceeded as e:
        jobs_mod.set_status(factory, job.id, "paused_budget", error=redact(str(e)))
        log.warning("job %s paused_budget: %s", job.id, redact(str(e)))
    except _Paused:
        jobs_mod.set_status(factory, job.id, "paused")
        log.info("job %s paused by owner", job.id)
    except Exception as e:  # noqa: BLE001 - a failed job must not kill the worker
        jobs_mod.set_status(factory, job.id, "failed", error=redact(str(e)))
        log.warning("job %s failed: %s", job.id, redact(str(e)))
    if mailbox is not None:
        notify_mod.job_finished(factory, settings, job.id)
        # SPEC v2 §4.2/§4.8: mirror the chapter (with text, for the app's
        # read-only reader) and the project; needs_attention / paused_budget
        # also mirror an attention doc with the cause.
        if job.kind == "produce_chapter":
            try:
                final = jobs_mod.get_job(factory, job.id)
                if final is not None:
                    detail = final.error or ""
                    ep_id = (final.result or {}).get("episode_id")
                    if ep_id:
                        mailbox.mirror_chapter(factory, int(ep_id))
                    bridge_mod.mirror_project(factory, settings, final.project_slug)
                    if final.status in ("needs_attention", "paused_budget"):
                        reason = detail or str((final.result or {}).get("edit") or "")
                        bridge_mod.mirror_attention(
                            factory, settings, final.project_slug,
                            final.status, reason)
            except Exception as e:  # noqa: BLE001 - mirroring must never fail a job
                log.warning("mirror after job %s failed: %s", job.id, redact(str(e)))
    return job.id


def run_loop(factory, settings, once: bool = False) -> None:
    """Poll forever (or once). Re-queues interrupted jobs on start."""
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    stop = {"flag": False}

    def _sig(signum, _frame):
        log.info("signal %s received — stopping after this iteration", signum)
        stop["flag"] = True

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    n = jobs_mod.requeue_interrupted(factory)
    log.info("worker started (poll %ss, %d interrupted job(s) requeued)",
             settings.worker_poll_seconds, n)
    mailbox = Mailbox(settings)
    drive = DriveExport(settings)
    log.info("mailbox: %s", mailbox.available())
    log.info("drive: %s", drive.available())
    last_mailbox_poll = 0.0
    while not stop["flag"]:
        run_one(factory, settings, mailbox=mailbox)
        now = time.monotonic()
        if now - last_mailbox_poll >= MAILBOX_POLL_SECONDS:
            last_mailbox_poll = now
            try:
                res = mailbox.poll_once(factory)
                if res.get("status") == "ok" and res.get("executed"):
                    log.info("mailbox: executed %s command(s)", res["executed"])
            except Exception as e:  # noqa: BLE001 - mailbox must never kill the worker
                log.warning("mailbox poll error: %s", redact(str(e)))
            # SPEC v2 §4.4/§5: per-story cron + hard expiry. Never raises.
            try:
                sched = bridge_mod.schedule_due_projects(factory, settings)
                if sched.get("status") == "expired":
                    log.warning("CRON_HARD_EXPIRY reached — scheduler stopped")
                elif sched.get("enqueued"):
                    log.info("scheduler: enqueued %s", sched["enqueued"])
            except Exception as e:  # noqa: BLE001 - scheduler must never kill the worker
                log.warning("scheduler error: %s", redact(str(e)))
        if once:
            break
        time.sleep(settings.worker_poll_seconds)
    log.info("worker stopped")


def main(argv=None) -> int:
    import argparse

    from novelos.config import load_settings
    from novelos.db import init_db, make_engine, session_factory

    ap = argparse.ArgumentParser(prog="novelos-autonom-worker")
    ap.add_argument("--once", action="store_true", help="run one iteration then exit")
    ap.add_argument("--poll", type=float, default=None, help="override poll seconds")
    args = ap.parse_args(argv)
    settings = load_settings()
    if args.poll is not None:
        settings = replace(settings, worker_poll_seconds=args.poll)
    engine = make_engine(settings.database_url)
    init_db(engine)
    run_loop(session_factory(engine), settings, once=args.once)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
