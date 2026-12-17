"""Assemble rendered manhwa panels into comic pages.

Primary path: template pages via composer.compose_template — one page per
scene, template chosen by the scene's panel count (pola Gambit Ep.1: 5
frame -> grid-32, 6 frame -> manga-6). The canvas aspect is chosen so the
template slots match the panel aspect, minimising crop (0% for uniform
templates, where every slot has the same geometry).

Fallback: the old vertical stack (composition.compose) when no template
fits the panel count (7, 10+, ...) or the template compose fails. The
fallback draws dialog itself; template pages get lettering via
composer.auto_lettering / render_lettering. composition.compose is kept —
never delete the fallback.
"""

from __future__ import annotations

import io

from PIL import Image

from novelos.rooms.manhwa import composition, composer

#: Panel count -> template id (Gambit pattern + uniform templates).
#: Counts without a template (7, 10+) fall back to the vertical stack.
TEMPLATE_BY_COUNT: dict[int, str] = {
    1: "photo-full",
    2: "manga-2v",
    3: "manga-3",
    4: "manga-4",
    5: "grid-32",
    6: "manga-6",
    8: "manga-8",
    9: "photo-grid-9",
}

#: Lettering kinds in the composer; panel dialog kinds map to these.
_KIND_MAP = {"narration": "narration", "dialogue": "speech"}
#: Dialog kinds that are not bubbles (drawn as SFX text by the fallback only).
_SKIP_KINDS = {"sfx"}


def choose_template(n: int) -> str | None:
    """Template id for a scene with `n` panel images, or None (fallback)."""
    return TEMPLATE_BY_COUNT.get(n)


def _crop(panel_aspect: float, slot_aspect: float) -> float:
    """Fraction of the panel cut away by cover-fit into a slot."""
    if panel_aspect <= 0 or slot_aspect <= 0:
        return 1.0
    return 1.0 - min(panel_aspect, slot_aspect) / max(panel_aspect, slot_aspect)


def best_canvas(template_id: str, panel_aspect: float, width: int = 800) -> tuple[int, int]:
    """Canvas (width, height) that minimises the worst slot crop.

    The template geometry is percentages, so the slot aspect is
    (w% * W) / (h% * H). For a uniform template there is an exact H that
    makes every slot match the panel aspect (crop 0%); for mixed templates
    the H with the lowest worst-slot crop is searched.
    """
    template = composer.get_template(template_id)
    if template is None:
        raise ValueError(f"unknown template: {template_id!r}")
    elements = template["elements"]
    if not elements:
        raise ValueError(f"template {template_id!r} has no slots")

    def worst_crop(h: int) -> float:
        worst = 0.0
        for e in elements:
            slot_aspect = (e["width"] * width) / (e["height"] * h)
            worst = max(worst, _crop(panel_aspect, slot_aspect))
        return worst

    # Exact H for each slot, plus a grid search around them.
    candidates = {round((e["width"] * width) / (e["height"] * panel_aspect)) for e in elements}
    best_h, best_c = None, None
    for h in sorted(c for c in candidates if 200 <= c <= 4000):
        c = worst_crop(h)
        if best_c is None or c < best_c:
            best_h, best_c = h, c
    if best_c is not None and best_c < 0.005:
        return width, best_h  # exact match: crop ~0
    for h in range(300, 3001, 20):
        c = worst_crop(h)
        if best_c is None or c < best_c:
            best_h, best_c = h, c
    return width, best_h


def dialog_entries(dialog: list[dict]) -> list[dict]:
    """Panel dialog -> lettering entries (narration/dialogue only; sfx skipped)."""
    entries = []
    for i, line in enumerate(dialog or []):
        kind = (line or {}).get("kind", "speech")
        if kind in _SKIP_KINDS:
            continue
        entries.append({
            "key": f"d{i + 1}",
            "kind": _KIND_MAP.get(kind, "speech"),
            "text": (line or {}).get("text", ""),
            "speaker": (line or {}).get("speaker", ""),
        })
    return [e for e in entries if e["text"].strip()]


def _lettering_for_slot(entries: list[dict], slot_w: int, slot_h: int) -> dict | None:
    """Auto-place one panel's dialog into a lettering doc (None if it fails).

    Two lessons from the Gambit proof, applied here: (1) the bubble must be
    wide enough that the longest word fits at the chosen size — otherwise
    _tokens splits the word mid-word ("Semuanya" -> "Semuany/a"); (2) a
    narrow bubble forces many wrapped lines, so the bubble grows tall and
    covers the panel. Hence a wide width_frac (0.6) and a small size for
    narrow slots.
    """
    if not entries:
        return None
    try:
        return composer.auto_lettering(
            entries, slot_w, slot_h,
            size_px=16 if slot_w < 300 else 20,
            width_frac=0.6,
        )
    except Exception:
        return None


def assemble_scene_page(images: list[Image.Image], dialogs: list[list[dict]] | None = None,
                        width: int = 800) -> tuple[Image.Image, str, dict]:
    """Assemble one scene's panel images into a page.

    Returns (page_image, method, report). `method` is "template:<id>" or
    "fallback". `report` holds the canvas, worst slot crop and any lettering
    slots that failed. The input images are not modified.
    """
    if not images:
        raise ValueError("assemble_scene_page needs at least one image")
    dialogs = dialogs or [[] for _ in images]
    if len(dialogs) != len(images):
        raise ValueError(f"{len(images)} images but {len(dialogs)} dialog lists")
    panel_aspect = images[0].width / max(images[0].height, 1)

    template_id = choose_template(len(images))
    if template_id is not None:
        try:
            w, h = best_canvas(template_id, panel_aspect, width)
            report: list[dict] = []
            page, boxes = composer.compose_template(images, template_id, width=w, height=h, report=report)
            lettering_by_slot: dict[int, dict] = {}
            failed_slots: list[int] = []
            for i, (img, dlg) in enumerate(zip(images, dialogs)):
                entries = dialog_entries(dlg)
                if not entries:
                    continue
                x0, y0, x1, y1 = boxes[i]
                doc = _lettering_for_slot(entries, x1 - x0, y1 - y0)
                if doc is None:
                    failed_slots.append(i)
                else:
                    lettering_by_slot[i] = doc
            if lettering_by_slot:
                page = composer.render_lettering(page, lettering_by_slot, boxes)
            return page, f"template:{template_id}", {
                "canvas": (w, h),
                "max_crop": max((r.get("crop", 0.0) for r in report), default=0.0),
                "slots": len(boxes),
                "lettering_failed_slots": failed_slots,
            }
        except Exception:
            pass  # fall through to the vertical stack

    # Fallback: old vertical stack (draws dialog itself, sfx included).
    panels = []
    for img, dlg in zip(images, dialogs):
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG")
        panels.append((buf.getvalue(), list(dlg or []), 12))
    comp = composition.compose(panels)
    return comp.image, "fallback", {"warnings": comp.warnings, "panels": len(panels)}
