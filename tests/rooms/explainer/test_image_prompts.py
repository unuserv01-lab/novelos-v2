"""Image prompts: every scene emits a complete prompt carrying the locked
design, and the writer re-derives the lock even when a text provider
returns a prompt draft without it."""

import copy

import pytest

from novelos.rooms.explainer.bible import DESIGN_LOCK, build_image_prompt
from novelos.rooms.explainer.schema import ExplainerScript
from novelos.rooms.explainer.writer import default_script, write_script


def test_every_scene_has_locked_image_prompt():
    script = default_script()
    prompts = [sc.image_prompt for sc in script.scenes]
    assert len(prompts) == 6
    for sc, prompt in zip(script.scenes, prompts):
        assert len(prompt) > 100, f"{sc.kind}: prompt suspiciously short"
        assert "LOCKED DESIGN" in prompt, f"{sc.kind}: lock marker missing"
        assert "Doni" in prompt and "Dina" in prompt, f"{sc.kind}: cast missing"
        assert "9:16" in prompt, f"{sc.kind}: framing missing"
        # 2D illustration design (27 Nov 2026): full character definitions.
        assert "2D flat illustration" in prompt, f"{sc.kind}: style missing"
        assert "orange short-sleeve t-shirt" in prompt, f"{sc.kind}: Doni's clothes missing"
        assert "blue dress" in prompt, f"{sc.kind}: Dina's clothes missing"
        # The lock carries "not stickman" as a negative constraint; the old
        # style phrase itself must be gone.
        assert "hand-drawn stickman" not in prompt.lower(), f"{sc.kind}: retired stickman style leaked in"
        assert "not stickman" in prompt, f"{sc.kind}: negative style constraint missing"
    # Two scenes never share a prompt: board lines + action differ per scene.
    assert len(set(prompts)) == 6


def test_character_definitions_are_complete():
    """CHARACTERS is the structured source of the lock: both children have
    a full look (hair, face, clothes, proportions, expression), not just a
    colour — and the lock prose carries the same facts."""
    from novelos.rooms.explainer.bible import CHARACTERS

    for key in ("doni", "dina"):
        c = CHARACTERS[key]
        for field in ("hair", "face", "clothes", "proportions", "expression"):
            assert c.get(field), f"{key}: {field} missing"
        assert c["clothes"] in DESIGN_LOCK, f"{key}: clothes not in lock"
    assert "orange cap" in DESIGN_LOCK and "two blue pigtails" in DESIGN_LOCK
    assert "not anime" in DESIGN_LOCK and "not stickman" in DESIGN_LOCK


def test_image_prompt_carries_board_lines():
    script = default_script()
    soal = script.scenes[1]
    assert "x + y = 5" in soal.image_prompt
    assert "x - y = 1" in soal.image_prompt
    matriks = script.scenes[4]
    assert "[1" in matriks.image_prompt and "matriks" in matriks.image_prompt.lower()


def test_build_image_prompt_from_plain_dict():
    d = {"kind": "soal", "title": "Soalnya", "narration": "Dua anak berbagi.",
         "board": ["x + y = 5"], "candies": [("doni", 3)], "characters": ["doni", "dina"]}
    prompt = build_image_prompt(d)
    assert "LOCKED DESIGN" in prompt
    assert "x + y = 5" in prompt
    assert "Doni has 3" in prompt


class FakeText:
    """Stand-in provider returning a fixed script dict."""

    name = "fake"

    def __init__(self, script_dict):
        self._script = script_dict

    def complete_json(self, task, system, user, payload):
        assert task == "explainer_script"
        return copy.deepcopy(self._script)


def test_writer_rederives_lock_from_provider_draft():
    """A provider that returns image prompts without the lock still yields
    locked prompts — the writer re-derives them, never trusts the draft."""
    d = copy.deepcopy(default_script().model_dump())
    for sc in d["scenes"]:
        sc["image_prompt"] = "a cat on a skateboard"
    script = write_script(FakeText(d), "other problem")
    for sc in script.scenes:
        assert "LOCKED DESIGN" in sc.image_prompt
        assert sc.image_prompt != "a cat on a skateboard"


def test_empty_image_prompt_rejected_by_schema():
    d = copy.deepcopy(default_script().model_dump())
    d["scenes"][0]["image_prompt"] = ""
    with pytest.raises(Exception):
        ExplainerScript.model_validate(d)


def test_missing_image_prompt_rejected_by_schema():
    d = copy.deepcopy(default_script().model_dump())
    del d["scenes"][0]["image_prompt"]
    with pytest.raises(Exception):
        ExplainerScript.model_validate(d)
