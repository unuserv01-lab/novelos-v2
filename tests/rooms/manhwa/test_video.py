"""Tests for the v2 video assembler (FFmpeg): SRT timing, transitions, ai_video fallback."""

import subprocess
from pathlib import Path

import pytest
from PIL import Image

from novelos.libs.media.video import ShotClip, build_ass, build_srt, compose_video
from tests.fakes import FakeTTS


def _png(path: Path, color=(40, 90, 160), size=(1280, 720)) -> Path:
    Image.new("RGB", size, color).save(path, "PNG")
    return path


def _mp3(path: Path, text: str) -> Path:
    data, _dur = FakeTTS().synthesize(text)
    path.write_bytes(data)
    return path


def _clip(tmp: Path, name: str, duration: float = 2.0, motion: str = "zoom_in",
          transition: str = "cut", text: str = "Halo dunia.", color=(40, 90, 160)) -> ShotClip:
    img = _png(tmp / f"{name}.png", color)
    audio = _mp3(tmp / f"{name}.mp3", text * 2)  # ~2s of speech
    return ShotClip(image_path=img, audio_path=audio, duration_sec=duration,
                    motion=motion, transition=transition, subtitles=[text])


def _probe_duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def test_build_srt_timing_accounts_for_crossfade_overlap(tmp_path):
    c1 = _clip(tmp_path, "a", duration=3.0, transition="crossfade")
    c2 = _clip(tmp_path, "b", duration=4.0, transition="cut")
    total = build_srt([c1, c2], tmp_path / "out.srt")
    assert total == pytest.approx(6.5)  # 3 + 4 - 0.5s crossfade overlap
    srt = (tmp_path / "out.srt").read_text()
    assert "00:00:00,000 --> 00:00:03,000" in srt
    assert "00:00:02,500 --> 00:00:06,500" in srt  # second clip starts 0.5s early


def test_compose_video_produces_playable_mp4(tmp_path):
    clips = [_clip(tmp_path, "a", text="Satu."), _clip(tmp_path, "b", text="Dua.", motion="pan_left")]
    comp = compose_video(clips, tmp_path / "ep.mp4")
    assert comp.video_path.exists() and comp.srt_path.exists()
    assert _probe_duration(comp.video_path) == pytest.approx(4.0, abs=0.5)
    assert comp.total_duration_sec == pytest.approx(4.0)
    assert (tmp_path / "ep.srt").read_text().count(" --> ") == 2


def test_crossfade_shortens_total_duration(tmp_path):
    clips = [_clip(tmp_path, "a", duration=3.0, transition="crossfade"),
             _clip(tmp_path, "b", duration=3.0, transition="cut")]
    comp = compose_video(clips, tmp_path / "ep.mp4", burn_subtitles=False)
    assert comp.total_duration_sec == pytest.approx(5.5)
    assert _probe_duration(comp.video_path) == pytest.approx(5.5, abs=0.5)


def test_fade_black_does_not_change_duration(tmp_path):
    clips = [_clip(tmp_path, "a", duration=3.0, transition="fade_black"),
             _clip(tmp_path, "b", duration=3.0, transition="cut")]
    comp = compose_video(clips, tmp_path / "ep.mp4", burn_subtitles=False)
    assert comp.total_duration_sec == pytest.approx(6.0)
    assert _probe_duration(comp.video_path) == pytest.approx(6.0, abs=0.5)


def test_ai_video_warns_and_falls_back_to_zoom_in(tmp_path):
    clips = [_clip(tmp_path, "a", motion="ai_video")]
    comp = compose_video(clips, tmp_path / "ep.mp4", burn_subtitles=False)
    assert any("ai_video" in w and "not implemented" in w for w in comp.warnings)
    assert _probe_duration(comp.video_path) > 0


# ---------------------------------------------------------------- subtitles (bug 27 Nov 2026:
# one giant wall-of-text event per clip, FontSize 20 against libass's
# default PlayRes 384x288 -> ~4x too big on 720x1280 + opaque black box)

LONG_NARRATION = (
    "Doni dan Dina punya permen, totalnya lima. Doni punya satu lebih "
    "banyak dari Dina. Berapa permen mereka masing-masing? Dalam "
    "matematika, ini ditulis: x tambah y sama dengan lima, x kurang y "
    "sama dengan satu."
)


def _cue_entries(srt_text: str) -> list[tuple[str, str, str]]:
    """Parse .srt into (index, timing, text) triples."""
    out = []
    for block in srt_text.strip().split("\n\n"):
        lines = block.splitlines()
        out.append((lines[0], lines[1], "\n".join(lines[2:])))
    return out


def test_build_srt_splits_long_narration_into_short_cues(tmp_path):
    clip = _clip(tmp_path, "a", duration=12.0, text=LONG_NARRATION)
    build_srt([clip], tmp_path / "out.srt")
    cues = _cue_entries((tmp_path / "out.srt").read_text())
    assert len(cues) >= 3  # one wall-of-text event is the bug, not the fix
    for _idx, timing, text in cues:
        lines = text.splitlines()
        assert len(lines) <= 2
        assert all(len(ln) <= 40 for ln in lines)
    # cues tile the clip contiguously: first starts at 0, last ends at 12
    assert cues[0][1].startswith("00:00:00,000")
    assert cues[-1][1].endswith("00:00:12,000")
    assert " ".join(t for _, _, t in cues).replace("\n", " ") == LONG_NARRATION


def test_build_srt_keeps_short_text_as_one_cue(tmp_path):
    clip = _clip(tmp_path, "a", duration=3.0, text="Halo dunia.")
    build_srt([clip], tmp_path / "out.srt")
    assert (tmp_path / "out.srt").read_text().count(" --> ") == 1


def _style_fields(ass_text: str) -> list[str]:
    for line in ass_text.splitlines():
        if line.startswith("Style: Default,"):
            return line.split(": ", 1)[1].split(",")
    raise AssertionError("no Default style in .ass")


def test_build_ass_playres_matches_output_size(tmp_path):
    clip = _clip(tmp_path, "a", duration=3.0, text="Halo dunia.")
    build_ass([clip], tmp_path / "v.ass", 720, 1280)
    ass = (tmp_path / "v.ass").read_text()
    assert "PlayResX: 720" in ass and "PlayResY: 1280" in ass
    fields = _style_fields(ass)
    assert 26 <= int(fields[2]) <= 32  # Fontsize, real pixels at PlayResY 1280
    assert fields[15] == "1"  # BorderStyle: outline only, no opaque box
    assert fields[18] == "2"  # Alignment: bottom-center
    assert int(fields[21]) >= 30  # MarginV keeps text off the bottom edge

    build_ass([clip], tmp_path / "h.ass", 1280, 720)
    ass16 = (tmp_path / "h.ass").read_text()
    assert "PlayResX: 1280" in ass16 and "PlayResY: 720" in ass16
    assert 14 <= int(_style_fields(ass16)[2]) <= 20  # same relative size


def test_burned_subtitles_do_not_cover_the_frame(tmp_path):
    """End-to-end guard for the 27 Nov 2026 bug: a long narration burned
    onto a solid frame must leave the picture visible (dark-pixel fraction
    small) while still showing some subtitle text (white pixels present)."""
    clip = _clip(tmp_path, "a", duration=6.0, text=LONG_NARRATION)
    comp = compose_video([clip], tmp_path / "ep.mp4", aspect_ratio="9:16")
    frame = tmp_path / "frame.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "3", "-i", str(comp.video_path),
                    "-frames:v", "1", str(frame)], check=True)
    img = Image.open(frame).convert("RGB")
    raw = img.tobytes()
    px = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]
    black = sum(1 for r, g, b in px if r < 10 and g < 10 and b < 10) / len(px)
    white = sum(1 for r, g, b in px if r > 240 and g > 240 and b > 240) / len(px)
    assert black < 0.25, f"subtitle wall covers the frame (black fraction {black:.2f})"
    assert white > 0.001, "no subtitle text visible in the burned frame"
