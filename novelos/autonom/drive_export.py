"""Google Drive auto-save (Fase 1, approved by Tuan 29 Nov 19:19).

Whenever a chapter is approved or the Story Bible/canon is updated, the
content is exported to a text file AND uploaded to a Google Drive folder —
in the same step as the Firebase mirror write, so one update fills both
places and Tuan never saves manually.

How it reaches Drive (changed 29 Nov 21:53 — Tuan corrected that Drive
was already connected):
- NO service-account key. Uploads go through Tuan's own connected Drive
  account (OAuth, EMAIL) via the system CLI
  ``hatch_gws_cli drive`` (subprocess). The worker never holds a key and
  never needs one; if the connection drops, calls degrade to "skipped".
- One file per chapter (plus one Story Bible file per project); an existing
  file with the same name is UPDATED in place, so Drive does not fill with
  duplicates.
- Target folder: ``NOVELOS_DRIVE_FOLDER_ID`` when set, otherwise the
  "NovelOS" folder in Tuan's Drive (id 14Xb4eeiHM5o9p9Vx1Iq2ay6fgZs9om9i).
- The CLI only accepts absolute paths inside the home directory (``/tmp``
  fails), so content is staged in ``<storage_dir>/.drive-tmp`` and removed
  right after the upload, success or failure.
- If Drive is unavailable, every call logs ONE warning and returns
  {"status": "skipped", ...} — never a crash, never a block.
- Errors never leak credentials: messages pass through redact().
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import uuid
from pathlib import Path

from novelos.autonom.secrets import redact

log = logging.getLogger("novelos.autonom.drive")

# System CLI for the connected Google Workspace account. Overridable for
# tests via NOVELOS_DRIVE_CLI (point it at a nonexistent path to simulate
# a missing/disconnected Drive).
_CLI = os.environ.get("NOVELOS_DRIVE_CLI", "/opt/hatch/bin/hatch_gws_cli")

# "NovelOS" folder in Tuan's Drive (EMAIL). Used when
# NOVELOS_DRIVE_FOLDER_ID is not set.
_DEFAULT_FOLDER_ID = "14Xb4eeiHM5o9p9Vx1Iq2ay6fgZs9om9i"


def _escape_query(s: str) -> str:
    """Escape a string literal for a Drive search query."""
    return s.replace("\\", "\\\\").replace("'", "\\'")


class DriveExport:
    def __init__(self, settings):
        self.settings = settings
        self._warned = False
        self._ready: bool | None = None
        self._folder_id: str | None = None

    # -- CLI plumbing -------------------------------------------------
    def _run_cli(self, args: list[str]) -> dict | None:
        """Run one `hatch_gws_cli drive ...` command; parsed JSON or None.

        Never raises. A None result means the CLI is missing, the command
        failed, or its output was not JSON.
        """
        try:
            proc = subprocess.run(
                [_CLI, "drive", *args],
                capture_output=True, text=True,
                timeout=float(self.settings.http_timeout))
        except FileNotFoundError:
            log.debug("Drive auto-save: CLI not found at %s", _CLI)
            return None
        except Exception as e:  # noqa: BLE001 - CLI failure must not crash the worker
            log.debug("Drive auto-save: CLI call failed: %s", redact(str(e)))
            return None
        if proc.returncode != 0:
            log.debug("Drive auto-save: CLI exit %s: %s",
                      proc.returncode, redact(proc.stderr.strip()[:300]))
            return None
        try:
            data = json.loads(proc.stdout)
        except Exception:
            log.debug("Drive auto-save: CLI output was not JSON: %s",
                      redact(proc.stdout.strip()[:300]))
            return None
        if isinstance(data, dict) and data.get("error"):
            log.debug("Drive auto-save: CLI error: %s", redact(str(data["error"])[:300]))
            return None
        return data if isinstance(data, dict) else None

    # -- availability -------------------------------------------------
    def available(self) -> dict:
        """Whether Drive upload can run (connected OAuth account). Never raises."""
        data = self._run_cli(["status"])
        if data is None:
            return {"available": False,
                    "reason": "Drive CLI unavailable — Drive auto-save disabled"}
        if data.get("ok") is True and data.get("status") == "connected":
            return {"available": True, "reason": "ok", "status": "connected"}
        return {"available": False,
                "reason": f"Drive not connected (status: {data.get('status', 'unknown')}) — "
                          "Drive auto-save disabled"}

    def _ready_or_none(self) -> bool:
        """True when the CLI connection works; logs ONE warning otherwise."""
        if self._ready is None:
            avail = self.available()
            self._ready = bool(avail["available"])
            if not self._ready and not self._warned:
                log.warning("Drive auto-save: %s", avail["reason"])
                self._warned = True
        return self._ready

    # -- folder -------------------------------------------------------
    def folder_id(self) -> str | None:
        """The target folder id: explicit id wins, else the NovelOS folder."""
        if self._folder_id:
            return self._folder_id
        self._folder_id = self.settings.drive_folder_id or _DEFAULT_FOLDER_ID
        return self._folder_id

    # -- lookup -------------------------------------------------------
    def _find_by_name(self, filename: str, folder: str) -> dict | None:
        """The non-trashed file with this name inside the folder, if any."""
        q = (f"name = '{_escape_query(filename)}' and "
             f"'{folder}' in parents and trashed = false")
        data = self._run_cli(["files", "list", "--params",
                              json.dumps({"q": q, "pageSize": 1})])
        if not data:
            return None
        files = data.get("files") or []
        return files[0] if files else None

    def _file_link(self, file_id: str) -> str:
        data = self._run_cli(["files", "get", "--params",
                              json.dumps({"fileId": file_id,
                                          "fields": "id,name,webViewLink"})])
        return str((data or {}).get("webViewLink") or "")

    # -- upload -------------------------------------------------------
    def upload_text(self, filename: str, content: str) -> dict:
        """Upload (or update in place) one text file. Never raises."""
        if not self._ready_or_none():
            return {"status": "skipped", "reason": "Drive unavailable"}
        folder = self.folder_id()
        if folder is None:
            return {"status": "error", "reason": "cannot resolve Drive folder"}
        # The CLI only accepts absolute paths inside the home directory
        # (/tmp fails), so stage the content under the storage dir and
        # remove it right after the upload, success or failure.
        tmpdir = Path(self.settings.storage_dir) / ".drive-tmp"
        safe_name = Path(filename).name or "novelos.txt"
        tmp_path = tmpdir / f"{uuid.uuid4().hex[:12]}-{safe_name}"
        try:
            tmpdir.mkdir(parents=True, exist_ok=True)
            tmp_path.write_text(content, encoding="utf-8")
            existing = self._find_by_name(safe_name, folder)
            if existing is not None:
                data = self._run_cli(["files", "update", "--params",
                                      json.dumps({"fileId": existing["id"]}),
                                      "--upload", str(tmp_path)])
                if data is None:
                    return {"status": "error",
                            "reason": "Drive update failed (see worker log)"}
                file_id = str(data.get("id") or existing["id"])
                link = str(data.get("webViewLink") or "") or self._file_link(file_id)
                return {"status": "updated", "file_id": file_id, "link": link}
            data = self._run_cli(["files", "create", "--upload", str(tmp_path),
                                  "--json", json.dumps(
                                      {"name": safe_name, "parents": [folder]})])
            if data is None:
                return {"status": "error",
                        "reason": "Drive upload failed (see worker log)"}
            file_id = str(data.get("id") or "")
            if not file_id:
                return {"status": "error",
                        "reason": "Drive upload returned no file id"}
            link = str(data.get("webViewLink") or "") or self._file_link(file_id)
            return {"status": "uploaded", "file_id": file_id, "link": link}
        except Exception as e:  # noqa: BLE001 - upload must never crash the worker
            log.warning("Drive auto-save upload %s failed: %s", safe_name, redact(str(e)))
            return {"status": "error", "reason": redact(str(e))}
        finally:
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass

    def save_chapter(self, project_slug: str, chapter_number: int, content: str) -> dict:
        return self.upload_text(f"{project_slug}-bab-{chapter_number:02d}.txt", content)

    def save_story_bible(self, project_slug: str, content: str) -> dict:
        return self.upload_text(f"{project_slug}-story-bible.txt", content)
