"""Panel layout, page composition and lettering for the manhwa room.

Extracted + adapted from open-source projects (see ATTRIBUTION below).
Pure PIL + stdlib: no network, no GPU, no new dependencies.

Two ideas from the sources shape this module:

* Layout is data. A page template is a list of percentage rectangles
  (TT_AutoManga) or a row/weight list (Agent Comic Kit); the same
  template renders at any canvas size.
* Lettering is data, separate from the image. Bubble positions live as
  fractions of their panel slot (Agent Comic Kit's lettering.yaml idea),
  so editing a line of dialogue and re-rendering never regenerates (or
  pays for) any picture. This matches the room's existing rule in
  composition.py: stored panel images never contain text.

ATTRIBUTION
-----------
* Panel slot geometry (slot_boxes, aspect_text) and page composition
  (cover_fit, compose_page, layout_json):
  Agent Comic Kit, https://github.com/Saeyeon-developer/agent-comic-kit
  (comic/layout.py, comic/imaging/compose.py), Apache License 2.0.
* Lettering (Bubble, measure, render, wrap_balanced, auto_place and
  helpers): Agent Comic Kit, same repo (comic/imaging/letter.py),
  Apache License 2.0.
* Layout presets (gen_rows, TEMPLATES, WEBTOON_TEMPLATES, get_template):
  TT_AutoManga, https://github.com/TTDiang2/TT_AutoManga
  (backend/composer_builtins.py, backend/api/layouts.py), MIT License.
  The bubble-shape reference for the four kinds (speech ellipse, thought
  cloud, shout star, narration box) is TT_AutoManga's
  backend/render/bubbles.py (MIT); the renderer implemented here is the
  Agent Comic Kit one, which already covers all four kinds, so the
  TT_AutoManga renderer was not duplicated.
* The Lettering-as-data layer (lettering_to_bubbles, auto_lettering,
  render_lettering) and the template_boxes bridge are NovelOS additions,
  written for this room.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from math import gcd
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------
# Same preference order as novelos.libs.models.adapters.FONT_PATHS.
# Agent Comic Kit's lettering takes a font path; this helper resolves the
# default so callers can omit it. DejaVu is not a variable font, so the
# set_variation_by_axes call in load_font is a harmless no-op here.


def default_font_path() -> str | None:
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        if Path(p).exists():
            return p
    return None


# ===========================================================================
# PART 1 — PANEL LAYOUT  (Agent Comic Kit, comic/layout.py, Apache-2.0)
# ===========================================================================

Box = tuple[int, int, int, int]


def slot_boxes(canvas_w: int, canvas_h: int, weights, margin: int, gutter: int) -> list[Box]:
    """Rows layout: panels stacked top to bottom at full content width.

    Slot heights are proportional to weights; the last slot absorbs rounding.
    Boxes are (x0, y0, x1, y1) with x1/y1 exclusive.
    """
    weights = [float(w) for w in weights]
    if not weights:
        return []
    if any(w <= 0 for w in weights):
        raise ValueError("panel weights must be positive")
    n = len(weights)
    x0, x1 = margin, canvas_w - margin
    avail = canvas_h - 2 * margin - gutter * (n - 1)
    if x1 <= x0 or avail < n:
        raise ValueError(f"canvas {canvas_w}x{canvas_h} too small for {n} panels with margin {margin}, gutter {gutter}")
    total = sum(weights)
    boxes = []
    y = margin
    for i, w in enumerate(weights):
        h = round(avail * w / total) if i < n - 1 else canvas_h - margin - y
        boxes.append((x0, y, x1, y + h))
        y += h + gutter
    return boxes


def aspect_text(w: float, h: float) -> str:
    """Reduced aspect ratio for prompts.

    Integer form when within 1% of a ratio with both terms <= 10
    (1080x1350 -> "4:5", 1536x1024 -> "3:2"); otherwise "2.39:1" (landscape)
    or "1:1.25" (portrait).
    """
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive")
    r = w / h
    best = None
    for b in range(1, 11):
        for a in range(1, 11):
            if gcd(a, b) != 1:
                continue
            err = abs(a / b - r) / r
            if err <= 0.01 and (best is None or err < best[0] - 1e-12):
                best = (err, a, b)
    if best:
        return f"{best[1]}:{best[2]}"
    if r >= 1:
        return f"{r:.2f}:1"
    return f"1:{1 / r:.2f}"


# ===========================================================================
# PART 2 — PAGE COMPOSITION  (Agent Comic Kit, comic/imaging/compose.py,
# Apache-2.0)
# ===========================================================================


def cover_fit(img: Image.Image, width: int, height: int, focus: float = 0.5) -> tuple[Image.Image, float]:
    """Scale img to cover width x height and crop. focus picks the vertical anchor
    (0 keep top, 1 keep bottom); horizontal crops are centred. Returns (image, cropped area fraction)."""
    focus = min(1.0, max(0.0, float(0.5 if focus is None else focus)))
    scale = max(width / img.width, height / img.height)
    rw, rh = max(width, round(img.width * scale)), max(height, round(img.height * scale))
    resized = img.resize((rw, rh), Image.LANCZOS)
    left = (rw - width) // 2
    top = round((rh - height) * focus)
    crop = 1.0 - (width * height) / (rw * rh)
    return resized.crop((left, top, left + width, top + height)), crop


def compose_page(panels, preset: dict, weights, focuses=None, report: list | None = None) -> tuple[Image.Image, list[Box]]:
    """Compose panel images onto preset width x height.

    Slots come from slot_boxes (rows layout); `layout.border` px is drawn
    inside each slot. If `report` is a list, one dict per slot is appended:
    {"size": (w, h), "crop": fraction of the scaled panel cut away}.
    (Adapted from Agent Comic Kit's compose(): renamed so it does not clash
    with the room's existing composition.compose, and the preset is a plain
    dict — see PRESETS below.)
    """
    width, height = int(preset["width"]), int(preset["height"])
    lay = preset.get("layout") or {}
    margin, gutter, border = int(lay.get("margin", 36)), int(lay.get("gutter", 24)), int(lay.get("border", 4))
    panels = list(panels)
    weights = list(weights)
    focuses = list(focuses) if focuses is not None else [0.5] * len(panels)
    if not (len(panels) == len(weights) == len(focuses)):
        raise ValueError("panels, weights and focuses must have the same length")
    boxes = slot_boxes(width, height, weights, margin, gutter)
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    for img, box, focus in zip(panels, boxes, focuses):
        x0, y0, x1, y1 = box
        fitted, crop = cover_fit(img.convert("RGB"), x1 - x0, y1 - y0, focus)
        canvas.paste(fitted, (x0, y0))
        if border > 0:
            draw.rectangle([x0, y0, x1 - 1, y1 - 1], outline="black", width=border)
        if report is not None:
            report.append({"size": (x1 - x0, y1 - y0), "crop": crop})
    return canvas, boxes


def layout_json(canvas_size, panel_ids, boxes) -> dict:
    """The composed page layout document: canvas + slot boxes per panel id."""
    return {"canvas": [int(canvas_size[0]), int(canvas_size[1])],
            "slots": {str(pid): [int(v) for v in box] for pid, box in zip(panel_ids, boxes)}}


# ===========================================================================
# PART 3 — LAYOUT PRESETS  (TT_AutoManga, MIT)
# backend/composer_builtins.py (gen_rows, TEMPLATES, WEBTOON_TEMPLATES) and
# backend/api/layouts.py (DEFAULT_LAYOUTS). Adapted: FastAPI/pydantic and
# the Chinese nameZh fields dropped; the geometry is unchanged. The
# DYNAMIC_TEMPLATES (slanted quadrilateral frames) are NOT included — the
# cover-fit renderer here only handles rectangles.
# ===========================================================================


def gen_rows(rows: list[int], margin: float = 2.0, gap: float = 2.0,
             label_start: int = 1) -> list[dict]:
    """Each number = column count of that row (percentages of the canvas)."""
    n = len(rows)
    row_h = (100 - 2 * margin - (n - 1) * gap) / n
    out, idx, y = [], label_start, margin
    for cols in rows:
        col_w = (100 - 2 * margin - (cols - 1) * gap) / cols
        x = margin
        for _ in range(cols):
            out.append({"type": "image-slot",
                        "x": round(x, 2), "y": round(y, 2),
                        "width": round(col_w, 2), "height": round(row_h, 2),
                        "rotation": 0, "label": str(idx)})
            x += col_w + gap
            idx += 1
        y += row_h + gap
    return out


def _slot(x, y, w, h, label) -> dict:
    return {"type": "image-slot", "x": x, "y": y, "width": w, "height": h,
            "rotation": 0, "label": label}


TEMPLATES: list[dict] = [
    {"id": "manga-2v", "name": "Manga 2V", "width": 600, "height": 900,
     "elements": gen_rows([1, 1])},
    {"id": "manga-2h", "name": "Manga 2H", "width": 600, "height": 900,
     "elements": gen_rows([2])},
    {"id": "manga-3", "name": "Manga 3", "width": 600, "height": 900,
     "elements": gen_rows([1, 2])},
    {"id": "manga-4", "name": "Manga 4", "width": 600, "height": 900,
     "elements": gen_rows([2, 2])},
    {"id": "manga-6", "name": "Manga 6", "width": 600, "height": 900,
     "elements": gen_rows([2, 2, 2])},
    {"id": "manga-8", "name": "Manga 8", "width": 600, "height": 900,
     "elements": gen_rows([4, 4])},
    {"id": "grid-12", "name": "Grid 1+2", "width": 600, "height": 900,
     "elements": gen_rows([1, 2])},
    {"id": "grid-21", "name": "Grid 2+1", "width": 600, "height": 900,
     "elements": gen_rows([2, 1])},
    {"id": "grid-23", "name": "Grid 2+3", "width": 600, "height": 900,
     "elements": gen_rows([2, 3])},
    {"id": "grid-32", "name": "Grid 3+2", "width": 600, "height": 900,
     "elements": gen_rows([3, 2])},
    {"id": "hero-br-4", "name": "Hero BR", "width": 600, "height": 900,
     "elements": [
         _slot(2, 2, 30, 47, "1"), _slot(34, 2, 30, 47, "2"),
         _slot(2, 51, 30, 47, "3"), _slot(34, 51, 64, 47, "4")]},
    {"id": "hero-br-wide", "name": "Hero BR Wide", "width": 600, "height": 900,
     "elements": [
         _slot(2, 2, 96, 30, "1"), _slot(2, 34, 30, 64, "2"),
         _slot(34, 34, 64, 64, "3")]},
    {"id": "hero-splash", "name": "Hero Splash", "width": 600, "height": 900,
     "elements": [
         _slot(2, 2, 30, 30, "1"), _slot(34, 2, 30, 30, "2"),
         _slot(66, 2, 32, 30, "3"), _slot(2, 34, 30, 64, "4"),
         _slot(34, 34, 64, 64, "5")]},
    {"id": "photo-full", "name": "Photo Full", "width": 600, "height": 900,
     "elements": gen_rows([1])},
    {"id": "photo-grid-9", "name": "Photo Grid 9", "width": 600, "height": 900,
     "elements": gen_rows([3, 3, 3])},
    # From TT_AutoManga layouts.py DEFAULT_LAYOUTS (percentage panels):
    {"id": "manga-rl", "name": "Manga R-L", "width": 600, "height": 900,
     "elements": [
         _slot(50, 0, 50, 50, "1"), _slot(0, 0, 50, 50, "2"),
         _slot(50, 50, 50, 50, "3"), _slot(0, 50, 50, 34, "4"),
         _slot(0, 84, 100, 16, "5")]},
    {"id": "splash-page", "name": "Splash Page", "width": 600, "height": 900,
     "elements": [_slot(0, 0, 100, 100, "1")]},
    {"id": "splash-2strip", "name": "Splash + 2 Strip", "width": 600, "height": 900,
     "elements": [
         _slot(0, 0, 100, 60, "1"), _slot(0, 60, 50, 20, "2"),
         _slot(50, 60, 50, 20, "3")]},
    {"id": "magazine", "name": "Magazine", "width": 600, "height": 900,
     "elements": [
         _slot(0, 0, 60, 60, "1"), _slot(60, 0, 40, 30, "2"),
         _slot(60, 30, 40, 30, "3"), _slot(0, 60, 40, 40, "4"),
         _slot(40, 60, 60, 20, "5"), _slot(40, 80, 60, 20, "6")]},
]

# Webtoon (long-strip) pages: narrow full-bleed column, one beat per row.
WEBTOON_TEMPLATES: list[dict] = [
    {"id": "webtoon-3", "name": "Webtoon 3", "width": 800, "height": 2400,
     "elements": gen_rows([1, 1, 1], margin=1, gap=3)},
    {"id": "webtoon-4-mix", "name": "Webtoon 4 Mix", "width": 800, "height": 3200,
     "elements": gen_rows([2, 1, 1], margin=1, gap=3)},
    {"id": "webtoon-6", "name": "Webtoon 6", "width": 800, "height": 4800,
     "elements": gen_rows([1, 1, 1, 1, 1, 1], margin=1, gap=3)},
]


_BY_ID = {t["id"]: t for t in TEMPLATES + WEBTOON_TEMPLATES}


def get_template(template_id: str) -> Optional[dict]:
    """Return a copy of the template (fresh element dicts), or None."""
    t = _BY_ID.get(template_id)
    if not t:
        return None
    return {**t, "elements": [dict(e) for e in t["elements"]]}


def list_template_ids() -> list[str]:
    return [t["id"] for t in TEMPLATES] + [t["id"] for t in WEBTOON_TEMPLATES]


def template_boxes(template: dict, width: int | None = None, height: int | None = None) -> list[Box]:
    """NovelOS bridge: percentage elements of a template -> pixel boxes.

    Defaults to the template's own canvas size. Boxes are (x0, y0, x1, y1)
    with x1/y1 exclusive, in reading order (the element label order).
    """
    w = int(width or template["width"])
    h = int(height or template["height"])
    boxes = []
    for e in template["elements"]:
        x0 = round(e["x"] / 100 * w)
        y0 = round(e["y"] / 100 * h)
        x1 = round((e["x"] + e["width"]) / 100 * w)
        y1 = round((e["y"] + e["height"]) / 100 * h)
        boxes.append((x0, y0, x1, y1))
    return boxes


def compose_template(panels, template_id: str, width: int | None = None,
                     height: int | None = None, border: int = 4,
                     report: list | None = None) -> tuple[Image.Image, list[Box]]:
    """Compose panels onto a named template (percentage geometry).

    Unlike compose_page (rows layout), this places each panel into its
    template slot — grids, hero layouts and webtoon strips included.
    """
    template = get_template(template_id)
    if template is None:
        raise ValueError(f"unknown template: {template_id!r}")
    w = int(width or template["width"])
    h = int(height or template["height"])
    boxes = template_boxes(template, w, h)
    if len(panels) != len(boxes):
        raise ValueError(f"template {template_id!r} has {len(boxes)} slots, got {len(panels)} panels")
    canvas = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(canvas)
    for img, box in zip(panels, boxes):
        x0, y0, x1, y1 = box
        fitted, crop = cover_fit(img.convert("RGB"), x1 - x0, y1 - y0)
        canvas.paste(fitted, (x0, y0))
        if border > 0:
            draw.rectangle([x0, y0, x1 - 1, y1 - 1], outline="black", width=border)
        if report is not None:
            report.append({"size": (x1 - x0, y1 - y0), "crop": crop})
    return canvas, boxes


# ===========================================================================
# PART 4 — LETTERING  (Agent Comic Kit, comic/imaging/letter.py, Apache-2.0)
# Adapted: render()/measure() accept font_path=None (resolved via
# default_font_path()); everything else is the original implementation.
# Bubble shapes (speech ellipse, thought cloud, shout star, narration box)
# match the TT_AutoManga bubbles.py reference; that renderer was not
# duplicated — this one already covers all four kinds.
# ===========================================================================

SS = 3  # supersampling factor
INK, PAPER = (20, 20, 20, 255), (255, 255, 255, 255)
WEIGHT = {"speech": 600, "shout": 900, "thought": 500, "narration": 500}
KINDS = tuple(WEIGHT)
LINE_HEIGHT = 1.32
TAIL_MAX = 90  # px at a 1080 px wide canvas, measured from the outer edge of the body
TAIL_MIN = {"speech": 24, "shout": 24, "thought": 40}  # shortest drawable tail, px at 1080
DEFAULT_WIDTH = 0.24  # max text width, fraction of the slot (auto placement, and placements without width)
CLOSING = set("!?.,…・、。，．！？）」』】〉》)]}~ー-")


# --------------------------------------------------------------------------- fonts


@lru_cache(maxsize=64)
def load_font(path: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(path), max(1, int(size)))
    try:
        font.set_variation_by_axes([weight])
    except Exception:  # not a variable font
        pass
    return font


def _font_path(font_path: str | None) -> str:
    """Resolve the font to use; falls back to PIL's default bitmap font."""
    if font_path:
        return font_path
    resolved = default_font_path()
    if resolved:
        return resolved
    return ""  # render()/measure() fall back to load_default below


def _load_font_or_default(font_path: str | None, size: int, weight: int):
    path = _font_path(font_path)
    if path:
        return load_font(path, size, weight)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


# --------------------------------------------------------------------------- wrapping


def _tokens(para: str, font, width: float) -> list[tuple[str, str]]:
    """(text, separator-before) chunks. Space-separated words; a word wider than
    `width` is split into characters (closing punctuation stays with the previous character)."""
    toks: list[tuple[str, str]] = []
    for word in para.split(" "):
        if not word:
            continue
        if font.getlength(word) <= width:
            toks.append((word, " "))
            continue
        first = True
        for ch in word:
            if not first and ch in CLOSING:
                text, sep = toks[-1]
                toks[-1] = (text + ch, sep)
            else:
                toks.append((ch, " " if first else ""))
            first = False
    return toks


def _greedy(toks, font, width: float) -> list[str]:
    lines, line = [], ""
    for text, sep in toks:
        cand = line + (sep if line else "") + text
        if not line or font.getlength(cand) <= width:
            line = cand
        else:
            lines.append(line)
            line = text
    if line:
        lines.append(line)
    return lines


def wrap_balanced(text: str, font, width: float) -> list[str]:
    """Wrap to at most `width` px with lines of similar length.

    The line count is what greedy wrapping needs at `width`; then the narrowest
    width that keeps that count is searched, which evens the lines out. Breaks
    at spaces; inside a word only when the word alone is wider than `width`.
    """
    lines: list[str] = []
    for para in str(text).split("\n"):
        toks = _tokens(para, font, width)
        if not toks:
            lines.append("")
            continue
        best = _greedy(toks, font, width)
        n = len(best)
        if n > 1:
            lo = max(font.getlength(t) for t, _ in toks)
            hi = float(width)
            for _ in range(14):
                mid = (lo + hi) / 2
                if len(_greedy(toks, font, mid)) <= n:
                    hi = mid
                else:
                    lo = mid
            cand = _greedy(toks, font, hi)
            if len(cand) <= n:
                best = cand
        lines += best
    return lines


# --------------------------------------------------------------------------- geometry


def _ellipse_point(cx, cy, a, b, ang):
    return cx + a * math.cos(ang), cy + b * math.sin(ang)


def _angle(cx, cy, a, b, target):
    return math.atan2((target[1] - cy) / b, (target[0] - cx) / a)


def _tail_room(cx, cy, ex, ey, target) -> float:
    """Distance from the body's outer edge (ellipse ex x ey) to target along the ray
    from the centre; negative when target lies inside."""
    dx, dy = target[0] - cx, target[1] - cy
    r = math.hypot(dx / ex, dy / ey)
    if r == 0:
        return -1.0
    d = math.hypot(dx, dy) * abs(1 - 1 / r)
    return d if r > 1 else -d


def _cap_tip(cx, cy, a, b, target, max_len):
    """Move the tail tip so it is at most max_len from the bubble edge."""
    ex, ey = _ellipse_point(cx, cy, a, b, _angle(cx, cy, a, b, target))
    dx, dy = target[0] - ex, target[1] - ey
    dist = math.hypot(dx, dy)
    if dist <= max_len or dist == 0:
        return tuple(target)
    return ex + dx / dist * max_len, ey + dy / dist * max_len


def shape_axes(kind: str, tw: float, th: float, u: float) -> tuple[float, float]:
    """Half-axes (a, b) of the bubble body for a text block tw x th; u = px per design unit."""
    if kind == "narration":
        pad = 18 * u
        return tw / 2 + pad, th / 2 + pad
    return tw / 2 * 1.32 + 20 * u, th / 2 * 1.42 + 18 * u


def shape_extents(kind: str, a: float, b: float, spike: float = 1.22) -> tuple[float, float]:
    """Half-size of everything drawn for the body (spikes, lobes) around the centre."""
    if kind == "shout":
        k = spike + 0.06
        return a * k, b * k
    if kind == "thought":
        r = min(a, b) * 0.42
        return a * 0.92 + r, b * 0.88 + r
    return a, b


def _fit_axis(c, half, lo, hi):
    if hi - lo <= 2 * half:
        return (lo + hi) / 2
    return min(max(c, lo + half), hi - half)


# --------------------------------------------------------------------------- drawing


@dataclass
class Bubble:
    kind: str
    text: str
    at: tuple[float, float]           # centre, page px
    width: float                      # max text line width, page px
    size: float                       # font size, page px
    tail: tuple[float, float] | None = None
    clamp: bool = False
    slot: tuple[int, int, int, int] | None = None   # page px, used by clamp
    key: str = ""
    info: dict = field(default_factory=dict)


def measure(bubble: Bubble, font_path=None, scale: float = 1.0) -> tuple[list[str], float, float, float, float]:
    """(lines, text_w, text_h, extent_x, extent_y) in page px (extents without tail)."""
    font = _load_font_or_default(font_path, round(bubble.size * SS), WEIGHT.get(bubble.kind, 600))
    lines = wrap_balanced(bubble.text, font, bubble.width * SS)
    tw = max(font.getlength(line) for line in lines) / SS
    th = bubble.size * LINE_HEIGHT * len(lines)
    a, b = shape_axes(bubble.kind, tw, th, scale)
    ex, ey = shape_extents(bubble.kind, a, b)
    return lines, tw, th, ex, ey


def _draw_body(d, kind, cx, cy, a, b, tip, stroke, u, spike):
    if kind == "narration":
        d.rectangle([cx - a, cy - b, cx + a, cy + b], fill=PAPER, outline=INK, width=stroke)
        return
    if kind == "speech":
        d.ellipse([cx - a - stroke, cy - b - stroke, cx + a + stroke, cy + b + stroke], fill=INK)
        if tip:
            ang = _angle(cx, cy, a, b, tip)
            p1 = _ellipse_point(cx, cy, a * 0.92, b * 0.92, ang - 0.22)
            p2 = _ellipse_point(cx, cy, a * 0.92, b * 0.92, ang + 0.22)
            d.polygon([p1, tuple(tip), p2], fill=PAPER, outline=INK, width=stroke)
        d.ellipse([cx - a, cy - b, cx + a, cy + b], fill=PAPER)
    elif kind == "shout":
        n, pts = 22, []
        tip_ang = _angle(cx, cy, a, b, tip) if tip else None
        for i in range(n * 2):
            ang = 2 * math.pi * i / (n * 2)
            r = 1.0 if i % 2 else spike + 0.06 * math.sin(i * 2.3)
            p = _ellipse_point(cx, cy, a * r, b * r, ang)
            if tip and i % 2 == 0 and abs((ang - tip_ang + math.pi) % (2 * math.pi) - math.pi) < math.pi / n:
                p = tuple(tip)
            pts.append(p)
        d.polygon(pts, fill=PAPER, outline=INK, width=stroke)
    elif kind == "thought":
        lobes = 12
        r = min(a, b) * 0.42
        centres = [_ellipse_point(cx, cy, a * 0.92, b * 0.88, 2 * math.pi * i / lobes) for i in range(lobes)]
        for x, y in centres:
            d.ellipse([x - r - stroke, y - r - stroke, x + r + stroke, y + r + stroke], fill=INK)
        for x, y in centres:
            d.ellipse([x - r, y - r, x + r, y + r], fill=PAPER)
        d.ellipse([cx - a * 0.95, cy - b * 0.95, cx + a * 0.95, cy + b * 0.95], fill=PAPER)
        if tip:
            # small circles between the outer edge of the cloud and the tip
            oa, ob = shape_extents("thought", a, b)
            sx, sy = _ellipse_point(cx, cy, oa, ob, _angle(cx, cy, oa, ob, tip))
            room = math.hypot(tip[0] - sx, tip[1] - sy)
            k_size = max(0.6, min(1.0, room / (70 * u)))
            for t, rr in ((0.30, 14), (0.62, 9), (0.90, 6)):
                x, y = sx + (tip[0] - sx) * t, sy + (tip[1] - sy) * t
                rr *= u * k_size
                d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=PAPER, outline=INK, width=stroke)


def render(base: Image.Image, bubbles: list[Bubble], font_path=None, scale: float = 1.0, border: int = 4) -> Image.Image:
    """Draw bubbles over base (3x supersampled). scale = canvas_width / 1080.

    A bubble with clamp=True and a slot keeps its body inside the slot's inner
    border: shout spikes shrink first, then the bubble moves inward.
    Each bubble's `info` gets {"moved": (dx, dy)} in page px when clamping moved it.
    Tails start at the final (clamped) bubble; when the tail target lies inside the
    body or closer than TAIL_MIN to its edge no tail is drawn and `info` gets
    {"tail_skipped": True}.
    """
    base = base.convert("RGBA")
    layer = Image.new("RGBA", (base.width * SS, base.height * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = scale * SS
    stroke = max(1, round(3 * u))
    for bb in bubbles:
        kind = bb.kind if bb.kind in WEIGHT else "speech"
        font = _load_font_or_default(font_path, round(bb.size * SS), WEIGHT[kind])
        lines = wrap_balanced(bb.text, font, bb.width * SS)
        lh = bb.size * SS * LINE_HEIGHT
        tw = max(font.getlength(line) for line in lines)
        th = lh * len(lines)
        cx, cy = bb.at[0] * SS, bb.at[1] * SS
        a, b = shape_axes(kind, tw, th, u)
        spike = 1.22
        if bb.clamp and bb.slot:
            x0, y0, x1, y1 = bb.slot
            inset = (border + 2 * scale) * SS
            ix0, iy0, ix1, iy1 = x0 * SS + inset, y0 * SS + inset, x1 * SS - inset, y1 * SS - inset
            ex, ey = shape_extents(kind, a, b, spike)
            if kind == "shout" and (cx - ex < ix0 or cx + ex > ix1 or cy - ey < iy0 or cy + ey > iy1):
                spike = 1.10
                ex, ey = shape_extents(kind, a, b, spike)
            ncx, ncy = _fit_axis(cx, ex, ix0, ix1), _fit_axis(cy, ey, iy0, iy1)
            if (ncx, ncy) != (cx, cy):
                bb.info["moved"] = (round((ncx - cx) / SS), round((ncy - cy) / SS))
            cx, cy = ncx, ncy
        tip = None
        if bb.tail and kind != "narration":
            # the tail always starts from the final (clamped) body position
            ex, ey = shape_extents(kind, a, b, spike)
            tip = _cap_tip(cx, cy, ex, ey, (bb.tail[0] * SS, bb.tail[1] * SS), TAIL_MAX * u)
            if bb.clamp and bb.slot:
                x0, y0, x1, y1 = bb.slot
                tip = (min(max(tip[0], x0 * SS), x1 * SS), min(max(tip[1], y0 * SS), y1 * SS))
            if _tail_room(cx, cy, ex, ey, tip) < TAIL_MIN[kind] * u:
                tip = None  # target inside or right at the edge of the bubble: a tail would be drawn inside
                bb.info["tail_skipped"] = True
        _draw_body(d, kind, cx, cy, a, b, tip, stroke, u, spike)
        for i, line in enumerate(lines):
            y = cy - th / 2 + lh * i + lh / 2
            d.text((cx, y), line, font=font, fill=INK, anchor="mm")
    layer = layer.resize(base.size, Image.LANCZOS)
    return Image.alpha_composite(base, layer).convert("RGB")


# --------------------------------------------------------------------------- automatic placement


_REGIONS_X = {"left": (0.02, 0.60), "right": (0.40, 0.98), "centre": (0.15, 0.85), None: (0.02, 0.98)}


def parse_bubble_space(text) -> tuple[str, str | None]:
    """'top-left' / 'upper right' / 'bottom centre' ... -> (vertical, horizontal). Unparseable -> ('top', None)."""
    t = str(text or "").lower()
    vertical = "bottom" if any(w in t for w in ("bottom", "lower", "below")) else "top"
    if "left" in t:
        horizontal = "left"
    elif "right" in t:
        horizontal = "right"
    elif any(w in t for w in ("centre", "center", "middle")):
        horizontal = "centre"
    else:
        horizontal = None
    return vertical, horizontal


FACE_HALF = 0.16   # half-size of the face box around a listed position, fraction of the panel height
MOUTH_DROP = 0.04  # the mouth is this far below the face centre, fraction of the panel height
TAIL_SHORT = 0.07  # auto tails stop this far before the mouth, fraction of the panel height


def face_boxes(positions: dict, slot_w: float, slot_h: float) -> dict:
    """{name: (x0, y0, x1, y1)} in slot px: a square of FACE_HALF * slot_h on each side
    of every listed face centre (fractions of the slot), clipped to the slot."""
    h = FACE_HALF * slot_h
    out = {}
    for name, (fx, fy) in (positions or {}).items():
        px, py = fx * slot_w, fy * slot_h
        out[name] = (max(0.0, px - h), max(0.0, py - h), min(float(slot_w), px + h), min(float(slot_h), py + h))
    return out


def mouth_point(position, slot_w: float, slot_h: float) -> tuple[float, float]:
    """Where an aimed tail points: just below the face centre, slot px."""
    return position[0] * slot_w, min(position[1] * slot_h + MOUTH_DROP * slot_h, float(slot_h))


def bubble_region(bubble_space, slot_w: float, slot_h: float) -> tuple[float, float, float, float]:
    """The preferred area for bubble centres parsed from bubble_space, slot px."""
    vertical, horizontal = parse_bubble_space(bubble_space)
    rx0, rx1 = (v * slot_w for v in _REGIONS_X[horizontal])
    ry0, ry1 = (0.0, 0.5 * slot_h) if vertical == "top" else (0.5 * slot_h, float(slot_h))
    return rx0, ry0, rx1, ry1


def _entry(e):
    """(key, kind, text, speaker) from a 3- or 4-tuple."""
    return (e[0], e[1], e[2], e[3] if len(e) > 3 else None)


def auto_place(entries, slot_w: int, slot_h: int, bubble_space, reading_direction: str, size_px: float,
               scale: float, measure_fn, positions: dict | None = None) -> dict:
    """Guess placements (fractions of the slot) for dialogue entries of one panel.

    entries: [(key, kind, text[, speaker])] in script order. measure_fn(kind, text,
    width_px, size_px) returns (extent_x, extent_y) of the bubble body in px.

    With `positions` ({character: [x, y]} face centres, fractions of the slot) the
    bubbles are searched for on a grid: never on a face box (see face_boxes) or on
    another bubble, near the speaker's mouth, preferring the bubble_space area and
    keeping the reading order; the tail aims at the speaker's mouth. Narration and
    speakers without a position get no aimed tail.

    Without positions bubbles are packed in reading order into rows inside the
    bubble_space area (top area when it cannot be parsed): left to right (right to
    left for rtl), a new row below (above, for bottom areas) when a row is full.
    Speech/shout/thought get a provisional tail pointing into the panel.
    """
    if not entries:
        return {}
    entries = [_entry(e) for e in entries]
    if positions:
        return _auto_place_faces(entries, slot_w, slot_h, bubble_space, reading_direction, size_px,
                                 scale, measure_fn, positions)
    vertical, horizontal = parse_bubble_space(bubble_space)
    rtl = reading_direction == "rtl"
    rx0, rx1 = (v * slot_w for v in _REGIONS_X[horizontal])
    align = horizontal or ("right" if rtl else "left")
    width_px = max(0.12 * slot_w, min(DEFAULT_WIDTH * slot_w, ((rx1 - rx0) - 44 * scale) / 1.32))
    gap = 0.02 * slot_w
    pad = 0.03 * slot_h
    stagger = 0.03 * slot_h

    sized = [(key, kind, *measure_fn(kind, text, width_px, size_px)) for key, kind, text, _sp in entries]
    rows, row, row_w = [], [], 0.0
    for item in sized:
        w = 2 * item[2]
        if row and row_w + gap + w > rx1 - rx0:
            rows.append(row)
            row, row_w = [], 0.0
        row_w += (gap if row else 0) + w
        row.append(item)
    rows.append(row)

    out = {}
    edge = pad if vertical == "top" else slot_h - pad
    for row in rows:
        total = sum(2 * ex for _, _, ex, _ in row) + gap * (len(row) - 1)
        if align == "left":
            start = rx0
        elif align == "right":
            start = rx1 - total
        else:
            start = (rx0 + rx1 - total) / 2
        row_h = max(2 * ey + k * stagger for k, (_, _, _, ey) in enumerate(row))
        # x positions left to right; reading order runs right to left for rtl
        xs, x = [], start
        for _, _, ex, _ in (reversed(row) if rtl else row):
            xs.append(x + ex)
            x += 2 * ex + gap
        if rtl:
            xs.reverse()
        for k, ((key, kind, ex, ey), cx) in enumerate(zip(row, xs)):
            if vertical == "top":
                cy = edge + ey + k * stagger
            else:
                cy = edge - row_h + ey + k * stagger
            cx = _fit_axis(cx, ex, 0.02 * slot_w, 0.98 * slot_w)
            cy = _fit_axis(cy, ey, 0.02 * slot_h, 0.98 * slot_h)
            place = {"at": [round(cx / slot_w, 3), round(cy / slot_h, 3)], "width": round(width_px / slot_w, 3)}
            if kind != "narration":
                ty = cy + ey + 0.10 * slot_h if vertical == "top" else cy - ey - 0.10 * slot_h
                tx = cx + (0.5 * slot_w - cx) * 0.25
                ty = min(max(ty, 0.02 * slot_h), 0.98 * slot_h)
                place["tail"] = [round(tx / slot_w, 3), round(ty / slot_h, 3)]
            place["auto"] = True
            out[key] = place
        edge = edge + row_h + stagger if vertical == "top" else edge - row_h - stagger
    return out


def _overlap(r1, r2) -> float:
    w = min(r1[2], r2[2]) - max(r1[0], r2[0])
    h = min(r1[3], r2[3]) - max(r1[1], r2[1])
    return w * h if w > 0 and h > 0 else 0.0


def _rect_dist(r, p) -> float:
    dx = max(r[0] - p[0], 0.0, p[0] - r[2])
    dy = max(r[1] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def _inside(r, p) -> bool:
    return r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3]


def _reads_before(n, p, rtl: bool) -> bool:
    """True when bubble rect n would be read before the already placed rect p."""
    if n[3] < p[1]:  # entirely above
        return True
    ncx, pcx = (n[0] + n[2]) / 2, (p[0] + p[2]) / 2
    ncy, pcy = (n[1] + n[3]) / 2, (p[1] + p[3]) / 2
    earlier_side = ncx >= pcx if rtl else ncx <= pcx
    return earlier_side and ncy < pcy + 0.25 * (p[3] - p[1])


def _span(lo, hi, step):
    if hi < lo:
        return [(lo + hi) / 2]
    n = max(1, int((hi - lo) / step))
    return [lo + (hi - lo) * i / n for i in range(n + 1)]


def _auto_place_faces(entries, slot_w, slot_h, bubble_space, reading_direction, size_px, scale, measure_fn,
                      positions) -> dict:
    rtl = reading_direction == "rtl"
    vertical, _horizontal = parse_bubble_space(bubble_space)
    faces = face_boxes(positions, slot_w, slot_h)
    clear = 1.0  # px; keeps placements rounded to 3 decimals off the boxes too
    face_list = [(b[0] - clear, b[1] - clear, b[2] + clear, b[3] + clear) for b in faces.values()]
    # the body below each face: a softer obstacle (bubbles belong above or beside heads)
    bodies = [(max(0.0, b[0] - 0.2 * (b[2] - b[0])), b[3], min(float(slot_w), b[2] + 0.2 * (b[2] - b[0])),
               float(slot_h)) for b in faces.values()]
    region = bubble_region(bubble_space, slot_w, slot_h)
    mx, my = 0.02 * slot_w, 0.02 * slot_h
    gap = 0.015 * slot_w
    base_w = max(0.12 * slot_w, DEFAULT_WIDTH * slot_w)
    widths = [base_w, max(0.12 * slot_w, 0.75 * base_w), max(0.12 * slot_w, 0.55 * base_w)]
    reach = TAIL_MAX * scale + TAIL_SHORT * slot_h  # farthest mouth a capped tail still points at
    corner = (float(slot_w) if rtl else 0.0, 0.0 if vertical == "top" else float(slot_h))
    placed: list[tuple[float, float, float, float]] = []
    out = {}
    for key, kind, text, speaker in entries:
        aimed = kind != "narration" and speaker in positions
        mouth = mouth_point(positions[speaker], slot_w, slot_h) if aimed else None
        best = None
        for wi, wpx in enumerate(widths):
            ex, ey = measure_fn(kind, text, wpx, size_px)
            area = max(1.0, 4 * ex * ey)
            for cx in _span(mx + ex, slot_w - mx - ex, slot_w / 48):
                for cy in _span(my + ey, slot_h - my - ey, slot_h / 48):
                    r = (cx - ex, cy - ey, cx + ex, cy + ey)
                    cost = 0.15 * wi
                    for box in face_list:
                        hit = _overlap(r, box)
                        if hit and kind == "narration":  # narration ignores positions: only a soft nudge
                            cost += 12 * hit / area
                        elif hit:  # never on a face, unless nothing else fits
                            cost += 100 + 12 * hit / area
                    for box in bodies:
                        cost += 1.5 * _overlap(r, box) / area
                    padded = (r[0] - gap, r[1] - gap, r[2] + gap, r[3] + gap)
                    for q in placed:
                        cost += 12 * _overlap(padded, q) / area
                        if _reads_before(r, q, rtl):
                            cost += 1.5
                    # centre inside the bubble_space area, and close to its top (bottom) edge
                    cost += 1.0 * (max(region[0] - cx, 0, cx - region[2]) / slot_w
                                   + max(region[1] - cy, 0, cy - region[3]) / slot_h)
                    cost += 0.3 * (cy / slot_h if vertical == "top" else 1 - cy / slot_h)
                    if mouth:
                        dist = _rect_dist(r, mouth)
                        cost += 2.5 * dist / slot_h + 6 * max(0.0, dist - reach) / slot_h
                        cost += 1.5 * max(0.0, cy - mouth[1]) / slot_h  # below the speaker's mouth
                        # a tail crossing someone else's face reads as the wrong speaker
                        for name, box in faces.items():
                            if name == speaker or _inside(box, mouth):
                                continue
                            if any(_inside(box, (cx + (mouth[0] - cx) * t, cy + (mouth[1] - cy) * t))
                                   for t in (0.2, 0.4, 0.6, 0.8)):
                                cost += 0.8
                                break
                    elif kind == "narration":
                        cost += 1.0 * math.hypot(cx - corner[0], cy - corner[1]) / slot_h
                    if best is None or cost < best[0]:
                        best = (cost, cx, cy, ex, ey, wpx)
        _cost, cx, cy, ex, ey, wpx = best
        rect = (cx - ex, cy - ey, cx + ex, cy + ey)
        placed.append(rect)
        place = {"at": [round(cx / slot_w, 3), round(cy / slot_h, 3)], "width": round(wpx / slot_w, 3)}
        if mouth:
            # stop a little before the mouth so the tail does not cover the face
            dx, dy = cx - mouth[0], cy - mouth[1]
            dist = math.hypot(dx, dy) or 1.0
            short = min(TAIL_SHORT * slot_h, max(0.0, _rect_dist(rect, mouth) - 0.05 * slot_h))
            tx, ty = mouth[0] + dx / dist * short, mouth[1] + dy / dist * short
            place["tail"] = [round(tx / slot_w, 3), round(ty / slot_h, 3)]
        elif kind != "narration":
            below = cy < slot_h / 2
            ty = cy + ey + 0.10 * slot_h if below else cy - ey - 0.10 * slot_h
            tx = cx + (0.5 * slot_w - cx) * 0.25
            ty = min(max(ty, 0.02 * slot_h), 0.98 * slot_h)
            place["tail"] = [round(tx / slot_w, 3), round(ty / slot_h, 3)]
        place["auto"] = True
        out[key] = place
    return out


# --------------------------------------------------------------------------- debug overlay


def debug_overlay(img: Image.Image, slots: dict, faces: dict, mouths: dict, regions: dict) -> Image.Image:
    """Translucent overlay of what auto placement assumed, all in page px:
    slots {id: box} (blue outline), regions {id: box} bubble_space area (green),
    faces {label: box} (red), mouths {label: (x, y)} (red dot)."""
    base = img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lw = max(2, round(base.width / 360))
    try:
        font = ImageFont.load_default(size=max(12, base.width // 60))
    except TypeError:  # Pillow < 10.1
        font = ImageFont.load_default()
    for _sid, box in regions.items():
        d.rectangle(box, fill=(60, 200, 90, 40), outline=(60, 200, 90, 200), width=lw)
    for sid, box in slots.items():
        d.rectangle(box, outline=(40, 110, 255, 220), width=lw * 2)
        d.text((box[0] + 4 * lw, box[1] + 3 * lw), f"slot {sid}", fill=(40, 110, 255, 255), font=font)
    for label, box in faces.items():
        d.rectangle(box, fill=(255, 40, 40, 60), outline=(255, 40, 40, 220), width=lw)
        d.text((box[0] + 3 * lw, box[3] - 3 * lw), label, fill=(255, 40, 40, 255), font=font, anchor="ld")
    for _label, (x, y) in mouths.items():
        r = 3 * lw
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 40, 40, 230))
    return Image.alpha_composite(base, layer).convert("RGB")


# ===========================================================================
# PART 5 — LETTERING AS DATA  (NovelOS addition)
# Mirrors Agent Comic Kit's lettering.yaml idea: bubble positions are stored
# as fractions of their panel slot, separate from the image. Editing a line
# of dialogue and re-rendering never regenerates any picture.
# A lettering document is plain JSON:
#   {"bubbles": [{"key": "d1", "kind": "speech", "text": "...",
#                 "speaker": "Rehan", "at": [0.3, 0.2], "width": 0.24,
#                 "size": 26, "tail": [0.5, 0.6], "auto": true}]}
# "at"/"tail"/"width" are fractions of the panel slot; "size" is font px
# on the page. A bubble without "at" is placed by auto_lettering().
# ===========================================================================


def lettering_to_bubbles(lettering: dict, slot: Box, font_path=None,
                         scale: float = 1.0, clamp: bool = True) -> list[Bubble]:
    """Stored lettering + a panel slot (page px) -> Bubble objects (page px)."""
    x0, y0, x1, y1 = slot
    slot_w, slot_h = x1 - x0, y1 - y0
    bubbles: list[Bubble] = []
    for entry in (lettering or {}).get("bubbles", []):
        kind = entry.get("kind", "speech")
        if kind not in KINDS:
            kind = "speech"
        at = entry.get("at") or [0.5, 0.15]
        tail = entry.get("tail")
        bubbles.append(Bubble(
            kind=kind,
            text=str(entry.get("text", "")),
            at=(x0 + float(at[0]) * slot_w, y0 + float(at[1]) * slot_h),
            width=float(entry.get("width", DEFAULT_WIDTH)) * slot_w,
            size=float(entry.get("size", 26)),
            tail=(x0 + float(tail[0]) * slot_w, y0 + float(tail[1]) * slot_h) if tail else None,
            clamp=clamp,
            slot=slot,
            key=str(entry.get("key", "")),
        ))
    return bubbles


def auto_lettering(entries: list[dict], slot_w: int, slot_h: int,
                   bubble_space: str = "top", reading_direction: str = "ltr",
                   size_px: float = 26, scale: float = 1.0,
                   font_path=None, positions: dict | None = None,
                   width_frac: float | None = None) -> dict:
    """Auto-place dialogue entries of one panel -> a lettering document.

    entries: [{"key", "kind", "text", "speaker"}] in script order.
    Returns {"bubbles": [...]} with fraction placements, ready to store.
    width_frac overrides the placed bubble width (fraction of the slot);
    the source default (0.24) is tuned for wide slots and is too narrow
    for long Indonesian words in narrow webtoon slots — use ~0.5 there.
    """
    def _measure_fn(kind, text, width_px, size):
        probe = Bubble(kind=kind, text=text, at=(0, 0), width=width_px, size=size)
        _lines, _tw, _th, ex, ey = measure(probe, font_path, scale)
        return ex, ey

    tuples = [(e.get("key", f"d{i}"), e.get("kind", "speech"), e.get("text", ""), e.get("speaker"))
              for i, e in enumerate(entries)]
    placed = auto_place(tuples, slot_w, slot_h, bubble_space, reading_direction,
                        size_px, scale, _measure_fn, positions)
    by_key = {e.get("key", f"d{i}"): e for i, e in enumerate(entries)}
    bubbles = []
    for key, place in placed.items():
        src = by_key[key]
        bubbles.append({
            "key": key,
            "kind": src.get("kind", "speech"),
            "text": src.get("text", ""),
            "speaker": src.get("speaker", ""),
            "at": place["at"],
            "width": width_frac if width_frac is not None else place["width"],
            "size": size_px,
            "tail": place.get("tail"),
            "auto": True,
        })
    return {"bubbles": bubbles}


def render_lettering(page: Image.Image, lettering_by_slot: dict, slots: list[Box],
                     font_path=None, scale: float = 1.0) -> Image.Image:
    """Render stored lettering onto a composed page.

    lettering_by_slot: {slot_index: lettering_document}. Slots are the page-px
    boxes from compose_page / compose_template. Returns a new image; the
    input page is not modified.
    """
    bubbles: list[Bubble] = []
    for idx, lettering in (lettering_by_slot or {}).items():
        bubbles += lettering_to_bubbles(lettering, slots[idx], font_path, scale)
    if not bubbles:
        return page
    return render(page, bubbles, font_path, scale)
