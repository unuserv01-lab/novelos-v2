"""Tests for the extracted composer (novelos/rooms/manhwa/composer.py).

Covers the three extracted pieces (panel layout, page composition,
lettering) plus the NovelOS lettering-as-data layer. Uses synthetic
images only — no network, no GPU.
"""
import io

import pytest
from PIL import Image

from novelos.rooms.manhwa import composer as C


def _img(color=(10, 200, 30), size=(800, 600)):
    im = Image.new("RGB", size, color)
    b = io.BytesIO()
    im.save(b, "PNG")
    return Image.open(io.BytesIO(b.getvalue()))


# ---------------------------------------------------------------- layout


def test_slot_boxes_rows_proportional_and_cover_canvas():
    boxes = C.slot_boxes(800, 1000, [1, 2, 1], margin=20, gutter=10)
    assert len(boxes) == 3
    assert boxes[0][0] == 20 and boxes[0][2] == 780  # full content width
    assert boxes[0][1] == 20 and boxes[-1][3] == 980  # top/bottom margins
    # heights proportional to weights (middle twice the others, ±1 rounding)
    h = [b[3] - b[1] for b in boxes]
    assert h[1] == pytest.approx(2 * h[0], abs=1)
    assert h[2] == pytest.approx(h[0], abs=1)


def test_slot_boxes_rejects_bad_input():
    assert C.slot_boxes(800, 1000, [], 20, 10) == []
    with pytest.raises(ValueError):
        C.slot_boxes(800, 1000, [1, 0], 20, 10)
    with pytest.raises(ValueError):
        C.slot_boxes(100, 100, [1, 1], 60, 10)


def test_aspect_text():
    assert C.aspect_text(1080, 1350) == "4:5"
    assert C.aspect_text(1536, 1024) == "3:2"
    assert C.aspect_text(1280, 720) == "1.78:1"


# ---------------------------------------------------------------- presets


def test_templates_load_and_cover_webtoon():
    ids = C.list_template_ids()
    assert "manga-4" in ids and "webtoon-4-mix" in ids and "webtoon-6" in ids
    assert len(ids) == len(set(ids))  # no duplicate ids
    t = C.get_template("webtoon-4-mix")
    assert t["width"] == 800 and t["height"] == 3200
    assert len(t["elements"]) == 4
    assert C.get_template("no-such-template") is None


def test_template_boxes_are_inside_canvas_and_in_order():
    boxes = C.template_boxes(C.get_template("manga-4"))
    assert len(boxes) == 4
    for x0, y0, x1, y1 in boxes:
        assert 0 <= x0 < x1 <= 600 and 0 <= y0 < y1 <= 900
    # webtoon-4-mix: first two slots share the top row, side by side
    w = C.template_boxes(C.get_template("webtoon-4-mix"))
    assert w[0][1] == w[1][1] and w[0][3] == w[1][3]
    assert w[0][2] <= w[1][0]  # no overlap


# ---------------------------------------------------------------- compose


def test_cover_fit_reports_crop_and_keeps_focus():
    tall = _img(size=(100, 400))
    fitted, crop = C.cover_fit(tall, 200, 100, focus=0.0)
    assert fitted.size == (200, 100)
    assert 0 < crop < 1
    # focus=0 keeps the top: top row of the fitted image is the original top
    assert fitted.getpixel((100, 0)) == (10, 200, 30)


def test_compose_page_rows_and_template_agree_on_slots():
    panels = [_img(color=(i * 40, 100, 30)) for i in range(4)]
    preset = {"width": 800, "height": 3200, "layout": {"margin": 36, "gutter": 24, "border": 4}}
    page, boxes = C.compose_page(panels, preset, [1, 1, 1, 1])
    assert page.size == (800, 3200)
    assert len(boxes) == 4
    tpage, tboxes = C.compose_template(panels, "webtoon-4-mix")
    assert tpage.size == (800, 3200)
    assert len(tboxes) == 4
    with pytest.raises(ValueError):
        C.compose_template(panels[:2], "webtoon-4-mix")  # wrong panel count
    with pytest.raises(ValueError):
        C.compose_template(panels, "no-such-template")


# ---------------------------------------------------------------- lettering


def test_bubble_kinds_render_and_change_pixels():
    base = Image.new("RGB", (800, 600), (90, 90, 90))
    bubbles = [
        C.Bubble(kind="speech", text="Halo", at=(200, 150), width=200, size=26, tail=(200, 300)),
        C.Bubble(kind="thought", text="Hmm...", at=(600, 150), width=200, size=26, tail=(600, 300)),
        C.Bubble(kind="shout", text="Awas!", at=(200, 400), width=200, size=26, tail=(200, 550)),
        C.Bubble(kind="narration", text="Narasi.", at=(600, 400), width=200, size=22),
    ]
    out = C.render(base, bubbles)
    assert out.size == base.size
    assert out.tobytes() != base.tobytes()
    # unknown kind falls back to speech instead of crashing
    out2 = C.render(base, [C.Bubble(kind="weird", text="x", at=(400, 300), width=100, size=20)])
    assert out2.tobytes() != base.tobytes()


def test_render_clamps_bubble_into_slot_and_records_it():
    base = Image.new("RGB", (800, 600), (90, 90, 90))
    slot = (100, 100, 700, 500)
    # centre hard against the slot's left edge: must be moved inward
    b = C.Bubble(kind="speech", text="Kata-kata panjang di sini",
                 at=(110, 300), width=200, size=26, tail=(400, 450),
                 clamp=True, slot=slot)
    C.render(base, [b])
    assert b.info.get("moved") is not None


def test_wrap_balanced_keeps_words_whole():
    font = C._load_font_or_default(None, 26, 600)
    lines = C.wrap_balanced("Tunjukkan.", font, 90)
    # a single word wider than the width is split only as a last resort;
    # at a sane width it must stay whole
    lines = C.wrap_balanced("Tunjukkan.", font, 200)
    assert lines == ["Tunjukkan."]


def test_auto_place_returns_fraction_placements():
    entries = [("d1", "narration", "Hari pertama.", None),
               ("d2", "speech", "Tunjukkan.", "Santoso")]
    placed = C.auto_place(entries, 380, 981, "top", "ltr", 26, 1.0,
                          lambda kind, text, w, s: (100.0, 40.0))
    assert set(placed) == {"d1", "d2"}
    for p in placed.values():
        assert 0 <= p["at"][0] <= 1 and 0 <= p["at"][1] <= 1
        assert p.get("auto") is True
    assert "tail" not in placed["d1"]  # narration has no tail
    assert "tail" in placed["d2"]


# ---------------------------------------------------------------- lettering as data


def test_lettering_round_trip_is_data_and_renders():
    lettering = {"bubbles": [
        {"key": "d1", "kind": "speech", "text": "Tunjukkan.",
         "speaker": "Santoso", "at": [0.5, 0.2], "width": 0.5,
         "size": 26, "tail": [0.5, 0.5], "auto": True},
        {"key": "d2", "kind": "thought", "text": "Rumus terakhir...",
         "at": [0.5, 0.6], "width": 0.5, "size": 26},
    ]}
    # JSON-serialisable: this is the point — it can be stored and edited
    import json
    assert json.loads(json.dumps(lettering)) == lettering
    slot = (0, 0, 800, 1000)
    bubbles = C.lettering_to_bubbles(lettering, slot)
    assert len(bubbles) == 2
    assert bubbles[0].at == (400.0, 200.0)  # fractions -> page px
    base = Image.new("RGB", (800, 1000), (90, 90, 90))
    out = C.render_lettering(base, {0: lettering}, [slot])
    assert out.tobytes() != base.tobytes()
    # editing the text and re-rendering needs no image regeneration:
    # same base, changed text -> different output, same image object input
    lettering["bubbles"][0]["text"] = "Berhenti."
    out2 = C.render_lettering(base, {0: lettering}, [slot])
    assert out2.tobytes() != out.tobytes()


def test_auto_lettering_produces_storable_document():
    entries = [{"key": "d1", "kind": "speech", "text": "Tunjukkan.", "speaker": "Santoso"}]
    doc = C.auto_lettering(entries, 380, 981, size_px=26, width_frac=0.55)
    assert set(doc) == {"bubbles"} and len(doc["bubbles"]) == 1
    b = doc["bubbles"][0]
    assert b["width"] == 0.55 and b["text"] == "Tunjukkan."
