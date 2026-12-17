"""Tests for page assembly (composer templates wired into the pipeline) and
the character gate enforced in the pipeline (render + scene_frame_prompts).

Template choice follows the Gambit pattern (5 -> grid-32, 6 -> manga-6);
counts without a template (7, 10+) fall back to the old vertical stack
(composition.compose), which is never deleted.
"""

import io

import pytest
from PIL import Image
from sqlalchemy import select

from novelos.db import Character, Episode, Panel, ProductionJob, Project, session_scope
from novelos.rooms.manhwa import characters as chars
from novelos.rooms.manhwa import composer, pages
from tests.conftest import PREMISE


def _img(w=1280, h=720, color=(200, 40, 40)):
    return Image.new("RGB", (w, h), color)


def _dialog():
    return [
        {"speaker": "narrator", "text": "Semuanya dimulai di sini.", "kind": "narration"},
        {"speaker": "CHR_KAEL_001", "text": "Kau terlambat.", "kind": "dialogue", "emotion_tone": "alert"},
        {"speaker": "", "text": "BOOOM", "kind": "sfx"},
    ]


# ---------------------------------------------------------------- template choice


@pytest.mark.parametrize("n,expected", [
    (1, "photo-full"), (2, "manga-2v"), (3, "manga-3"), (4, "manga-4"),
    (5, "grid-32"), (6, "manga-6"), (7, None), (8, "manga-8"),
    (9, "photo-grid-9"), (10, None), (12, None),
])
def test_choose_template(n, expected):
    assert pages.choose_template(n) == expected


def test_best_canvas_zero_crop_for_uniform_templates():
    # Landscape panels (16:9) into manga-4 (uniform 2x2): canvas aspect is
    # chosen so every slot matches the panel aspect -> crop ~0.
    w, h = pages.best_canvas("manga-4", 1280 / 720)
    assert (w, h) == (800, 450)
    template = composer.get_template("manga-4")
    for e in template["elements"]:
        slot_aspect = (e["width"] * w) / (e["height"] * h)
        assert abs(slot_aspect - 1280 / 720) < 0.01
    # Portrait panels (9:16) into manga-6 (uniform 2x3): same, crop ~0.
    w, h = pages.best_canvas("manga-6", 720 / 1280)
    template = composer.get_template("manga-6")
    for e in template["elements"]:
        slot_aspect = (e["width"] * w) / (e["height"] * h)
        assert abs(slot_aspect - 720 / 1280) < 0.02


def test_best_canvas_mixed_template_keeps_crop_bounded():
    # grid-32 slots have mixed aspects, so some crop is unavoidable — but
    # the chosen canvas must keep the worst slot under 35%.
    w, h = pages.best_canvas("grid-32", 1280 / 720)
    template = composer.get_template("grid-32")
    worst = 0.0
    for e in template["elements"]:
        slot_aspect = (e["width"] * w) / (e["height"] * h)
        worst = max(worst, pages._crop(1280 / 720, slot_aspect))
    assert worst < 0.35


# ---------------------------------------------------------------- page assembly


def test_dialog_entries_skips_sfx():
    entries = pages.dialog_entries(_dialog())
    assert [e["kind"] for e in entries] == ["narration", "speech"]
    assert entries[0]["text"] == "Semuanya dimulai di sini."
    assert entries[1]["text"] == "Kau terlambat."


def test_assemble_scene_page_template_with_lettering():
    images = [_img(color=(200 + i * 10, 40, 40)) for i in range(4)]
    dialogs = [_dialog(), [], _dialog(), []]
    page, method, report = pages.assemble_scene_page(images, dialogs)
    assert method == "template:manga-4"
    assert report["slots"] == 4
    assert report["max_crop"] < 0.01  # uniform template, matched canvas
    assert page.size == (800, 450)
    # Lettering must actually be drawn: the same page without dialog differs.
    plain, _, _ = pages.assemble_scene_page(images, [[] for _ in images])
    assert page.tobytes() != plain.tobytes()
    assert report["lettering_failed_slots"] == []


def test_assemble_scene_page_fallback_for_seven_panels():
    images = [_img(color=(40, 40, 200 + i * 5)) for i in range(7)]
    page, method, report = pages.assemble_scene_page(images, [[] for _ in images])
    assert method == "fallback"
    # Vertical stack: each 1280x720 tile resized to 800 wide (800x450),
    # 12 px gap after EACH panel (including the last).
    assert page.size == (800, 7 * 450 + 7 * 12)


def test_assemble_scene_page_empty_raises():
    with pytest.raises(ValueError, match="at least one image"):
        pages.assemble_scene_page([])


# ---------------------------------------------------------------- gate in the pipeline


def _unapproved_character(s, studio, project):
    """A character whose only reference is still a draft."""
    c = chars.create_character(
        s, project, "CHR_NEW_001", "Baru",
        identity={"rambut": "pirang"}, outfits={}, state={})
    chars.add_reference(s, studio.storage, c, b"NEW-DRAFT", kind="reference")
    return c


def _panel_with_character(episode_id, code):
    # index=99: the script step owns 0..11 (UNIQUE episode_id+index), so a
    # hand-added panel must not collide with it.
    return Panel(episode_id=episode_id, index=99, scene_no=1,
                 spec={"description": "Baru muncul.", "camera": "medium shot",
                       "emotion": "calm", "characters": [code],
                       "location": "LOC_RUINED_KEEP"},
                 dialog=[])


def test_sample_placeholder_is_approved(studio):
    """Option A: the sample fixture's placeholder reference is approved at
    seed time, so the sample pipeline passes the gate (the gate stays
    strict — it is the fixture that is brought into compliance)."""
    with session_scope(studio.factory) as s:
        project = s.scalar(select(Project).where(Project.slug == "sample-manhwa"))
        for c in s.scalars(select(Character).where(Character.project_id == project.id)):
            assert chars.approved_references(s, c), f"{c.code} has no approved reference"


def test_scene_frame_prompts_enforces_gate(studio):
    eid = studio.create_episode("sample-manhwa", PREMISE)
    with session_scope(studio.factory) as s:
        project = s.scalar(select(Project).where(Project.slug == "sample-manhwa"))
        _unapproved_character(s, studio, project)
        s.add(_panel_with_character(eid, "CHR_NEW_001"))
    with pytest.raises(ValueError, match="CHR_NEW_001"):
        studio.scene_frame_prompts(eid)


def test_pipeline_render_enforces_gate_and_logs_gate_step(studio):
    eid = studio.create_episode("sample-manhwa", PREMISE)
    with session_scope(studio.factory) as s:
        project = s.scalar(select(Project).where(Project.slug == "sample-manhwa"))
        _unapproved_character(s, studio, project)
        s.add(_panel_with_character(eid, "CHR_NEW_001"))
    r = studio.produce(eid)
    assert r["status"] == "needs_attention"
    with session_scope(studio.factory) as s:
        gate_jobs = s.scalars(select(ProductionJob).where(
            ProductionJob.episode_id == eid, ProductionJob.step == "gate")).all()
        assert gate_jobs, "expected a 'gate' job, not a generic provider failure"
        assert "CHR_NEW_001" in gate_jobs[0].detail


def test_pipeline_assemble_writes_template_pages(studio):
    eid = studio.create_episode("sample-manhwa", PREMISE)
    r = studio.produce(eid)
    assert r["status"] == "awaiting_approval"
    # Fake script: Pembukaan 4 shots, Konflik 5, Puncak 2, Penutup 1.
    expected = {1: "template:manga-4", 2: "template:grid-32",
                3: "template:manga-2v", 4: "template:photo-full"}
    for scene_no, method in expected.items():
        rel = f"pages/ep001/scene{scene_no:02d}.jpg"
        assert studio.storage.exists(rel), f"missing page {rel}"
        im = Image.open(io.BytesIO(studio.storage.read(rel)))
        assert im.size[0] == 800
    with session_scope(studio.factory) as s:
        job = s.scalars(select(ProductionJob).where(
            ProductionJob.episode_id == eid, ProductionJob.step == "assemble")).first()
        assert job is not None and "pages:" in job.detail
        for scene_no, method in expected.items():
            assert f"scene{scene_no} {method}" in job.detail
