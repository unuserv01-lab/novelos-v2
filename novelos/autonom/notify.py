"""Notify: one update fills both places (Firebase mirror + Google Drive).

Every function here is best-effort and never raises: the DB change it
follows has already happened, so a missing key or a network failure must
never undo it — it only logs a warning and reports {"status": "skipped"}.
Callers (API, mailbox, worker) invoke these after the state change.
"""

from __future__ import annotations

import logging
from pathlib import Path

from novelos.autonom import export as export_mod
from novelos.autonom.drive_export import DriveExport
from novelos.autonom.mailbox import Mailbox
from novelos.autonom.secrets import redact

log = logging.getLogger("novelos.autonom.notify")


def chapter_approved(factory, settings, episode_id: int) -> dict:
    """After a chapter is approved: save its text to Drive + mirror it."""
    out: dict = {"drive": {"status": "skipped"}, "mirror": {"status": "skipped"}}
    try:
        filename, content = export_mod.chapter_text(factory, episode_id)
        from sqlalchemy import select
        from novelos.db import Episode
        from novelos.db import session_scope
        with session_scope(factory) as s:
            ep = s.get(Episode, episode_id)
            number = ep.number if ep else 0
            project_id = ep.project_id if ep else 0
        from novelos.db import Project
        with session_scope(factory) as s:
            project = s.get(Project, project_id)
            slug = project.slug if project else "project"
        out["drive"] = DriveExport(settings).save_chapter(slug, number, content)
        out["mirror"] = Mailbox(settings).mirror_chapter(factory, episode_id)
    except Exception as e:
        log.warning("notify chapter_approved %s failed: %s", episode_id, redact(str(e)))
        out["error"] = redact(str(e))
    return out


def canon_approved(factory, settings, project_slug: str) -> dict:
    """After canon is approved: save the Story Bible to Drive + mirror it."""
    out: dict = {"drive": {"status": "skipped"}, "mirror": {"status": "skipped"}}
    try:
        filename, content = export_mod.story_bible_text(factory, project_slug)
        out["drive"] = DriveExport(settings).save_story_bible(project_slug, content)
        out["mirror"] = Mailbox(settings).mirror_doc(f"canon-{project_slug}", {
            "type": "canon", "project": project_slug, "status": "approved"})
    except Exception as e:
        log.warning("notify canon_approved %s failed: %s", project_slug, redact(str(e)))
        out["error"] = redact(str(e))
    return out


def chapter_exported(factory, settings, episode_id: int, path: str | Path) -> dict:
    """After a chapter is exported: upload the exported file to Drive + mirror."""
    out: dict = {"drive": {"status": "skipped"}, "mirror": {"status": "skipped"}}
    try:
        p = Path(path)
        out["drive"] = DriveExport(settings).upload_text(p.name, p.read_text(encoding="utf-8"))
        out["mirror"] = Mailbox(settings).mirror_chapter(factory, episode_id)
    except Exception as e:
        log.warning("notify chapter_exported %s failed: %s", episode_id, redact(str(e)))
        out["error"] = redact(str(e))
    return out


def job_finished(factory, settings, job_id: int) -> dict:
    """After a job reaches a terminal state: mirror it."""
    try:
        return Mailbox(settings).mirror_job(factory, job_id)
    except Exception as e:
        log.warning("notify job_finished %s failed: %s", job_id, redact(str(e)))
        return {"status": "error", "reason": redact(str(e))}
