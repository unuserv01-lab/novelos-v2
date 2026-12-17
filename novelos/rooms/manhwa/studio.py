"""Studio composition — the AI Manga Studio composition model, re-implemented
for the NovelOS manhwa room.

Pure deterministic code: no network, no image generation, no calls to any
external service. The model mirrors the composition of AI Manga Studio as
exposed by its own tool catalog:

* planning: series -> episodes (title, synopsis, plot, script) + characters,
  locations, props, relationships, foreshadowings, setting notes;
* episode -> work: pages, each with a panel layout (T00-T21, K00, Y00-Y03,
  F00) chosen by panel count;
* panel: scene description, dialogue lines, characters present, location,
  and ONE effect (focus/speed/parallel lines, tones, stamps);
* page: a drawing brief (like their get_page_materials) + character
  references + layout template, so a later drawing step has everything;
* page assembly: layout + panels + speech bubbles (ellipse, cloud, shout,
  jagged, square, ...) + text blocks (narration/captions);
* volume: episodes joined per story arc.

The code here is NovelOS's own implementation of that composition, written
for the manhwa room's existing Frame/Panel data. Nothing is copied from the
service: the catalog ids and the composition shape are the interface, the
selection rules and the code are ours.

What this module deliberately does NOT do: generate images, call the AI
Manga Studio connector (the account's 7 free generations are never spent
here), or write to the Story Bible — planning only READS the Bible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select

from novelos.db import ArcOutline, Character, Location, Project, StoryBible, session_scope
from novelos.rooms.manhwa.agents import artist as artist_mod

# ---------------------------------------------------------------------------
# Layout catalog (AI Manga Studio layout ids)
# geometry: "rows" = row/col grid (mappable to composer.gen_rows),
# "tall-side" = a tall side panel + rows on the other side,
# "spread" = one wide image across two pages, "free" = variable panel count.
# ---------------------------------------------------------------------------

LAYOUTS: dict[str, dict] = {
    "T00": {"id": "T00", "name": "Cover", "description": "Cover", "panel_count": 1,
            "orientation": "portrait", "geometry": "rows", "rows": [1]},
    "T01": {"id": "T01", "name": "Full page", "description": "Full page", "panel_count": 1,
            "orientation": "portrait", "geometry": "rows", "rows": [1]},
    "T02": {"id": "T02", "name": "Two equal rows", "description": "Two equal rows", "panel_count": 2,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1]},
    "T03": {"id": "T03", "name": "Large top row, small bottom row",
            "description": "Large top row, small bottom row", "panel_count": 2,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1], "weights": [2, 1]},
    "T04": {"id": "T04", "name": "Small top row, large bottom row",
            "description": "Small top row, large bottom row", "panel_count": 2,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1], "weights": [1, 2]},
    "T05": {"id": "T05", "name": "Three equal rows", "description": "Three equal rows", "panel_count": 3,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1, 1]},
    "T06": {"id": "T06", "name": "Top row, bottom row split in two",
            "description": "Top row, bottom row split in two", "panel_count": 3,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 2]},
    "T07": {"id": "T07", "name": "Top row split in two, bottom row",
            "description": "Top row split in two, bottom row", "panel_count": 3,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 1]},
    "T08": {"id": "T08", "name": "Top row, middle row split in two, bottom row",
            "description": "Top row, middle row split in two, bottom row", "panel_count": 4,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 2, 1]},
    "T09": {"id": "T09", "name": "Top row, tall panel on the right with two rows on the left",
            "description": "Top row, tall panel on the right with two rows on the left", "panel_count": 4,
            "orientation": "portrait", "geometry": "tall-side", "rows": None},
    "T10": {"id": "T10", "name": "Four equal rows", "description": "Four equal rows", "panel_count": 4,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1, 1, 1]},
    "T11": {"id": "T11", "name": "Top row split in two, middle row, bottom row",
            "description": "Top row split in two, middle row, bottom row", "panel_count": 4,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 1, 1]},
    "T12": {"id": "T12", "name": "Two-by-two grid", "description": "Two-by-two grid", "panel_count": 4,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 2]},
    "T13": {"id": "T13", "name": "Top row, middle row, bottom row split in two",
            "description": "Top row, middle row, bottom row split in two", "panel_count": 4,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 1, 2]},
    "T14": {"id": "T14", "name": "Top row, tall panel on the right with two rows on the left (variant B)",
            "description": "Top row, tall panel on the right with two rows on the left (variant B)",
            "panel_count": 4, "orientation": "portrait", "geometry": "tall-side", "rows": None},
    "T15": {"id": "T15", "name": "Top row, tall panel on the left with two rows on the right",
            "description": "Top row, tall panel on the left with two rows on the right", "panel_count": 4,
            "orientation": "portrait", "geometry": "tall-side", "rows": None},
    "T16": {"id": "T16", "name": "Tall panel on the right with two rows on the left, bottom row",
            "description": "Tall panel on the right with two rows on the left, bottom row", "panel_count": 4,
            "orientation": "portrait", "geometry": "tall-side", "rows": None},
    "T17": {"id": "T17", "name": "Top row split in two, middle row split in two, bottom row",
            "description": "Top row split in two, middle row split in two, bottom row", "panel_count": 5,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 2, 1]},
    "T18": {"id": "T18", "name": "Top row split in two, middle row, bottom row split in two",
            "description": "Top row split in two, middle row, bottom row split in two", "panel_count": 5,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 1, 2]},
    "T19": {"id": "T19", "name": "Top row, middle row split in two, bottom row split in two",
            "description": "Top row, middle row split in two, bottom row split in two", "panel_count": 5,
            "orientation": "portrait", "geometry": "rows", "rows": [1, 2, 2]},
    "T20": {"id": "T20", "name": "Split into left and right, with the right side in three rows",
            "description": "Split into left and right, with the right side in three rows", "panel_count": 5,
            "orientation": "portrait", "geometry": "tall-side", "rows": None},
    "T21": {"id": "T21", "name": "Three rows, each split into left and right",
            "description": "Three rows, each split into left and right", "panel_count": 6,
            "orientation": "portrait", "geometry": "rows", "rows": [2, 2, 2]},
    "K00": {"id": "K00", "name": "Double-page spread",
            "description": "Double-page spread (one wide image)", "panel_count": 1,
            "orientation": "spread", "geometry": "spread", "rows": [1]},
    "Y00": {"id": "Y00", "name": "Full page (landscape)", "description": "Full page (landscape)",
            "panel_count": 1, "orientation": "landscape", "geometry": "rows", "rows": [1]},
    "Y01": {"id": "Y01", "name": "Left and right halves (landscape)",
            "description": "Left and right halves (landscape)", "panel_count": 2,
            "orientation": "landscape", "geometry": "rows", "rows": [2]},
    "Y02": {"id": "Y02", "name": "Large right panel, left side split into top and bottom (landscape)",
            "description": "Large right panel, left side split into top and bottom (landscape)",
            "panel_count": 3, "orientation": "landscape", "geometry": "tall-side", "rows": None},
    "Y03": {"id": "Y03", "name": "Right side split into top and bottom, large left panel (landscape)",
            "description": "Right side split into top and bottom, large left panel (landscape)",
            "panel_count": 3, "orientation": "landscape", "geometry": "tall-side", "rows": None},
    "F00": {"id": "F00", "name": "Free layout", "description": "Free layout", "panel_count": 0,
            "orientation": "portrait", "geometry": "free", "rows": None},
}


def get_layout(layout_id: str) -> dict:
    """A copy of one layout entry, or raise ValueError for an unknown id."""
    layout = LAYOUTS.get(layout_id)
    if layout is None:
        raise ValueError(f"unknown layout: {layout_id!r}")
    return dict(layout)


def list_layout_ids() -> list[str]:
    return list(LAYOUTS)


def choose_layout(panel_count: int, *, first_emphasis: str = "sedang",
                  cover: bool = False, spread: bool = False,
                  landscape: bool = False) -> str:
    """Layout id for a page holding `panel_count` panels.

    Deterministic: equal rows by default; when the first panel is the
    establishing frame (emphasis "besar") the hero variant with a large
    top row is picked instead. Counts above 6 (or 0) use the free layout.
    """
    if cover:
        return "T00"
    if spread:
        return "K00"
    if landscape and panel_count in (1, 2, 3):
        return {1: "Y00", 2: "Y01", 3: "Y02"}[panel_count]
    hero = first_emphasis == "besar"
    return {
        1: "T01",
        2: "T03" if hero else "T02",
        3: "T06" if hero else "T05",
        4: "T08" if hero else "T10",
        5: "T19" if hero else "T17",
        6: "T21",
    }.get(panel_count, "F00")


# ---------------------------------------------------------------------------
# Effect catalog (AI Manga Studio effect ids)
# ---------------------------------------------------------------------------

EFFECTS: dict[str, dict] = {
    "focus": {"id": "focus", "name": "Focus Lines", "category": "radial",
              "description": "Converging lines on the subject: shock, sudden realisation, attention."},
    "speed": {"id": "speed", "name": "Speed Lines", "category": "radial",
              "description": "Motion lines: running, fighting, impact, fast action."},
    "parallel": {"id": "parallel", "name": "Parallel Lines", "category": "parallel",
                 "description": "Even parallel lines: calm, steady, establishing."},
    "tone-dot": {"id": "tone-dot", "name": "Dot Tone", "category": "tone",
                 "description": "Screentone dots: quiet, sad, lonely mood."},
    "tone-line": {"id": "tone-line", "name": "Line Tone", "category": "tone",
                  "description": "Line screentone: neutral shading, the default."},
    "tone-cross": {"id": "tone-cross", "name": "Crosshatch", "category": "tone",
                   "description": "Dense cross-hatching: heavy, dark, threatening."},
    "tone-gray": {"id": "tone-gray", "name": "Gray Fill", "category": "tone",
                  "description": "Flat gray fill: gloom, rain, overcast mood."},
    "jealousy": {"id": "jealousy", "name": "Jealousy", "category": "stamp",
                 "description": "Jealousy stamp: envy, resentment."},
    "custom-1": {"id": "custom-1", "name": "Custom Effect 1", "category": "stamp",
                 "description": "Reserved custom stamp (never auto-chosen)."},
    "custom-2": {"id": "custom-2", "name": "Custom Effect 2", "category": "stamp",
                 "description": "Reserved custom stamp (never auto-chosen)."},
}

#: Keyword rules for choose_effect, checked in order. Each entry is
#: (effect id, keywords). Suddenness outranks action: a poster that
#: suddenly falls is a shock moment (focus), not a chase (speed).
#: Matching is per word-token (a keyword matches when it appears inside
#: a token, so "berlari" matches "lari" and "terjatuh" matches "jatuh");
#: the bare word "iri" is deliberately NOT a keyword — it appears inside
#: innocent words like "sendiri" and would misfire as jealousy. "gelap"
#: is likewise NOT a keyword: it usually describes an object ("celemek
#: yang gelap"), not a mood — darkness as a mood is "kegelapan".
_EFFECT_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("jealousy", ("cemburu", "cemburuan", "dengki")),
    ("focus", ("tiba-tiba", "mendadak", "terkejut", "kaget", "terperanjat", "tersentak")),
    ("speed", ("lari", "kejar", "pukul", "tabrak",
               "serang", "kabur", "lompat",
               "jatuh", "dorong", "tarik",
               "berkelahi", "ledak", "tembak", "tikam",
               "hantam", "tendang",
               "remuk", "bentrok", "kebut", "balap", "perkelahian")),
    ("focus", ("hening", "menatap", "sadar", "tersadar", "ketahuan",
               "terbongkar", "terungkap", "terdiam")),
    ("tone-cross", ("ancaman", "mengancam", "bahaya", "maut", "mati",
                    "takut", "ketakutan", "mencekam", "horor", "darah",
                    "membunuh", "kegelapan")),
    ("tone-gray", ("hujan", "gerimis", "mendung", "kelabu", "suram")),
    ("tone-dot", ("sedih", "sepi", "sunyi", "sendiri", "kesepian", "lelah",
                  "rindu", "menangis", "muram", "sendu", "duka")),
]

_TOKEN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

_EXPRESSION_EFFECTS: dict[str, str] = {
    "shocked": "focus", "surprised": "focus", "terkejut": "focus",
    "angry": "speed", "marah": "speed", "furious": "speed",
    "sad": "tone-dot", "sedih": "tone-dot", "lonely": "tone-dot",
    "fearful": "tone-cross", "takut": "tone-cross",
}


def choose_effect(frame, extra_text: str = "") -> str:
    """One effect id for a frame, from its scene text and expression.

    `frame` is an artist.Frame (or a dict with moment/action/expression/
    emphasis keys). `extra_text` is the panel's own dialogue text: for a
    beat frame that is the spoken line, which outranks the shot's action
    description — a sad line spoken during a chase is a sad panel, not a
    fast one. Deterministic: keyword rules first (in the order above),
    then the expression, then the default — "parallel" for the
    establishing frame, "tone-line" otherwise.
    """
    if isinstance(frame, dict):
        moment = str(frame.get("moment") or "")
        action = str(frame.get("action") or "")
        expression = str(frame.get("expression") or "")
        emphasis = str(frame.get("emphasis") or "sedang")
    else:
        moment = str(getattr(frame, "moment", "") or "")
        action = str(getattr(frame, "action", "") or "")
        expression = str(getattr(frame, "expression", "") or "")
        emphasis = str(getattr(frame, "emphasis", "") or "sedang")
    for source in (str(extra_text or ""), f"{moment} {action}"):
        tokens = _TOKEN.findall(source.lower())
        for effect_id, keywords in _EFFECT_RULES:
            if any(k in tok for tok in tokens for k in keywords):
                return effect_id
    by_expression = _EXPRESSION_EFFECTS.get(expression.lower())
    if by_expression:
        return by_expression
    if emphasis == "besar":
        return "parallel"
    return "tone-line"


# ---------------------------------------------------------------------------
# Bubble shape catalog (AI Manga Studio bubble/shape ids)
# ---------------------------------------------------------------------------

BUBBLE_SHAPES: dict[str, dict] = {
    "ellipse": {"id": "ellipse", "kind": "bubble", "name": "Ellipse", "use": "speech"},
    "cloud2": {"id": "cloud2", "kind": "bubble", "name": "Cloud", "use": "thought"},
    "oval2": {"id": "oval2", "kind": "bubble", "name": "Focus lines", "use": "emphasis"},
    "cloud2_flip": {"id": "cloud2_flip", "kind": "bubble", "name": "Cloud (flipped)", "use": "thought"},
    "burst1": {"id": "burst1", "kind": "bubble", "name": "Shout", "use": "shout"},
    "circle1": {"id": "circle1", "kind": "bubble", "name": "Circle", "use": "speech"},
    "rect1": {"id": "rect1", "kind": "bubble", "name": "Square", "use": "narration"},
    "jagged1": {"id": "jagged1", "kind": "bubble", "name": "Jagged", "use": "sfx"},
    "rect": {"id": "rect", "kind": "shape", "name": "Rectangle", "use": "graphic"},
    "triangle": {"id": "triangle", "kind": "shape", "name": "Triangle", "use": "graphic"},
    "circle": {"id": "circle", "kind": "shape", "name": "Circle", "use": "graphic"},
    "arrow": {"id": "arrow", "kind": "shape", "name": "Arrow", "use": "graphic"},
}

#: Dialogue kind -> bubble shape. "dialogue" is the room's speech kind;
#: "speech" is the composer's kind name for the same thing.
_BUBBLE_BY_KIND: dict[str, str] = {
    "narration": "rect1",
    "dialogue": "ellipse",
    "speech": "ellipse",
    "thought": "cloud2",
    "shout": "burst1",
    "sfx": "jagged1",
    "focus": "oval2",
}


def bubble_shape_for(kind: str) -> str:
    """Bubble shape id for a dialogue kind; unknown kinds get "ellipse"."""
    return _BUBBLE_BY_KIND.get(str(kind or "").lower(), "ellipse")


# ---------------------------------------------------------------------------
# Style presets (AI Manga Studio art style ids; stored as a plain string)
# ---------------------------------------------------------------------------

STYLE_PRESETS: list[str] = [
    "webtoon", "anime", "ethereal-anime", "soft-pastel-anime", "anime-rough",
    "90s-anime", "chibi", "watercolor", "gekiga", "bw-manga", "bw-manga-b",
    "shonen-shojo-mix", "dark-fantasy", "photoreal", "american-comic",
    "pop-art", "coloring",
]

DEFAULT_STYLE_PRESET = "webtoon"

#: One-line description of the default preset, used in drawing briefs.
_STYLE_DESCRIPTIONS: dict[str, str] = {
    "webtoon": "Modern full-color digital art typical of Korean webtoons with glossy and vibrant coloring.",
    "anime": "Vibrant Japanese anime style with sharp linework and cel shading.",
    "bw-manga": "Classic black & white manga with screentones and speed lines.",
    "gekiga": "Heavy dramatic gekiga style with bold brush strokes and deep shadows.",
    "dark-fantasy": "Gritty seinen manga style with dense cross-hatching, heavy ink, and highly detailed dark art.",
}


def style_description(preset: str) -> str:
    return _STYLE_DESCRIPTIONS.get(preset, f"Art style preset {preset!r}.")


# ---------------------------------------------------------------------------
# Planning layer — series -> episode + cast/locations/props/relationships/
# foreshadowings/setting notes. Read-only: the Bible is never modified.
# ---------------------------------------------------------------------------

#: "Lokasi kunci" lines in a Bible style block look like:
#:   1. **Gudang Ripan** — gudang bekas granggang bata, ...
_LOCATION_LINE = re.compile(r"^\s*\d+\.\s+\*\*(.+?)\*\*\s*[—–-]\s*(.+?)\s*$")
#: "Karakter: Ripan, Ahyar." lines inside outline chapter beats.
_BEAT_CAST_LINE = re.compile(r"Karakter:\s*([^\.]+)\.")


def _identity_text(identity: dict | None) -> str:
    identity = dict(identity or {})
    if "description" in identity and identity["description"]:
        return str(identity["description"]).strip()
    parts = [f"{k}: {v}" for k, v in identity.items() if v and k != "description"]
    return "; ".join(parts)


def _locations_from_style(style: str) -> list[dict]:
    """Key locations listed in the Bible style block ("Lokasi kunci").
    Source-tagged, because they are not Location rows."""
    out: list[dict] = []
    for i, line in enumerate(str(style or "").splitlines(), 1):
        m = _LOCATION_LINE.match(line)
        if not m:
            continue
        out.append({"code": f"LOC_BIBLE_{len(out) + 1:02d}", "name": m.group(1).strip(),
                    "description": m.group(2).strip(), "source": "bible-style"})
    return out


def _setting_notes(bible_lore: str, world_rules: list, style: str) -> list[str]:
    notes = [str(r) for r in (world_rules or []) if str(r).strip()]
    # The style block opens with the time & place paragraph (before the
    # "Lokasi kunci" section); keep it as the setting note.
    head = str(style or "").split("**Lokasi kunci:**")[0].strip()
    if head:
        notes.append(head)
    return notes


def _relationships_from_arcs(arcs: list[dict], max_pairs: int = 10) -> list[dict]:
    """Character pairs that appear together in outline chapter beats.

    The stored chapter `characters` lists are empty; the beats carry a
    "Karakter: A, B." line instead, which is what is parsed here.
    """
    counts: dict[tuple[str, str], list[int]] = {}
    for arc in arcs:
        for ch in arc.get("chapters") or []:
            names: list[str] = []
            for beat in ch.get("beats") or []:
                m = _BEAT_CAST_LINE.search(str(beat))
                if m:
                    names = [n.strip() for n in m.group(1).split(",") if n.strip()]
                    break
            seen = sorted(set(names))
            for i in range(len(seen)):
                for j in range(i + 1, len(seen)):
                    counts.setdefault((seen[i], seen[j]), []).append(int(ch.get("number") or 0))
    out = []
    for (a, b), chapters in sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        out.append({"a": a, "b": b, "chapters": sorted(set(chapters)),
                    "note": f"Tampil bersama di Bab {', '.join(str(n) for n in sorted(set(chapters)))}."})
        if len(out) >= max_pairs:
            break
    return out


def _foreshadowings_from_arcs(arcs: list[dict], episode_number: int | None,
                              max_items: int = 3) -> list[dict]:
    """Later chapters in the same arc as the episode: title + goal as the
    planted hint. Nothing is invented — only stored outline text is used."""
    if episode_number is None:
        return []
    for arc in arcs:
        numbers = [int(c.get("number") or 0) for c in arc.get("chapters") or []]
        if episode_number not in numbers:
            continue
        out = []
        for ch in arc.get("chapters") or []:
            n = int(ch.get("number") or 0)
            if n <= episode_number:
                continue
            out.append({"chapter": n, "title": str(ch.get("title") or ""),
                        "hint": str(ch.get("goal") or "")[:200]})
            if len(out) >= max_items:
                break
        return out
    return []


def build_planning(*, series: dict, episode: dict, characters: list[dict],
                   locations: list[dict], world_rules: list, setting_notes: list,
                   relationships: list | None = None, foreshadowings: list | None = None,
                   volume: dict | None = None, source: str = "story_bible",
                   style_preset: str = DEFAULT_STYLE_PRESET) -> dict:
    """Assemble the planning document from its parts (all plain data)."""
    if style_preset not in STYLE_PRESETS:
        raise ValueError(f"unknown style preset: {style_preset!r}")
    return {
        "series": {"slug": series.get("slug", ""), "title": series.get("title", ""),
                   "genre": series.get("genre", ""), "style_preset": style_preset},
        "episode": {"number": episode.get("number"), "title": episode.get("title", ""),
                    "synopsis": episode.get("synopsis", "")},
        "characters": characters,
        "locations": locations,
        # Props are not stored anywhere in the Bible schema; the list stays
        # honestly empty instead of inventing props from prose.
        "props": [],
        "relationships": list(relationships or []),
        "foreshadowings": list(foreshadowings or []),
        "setting_notes": list(setting_notes or []),
        "world_rules": [str(r) for r in (world_rules or [])],
        "volume": volume,
        "source": source,
        "notes": ("Props are not stored in the Story Bible schema, so the "
                  "props list is empty by design — add props to the Bible "
                  "first if a later step needs them."),
    }


def plan_from_cast(cast_dicts: list[dict], loc_dicts: list[dict], *,
                   episode_number: int | None = None, title: str = "",
                   synopsis: str = "", genre: str = "",
                   style_preset: str = DEFAULT_STYLE_PRESET,
                   source: str = "episode_text") -> dict:
    """Planning from a transient cast (the bridge's _extract_cast output):
    characters + locations as named in the episode text itself."""
    characters = [{"code": c.get("code", ""), "name": c.get("name", ""),
                   "description": _identity_text(c.get("identity")),
                   "role": "", "source": source}
                  for c in cast_dicts]
    locations = [{"code": x.get("code", ""), "name": x.get("name", ""),
                  "description": str(x.get("description") or ""), "source": source}
                 for x in loc_dicts]
    return build_planning(
        series={"slug": "", "title": "", "genre": genre},
        episode={"number": episode_number, "title": title, "synopsis": synopsis},
        characters=characters, locations=locations, world_rules=[],
        setting_notes=[], source=source, style_preset=style_preset)


def plan_from_project(factory, project_slug: str, episode_number: int | None = None,
                      episode_title: str = "", episode_synopsis: str = "",
                      style_preset: str = DEFAULT_STYLE_PRESET,
                      extra_characters: list[dict] | None = None,
                      extra_locations: list[dict] | None = None) -> dict:
    """Planning from a stored project: the full Story Bible + cast +
    locations + arcs. Read-only — nothing in the DB is written.

    `extra_characters` / `extra_locations` are episode-level entries
    (e.g. the bridge's _extract_cast output): anyone named in the episode
    who is NOT in the Bible is appended with source "episode_text" instead
    of being dropped — the Bible stays canonical, the episode stays
    complete. Matching is by name (case-insensitive)."""
    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == project_slug))
        if project is None:
            raise ValueError(f"unknown project '{project_slug}'")
        bible = s.scalar(select(StoryBible).where(StoryBible.project_id == project.id))
        lore = bible.lore if bible else ""
        rules = list(bible.world_rules) if bible and bible.world_rules else []
        style = bible.style if bible else ""
        characters = [{"code": c.code, "name": c.name,
                       "description": _identity_text(c.identity),
                       "role": "", "source": "story_bible"}
                      for c in s.scalars(select(Character).where(
                          Character.project_id == project.id).order_by(Character.id))]
        locations = [{"code": x.code, "name": x.name,
                      "description": x.description or "", "source": "story_bible"}
                     for x in s.scalars(select(Location).where(
                         Location.project_id == project.id).order_by(Location.id))]
        if not locations:
            locations = _locations_from_style(style)
        arcs = [{"arc_number": a.arc_number, "title": a.title,
                 "chapters": list(a.chapters or [])}
                for a in s.scalars(select(ArcOutline).where(
                    ArcOutline.project_id == project.id).order_by(ArcOutline.arc_number))]
    # Episode-level extras (not in the Bible) are appended, never merged
    # over a Bible entry: the Bible stays canonical.
    known_names = {c["name"].casefold() for c in characters}
    for c in extra_characters or []:
        name = str(c.get("name") or "").strip()
        if not name or name.casefold() in known_names:
            continue
        known_names.add(name.casefold())
        characters.append({"code": str(c.get("code") or ""), "name": name,
                           "description": _identity_text(c.get("identity")),
                           "role": "", "source": "episode_text"})
    known_loc_names = {x["name"].casefold() for x in locations}
    for x in extra_locations or []:
        name = str(x.get("name") or "").strip()
        if not name or name.casefold() in known_loc_names:
            continue
        known_loc_names.add(name.casefold())
        locations.append({"code": str(x.get("code") or ""), "name": name,
                          "description": str(x.get("description") or ""),
                          "source": "episode_text"})
    volume = volume_for_episode(arcs, episode_number) if episode_number is not None else None
    return build_planning(
        series={"slug": project.slug, "title": project.name, "genre": project.genre},
        episode={"number": episode_number, "title": episode_title, "synopsis": episode_synopsis},
        characters=characters, locations=locations, world_rules=rules,
        setting_notes=_setting_notes(lore, rules, style),
        relationships=_relationships_from_arcs(arcs),
        foreshadowings=_foreshadowings_from_arcs(arcs, episode_number),
        volume=volume, source="story_bible", style_preset=style_preset)


# ---------------------------------------------------------------------------
# Volume — episodes joined per story arc
# ---------------------------------------------------------------------------

def volume_for_episode(arcs: list[dict], episode_number: int | None) -> dict | None:
    """The arc (volume) containing an episode number, from stored outlines."""
    if episode_number is None:
        return None
    for arc in arcs:
        numbers = [int(c.get("number") or 0) for c in arc.get("chapters") or []]
        if episode_number in numbers:
            return {"volume_no": int(arc.get("arc_number") or 0),
                    "arc_number": int(arc.get("arc_number") or 0),
                    "arc_title": str(arc.get("title") or ""),
                    "episodes": sorted(numbers),
                    "chapter_range": [min(numbers), max(numbers)] if numbers else [],
                    "total_chapters": len(numbers)}
    return None


def build_volume(arcs: list[dict], arc_number: int, episode_numbers: list[int]) -> dict:
    """A volume record for one arc and the episodes it contains."""
    arc = next((a for a in arcs if int(a.get("arc_number") or 0) == arc_number), None)
    if arc is None:
        raise ValueError(f"unknown arc {arc_number}")
    numbers = [int(c.get("number") or 0) for c in arc.get("chapters") or []]
    contained = sorted(n for n in episode_numbers if n in numbers)
    return {"volume_no": arc_number, "arc_number": arc_number,
            "arc_title": str(arc.get("title") or ""),
            "episodes": contained,
            "chapter_range": [min(numbers), max(numbers)] if numbers else [],
            "total_chapters": len(numbers)}


# ---------------------------------------------------------------------------
# Panels — one artist.Frame becomes one composed panel
# ---------------------------------------------------------------------------

@dataclass
class _PanelOut:
    panel_no: int
    scene_no: int
    frame_no: int
    frame_total: int
    moment: str
    shot: str
    action: str
    characters: list[str]
    character_codes: list[str]
    location: str
    expression: str
    emphasis: str
    effect: str
    dialogue: list[dict]
    prompt: str
    image_status: str = "not_generated"

    def as_dict(self) -> dict:
        return {"panel_no": self.panel_no, "scene_no": self.scene_no,
                "frame_no": self.frame_no, "frame_total": self.frame_total,
                "moment": self.moment, "shot": self.shot, "action": self.action,
                "characters": list(self.characters),
                "character_codes": list(self.character_codes),
                "location": self.location, "expression": self.expression,
                "emphasis": self.emphasis, "effect": self.effect,
                "dialogue": [dict(d) for d in self.dialogue],
                "prompt": self.prompt, "image_status": self.image_status}


def compose_panels(batches: list[artist_mod.SceneFrameBatch],
                   names: dict[str, str] | None = None) -> list[dict]:
    """Scene frame batches -> composed panels in reading order.

    Each panel carries scene + dialogue (with bubble shapes) + characters
    + location + one effect + the Agent 3 frame prompt. No image is
    generated: image_status stays "not_generated".
    """
    names = dict(names or {})
    panels: list[dict] = []
    panel_no = 0
    for batch in sorted(batches, key=lambda b: b.scene_no):
        for frame, prompt in zip(batch.frames, batch.prompts):
            panel_no += 1
            dialogue = []
            for i, line in enumerate(getattr(frame, "dialogue", None) or []):
                kind = str(line.get("kind", "dialogue"))
                dialogue.append({"key": f"p{panel_no}d{i + 1}",
                                 "speaker": str(line.get("speaker", "narrator")),
                                 "kind": kind, "text": str(line.get("text", "")),
                                 "bubble_shape": bubble_shape_for(kind)})
            panels.append(_PanelOut(
                panel_no=panel_no, scene_no=batch.scene_no,
                frame_no=frame.frame_no, frame_total=frame.frame_total,
                moment=frame.moment, shot=frame.shot, action=frame.action,
                characters=[names.get(c, c) for c in frame.characters],
                character_codes=list(frame.characters),
                location=frame.setting, expression=frame.expression,
                emphasis=frame.emphasis,
                effect=choose_effect(frame, " ".join(
                    str(d.get("text", "")) for d in dialogue)),
                dialogue=dialogue, prompt=prompt).as_dict())
    return panels


# ---------------------------------------------------------------------------
# Pages — group panels per scene, pick a layout, write the drawing brief
# ---------------------------------------------------------------------------

def _shorten(text: str, limit: int = 250) -> str:
    """Truncate a character description for a drawing brief, at a word
    boundary. The full description lives in the planning document; the
    brief only needs the visual core (usually first: age, build, face)."""
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + " …"


def build_page_brief(page: dict, planning: dict) -> str:
    """The drawing brief for one page (get_page_materials equivalent):
    layout + style + every character and location on the page by name +
    a per-panel moment/effect note. A drawing step (Flow, later, by hand)
    has everything it needs from this text alone."""
    layout = page["layout"]
    preset = page.get("style_preset", DEFAULT_STYLE_PRESET)
    chars_on_page: dict[str, str] = {}
    locations_on_page: list[str] = []
    for panel in page["panels"]:
        for code, name in zip(panel.get("character_codes", []), panel.get("characters", [])):
            # Match by code first (same cast), then by name: the bridge's
            # episode cast uses CHR_01-style codes while the Bible cast
            # uses its own codes — the name is what identifies a person.
            by_code = next((c for c in planning.get("characters", [])
                            if c.get("code") == code), None)
            by_name = next((c for c in planning.get("characters", [])
                            if c.get("name", "").casefold() == name.casefold()), None)
            found = by_code or by_name
            chars_on_page[name] = (found or {}).get("description", "") or ""
        loc = (panel.get("location") or "").strip()
        if loc and loc not in locations_on_page:
            locations_on_page.append(loc)
    lines = [
        f"Halaman {page['page_no']} — layout {layout['id']} ({layout['name']}, "
        f"{layout['panel_count']} panel).",
        f"Gaya: {preset} — {style_description(preset)}",
    ]
    if chars_on_page:
        lines.append("Karakter di halaman ini:")
        for name, desc in chars_on_page.items():
            lines.append(f"- {name}" + (f": {_shorten(desc)}" if desc else ""))
    else:
        lines.append("Karakter di halaman ini: tidak ada — halaman ini hanya latar.")
    if locations_on_page:
        lines.append("Lokasi: " + "; ".join(locations_on_page) + ".")
    else:
        lines.append("Lokasi: tidak disebutkan.")
    for panel in page["panels"]:
        eff = EFFECTS[panel["effect"]]
        lines.append(
            f"Panel {panel['panel_no']} (Adegan {panel['scene_no']}, frame "
            f"{panel['frame_no']}/{panel['frame_total']}): {panel['moment']} "
            f"Shot: {panel['shot']}. Efek: {eff['name']} ({eff['description']})")
    lines.append("Referensi: pertahankan wajah, warna rambut, dan ciri khas fisik "
                 "tiap karakter sesuai Bible — JANGAN diubah. JANGAN sertakan "
                 "teks/tulisan apa pun di dalam gambar; bubble dan narasi "
                 "ditempel belakangan sebagai layer terpisah.")
    return "\n".join(lines)


def compose_pages(panels: list[dict], planning: dict, *,
                  panels_per_page: int = 4,
                  style_preset: str = DEFAULT_STYLE_PRESET,
                  episode_title: str = "", include_cover: bool = True) -> list[dict]:
    """Panels -> composed pages.

    One scene never shares a page with another scene (a page holds panels
    from a single scene, like the room's _assemble_pages); a scene longer
    than `panels_per_page` flows onto consecutive pages. Page 1 is the
    cover (layout T00) when include_cover is set. Every page gets its
    layout, its bubbles + text blocks, and its drawing brief.
    """
    if panels_per_page < 1:
        raise ValueError("panels_per_page must be >= 1")
    grouped: dict[int, list[dict]] = {}
    for panel in panels:
        grouped.setdefault(panel["scene_no"], []).append(panel)

    pages: list[dict] = []
    page_no = 0
    if include_cover:
        page_no += 1
        cover_panel = {"panel_no": 0, "scene_no": panels[0]["scene_no"] if panels else 1,
                       "frame_no": 0, "frame_total": 0, "moment": episode_title or "Cover",
                       "shot": "cover art", "action": episode_title or "Cover",
                       "characters": [], "character_codes": [], "location": "",
                       "expression": "", "emphasis": "besar", "effect": "parallel",
                       "dialogue": [], "prompt": "", "image_status": "not_generated",
                       "kind": "cover"}
        cover = {"page_no": page_no, "layout_id": "T00", "layout": get_layout("T00"),
                 "panels": [cover_panel], "bubbles": [],
                 "text_blocks": [{"panel_no": 0, "kind": "title",
                                  "text": episode_title or "Cover"}],
                 "style_preset": style_preset}
        cover["brief"] = build_page_brief(cover, planning)
        pages.append(cover)

    for scene_no in sorted(grouped):
        scene_panels = grouped[scene_no]
        for start in range(0, len(scene_panels), panels_per_page):
            chunk = scene_panels[start:start + panels_per_page]
            page_no += 1
            layout_id = choose_layout(len(chunk), first_emphasis=chunk[0].get("emphasis", "sedang"))
            bubbles, text_blocks = [], []
            for panel in chunk:
                for line in panel["dialogue"]:
                    bubbles.append({"panel_no": panel["panel_no"], "key": line["key"],
                                    "kind": line["kind"], "text": line["text"],
                                    "speaker": line["speaker"],
                                    "shape": line["bubble_shape"], "tail": None})
                    if line["kind"] == "narration":
                        text_blocks.append({"panel_no": panel["panel_no"], "kind": "narration",
                                            "text": line["text"]})
            page = {"page_no": page_no, "layout_id": layout_id,
                    "layout": get_layout(layout_id), "panels": chunk,
                    "bubbles": bubbles, "text_blocks": text_blocks,
                    "style_preset": style_preset}
            page["brief"] = build_page_brief(page, planning)
            pages.append(page)
    return pages


def compose_episode(batches: list[artist_mod.SceneFrameBatch], planning: dict, *,
                    panels_per_page: int = 4,
                    style_preset: str = DEFAULT_STYLE_PRESET,
                    episode_title: str = "", include_cover: bool = True,
                    names: dict[str, str] | None = None) -> dict:
    """Scene frame batches + planning -> the full composed episode:
    planning + pages (each with layout, panels, bubbles, text blocks and
    its drawing brief) + the volume the episode belongs to (from planning).
    """
    panels = compose_panels(batches, names)
    pages = compose_pages(panels, planning, panels_per_page=panels_per_page,
                          style_preset=style_preset, episode_title=episode_title,
                          include_cover=include_cover)
    return {"planning": planning, "pages": pages,
            "briefs": [p["brief"] for p in pages],
            "total_panels": len(panels), "total_pages": len(pages),
            "style_preset": style_preset,
            "volume": planning.get("volume")}
