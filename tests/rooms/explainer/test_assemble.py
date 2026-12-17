"""Assemble: rendered frames + FakeTTS narration -> a playable 9:16 mp4.

Uses short test narrations so the render stays fast; the full-length
narration path is covered by the end-to-end room test. Frames here are
plain PIL placeholders — the assembler only needs real PNGs, not the
room's image prompts.
"""

import subprocess

import pytest
from PIL import Image

from novelos import sample
from novelos.libs.media.video import ShotClip, compose_video


@pytest.fixture
def explainer_studio(make_studio):
    st = make_studio()
    sample.ensure_project(st.factory, "sample-explainer", "explainer")
    return st


def _ffprobe_duration(path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def _frame(path, color=(253, 246, 227)):
    Image.new("RGB", (720, 1280), color).save(path)


def test_compose_video_from_rendered_frames(make_studio, tmp_path):
    st = make_studio()
    clips = []
    for i in range(2):
        frame = tmp_path / f"f{i}.png"
        _frame(frame)
        audio_bytes, dur = st.tts.synthesize("Halo.")
        audio = tmp_path / f"a{i}.mp3"
        audio.write_bytes(audio_bytes)
        clips.append(ShotClip(image_path=frame, audio_path=audio, duration_sec=dur,
                              motion="static", transition="cut",
                              subtitles=["Halo."], subtitle_style="bottom_box"))
    out = tmp_path / "out.mp4"
    comp = compose_video(clips, out, aspect_ratio="9:16")
    assert out.read_bytes()[4:8] == b"ftyp"
    assert comp.total_duration_sec > 0
    assert _ffprobe_duration(out) > 0
    assert comp.srt_path.exists() and comp.srt_path.read_text().strip() != ""


def test_compose_video_rejects_zero_clips(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        compose_video([], tmp_path / "out.mp4", aspect_ratio="9:16")


def test_assemble_refuses_episode_without_images(explainer_studio):
    """clips_for_episode reports prompts-only honestly instead of a blank video."""
    from novelos.db import session_scope
    from novelos.rooms.explainer import assemble

    st = explainer_studio
    eid = st.create_episode("sample-explainer", "SPLDV bagi permen")
    st.produce(eid)  # stops at prompts_ready: prompts recorded, no images
    with session_scope(st.factory) as s:
        from novelos.db import Episode
        ep = s.get(Episode, eid)
        assert ep.status == "prompts_ready"
        with pytest.raises(ValueError, match="prompts-only"):
            assemble.clips_for_episode(st.storage, s, ep)
