"""FastAPI backend (Fase 1): the Owner's control surface for autonomous production.

Endpoints (all behind X-Token except /health):
- GET  /health, GET /projects, POST /projects
- POST /production/start {project, chapter, premise?, cost_estimate?, caps?}
- GET  /jobs, GET /jobs/{id}, GET /jobs/{id}/log
- POST /jobs/{id}/pause | /resume | /stop
- GET  /chapters/{episode_id}
- POST /chapters/{episode_id}/approve | /reject | /export
- GET  /canon/{project_slug}
- POST /canon/{project_slug}/propose
- POST /canon/proposals/{pid}/approve | /reject

Auth: token from NOVELOS_API_TOKEN env or <repo>/secrets/api-token. If no
token is configured the server refuses authenticated requests (fail closed).
OpenAPI is served at /openapi.json and /docs by FastAPI.

The app is built by create_app(factory, settings) so tests can pass an
isolated (tmp) database. Importing this module never touches the real DB:
the real engine is built lazily on the first request (or by the serve
command, which inits explicitly).
"""

from __future__ import annotations

import hmac
import threading

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from novelos.config import load_settings
from novelos.core.approval import ApprovalError
from novelos.db import CanonProposal, Episode, Project, StoryBible, init_db, make_engine, session_factory, session_scope

from novelos.autonom import jobs as jobs_mod
from novelos.autonom import notify as notify_mod
from novelos.autonom import owner as owner_mod
from novelos.autonom.mailbox import Mailbox
from novelos.autonom.secrets import resolve_api_token


def _wrap(fn):
    try:
        return fn()
    except ApprovalError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


class StartProduction(BaseModel):
    project: str
    chapter: int = 1
    premise: str = ""
    cost_estimate: float = 0.0
    cap_chapter_usd: float | None = None
    cap_day_usd: float | None = None


class NewProject(BaseModel):
    slug: str
    name: str | None = None
    genre: str = "novel"
    project_type: str = "novel"


class CanonDiff(BaseModel):
    diff: dict
    note: str = ""


class RejectBody(BaseModel):
    note: str = ""


def create_app(factory=None, settings=None):
    settings = settings or load_settings()
    app = FastAPI(title="NovelOS Autonomous Backend", version="1.0.0",
                  description="Fase 1: job queue + worker + Owner gates + Firebase mailbox + Drive auto-save. Novel only.")
    app.state.settings = settings
    app.state.factory = factory
    app.state._factory_lock = threading.Lock()

    def get_factory():
        if app.state.factory is None:
            with app.state._factory_lock:
                if app.state.factory is None:
                    engine = make_engine(settings.database_url)
                    init_db(engine)
                    app.state.factory = session_factory(engine)
        return app.state.factory

    def auth(x_token: str | None = Header(default=None)):
        want = resolve_api_token(settings)
        if not want:
            raise HTTPException(500, "API token not configured "
                                     "(set NOVELOS_API_TOKEN or secrets/api-token)")
        if not (x_token and hmac.compare_digest(x_token, want)):
            raise HTTPException(401, "bad token")

    def ctx():
        return get_factory(), settings

    @app.get("/health")
    def health():
        from novelos.autonom.drive_export import DriveExport
        return {"status": "ok", "fase": 1,
                "mailbox": Mailbox(settings).available(),
                "drive": DriveExport(settings).available()}

    @app.get("/projects", dependencies=[Depends(auth)])
    def list_projects():
        factory, _ = ctx()
        with session_scope(factory) as s:
            rows = s.scalars(select(Project).order_by(Project.id)).all()
            return [{"slug": p.slug, "name": p.name, "genre": p.genre,
                     "project_type": p.project_type or "manhwa"} for p in rows]

    @app.post("/projects", dependencies=[Depends(auth)])
    def new_project(b: NewProject):
        factory, _ = ctx()

        def _create():
            with session_scope(factory) as s:
                if s.scalar(select(Project).where(Project.slug == b.slug)):
                    raise ValueError(f"project {b.slug} already exists")
                p = Project(slug=b.slug, name=b.name or b.slug,
                            genre=b.genre, project_type=b.project_type)
                s.add(p)
                s.flush()
                s.add(StoryBible(project_id=p.id))
            return b.slug

        return {"project": _wrap(_create), "project_type": b.project_type}

    @app.post("/production/start", dependencies=[Depends(auth)])
    def start_production(b: StartProduction):
        factory, settings_ = ctx()
        if b.chapter < 1:
            raise HTTPException(422, "chapter must be >= 1")
        payload = {"chapter": b.chapter, "premise": b.premise}
        if b.cap_chapter_usd is not None:
            payload["cap_chapter_usd"] = b.cap_chapter_usd
        if b.cap_day_usd is not None:
            payload["cap_day_usd"] = b.cap_day_usd
        # Same `start` idempotency as the mailbox: a second start for the
        # same (project, chapter) while a produce job is in flight returns
        # the existing job instead of queueing a duplicate run (v3 race).
        existing = jobs_mod.active_produce_job(
            factory, b.project, f"chapter:{b.chapter}")
        if existing is not None:
            return {"job_id": existing.id, "status": existing.status,
                    "project": b.project, "chapter": b.chapter,
                    "duplicate": True}
        job_id = jobs_mod.create_job(factory, b.project, "produce_chapter",
                                     target=f"chapter:{b.chapter}", payload=payload,
                                     cost_estimate=b.cost_estimate)
        return {"job_id": job_id, "status": "queued", "project": b.project,
                "chapter": b.chapter}

    @app.get("/jobs", dependencies=[Depends(auth)])
    def list_jobs_(limit: int = 50):
        factory, _ = ctx()
        return [_job_view(j) for j in jobs_mod.list_jobs(factory, limit=limit)]

    @app.get("/jobs/{job_id}", dependencies=[Depends(auth)])
    def job_status(job_id: int):
        factory, _ = ctx()
        job = jobs_mod.get_job(factory, job_id)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        return _job_view(job)

    @app.get("/jobs/{job_id}/log", dependencies=[Depends(auth)])
    def job_log(job_id: int):
        factory, _ = ctx()
        job = jobs_mod.get_job(factory, job_id)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        steps = jobs_mod.job_steps(factory, job_id)
        return {"job_id": job_id, "status": job.status, "error": job.error,
                "steps": [{"name": s.name, "status": s.status, "detail": s.detail,
                           "cost": s.cost, "seconds": round(s.seconds, 3)}
                          for s in steps]}

    @app.post("/jobs/{job_id}/pause", dependencies=[Depends(auth)])
    def pause_job(job_id: int):
        factory, _ = ctx()
        job = jobs_mod.get_job(factory, job_id)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        if job.status not in ("queued", "running"):
            raise HTTPException(409, f"cannot pause a {job.status} job")
        jobs_mod.set_status(factory, job_id, "paused")
        return {"job_id": job_id, "status": "paused"}

    @app.post("/jobs/{job_id}/resume", dependencies=[Depends(auth)])
    def resume_job(job_id: int):
        factory, _ = ctx()
        job = jobs_mod.get_job(factory, job_id)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        if job.status not in ("paused", "paused_budget", "needs_attention"):
            raise HTTPException(409, f"cannot resume a {job.status} job")
        jobs_mod.set_status(factory, job_id, "queued")
        return {"job_id": job_id, "status": "queued"}

    @app.post("/jobs/{job_id}/stop", dependencies=[Depends(auth)])
    def stop_job(job_id: int):
        factory, _ = ctx()
        job = jobs_mod.get_job(factory, job_id)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        if job.status in ("done", "failed", "cancelled"):
            raise HTTPException(409, f"job already {job.status}")
        jobs_mod.set_status(factory, job_id, "cancelled", error="stopped by owner")
        return {"job_id": job_id, "status": "cancelled"}

    @app.get("/chapters/{episode_id}", dependencies=[Depends(auth)])
    def read_chapter(episode_id: int):
        factory, _ = ctx()
        with session_scope(factory) as s:
            ep = s.get(Episode, episode_id)
            if ep is None:
                raise HTTPException(404, f"unknown episode {episode_id}")
            project = s.get(Project, ep.project_id)
            return {"episode_id": ep.id, "project": project.slug if project else None,
                    "number": ep.number, "status": ep.status, "premise": ep.premise,
                    "script": ep.script,
                    "approved_at": ep.approved_at.isoformat() if ep.approved_at else None}

    @app.post("/chapters/{episode_id}/approve", dependencies=[Depends(auth)])
    def approve_chapter(episode_id: int):
        factory, settings_ = ctx()
        out = _wrap(lambda: owner_mod.approve_chapter(factory, episode_id))
        out["notify"] = notify_mod.chapter_approved(factory, settings_, episode_id)
        return out

    @app.post("/chapters/{episode_id}/reject", dependencies=[Depends(auth)])
    def reject_chapter(episode_id: int, b: RejectBody | None = None):
        factory, settings_ = ctx()
        out = _wrap(lambda: owner_mod.reject_chapter(
            factory, episode_id, note=(b.note if b else "")))
        Mailbox(settings_).mirror_chapter(factory, episode_id)
        return out

    @app.post("/chapters/{episode_id}/export", dependencies=[Depends(auth)])
    def export_chapter(episode_id: int):
        factory, settings_ = ctx()
        out = _wrap(lambda: owner_mod.export_chapter(
            factory, episode_id, settings_.storage_dir))
        out["notify"] = notify_mod.chapter_exported(factory, settings_, episode_id, out["path"])
        return out

    @app.get("/canon/{project_slug}", dependencies=[Depends(auth)])
    def read_canon(project_slug: str):
        factory, _ = ctx()
        with session_scope(factory) as s:
            project = s.scalar(select(Project).where(Project.slug == project_slug))
            if project is None:
                raise HTTPException(404, f"unknown project {project_slug}")
            bible = s.scalar(select(StoryBible).where(StoryBible.project_id == project.id))
            return {"project": project_slug,
                    "lore": bible.lore if bible else "",
                    "style": bible.style if bible else "",
                    "world_rules": bible.world_rules if bible else [],
                    "timeline": bible.timeline if bible else []}

    @app.post("/canon/{project_slug}/propose", dependencies=[Depends(auth)])
    def propose_canon(project_slug: str, b: CanonDiff):
        factory, _ = ctx()
        return _wrap(lambda: owner_mod.propose_canon(factory, project_slug, b.diff, b.note))

    @app.post("/canon/proposals/{proposal_id}/approve", dependencies=[Depends(auth)])
    def approve_canon(proposal_id: int):
        factory, settings_ = ctx()
        out = _wrap(lambda: owner_mod.decide_canon(factory, proposal_id, approve=True))
        with session_scope(factory) as s:
            proposal = s.get(CanonProposal, proposal_id)
            project = s.get(Project, proposal.project_id) if proposal else None
            slug = project.slug if project else None
        if slug:
            out["notify"] = notify_mod.canon_approved(factory, settings_, slug)
        return out

    @app.post("/canon/proposals/{proposal_id}/reject", dependencies=[Depends(auth)])
    def reject_canon(proposal_id: int):
        factory, _ = ctx()
        return _wrap(lambda: owner_mod.decide_canon(factory, proposal_id, approve=False))

    return app


def _job_view(job) -> dict:
    return {"job_id": job.id, "project": job.project_slug, "kind": job.kind,
            "target": job.target, "status": job.status,
            "cost_estimate": job.cost_estimate, "cost_spent": job.cost_spent,
            "error": job.error or "", "result": job.result,
            "command_id": job.command_id,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None}


app = create_app()
