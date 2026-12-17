"""Fase 2 fixtures: a novel project with a small fixture Story Bible.

The bible is a FIXTURE (two characters, two locations) — never a real
project's bible. Fase 3 asks Tuan for the real Story Bible; nothing here
invents one for a real project.
"""

import pytest
from sqlalchemy import select

from novelos.config import load_settings
from novelos.db import (Character, Location, Project, StoryBible, init_db,
                        make_engine, session_factory, session_scope)
from novelos.rooms.novel import bible as bible_mod
from novelos.rooms.novel.pipeline import NovelPipeline

TOKEN = "test-token-fase1"


def make_fixture_bible(factory, slug="novel-test", target_words=1500):
    """Create a novel project + Story Bible + characters + locations."""
    with session_scope(factory) as s:
        project = Project(slug=slug, name="Novel Test", genre="fantasy",
                          project_type="novel", chapter_target_words=target_words)
        s.add(project)
        s.flush()
        s.add(StoryBible(
            project_id=project.id,
            lore="Dunia fantasi di mana sihir langka dan lapas menyimpan rahasia.",
            style="Naratif orang ketiga, kalimat pendek, suasana tegang.",
            world_rules=["Sihir langka dan mahal.", "Lapas dijaga ketat."],
            timeline=["Tahun 1: Rehan masuk lapas."]))
        s.add(Character(project_id=project.id, code="CHR_REHAN", name="Rehan",
                        state={"location": "Lapas"}))
        s.add(Character(project_id=project.id, code="CHR_SANTOSO", name="Santoso",
                        state={"location": "Lapas"}))
        s.add(Location(project_id=project.id, code="LOC_LAPAS", name="Lapas",
                       description="Lapas kelas I."))
        s.add(Location(project_id=project.id, code="LOC_JAKARTA", name="Jakarta",
                       description="Ibu kota."))
        return project.id


@pytest.fixture
def novel(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVELOS_API_TOKEN", TOKEN)
    settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                              "NOVELOS_API_TOKEN": TOKEN})
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = session_factory(engine)
    project_id = make_fixture_bible(factory)
    from tests.fakes import FakeText
    text = FakeText()
    pipeline = NovelPipeline(factory, settings, text)
    return {"settings": settings, "factory": factory, "tmp": tmp_path,
            "project_id": project_id, "slug": "novel-test",
            "text": text, "pipeline": pipeline}


@pytest.fixture
def bible_ctx(novel):
    return bible_mod.load_bible_context(novel["factory"], novel["project_id"])
