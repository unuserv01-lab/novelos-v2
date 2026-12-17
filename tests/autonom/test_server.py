"""API: token auth, production flow, approval gates over HTTP."""

import novelos.autonom.drive_export as drive_mod
from sqlalchemy import select

from novelos.db import Episode, Project, StoryBible, session_scope
from tests.autonom.conftest import auth_headers


def _make_episode(fase1, status, number=1):
    f = fase1["factory"]
    with session_scope(f) as s:
        p = Project(slug="novel-a", name="Novel A", genre="novel", project_type="novel")
        s.add(p)
        s.flush()
        s.add(StoryBible(project_id=p.id, lore="old lore"))
        ep = Episode(project_id=p.id, number=number, premise="premis", status=status)
        s.add(ep)
        s.flush()
        return ep.id


def test_auth_required(client):
    assert client.get("/projects").status_code == 401
    assert client.get("/projects", headers={"X-Token": "wrong"}).status_code == 401
    assert client.get("/projects", headers=auth_headers()).status_code == 200


def test_health_public_and_reports_missing_keys(client, monkeypatch):
    # Simulate a disconnected Drive: point the Drive CLI at a missing binary.
    monkeypatch.setattr(drive_mod, "_CLI", "/nonexistent/hatch_gws_cli")
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["fase"] == 1
    # No Firebase key exists in the tmp test env and Drive is disconnected:
    # both report unavailable.
    assert body["mailbox"]["available"] is False
    assert body["drive"]["available"] is False


def test_production_start_duplicate_returns_existing_job(client):
    """Duplicate /production/start for the same (project, chapter) while a
    produce job is in flight returns the existing job instead of queueing
    a second run (v3 resurrection race)."""
    r = client.post("/projects", json={"slug": "novel-b", "name": "Novel B"},
                    headers=auth_headers())
    assert r.status_code == 200
    body = {"project": "novel-b", "chapter": 1, "premise": "p"}
    r1 = client.post("/production/start", json=body, headers=auth_headers())
    assert r1.status_code == 200
    r2 = client.post("/production/start", json=body, headers=auth_headers())
    assert r2.status_code == 200
    assert r2.json()["job_id"] == r1.json()["job_id"]
    assert r2.json()["duplicate"] is True


def test_production_flow_pause_resume_stop(client):
    r = client.post("/projects", json={"slug": "novel-a", "name": "Novel A"},
                    headers=auth_headers())
    assert r.status_code == 200
    r = client.post("/production/start",
                    json={"project": "novel-a", "chapter": 1, "premise": "p"},
                    headers=auth_headers())
    assert r.status_code == 200
    jid = r.json()["job_id"]
    r = client.get(f"/jobs/{jid}", headers=auth_headers())
    assert r.json()["status"] == "queued"
    assert client.post(f"/jobs/{jid}/pause", headers=auth_headers()).json()["status"] == "paused"
    assert client.post(f"/jobs/{jid}/resume", headers=auth_headers()).json()["status"] == "queued"
    assert client.post(f"/jobs/{jid}/stop", headers=auth_headers()).json()["status"] == "cancelled"
    r = client.get(f"/jobs/{jid}/log", headers=auth_headers())
    assert r.status_code == 200
    assert r.json()["job_id"] == jid


def test_export_gate_via_api(client, fase1, monkeypatch):
    # Drive disconnected in this test: the notify sub-result must skip.
    monkeypatch.setattr(drive_mod, "_CLI", "/nonexistent/hatch_gws_cli")
    eid = _make_episode(fase1, "awaiting_approval")
    assert client.post(f"/chapters/{eid}/export", headers=auth_headers()).status_code == 409
    r = client.post(f"/chapters/{eid}/approve", headers=auth_headers())
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
    r = client.post(f"/chapters/{eid}/export", headers=auth_headers())
    assert r.status_code == 200
    assert r.json()["status"] == "exported"
    # The notify sub-results report skipped (no keys) instead of failing.
    assert r.json()["notify"]["drive"]["status"] == "skipped"
    assert r.json()["notify"]["mirror"]["status"] == "skipped"


def test_canon_flow_via_api(client, fase1):
    _make_episode(fase1, "draft")
    r = client.post("/canon/novel-a/propose",
                    json={"diff": {"lore": "lore baru"}, "note": "x"},
                    headers=auth_headers())
    assert r.status_code == 200
    pid = r.json()["proposal_id"]
    r = client.post(f"/canon/proposals/{pid}/approve", headers=auth_headers())
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
    r = client.get("/canon/novel-a", headers=auth_headers())
    assert r.json()["lore"] == "lore baru"


def test_openapi_present(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "/production/start" in r.json()["paths"]
    assert "/chapters/{episode_id}/export" in r.json()["paths"]
