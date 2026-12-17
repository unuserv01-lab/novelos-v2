"""Mailbox + Drive: a missing key / disconnected Drive must degrade
gracefully, never crash, and never leak key material into logs or results.

Drive now goes through Tuan's connected OAuth account via the
``hatch_gws_cli drive`` CLI (no service-account key). The CLI is stubbed
here by patching ``DriveExport._run_cli`` / the module ``_CLI`` path.
"""

from dataclasses import replace

import novelos.autonom.drive_export as drive_mod
from novelos.autonom.drive_export import DriveExport
from novelos.autonom.mailbox import Mailbox


def test_mailbox_skipped_without_key(fase1):
    mb = Mailbox(fase1["settings"])
    assert mb.available()["available"] is False
    assert mb.poll_once(fase1["factory"])["status"] == "skipped"
    assert mb.mirror_job(fase1["factory"], 1)["status"] == "skipped"
    assert mb.mirror_chapter(fase1["factory"], 1)["status"] == "skipped"


def test_drive_skipped_when_cli_missing(fase1, monkeypatch):
    monkeypatch.setattr(drive_mod, "_CLI", "/nonexistent/hatch_gws_cli")
    d = DriveExport(fase1["settings"])
    assert d.available()["available"] is False
    assert d.upload_text("x.txt", "hello")["status"] == "skipped"


def test_drive_skipped_when_disconnected(fase1, monkeypatch):
    d = DriveExport(fase1["settings"])
    monkeypatch.setattr(d, "_run_cli", lambda args: {"ok": False, "status": "not_connected"})
    assert d.available()["available"] is False
    assert d.upload_text("x.txt", "hello")["status"] == "skipped"


def test_drive_available_when_connected(fase1, monkeypatch):
    d = DriveExport(fase1["settings"])
    monkeypatch.setattr(d, "_run_cli", lambda args: {"ok": True, "status": "connected"})
    assert d.available() == {"available": True, "reason": "ok", "status": "connected"}


class _FakeCli:
    """Simulate `hatch_gws_cli drive ...` for upload tests."""

    def __init__(self, existing=None):
        self.existing = existing  # file dict returned by list, or None
        self.calls = []

    def __call__(self, args):
        self.calls.append(list(args))
        if args[0] == "status":
            return {"ok": True, "status": "connected"}
        if args[0] == "files" and args[1] == "list":
            return {"files": [self.existing] if self.existing else []}
        if args[0] == "files" and args[1] == "create":
            return {"id": "FILEID1", "name": "x.txt",
                    "webViewLink": "https://drive.google.com/file/d/FILEID1/view"}
        if args[0] == "files" and args[1] == "update":
            return {"id": "FILEID2", "name": "x.txt",
                    "webViewLink": "https://drive.google.com/file/d/FILEID2/view"}
        if args[0] == "files" and args[1] == "get":
            return {"id": "FILEID1", "name": "x.txt",
                    "webViewLink": "https://drive.google.com/file/d/FILEID1/view"}
        raise AssertionError(f"unexpected CLI call: {args}")


def test_drive_upload_new_file(fase1, monkeypatch):
    d = DriveExport(fase1["settings"])
    fake = _FakeCli(existing=None)
    monkeypatch.setattr(d, "_run_cli", fake)
    res = d.upload_text("x.txt", "hello drive")
    assert res["status"] == "uploaded"
    assert res["file_id"] == "FILEID1"
    assert res["link"] == "https://drive.google.com/file/d/FILEID1/view"
    # The create call staged the content in a temp file under the storage
    # dir (inside home — the real CLI rejects /tmp) and cleaned it up.
    create = [c for c in fake.calls if len(c) > 1 and c[1] == "create"][0]
    assert "--upload" in create and "--json" in create
    staged = create[create.index("--upload") + 1]
    assert staged.startswith(str(fase1["settings"].storage_dir))
    assert '"name": "x.txt"' in create[create.index("--json") + 1]
    tmpdir = fase1["settings"].storage_dir / ".drive-tmp"
    assert list(tmpdir.glob("*")) == []


def test_drive_update_existing_file(fase1, monkeypatch):
    d = DriveExport(fase1["settings"])
    fake = _FakeCli(existing={"id": "FILEID2", "name": "x.txt"})
    monkeypatch.setattr(d, "_run_cli", fake)
    res = d.upload_text("x.txt", "new content")
    assert res["status"] == "updated"
    assert res["file_id"] == "FILEID2"
    assert res["link"] == "https://drive.google.com/file/d/FILEID2/view"
    assert any(len(c) > 1 and c[1] == "update" for c in fake.calls)
    assert not any(len(c) > 1 and c[1] == "create" for c in fake.calls)


def test_drive_cli_failure_is_error_not_crash(fase1, monkeypatch):
    d = DriveExport(fase1["settings"])

    def flaky(args):
        if args[0] == "status":
            return {"ok": True, "status": "connected"}
        return None  # every real operation fails

    monkeypatch.setattr(d, "_run_cli", flaky)
    res = d.upload_text("x.txt", "SECRET-CONTENT-123")
    assert res["status"] == "error"
    assert "SECRET-CONTENT-123" not in str(res)


def test_bad_key_file_does_not_crash_or_leak(fase1, tmp_path, monkeypatch):
    bad = tmp_path / "bad.json"
    bad.write_text('{"type": "service_account", "private_key": "FAKEKEY123"}')
    settings = replace(fase1["settings"], firebase_key_path=str(bad),
                       drive_key_path=str(bad))
    mb = Mailbox(settings)
    res = mb.poll_once(fase1["factory"])
    assert res["status"] in ("skipped", "error")
    assert "FAKEKEY123" not in str(res)
    # Drive no longer reads any key file: with the CLI missing it just skips.
    monkeypatch.setattr(drive_mod, "_CLI", "/nonexistent/hatch_gws_cli")
    d = DriveExport(settings)
    res = d.upload_text("x.txt", "hello")
    assert res["status"] == "skipped"
    assert "FAKEKEY123" not in str(res)
