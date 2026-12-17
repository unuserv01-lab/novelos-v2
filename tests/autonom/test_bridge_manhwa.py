"""NovelOS v3.2: manhwa_frame_prompts — paste episode text, get Agent 3
frame prompts back. All Lebrel calls go through the deterministic fake
in tests/fakes.py; Firestore is faked — nothing here touches the network."""

import pytest

from novelos.autonom import bridge as bridge_mod
from novelos.autonom.mailbox import ACTIONS, Mailbox
from novelos.libs.models.adapters import ProviderError
from novelos.rooms.manhwa.agents import artist as artist_mod
from tests.fakes import FakeText

GAMBIT_TEXT = (
    "Rehan duduk sendirian di selnya di Lapas Sukamiskin. Pensil pemberian "
    "Santoso masih di tangannya. Di luar, Damar tersenyum dari balik jeruji "
    "lorong, seolah sudah tahu semua yang akan Rehan lakukan malam ini."
)

GENERIC_TEXT = (
    "Budi berdiri di depan rumah tuanya di ujung gang. Sari muncul dari "
    "balik pagar sambil membawa keranjang. 'Kau terlambat,' kata Sari. "
    "Budi menggeleng, lalu menatap langit yang mulai gelap."
)


# ------------------------------------------------------------------ fakes
class _FakeDoc:
    def __init__(self, store, doc_id):
        self._store = store
        self._doc_id = doc_id

    def set(self, data, merge=False):
        self._store[self._doc_id] = dict(data)


class _FakeCollection:
    def __init__(self, store):
        self._store = store

    def document(self, doc_id):
        return _FakeDoc(self._store, doc_id)


class _FakeMirror:
    """Only mirror_doc is needed: collection().document().set()."""

    def __init__(self):
        self.written = {}

    def collection(self, name):
        return _FakeCollection(self.written)


@pytest.fixture
def fake_mirror(monkeypatch):
    fake = _FakeMirror()
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    return fake


@pytest.fixture
def fake_text():
    return FakeText()


class _FailingText:
    """Provider that fails on the script call (Gambit path: no cast call)."""

    name = "failing-text"

    def complete_json(self, task, system, user, payload):
        raise ProviderError("fake: model down")

    def complete_text(self, system, user):
        raise ProviderError("fake: model down")


# ------------------------------------------------------------------ handler
def test_manhwa_gambit_uses_locked_cast_one_llm_call(fase1, fake_mirror, fake_text):
    """Gambit text -> locked bible cast, ONE LLM call (script only)."""
    result = bridge_mod.manhwa_frame_prompts(
        fase1["factory"], fase1["settings"],
        {"episode_text": GAMBIT_TEXT, "judul": "Rumus Terakhir"},
        "uuid-gambit-1", text=fake_text)
    assert fake_text.calls == ["script"]
    assert result["is_gambit"] is True
    assert result["doc"] == "manhwa-uuid-gambit-1"
    assert result["total_scenes"] == 4
    assert result["total_frames"] == 21
    assert len(result["scenes"]) == 4
    assert result["scenes"][0]["frame_count"] == 8
    first_prompt = result["scenes"][0]["prompts"][0]
    assert artist_mod.WEBTOON_STYLE in first_prompt
    assert "JANGAN sertakan teks" in first_prompt
    assert "Rehan Ardianto" in first_prompt
    doc = fake_mirror.written["manhwa-uuid-gambit-1"]
    assert doc["type"] == "manhwa_frame_prompts"
    assert doc["total_frames"] == 21


def test_manhwa_generic_extracts_cast_two_llm_calls(fase1, fake_mirror, fake_text):
    """Non-Gambit text -> cast extraction + script (two LLM calls)."""
    result = bridge_mod.manhwa_frame_prompts(
        fase1["factory"], fase1["settings"],
        {"episode_text": GENERIC_TEXT}, "uuid-generic-1", text=fake_text)
    assert fake_text.calls == ["manhwa_cast", "script"]
    assert result["is_gambit"] is False
    assert result["total_scenes"] == 4
    assert result["total_frames"] == 21
    first_prompt = result["scenes"][0]["prompts"][0]
    assert "Budi" in first_prompt
    assert "manhwa-uuid-generic-1" in fake_mirror.written


def test_manhwa_idempotent_same_command_id(fase1, fake_mirror, fake_text):
    """Same command_id twice: second run returns the stored result and
    makes no second LLM call."""
    payload = {"episode_text": GAMBIT_TEXT}
    first = bridge_mod.manhwa_frame_prompts(
        fase1["factory"], fase1["settings"], payload, "uuid-dup-1", text=fake_text)
    calls_after_first = list(fake_text.calls)
    second = bridge_mod.manhwa_frame_prompts(
        fase1["factory"], fase1["settings"], payload, "uuid-dup-1", text=fake_text)
    assert second["already"] is True
    assert second["total_frames"] == first["total_frames"]
    assert fake_text.calls == calls_after_first


def test_manhwa_validates_episode_text(fase1, fake_mirror, fake_text):
    with pytest.raises(ValueError, match="episode_text"):
        bridge_mod.manhwa_frame_prompts(
            fase1["factory"], fase1["settings"], {"episode_text": "   "},
            "uuid-bad-1", text=fake_text)
    with pytest.raises(ValueError, match="too long"):
        bridge_mod.manhwa_frame_prompts(
            fase1["factory"], fase1["settings"],
            {"episode_text": "x" * 20001}, "uuid-bad-2", text=fake_text)


def test_manhwa_failure_mirrors_error(fase1, fake_mirror):
    """A provider failure still mirrors an error doc, so the app shows
    it instead of waiting forever — and the command is NOT recorded done,
    so a retry re-runs."""
    with pytest.raises(ProviderError):
        bridge_mod.manhwa_frame_prompts(
            fase1["factory"], fase1["settings"],
            {"episode_text": GAMBIT_TEXT}, "uuid-fail-1", text=_FailingText())
    doc = fake_mirror.written["manhwa-uuid-fail-1"]
    assert doc["type"] == "manhwa_frame_prompts"
    assert "model down" in doc["error"]


def test_mailbox_dispatches_manhwa_frame_prompts(fase1, fake_mirror, fake_text, monkeypatch):
    """The mailbox accepts the new action and routes it to the handler."""
    assert "manhwa_frame_prompts" in ACTIONS
    monkeypatch.setattr(bridge_mod, "make_text", lambda settings: fake_text)
    mailbox = Mailbox(fase1["settings"])
    mailbox._execute(fase1["factory"], "uuid-mb-1", "manhwa_frame_prompts",
                     {"episode_text": GAMBIT_TEXT, "judul": "Tes"})
    doc = fake_mirror.written["manhwa-uuid-mb-1"]
    assert doc["total_frames"] == 21


def test_manhwa_gambit_detected_from_judul(fase1, fake_mirror, fake_text):
    """Judul containing 'gambit' selects the locked cast even when the
    text names no Gambit character."""
    result = bridge_mod.manhwa_frame_prompts(
        fase1["factory"], fase1["settings"],
        {"episode_text": "Seorang tahanan duduk di selnya, menghitung hari.",
         "judul": "Gambit Bab 5"}, "uuid-judul-1", text=fake_text)
    assert result["is_gambit"] is True
    assert fake_text.calls == ["script"]
