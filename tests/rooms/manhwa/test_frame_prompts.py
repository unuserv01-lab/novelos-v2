"""Tests for the frame-per-scene reset (28 Nov 2026): 1 adegan -> puluhan prompt
gambar per frame (format webtoon AGENT3, bahasa Indonesia), satu batch per adegan
dikirim sekali jalan ke Google Flow. The old build_prompt ("Video frame...") is
kept as-is; these tests guard both the new model and the old one."""

import pytest
from sqlalchemy import select

from novelos.db import Character, Location, Panel, session_scope
from novelos.rooms.manhwa.agents import artist
from tests.conftest import PREMISE


def _char(code="CHR_KAEL_001", name="Kael"):
    return Character(project_id=1, code=code, name=name,
                     identity={"hair": "black short", "eyes": "crimson", "body": "tall"},
                     outfits={"default": "dark robe"}, state={})


def _loc(code="LOC_RUINED_KEEP", name="Benteng Reruntuhan", desc="Reruntuhan batu kuno."):
    return Location(project_id=1, code=code, name=name, description=desc)


def _panel(index, scene_no=1, desc="Kael berdiri di reruntuhan.",
           camera="wide shot", emotion="calm", chars=("CHR_KAEL_001",),
           location="LOC_RUINED_KEEP", dialog=()):
    return Panel(episode_id=1, index=index, scene_no=scene_no,
                 spec={"description": desc, "camera": camera, "emotion": emotion,
                       "characters": list(chars), "location": location},
                 dialog=list(dialog))


def test_split_counts_shot_frames_plus_spoken_line_beats_not_sfx():
    panels = [
        _panel(0, dialog=[
            {"speaker": "narrator", "text": "Semuanya dimulai di sini.", "kind": "narration", "emotion_tone": "calm"},
            {"speaker": "CHR_KAEL_001", "text": "Ini tidak seharusnya terjadi.", "kind": "dialogue", "emotion_tone": "tense"},
            {"speaker": "narrator", "text": "DEG", "kind": "sfx", "emotion_tone": "tense"},
        ]),
        _panel(1, desc="Vorn muncul dari balik bayangan.", camera="medium shot", emotion="alert",
               dialog=[{"speaker": "CHR_KAEL_001", "text": "Kau terlambat.", "kind": "dialogue", "emotion_tone": "alert"}]),
    ]
    frames = artist.split_scene_into_frames(panels, locs={"LOC_RUINED_KEEP": _loc()})
    # 2 shot frames + 3 spoken-line beats (sfx excluded) = 5 frames
    assert len(frames) == 5
    assert [f.frame_no for f in frames] == [1, 2, 3, 4, 5]
    assert all(f.frame_total == 5 for f in frames)
    assert all(f.scene_no == 1 for f in frames)
    assert frames[0].emphasis == "besar"  # establishing frame
    assert all(f.emphasis == "sedang" for f in frames[1:])
    assert frames[2].expression == "tense"  # beat frame carries the line's emotion_tone
    assert frames[0].setting == "Reruntuhan batu kuno."


def test_split_rejects_empty_and_mixed_scenes():
    with pytest.raises(ValueError):
        artist.split_scene_into_frames([])
    with pytest.raises(ValueError):
        artist.split_scene_into_frames([_panel(0, scene_no=1), _panel(1, scene_no=2)])


def test_frame_prompt_follows_agent3_webtoon_format():
    kael = _char()
    frame = artist.Frame(scene_no=1, frame_no=2, frame_total=5, moment="Kael menatap Vorn",
                         shot="close-up", action="Kael menatap Vorn tanpa mundur.",
                         characters=["CHR_KAEL_001"], expression="defiant",
                         setting="Reruntuhan batu kuno.", emphasis="sedang")
    prompt = artist.build_frame_prompt("", frame, [kael])
    assert prompt.startswith("Digital webtoon art, clean lineart, cel-shading")
    assert "Referensi karakter: gambar yang di-attach (Kael)" in prompt
    assert "CHARACTER:CHR_KAEL_001 Kael" in prompt  # locked identity from Agent 2
    assert "Frame 2 dari 5 — Adegan 1: Kael menatap Vorn" in prompt
    assert "Shot: close-up" in prompt
    assert "Adegan: Kael menatap Vorn tanpa mundur." in prompt
    assert "Karakter & ekspresi: Kael — defiant" in prompt
    assert "Setting/background: Reruntuhan batu kuno." in prompt
    assert "Format: panel webtoon vertical scroll, rasio lebar tetap, tinggi sedang." in prompt
    assert "JANGAN sertakan teks/tulisan apa pun di dalam gambar." in prompt
    assert "Video frame" not in prompt  # not a video prompt


def test_frame_prompt_without_cast_is_still_valid():
    frame = artist.Frame(scene_no=1, frame_no=1, frame_total=1, moment="Sel kosong",
                         shot="wide shot", action="Sel kosong.", characters=[],
                         expression="calm", setting="Sel Blok C-7.", emphasis="besar")
    prompt = artist.build_frame_prompt("Digital webtoon art, clean lineart, cel-shading, warna cerah semi-realistis.",
                                       frame, [])
    assert "Referensi karakter: tidak ada" in prompt
    assert "Frame 1 dari 1" in prompt


def test_build_prompt_lama_tidak_berubah():
    # Regression guard: model video narasi lama tetap memakai format "Video frame...".
    kael = _char()
    panel = _panel(0)
    prompt = artist.build_prompt("cinematic", panel, [kael], _loc(), [])
    assert prompt.startswith("Video frame for a narrated story video")
    assert "Scene: Kael berdiri di reruntuhan." in prompt
    assert "CHARACTER:CHR_KAEL_001 Kael" in prompt


def test_scene_batch_numbers_frames_and_joins_as_text():
    panels = [_panel(0, dialog=[{"speaker": "narrator", "text": "Narasi.", "kind": "narration", "emotion_tone": "calm"}]),
              _panel(1, desc="Vorn muncul.", camera="medium shot", emotion="alert")]
    batch = artist.build_scene_frame_prompts("", panels, {"CHR_KAEL_001": _char()},
                                             locs={"LOC_RUINED_KEEP": _loc()})
    assert batch.scene_no == 1
    assert len(batch.prompts) == 3  # 2 shot frames + 1 beat
    assert "Frame 1 dari 3" in batch.prompts[0]
    assert "Frame 3 dari 3" in batch.prompts[2]
    assert batch.as_text().count("JANGAN sertakan teks") == 3
    assert batch.as_text().count("---") == 2  # separators between the 3 prompts


def test_scene_batches_group_by_scene_in_order():
    panels = [_panel(1, scene_no=2, desc="Adegan dua."), _panel(0, scene_no=1),
              _panel(2, scene_no=2, desc="Adegan dua lanjut.")]
    batches = artist.scene_frame_batches("", panels, {"CHR_KAEL_001": _char()},
                                         locs={"LOC_RUINED_KEEP": _loc()})
    assert [b.scene_no for b in batches] == [1, 2]
    assert [len(b.prompts) for b in batches] == [1, 2]


def test_pipeline_scene_frame_prompts_is_read_only_batch(studio):
    eid = studio.create_episode("sample-manhwa", PREMISE)
    studio.produce(eid)  # fake adapters: full run to the human gate
    batches = studio.scene_frame_prompts(eid)
    assert batches  # at least one scene
    total_frames = 0
    for scene_no, batch in sorted(batches.items()):
        assert batch["frame_count"] == len(batch["prompts"]) == len(batch["moments"])
        assert batch["frame_count"] > 0
        assert all("Frame " in p and "JANGAN sertakan teks" in p for p in batch["prompts"])
        assert all("Video frame" not in p for p in batch["prompts"])
        total_frames += batch["frame_count"]
    with session_scope(studio.factory) as s:
        n_panels = len(s.scalars(select(Panel)).all())
    assert total_frames >= n_panels  # beats add frames on top of one-per-shot
    # read-only: episode status untouched by the call
    assert studio.status(eid)["status"] == "awaiting_approval"
