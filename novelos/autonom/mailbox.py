"""Firebase mailbox (Fase 1): the reverse channel between the VM and Android.

The VM never accepts inbound connections. Instead it POLLS the Firestore
collection `novelos_mailbox` for commands the Android app wrote there
(start/approve/reject/pause, each as a document whose id IS the unique
command id) and mirrors results to `novelos_mirror`.

Design notes:
- Google imports are lazy: the worker/API run fine without the Firebase
  library installed. If the service-account key file is absent (the
  expected state until Tuan provides it), every call logs ONE warning and
  returns {"status": "skipped", ...} — never a crash, never a block.
- Idempotency: a command document is executed at most once. The doc id is
  stored as jobs.command_id (unique); a re-poll that finds the same
  command_id only marks the doc processed. A command whose action fails is
  still marked processed, with the error recorded on the doc, so a bad
  command cannot poison the queue forever.
- Errors never leak the key: messages pass through redact().
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from novelos.autonom import jobs as jobs_mod
from novelos.autonom import owner as owner_mod
from novelos.autonom.secrets import key_status, redact
from novelos.db import session_scope

log = logging.getLogger("novelos.autonom.mailbox")

ACTIONS = ("start", "approve", "reject", "pause",
           # SPEC v2 §4.3 (bridge): app-driven commands.
           "buat_proyek", "jeda", "lanjut", "revisi_episode", "kill_switch_global",
           # v3 (30 Nov 2026): Jembatan 2 tahap — konsep lalu dokumen produksi.
           "buat_konsep", "kembangkan_konsep",
           # v3.2 (1 Des 2026): Manhwa — tempel teks episode, terima prompt frame.
           "manhwa_frame_prompts")


class Mailbox:
    def __init__(self, settings):
        self.settings = settings
        self._warned = False
        self._client = None

    # -- availability -------------------------------------------------
    def available(self) -> dict:
        """Whether polling/mirroring can run. Never raises."""
        st = key_status(self.settings.firebase_key_path)
        if not st["present"]:
            return {"available": False,
                    "reason": f"Firebase service-account key not found at {st['path']} — "
                              "mailbox disabled (create the key to enable it)"}
        try:
            import google.cloud.firestore  # noqa: F401
        except ImportError:
            return {"available": False,
                    "reason": "google-cloud-firestore not installed — run deploy/bootstrap.sh"}
        return {"available": True, "reason": "ok", "key": st}

    def _client_or_none(self):
        if self._client is not None:
            return self._client
        avail = self.available()
        if not avail["available"]:
            if not self._warned:
                log.warning("Firebase mailbox: %s", avail["reason"])
                self._warned = True
            return None
        from google.cloud.firestore import Client
        try:
            self._client = Client.from_service_account_json(
                self.settings.firebase_key_path, project=self.settings.firebase_project)
        except Exception as e:  # bad key file, wrong project, no network
            log.warning("Firebase mailbox: cannot create client: %s", redact(str(e)))
            return None
        return self._client

    # -- polling ------------------------------------------------------
    def poll_once(self, factory, limit: int = 20) -> dict:
        """Read unprocessed commands once and execute each at most once.
        Returns counts; never raises."""
        client = self._client_or_none()
        if client is None:
            return {"status": "skipped", "reason": "mailbox unavailable"}
        try:
            docs = list(client.collection(self.settings.mailbox_collection)
                        .limit(limit).stream())
        except Exception as e:
            log.warning("Firebase mailbox poll failed: %s", redact(str(e)))
            return {"status": "error", "reason": redact(str(e))}
        executed, skipped, failed = 0, 0, 0
        for doc in docs:
            data = doc.to_dict() or {}
            if data.get("processed") is True:
                skipped += 1
                continue
            command_id = str(data.get("command_id") or doc.id)
            action = str(data.get("action") or "")
            payload = data.get("payload") or {}
            try:
                self._execute(factory, command_id, action, payload)
                executed += 1
                self._mark(doc, {"processed": True,
                                 "processed_at": datetime.now(timezone.utc).isoformat()})
            except Exception as e:
                failed += 1
                log.warning("mailbox command %s failed: %s", command_id, redact(str(e)))
                self._mark(doc, {"processed": True, "error": redact(str(e)),
                                 "processed_at": datetime.now(timezone.utc).isoformat()})
        return {"status": "ok", "executed": executed, "skipped": skipped, "failed": failed}

    def _execute(self, factory, command_id: str, action: str, payload: dict) -> None:
        if action not in ACTIONS:
            raise ValueError(f"unknown mailbox action: {action!r}")
        if action == "start":
            project = str(payload.get("project") or "")
            chapter = int(payload.get("chapter") or 1)
            if not project:
                raise ValueError("start command needs payload.project")
            target = f"chapter:{chapter}"
            # Duplicate start for the same (project, chapter) while a
            # produce job is still in flight: ignore it — the first job is
            # the one that runs (resurrection race, v3).
            existing = jobs_mod.active_produce_job(factory, project, target)
            if existing is not None:
                log.info("mailbox start for %s %s ignored — job %s already %s",
                         project, target, existing.id, existing.status)
                return
            jobs_mod.create_job(factory, project, "produce_chapter",
                                target=target, payload=dict(payload),
                                cost_estimate=float(payload.get("cost_estimate") or 0.0),
                                command_id=command_id)
        elif action == "approve":
            owner_mod.approve_chapter(factory, int(payload["episode_id"]))
        elif action == "reject":
            owner_mod.reject_chapter(factory, int(payload["episode_id"]),
                                     note=str(payload.get("note") or ""))
        elif action == "pause":
            job_id = int(payload["job_id"])
            job = jobs_mod.get_job(factory, job_id)
            if job is None:
                raise ValueError(f"unknown job {job_id}")
            if job.status in ("queued", "running"):
                jobs_mod.set_status(factory, job_id, "paused")
        elif action in ("buat_proyek", "jeda", "lanjut", "revisi_episode",
                        "kill_switch_global", "buat_konsep", "kembangkan_konsep",
                        "manhwa_frame_prompts"):
            # SPEC v2 §4.3: bridge commands live in novelos.autonom.bridge.
            from novelos.autonom import bridge as bridge_mod

            if action == "buat_konsep":
                bridge_mod.buat_konsep(factory, self.settings,
                                       dict(payload), command_id)
            elif action == "kembangkan_konsep":
                bridge_mod.kembangkan_konsep(factory, self.settings,
                                             dict(payload), command_id)
            elif action == "manhwa_frame_prompts":
                bridge_mod.manhwa_frame_prompts(factory, self.settings,
                                                dict(payload), command_id)
            elif action == "buat_proyek":
                bridge_mod.create_bridge_project(factory, self.settings,
                                                 dict(payload), command_id)
            elif action == "jeda":
                bridge_mod.pause_project(factory, self.settings,
                                         str(payload.get("project") or ""))
            elif action == "lanjut":
                bridge_mod.resume_project(factory, self.settings,
                                          str(payload.get("project") or ""))
            elif action == "revisi_episode":
                bridge_mod.revise_episode(factory, self.settings,
                                          dict(payload), command_id)
            elif action == "kill_switch_global":
                bridge_mod.kill_switch(factory, self.settings)

    @staticmethod
    def _mark(doc, fields: dict) -> None:
        try:
            doc.reference.set(fields, merge=True)
        except Exception as e:
            log.warning("mailbox: could not mark doc %s: %s", doc.id, redact(str(e)))

    # -- mirroring ----------------------------------------------------
    def mirror_job(self, factory, job_id: int) -> dict:
        """Mirror a job's status/progress to novelos_mirror. Best-effort."""
        client = self._client_or_none()
        if client is None:
            return {"status": "skipped", "reason": "mailbox unavailable"}
        try:
            job = jobs_mod.get_job(factory, job_id)
            if job is None:
                return {"status": "error", "reason": f"unknown job {job_id}"}
            steps = jobs_mod.job_steps(factory, job_id)
            client.collection(self.settings.mirror_collection).document(f"job-{job_id}").set({
                "type": "job", "job_id": job_id, "kind": job.kind,
                "project": job.project_slug, "target": job.target,
                "status": job.status, "cost_estimate": job.cost_estimate,
                "cost_spent": job.cost_spent, "error": job.error or "",
                "steps": [{"name": s.name, "status": s.status} for s in steps],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, merge=True)
            return {"status": "ok", "doc": f"job-{job_id}"}
        except Exception as e:
            log.warning("mirror job %s failed: %s", job_id, redact(str(e)))
            return {"status": "error", "reason": redact(str(e))}

    def mirror_chapter(self, factory, episode_id: int) -> dict:
        """Mirror a chapter's approval/export state + its text, so the app
        can read it (SPEC v2 §4.2: read-only reader). Best-effort."""
        client = self._client_or_none()
        if client is None:
            return {"status": "skipped", "reason": "mailbox unavailable"}
        try:
            from sqlalchemy import select
            from novelos.db import Episode
            with session_scope(factory) as s:
                ep = s.get(Episode, episode_id)
                if ep is None:
                    return {"status": "error", "reason": f"unknown episode {episode_id}"}
                script = dict(ep.script or {}) if isinstance(ep.script, dict) else {}
                text = str(script.get("text") or "")
                data = {"type": "chapter", "episode_id": ep.id,
                        "project_id": ep.project_id, "number": ep.number,
                        "status": ep.status,
                        "text": text,
                        "summary": str(script.get("summary") or ""),
                        "word_count": len(text.split()),
                        "approved_at": ep.approved_at.isoformat() if ep.approved_at else None,
                        "updated_at": datetime.now(timezone.utc).isoformat()}
            client.collection(self.settings.mirror_collection).document(
                f"chapter-{episode_id}").set(data, merge=True)
            return {"status": "ok", "doc": f"chapter-{episode_id}"}
        except Exception as e:
            log.warning("mirror chapter %s failed: %s", episode_id, redact(str(e)))
            return {"status": "error", "reason": redact(str(e))}

    def mirror_doc(self, doc_id: str, data: dict) -> dict:
        """Mirror an arbitrary document (e.g. canon). Best-effort."""
        client = self._client_or_none()
        if client is None:
            return {"status": "skipped", "reason": "mailbox unavailable"}
        try:
            payload = dict(data)
            payload["updated_at"] = datetime.now(timezone.utc).isoformat()
            client.collection(self.settings.mirror_collection).document(doc_id).set(
                payload, merge=True)
            return {"status": "ok", "doc": doc_id}
        except Exception as e:
            log.warning("mirror doc %s failed: %s", doc_id, redact(str(e)))
            return {"status": "error", "reason": redact(str(e))}
