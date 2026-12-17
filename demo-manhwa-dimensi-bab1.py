"""Demo: compose DIMENSI Bab 1 into studio-composed manhwa pages.

Reads the Bab 1 draft from the DB, runs the same steps as the
`manhwa_frame_prompts` mailbox command (cast extraction + Agent 1 script
via the real text provider, then Agent 3 frame prompts, all pure code
after that), composes the episode with the studio composition layer
(planning from the DIMENSI Story Bible + pages + drawing briefs), and
writes the result to out/manhwa-dimensi-bab1-composed.json.

Deliberately does NOT go through bridge.manhwa_frame_prompts: that
function mirrors to Firebase and records a command row, and this demo
must not touch the live mailbox or write to the DB. It also generates
NO images and calls NO AI Manga Studio service.

Run: ./venv/bin/python demo-manhwa-dimensi-bab1.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import select

from novelos.autonom import bridge as bridge_mod
from novelos.db import Episode, Project, session_scope
from novelos.rooms.manhwa import studio as studio_mod
from novelos.rooms.manhwa.agents import artist as artist_mod
from novelos.rooms.manhwa.agents import writer as writer_mod
from novelos.studio import build

OUT_PATH = Path(__file__).resolve().parent / "out" / "manhwa-dimensi-bab1-composed.json"


def main() -> int:
    pipeline = build()
    factory = pipeline.factory
    provider = pipeline.text

    with session_scope(factory) as s:
        project = s.scalar(select(Project).where(Project.slug == "dimensi"))
        episode = s.scalar(select(Episode).where(
            Episode.project_id == project.id, Episode.number == 1))
        episode_text = (episode.script or {}).get("text", "")
        title = "Minyak jelantah"
    if not episode_text:
        print("Bab 1 has no stored draft text — nothing to compose.")
        return 1
    print(f"Bab 1 draft: {len(episode_text)} chars")

    # Same two LLM steps as the bridge (cast extraction + Agent 1 script).
    cast_dicts, loc_dicts = bridge_mod._extract_cast(provider, episode_text)
    print(f"cast: {len(cast_dicts)} characters, {len(loc_dicts)} locations")
    bible = {"genre": "", "lore": "", "rules": [], "timeline": [],
             "style": artist_mod.WEBTOON_STYLE}
    script = writer_mod.write_script(provider, episode_text, bible, cast_dicts, loc_dicts)
    print(f"script: {len(script.scenes)} scenes")

    panels = bridge_mod._script_to_panels(script)
    cast_by_code = {c["code"]: bridge_mod._transient_character(c) for c in cast_dicts}
    locs = {x["code"]: bridge_mod._transient_location(x) for x in loc_dicts}
    batches = artist_mod.scene_frame_batches(
        artist_mod.WEBTOON_STYLE, panels, cast_by_code, locs, s=None)
    total_frames = sum(len(b.frames) for b in batches)
    print(f"frames: {total_frames} across {len(batches)} scenes")

    summaries = {i + 1: sc.summary for i, sc in enumerate(script.scenes)}
    synopsis = " ".join(summaries.get(n, "") for n in sorted(summaries)[:2])[:500]
    planning = studio_mod.plan_from_project(
        factory, "dimensi", 1, title, synopsis,
        extra_characters=cast_dicts, extra_locations=loc_dicts)
    names = {c["code"]: c["name"] for c in cast_dicts}
    composed = studio_mod.compose_episode(
        batches, planning, episode_title=f"DIMENSI Bab 1 — {title}", names=names)
    print(f"composed: {composed['total_panels']} panels, {composed['total_pages']} pages")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(
        {"request": "demo-manhwa-dimensi-bab1", "episode": 1, "title": title,
         "total_scenes": len(batches), "total_frames": total_frames,
         **composed}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT_PATH}")

    # ---- verify by reading the file back (not the in-memory object) ----
    data = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    problems: list[str] = []
    layouts_used: dict[str, int] = {}
    effects_used: dict[str, int] = {}
    dialogue_seen: list[tuple[str, str, str]] = []
    for page in data["pages"]:
        if page["layout_id"] not in studio_mod.LAYOUTS:
            problems.append(f"page {page['page_no']}: unknown layout {page['layout_id']!r}")
        layouts_used[page["layout_id"]] = layouts_used.get(page["layout_id"], 0) + 1
        if not (page.get("brief") or "").strip():
            problems.append(f"page {page['page_no']}: empty drawing brief")
        if page["page_no"] == 1:
            if title not in page["brief"]:
                problems.append("cover brief does not mention the episode title")
            continue
        if not page["panels"]:
            problems.append(f"page {page['page_no']}: no panels")
        # A brief must name the page's characters and locations — when the
        # page has any. (A page with no characters honestly says so.)
        has_chars = any(p.get("characters") for p in page["panels"])
        has_locs = any((p.get("location") or "").strip() for p in page["panels"])
        brief_names = [c["name"] for c in data["planning"]["characters"]
                       if c["name"] in page["brief"]]
        if has_chars and not brief_names:
            problems.append(f"page {page['page_no']}: brief names no character")
        if has_locs and "Lokasi: tidak disebutkan." in page["brief"]:
            problems.append(f"page {page['page_no']}: brief names no location")
        for panel in page["panels"]:
            if panel["effect"] not in studio_mod.EFFECTS:
                problems.append(f"panel {panel['panel_no']}: unknown effect {panel['effect']!r}")
            effects_used[panel["effect"]] = effects_used.get(panel["effect"], 0) + 1
            for key in ("scene_no", "moment", "location", "prompt"):
                if not panel.get(key) and panel.get(key) != 0:
                    problems.append(f"panel {panel['panel_no']}: missing {key}")
            if not isinstance(panel.get("dialogue"), list):
                problems.append(f"panel {panel['panel_no']}: dialogue is not a list")
            if not isinstance(panel.get("characters"), list):
                problems.append(f"panel {panel['panel_no']}: characters is not a list")
            for line in panel["dialogue"]:
                dialogue_seen.append((line["speaker"], line["kind"], line["text"]))
                if line["bubble_shape"] not in studio_mod.BUBBLE_SHAPES:
                    problems.append(f"panel {panel['panel_no']}: unknown bubble shape "
                                    f"{line['bubble_shape']!r}")
    # No dialogue line lost or duplicated across the composed panels.
    script_lines = [(ln.get("speaker", ""), ln.get("kind", ""), ln.get("text", ""))
                    for p in panels for ln in (p.dialog or [])]
    if sorted(dialogue_seen) != sorted(script_lines):
        problems.append(
            f"dialogue mismatch: script has {len(script_lines)} lines, "
            f"composed panels carry {len(dialogue_seen)} "
            f"(lost/duplicated lines: "
            f"{sorted(set(script_lines) - set(dialogue_seen))[:3]})")
    print(f"layouts used: {layouts_used}")
    print(f"effects used: {effects_used}")
    print(f"dialogue lines: {len(dialogue_seen)} (script: {len(script_lines)})")
    if problems:
        print("VERIFICATION FAILED:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("VERIFICATION PASSED: every page has a catalog layout + brief naming "
          "its characters and location; every panel has scene + dialogue + "
          "characters + location + effect; no dialogue line lost or duplicated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
