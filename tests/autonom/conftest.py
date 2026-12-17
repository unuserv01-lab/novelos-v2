"""Fase 1 fixtures: an isolated tmp database + settings per test."""

import pytest
from fastapi.testclient import TestClient

from novelos.autonom.server import create_app
from novelos.config import load_settings
from novelos.db import init_db, make_engine, session_factory

TOKEN = "test-token-fase1"


@pytest.fixture
def fase1(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVELOS_API_TOKEN", TOKEN)
    settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                              "NOVELOS_API_TOKEN": TOKEN})
    engine = make_engine(settings.database_url)
    init_db(engine)
    return {"settings": settings, "factory": session_factory(engine),
            "tmp": tmp_path}


@pytest.fixture
def client(fase1):
    app = create_app(fase1["factory"], fase1["settings"])
    with TestClient(app) as c:
        yield c


def auth_headers():
    return {"X-Token": TOKEN}
