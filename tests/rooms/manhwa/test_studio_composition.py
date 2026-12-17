"""Tests for the studio composition module (novelos/rooms/manhwa/studio.py):
layout/effect/bubble/style catalogs, planning (episode cast + real Story
Bible), volumes, panel/page composition, the artist.Frame dialogue split,
and the bridge backwards-compat keys for manhwa_frame_prompts.

Pure deterministic code except plan_from_project (reads the real DB
read-only) and the bridge test (tmp DB + fake text provider + fake
Firestore mirror — nothing touches the network)."""

import pytest

from novelos.autonom import bridge as bridge_mod
from novelos.autonom.mailbox import Mailbox
from novelos.config import load_settings
from novelos.db import (
    Character,
    Location,
    Panel,
    init_db,
    make_engine,
    session_factory,
)
from novelos.rooms.manhwa import studio
from novelos.rooms.manhwa.agents import artist
from tests.fakes import FakeText

# ---------------------------------------------------------------------------
# Shared helpers (same _char/_loc/_panel pattern as test_frame_prompts.py)
# ---------------------------------------------------------------------------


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


def _cast_dicts():
    return [{"code": "CHR_KAEL_001", "name": "Kael",
             "identity": {"description": "Pendekar berambut hitam, mata merah."}}]


def _loc_dicts():
    return [{"code": "LOC_RUINED_KEEP", "name": "Benteng Reruntuhan",
             "description": "Reruntuhan batu kuno."}]


def _planning(**overrides):
    kw = {"episode_number": 1, "title": "Uji", "synopsis": "Kael di benteng.",
          "genre": "fantasi"}
    kw.update(overrides)
    return studio.plan_from_cast(_cast_dicts(), _loc_dicts(), **kw)


def _arcs():
    """Synthetic arcs: arc 1 ch 1-18, arc 2 ch 19-40, arc 3 ch 41-60."""
    return [
        {"arc_number": 1, "title": "Arc Satu",
         "chapters": [{"number": n, "title": f"Bab {n}", "goal": f"Tujuan {n}",
                       "beats": []} for n in range(1, 19)]},
        {"arc_number": 2, "title": "Arc Dua",
         "chapters": [{"number": n, "title": f"Bab {n}", "goal": f"Tujuan {n}",
                       "beats": []} for n in range(19, 41)]},
        {"arc_number": 3, "title": "Arc Tiga",
         "chapters": [{"number": n, "title": f"Bab {n}", "goal": f"Tujuan {n}",
                       "beats": []} for n in range(41, 61)]},
    ]


def _two_scene_batches():
    """Scene 1: 5 frames (2 shots + 3 spoken beats); scene 2: 3 frames
    (1 shot + 2 spoken beats). 8 panels total."""
    cast_by_code = {"CHR_KAEL_001": _char()}
    locs = {"LOC_RUINED_KEEP": _loc()}
    scene1 = [
        _panel(0, dialog=[
            {"speaker": "narrator", "text": "Malam turun di benteng.", "kind": "narration", "emotion_tone": "calm"},
            {"speaker": "CHR_KAEL_001", "text": "Kita harus pergi.", "kind": "dialogue", "emotion_tone": "tense"},
            {"speaker": "narrator", "text": "DEG", "kind": "sfx", "emotion_tone": "tense"},
        ]),
        _panel(1, desc="Vorn muncul dari balik bayangan.", camera="medium shot", emotion="alert",
               dialog=[{"speaker": "CHR_KAEL_001", "text": "Kau terlambat.", "kind": "dialogue", "emotion_tone": "alert"}]),
    ]
    scene2 = [
        _panel(0, scene_no=2, desc="Fajar menyingsing di atas benteng.", camera="wide shot",
               emotion="calm", dialog=[
                   {"speaker": "narrator", "text": "Fajar menyingsing.", "kind": "narration", "emotion_tone": "calm"},
                   {"speaker": "CHR_KAEL_001", "text": "Aku tidak takut.", "kind": "dialogue", "emotion_tone": "defiant"},
               ]),
    ]
    batches = [
        artist.build_scene_frame_prompts("", scene1, cast_by_code, locs=locs),
        artist.build_scene_frame_prompts("", scene2, cast_by_code, locs=locs),
    ]
    return batches, {"CHR_KAEL_001": "Kael"}


# ---------------------------------------------------------------------------
# Layout catalog
# ---------------------------------------------------------------------------

EXPECTED_LAYOUT_IDS = (
    [f"T{i:02d}" for i in range(22)] + ["K00", "Y00", "Y01", "Y02", "Y03", "F00"]
)


def test_layouts_catalog_has_28_entries_with_required_fields():
    assert len(studio.LAYOUTS) == 28
    assert set(studio.LAYOUTS) == set(EXPECTED_LAYOUT_IDS)
    for layout_id, entry in studio.LAYOUTS.items():
        assert entry["id"] == layout_id
        for key in ("id", "name", "description", "panel_count",
                    "orientation", "geometry", "rows"):
            assert key in entry, f"{layout_id} missing {key}"
        assert entry["name"] and entry["description"]
    assert studio.LAYOUTS["T21"]["panel_count"] == 6
    assert studio.LAYOUTS["F00"]["panel_count"] == 0
    assert studio.LAYOUTS["K00"]["orientation"] == "spread"
    assert studio.LAYOUTS["Y00"]["orientation"] == "landscape"


def test_get_layout_returns_copy_and_rejects_unknown():
    layout = studio.get_layout("T05")
    assert layout["id"] == "T05" and layout["panel_count"] == 3
    layout["name"] = "DIUBAH"
    assert studio.LAYOUTS["T05"]["name"] != "DIUBAH"  # mutating the copy is safe
    with pytest.raises(ValueError, match="unknown layout"):
        studio.get_layout("T99")


def test_list_layout_ids():
    ids = studio.list_layout_ids()
    assert len(ids) == 28
    assert set(ids) == set(EXPECTED_LAYOUT_IDS)
    for wanted in ("T00", "T01", "K00", "Y00", "F00"):
        assert wanted in ids


@pytest.mark.parametrize("count,kwargs,expected", [
    (1, {}, "T01"),
    (2, {}, "T02"),
    (2, {"first_emphasis": "besar"}, "T03"),
    (3, {}, "T05"),
    (3, {"first_emphasis": "besar"}, "T06"),
    (4, {}, "T10"),
    (4, {"first_emphasis": "besar"}, "T08"),
    (5, {}, "T17"),
    (5, {"first_emphasis": "besar"}, "T19"),
    (6, {}, "T21"),
    (0, {}, "F00"),
    (7, {}, "F00"),
    (99, {}, "F00"),
    (3, {"cover": True}, "T00"),
    (1, {"cover": True}, "T00"),
    (2, {"spread": True}, "K00"),
    (2, {"spread": True, "landscape": True}, "K00"),
    (1, {"landscape": True}, "Y00"),
    (2, {"landscape": True}, "Y01"),
    (3, {"landscape": True}, "Y02"),
    (4, {"landscape": True}, "T10"),  # landscape only covers 1-3 panels
    (2, {"cover": True, "spread": True}, "T00"),  # cover wins over spread
])
def test_choose_layout(count, kwargs, expected):
    assert studio.choose_layout(count, **kwargs) == expected


# ---------------------------------------------------------------------------
# Effects
# ---------------------------------------------------------------------------

def test_effects_catalog_has_10_entries():
    assert len(studio.EFFECTS) == 10
    for wanted in ("focus", "speed", "parallel", "tone-dot", "tone-line",
                   "tone-cross", "tone-gray", "jealousy", "custom-1", "custom-2"):
        assert wanted in studio.EFFECTS


@pytest.mark.parametrize("moment,action,expression,emphasis,expected", [
    ("Ripan cemburu pada Ahyar", "", "", "sedang", "jealousy"),
    ("Dengki membakar dadanya", "", "", "sedang", "jealousy"),
    ("Tiba-tiba pintu terbuka", "", "", "sedang", "focus"),
    ("Mendadak ia sadar", "", "", "sedang", "focus"),
    ("Ia terkejut melihat itu", "", "", "sedang", "focus"),
    ("Kael berlari mengejar Vorn", "", "", "sedang", "speed"),
    ("Ia jatuh dari tangga", "", "", "sedang", "speed"),
    ("Pukul itu mendarat", "", "", "sedang", "speed"),
    ("Kael menatap Vorn", "", "", "sedang", "focus"),
    ("Hening menyelimuti ruangan", "", "", "sedang", "focus"),
    ("Suasana gelap dan mencekam", "", "", "sedang", "tone-cross"),
    ("Hujan turun deras", "", "", "sedang", "tone-gray"),
    ("Gerimis di luar jendela", "", "", "sedang", "tone-gray"),
    ("Ia merasa sedih", "", "", "sedang", "tone-dot"),
    ("Sepi di lorong itu", "", "", "sedang", "tone-dot"),
    ("", "", "shocked", "sedang", "focus"),
    ("", "", "angry", "sedang", "speed"),
    ("", "", "sad", "sedang", "tone-dot"),
    ("Pemandangan kota", "", "", "besar", "parallel"),
    ("Pemandangan kota", "", "", "sedang", "tone-line"),
    ("", "", "", "sedang", "tone-line"),
])
def test_choose_effect_rules(moment, action, expression, emphasis, expected):
    frame = {"moment": moment, "action": action,
             "expression": expression, "emphasis": emphasis}
    assert studio.choose_effect(frame) == expected


def test_choose_effect_suddenness_outranks_action():
    # A poster that suddenly falls is a shock moment (focus), not a chase.
    assert studio.choose_effect(
        {"moment": "Tiba-tiba ia jatuh dari tangga", "action": "",
         "expression": "", "emphasis": "sedang"}) == "focus"


def test_choose_effect_accepts_frame_object():
    frame = artist.Frame(scene_no=1, frame_no=1, frame_total=1,
                         moment="Kael berlari", shot="wide shot",
                         action="Kael berlari mengejar Vorn.",
                         characters=["CHR_KAEL_001"], expression="calm",
                         setting="Benteng.", emphasis="sedang")
    assert studio.choose_effect(frame) == "speed"


def test_choose_effect_sendiri_is_not_jealousy():
    """Regression: "sendiri" contains "iri" but must NOT yield jealousy."""
    assert studio.choose_effect(
        {"moment": "Rehan duduk sendiri di selnya", "action": "",
         "expression": "", "emphasis": "sedang"}) == "tone-dot"
    assert studio.choose_effect(
        {"moment": "Ia pulang sendiri", "action": "",
         "expression": "", "emphasis": "sedang"}) != "jealousy"


# ---------------------------------------------------------------------------
# Bubble shapes
# ---------------------------------------------------------------------------

def test_bubble_shapes_catalog_has_12_entries():
    assert len(studio.BUBBLE_SHAPES) == 12
    for wanted in ("ellipse", "cloud2", "oval2", "burst1", "rect1", "jagged1"):
        assert wanted in studio.BUBBLE_SHAPES


@pytest.mark.parametrize("kind,expected", [
    ("narration", "rect1"),
    ("dialogue", "ellipse"),
    ("speech", "ellipse"),
    ("thought", "cloud2"),
    ("shout", "burst1"),
    ("sfx", "jagged1"),
    ("focus", "oval2"),
    ("unknown-kind", "ellipse"),
    ("", "ellipse"),
])
def test_bubble_shape_for(kind, expected):
    assert studio.bubble_shape_for(kind) == expected


# ---------------------------------------------------------------------------
# Style presets
# ---------------------------------------------------------------------------

def test_style_presets():
    assert len(studio.STYLE_PRESETS) == 17
    assert studio.STYLE_PRESETS[0] == "webtoon"
    assert studio.DEFAULT_STYLE_PRESET == "webtoon"
    for wanted in ("anime", "bw-manga", "gekiga", "dark-fantasy", "chibi"):
        assert wanted in studio.STYLE_PRESETS


def test_style_description():
    assert "webtoon" in studio.style_description("webtoon").lower()
    assert "bw-manga" in studio.style_description("bw-manga").lower() or \
        "manga" in studio.style_description("bw-manga").lower()
    assert "nope" in studio.style_description("nope")


def test_build_planning_rejects_unknown_style_preset():
    with pytest.raises(ValueError, match="unknown style preset"):
        studio.build_planning(series={}, episode={}, characters=[], locations=[],
                              world_rules=[], setting_notes=[],
                              style_preset="tidak-ada")
    with pytest.raises(ValueError, match="unknown style preset"):
        studio.plan_from_cast([], [], style_preset="tidak-ada")


# ---------------------------------------------------------------------------
# Planning from a transient cast
# ---------------------------------------------------------------------------

def test_plan_from_cast_copies_cast_with_episode_text_source():
    planning = _planning()
    assert planning["source"] == "episode_text"
    assert planning["props"] == []
    assert planning["episode"] == {"number": 1, "title": "Uji",
                                   "synopsis": "Kael di benteng."}
    assert planning["series"]["genre"] == "fantasi"
    assert planning["characters"] == [
        {"code": "CHR_KAEL_001", "name": "Kael",
         "description": "Pendekar berambut hitam, mata merah.",
         "role": "", "source": "episode_text"}]
    assert planning["locations"] == [
        {"code": "LOC_RUINED_KEEP", "name": "Benteng Reruntuhan",
         "description": "Reruntuhan batu kuno.", "source": "episode_text"}]
    assert planning["world_rules"] == []
    assert planning["volume"] is None


# ---------------------------------------------------------------------------
# Planning from the real project (read-only DB)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def dimensi_factory():
    return session_factory(make_engine("sqlite:///data/novelos.db"))


def test_plan_from_project_dimensi_real_db(dimensi_factory):
    planning = studio.plan_from_project(
        dimensi_factory, "dimensi", 1, "Minyak jelantah", "Bab 1")
    assert planning["source"] == "story_bible"
    assert planning["series"]["slug"] == "dimensi"
    assert planning["episode"] == {"number": 1, "title": "Minyak jelantah",
                                   "synopsis": "Bab 1"}
    assert planning["props"] == []
    # Cast: 7 characters, first is Ripan.
    assert len(planning["characters"]) == 7
    assert planning["characters"][0]["name"] == "Ripan"
    assert all(c["source"] == "story_bible" for c in planning["characters"])
    # Locations parsed from the Bible style block ("Lokasi kunci").
    by_name = {x["name"]: x for x in planning["locations"]}
    assert "Pasar Sungsang" in by_name
    assert "Gudang Ripan" in by_name
    assert by_name["Pasar Sungsang"]["source"] == "bible-style"
    assert by_name["Gudang Ripan"]["source"] == "bible-style"
    # Volume: arc 1, 18 chapters total.
    assert planning["volume"]["arc_number"] == 1
    assert planning["volume"]["total_chapters"] == 18
    assert planning["volume"]["chapter_range"] == [1, 18]
    # Foreshadowings start at chapter 2; world rules + setting notes present.
    assert planning["foreshadowings"]
    assert planning["foreshadowings"][0]["chapter"] == 2
    assert planning["world_rules"]
    assert planning["setting_notes"]


def test_plan_from_project_extras_merging(dimensi_factory):
    planning = studio.plan_from_project(
        dimensi_factory, "dimensi", 1, "Minyak jelantah", "Bab 1",
        extra_characters=[
            {"code": "CHR_99", "name": "Mak Iyem",
             "identity": {"description": "penjual jelantah"}},
            # Ripan is already in the Bible: must NOT be duplicated.
            {"code": "CHR_XX", "name": "Ripan",
             "identity": {"description": "duplikat"}},
        ],
        extra_locations=[
            {"code": "LOC_99", "name": "Pasar Sungsang",
             "description": "duplikat lokasi"},
        ])
    names = [c["name"] for c in planning["characters"]]
    assert len(planning["characters"]) == 8
    assert names.count("Ripan") == 1
    mak_iyem = next(c for c in planning["characters"] if c["name"] == "Mak Iyem")
    assert mak_iyem["code"] == "CHR_99"
    assert mak_iyem["description"] == "penjual jelantah"
    assert mak_iyem["source"] == "episode_text"
    loc_names = [x["name"] for x in planning["locations"]]
    assert loc_names.count("Pasar Sungsang") == 1


def test_plan_from_project_unknown_slug_raises(dimensi_factory):
    with pytest.raises(ValueError, match="unknown project"):
        studio.plan_from_project(dimensi_factory, "tidak-ada-proyek", 1)


# ---------------------------------------------------------------------------
# Volume
# ---------------------------------------------------------------------------

def test_volume_for_episode_synthetic_arcs():
    arcs = _arcs()
    v1 = studio.volume_for_episode(arcs, 1)
    assert v1["arc_number"] == 1
    assert v1["total_chapters"] == 18
    assert v1["chapter_range"] == [1, 18]
    assert v1["episodes"] == list(range(1, 19))
    assert studio.volume_for_episode(arcs, 19)["arc_number"] == 2
    assert studio.volume_for_episode(arcs, 60)["arc_number"] == 3
    assert studio.volume_for_episode(arcs, 61) is None
    assert studio.volume_for_episode(arcs, None) is None


def test_build_volume():
    volume = studio.build_volume(_arcs(), 2, [19, 20, 41])
    assert volume["episodes"] == [19, 20]  # 41 belongs to arc 3, not arc 2
    assert volume["arc_number"] == 2
    assert volume["total_chapters"] == 22
    assert volume["chapter_range"] == [19, 40]
    with pytest.raises(ValueError, match="unknown arc"):
        studio.build_volume(_arcs(), 99, [1])


# ---------------------------------------------------------------------------
# Panels and pages
# ---------------------------------------------------------------------------

def test_compose_panels_carry_scene_dialogue_effect_and_prompt():
    batches, names = _two_scene_batches()
    panels = studio.compose_panels(batches, names)
    assert len(panels) == 8
    assert [p["panel_no"] for p in panels] == list(range(1, 9))
    for panel in panels:
        assert panel["scene_no"] in (1, 2)
        assert isinstance(panel["dialogue"], list)
        assert panel["characters"] == ["Kael"]
        assert panel["location"] == "Reruntuhan batu kuno."
        assert panel["effect"] in studio.EFFECTS
        assert panel["prompt"]  # fake prompt text from the batch
        assert panel["image_status"] == "not_generated"
        for line in panel["dialogue"]:
            assert line["bubble_shape"] == studio.bubble_shape_for(line["kind"])
            assert line["key"].startswith(f"p{panel['panel_no']}d")
    # The sfx line lives on the first (shot) panel only.
    sfx_panels = [p for p in panels
                  if any(d["kind"] == "sfx" for d in p["dialogue"])]
    assert len(sfx_panels) == 1
    assert sfx_panels[0]["panel_no"] == 1
    assert [d["text"] for d in sfx_panels[0]["dialogue"]] == ["DEG"]


def test_compose_episode_cover_present_and_absent():
    batches, names = _two_scene_batches()
    planning = _planning()
    with_cover = studio.compose_episode(
        batches, planning, episode_title="Uji", include_cover=True)
    assert with_cover["pages"][0]["layout_id"] == "T00"
    assert with_cover["pages"][0]["layout"]["id"] == "T00"
    assert with_cover["total_pages"] == len(with_cover["pages"]) == 4  # cover + 3
    assert with_cover["total_panels"] == 8
    assert len(with_cover["briefs"]) == with_cover["total_pages"]
    without_cover = studio.compose_episode(
        batches, planning, episode_title="Uji", include_cover=False)
    assert all(p["layout_id"] != "T00" for p in without_cover["pages"])
    assert without_cover["total_pages"] == 3  # scene 1 (5) -> 2 pages, scene 2 -> 1
    assert without_cover["total_panels"] == 8


def test_compose_episode_pages_never_mix_scenes():
    batches, names = _two_scene_batches()
    composed = studio.compose_episode(batches, _planning(), episode_title="Uji")
    for page in composed["pages"][1:]:  # skip the cover page
        scene_nos = {p["scene_no"] for p in page["panels"]}
        assert len(scene_nos) == 1, f"page {page['page_no']} mixes scenes {scene_nos}"


def test_compose_episode_panels_per_page_cap():
    batches, names = _two_scene_batches()
    composed = studio.compose_episode(
        batches, _planning(), episode_title="Uji", panels_per_page=2)
    content_pages = composed["pages"][1:]  # skip the cover page
    assert all(len(p["panels"]) <= 2 for p in content_pages)
    assert len(content_pages) == 5  # scene 1 (5 panels) -> 3 pages, scene 2 (3) -> 2
    assert composed["total_pages"] == 6
    assert composed["total_panels"] == 8


def test_compose_episode_page_layouts_and_briefs():
    batches, names = _two_scene_batches()
    composed = studio.compose_episode(batches, _planning(), episode_title="Uji")
    for page in composed["pages"]:
        assert page["layout_id"] in studio.LAYOUTS
        assert page["layout"]["id"] == page["layout_id"]
        assert page["brief"]
    # Non-cover pages: brief mentions a character name and a location
    # string actually present on that page.
    for page in composed["pages"][1:]:
        names_on_page = {n for p in page["panels"] for n in p["characters"]}
        locs_on_page = {p["location"] for p in page["panels"] if p["location"]}
        assert any(name in page["brief"] for name in names_on_page)
        assert any(loc in page["brief"] for loc in locs_on_page)
    # Layout follows panel count AND first-panel emphasis: the 4-panel
    # page opens with the establishing frame ("besar") so it gets the
    # hero variant T08, not the plain T10; same for the 3-panel page (T06).
    by_count = {len(p["panels"]): p["layout_id"]
                for p in composed["pages"][1:]}
    assert by_count[4] == "T08"
    assert by_count[3] == "T06"
    assert by_count[1] == "T01"


def test_compose_episode_volume_passes_through_from_planning():
    batches, names = _two_scene_batches()
    planning = _planning()
    planning["volume"] = studio.volume_for_episode(_arcs(), 1)
    composed = studio.compose_episode(batches, planning, episode_title="Uji")
    assert composed["volume"]["arc_number"] == 1
    assert composed["volume"]["total_chapters"] == 18


def test_compose_episode_style_preset_flows_into_pages_and_briefs():
    batches, names = _two_scene_batches()
    composed = studio.compose_episode(
        batches, _planning(), episode_title="Uji", style_preset="bw-manga")
    assert composed["style_preset"] == "bw-manga"
    assert all(p["style_preset"] == "bw-manga" for p in composed["pages"])
    assert all("bw-manga" in p["brief"] for p in composed["pages"])


def test_compose_pages_rejects_bad_panels_per_page():
    with pytest.raises(ValueError):
        studio.compose_pages([], _planning(), panels_per_page=0)


# ---------------------------------------------------------------------------
# artist.Frame dialogue split
# ---------------------------------------------------------------------------

def test_split_scene_into_frames_dialogue_goes_to_shot_and_beats():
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
    # Existing behaviour still holds: 2 shots + 3 spoken beats (sfx excluded).
    assert len(frames) == 5
    assert [f.frame_no for f in frames] == [1, 2, 3, 4, 5]
    assert all(f.frame_total == 5 for f in frames)
    assert frames[0].emphasis == "besar"
    assert all(f.emphasis == "sedang" for f in frames[1:])
    assert frames[2].expression == "tense"
    # New behaviour: the shot frame carries ONLY the sfx line.
    assert [d["text"] for d in frames[0].dialogue] == ["DEG"]
    assert all(d["kind"] == "sfx" for d in frames[0].dialogue)
    # Each beat frame carries exactly its own single line.
    assert [d["text"] for d in frames[1].dialogue] == ["Semuanya dimulai di sini."]
    assert [d["text"] for d in frames[2].dialogue] == ["Ini tidak seharusnya terjadi."]
    assert [d["text"] for d in frames[4].dialogue] == ["Kau terlambat."]
    assert all(len(f.dialogue) == 1 for f in (frames[1], frames[2], frames[4]))
    # Shot frames (frames[0] and frames[3]) carry only sfx lines — panel 1
    # has no sfx, so its shot frame carries none at all.
    assert all(d["kind"] == "sfx" for f in (frames[0], frames[3])
               for d in f.dialogue)
    assert frames[3].dialogue == []
    # No line text appears in two frames' dialogue (no duplication).
    all_texts = [d["text"] for f in frames for d in f.dialogue]
    assert len(all_texts) == len(set(all_texts)) == 4
    assert set(all_texts) == {"Semuanya dimulai di sini.",
                              "Ini tidak seharusnya terjadi.", "DEG",
                              "Kau terlambat."}


# ---------------------------------------------------------------------------
# Bridge backwards-compat (fully offline: tmp DB + fake text + fake mirror)
# ---------------------------------------------------------------------------

GAMBIT_TEXT = (
    "Rehan duduk sendirian di selnya di Lapas Sukamiskin. Pensil pemberian "
    "Santoso masih di tangannya. Di luar, Damar tersenyum dari balik jeruji "
    "lorong, seolah sudah tahu semua yang akan Rehan lakukan malam ini."
)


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
def _bridge_env(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVELOS_API_TOKEN", "test-token-studio")
    settings = load_settings({"NOVELOS_HOME": str(tmp_path),
                              "NOVELOS_API_TOKEN": "test-token-studio"})
    engine = make_engine(settings.database_url)
    init_db(engine)
    fake = _FakeMirror()
    monkeypatch.setattr(Mailbox, "_client_or_none", lambda self: fake)
    return {"settings": settings, "factory": session_factory(engine),
            "mirror": fake}


def test_bridge_manhwa_frame_prompts_keeps_old_keys_and_adds_new(_bridge_env):
    result = bridge_mod.manhwa_frame_prompts(
        _bridge_env["factory"], _bridge_env["settings"],
        {"episode_text": GAMBIT_TEXT, "judul": "Rumus Terakhir"},
        "uuid-studio-1", text=FakeText())
    # Old keys (backwards-compatible).
    for key in ("scenes", "total_scenes", "total_frames", "request_id"):
        assert key in result, f"missing old key {key}"
    assert result["total_scenes"] == 4
    assert result["total_frames"] == 21
    # New keys (studio composition).
    for key in ("planning", "pages", "briefs", "total_panels", "total_pages",
                "style_preset", "volume"):
        assert key in result, f"missing new key {key}"
    assert result["total_panels"] == result["total_frames"] == 21
    assert result["total_pages"] == len(result["pages"])
    assert result["style_preset"] == "webtoon"
    assert len(result["briefs"]) == result["total_pages"]
    assert result["planning"]["characters"]  # Gambit locked cast
    assert result["planning"]["source"] == "episode_text"
    # The mirrored doc carries the new keys too.
    doc = _bridge_env["mirror"].written["manhwa-uuid-studio-1"]
    assert doc["type"] == "manhwa_frame_prompts"
    assert doc["total_panels"] == 21
    assert doc["total_pages"] == result["total_pages"]
