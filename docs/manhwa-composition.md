# Manhwa studio composition — design note

**Status:** implemented 1 Dec 2026 (module `novelos/rooms/manhwa/studio.py` +
`artist.Frame.dialogue` + `bridge.manhwa_frame_prompts` extension).
**Demo:** `out/manhwa-dimensi-bab1-composed.json` (DIMENSI Bab 1, read back
and verified by `demo-manhwa-dimensi-bab1.py`).

## What this is

The composition model of AI Manga Studio, re-implemented as NovelOS's own
deterministic code. The catalog ids and the composition shape are the
interface (read from the service's own tool catalog); the selection rules
and all the code are ours. No service call, no image generation, no
Bible writes anywhere in this layer.

## The mapping (planning → pages → panels → brief → volume)

| AI Manga Studio | NovelOS (`studio.py`) |
|---|---|
| Planning: series → episodes (title, synopsis, plot, script) + characters, locations, props, relationships, foreshadowings, setting notes | `plan_from_project()` reads Project + StoryBible + Character + Location + ArcOutline rows (read-only); `plan_from_cast()` builds the same shape from the bridge's transient episode cast. Props stay honestly empty — the Bible schema stores no props. |
| Episode → work: pages | `compose_episode()` — one scene never shares a page with another scene (same rule as the room's `_assemble_pages`); a scene longer than `panels_per_page` (default 4) flows onto consecutive pages. Page 1 is the cover (T00). |
| Layout per page | `LAYOUTS` — the full catalog: T00–T21, K00, Y00–Y03, F00 (28 ids). `choose_layout()` picks equal rows by default, the hero variant (large top row) when the first panel is the establishing frame (emphasis "besar"). |
| Panel: scene, dialogue, characters, location, ONE effect | `compose_panels()` — one `artist.Frame` becomes one panel. Effect from `choose_effect()`: keyword rules on the scene text (suddenness → focus, action verbs → speed, dark → crosshatch, rain → gray fill, sad/quiet → dot tone), then the expression, then the default (parallel for establishing frames, line tone otherwise). A beat frame's own spoken line outranks the shot's action description. Two keyword traps found on the real Bab 1 run and fixed: bare "iri" misfires inside "sendiri" (dropped), and "gelap" misfires on objects ("celemek yang gelap") — darkness as a mood is "kegelapan". |
| Drawing brief per page (`get_page_materials`) | `build_page_brief()` — layout + style preset + every character and location on the page by name + a per-panel moment/effect note + the consistency reminder (keep faces/hair per Bible, no text inside the image). Character descriptions are shortened to ~250 chars in the brief (the full sheet lives in the planning document). |
| Page assembly: layout + panels + bubbles + text blocks | Page record: `layout` + `panels` + `bubbles` (shape per dialogue kind: narration → rect1/square, speech → ellipse, thought → cloud2, shout → burst1, sfx → jagged1) + `text_blocks` (narration lines) + `brief`. Lettering stays data, separate from any image — same rule as `composer.py`. |
| Volume | `volume_for_episode()` / `build_volume()` — one volume per stored arc (DIMENSI: Arc I ch 1–18, Arc II ch 19–40, Arc III ch 41–60, read from `arc_outlines`, never invented). |
| Style preset | `STYLE_PRESETS` (17 ids, default `webtoon` for DIMENSI), stored as a plain string. |

## Dialogue ownership (why a line is never shown twice)

`artist.Frame` gained a `dialogue` field. In `split_scene_into_frames`:

- a **shot frame** carries only the sfx lines (sound effects belong on the
  action image);
- a **beat frame** carries exactly its own spoken/narration line.

So every script line appears exactly once across the composed panels —
the demo verifies this by comparing the composed dialogue against the
script lines. A shot panel with no sfx has an empty dialogue list, which
is correct: it is a silent action panel, not a missing line.

## Bridge change (`manhwa_frame_prompts`)

Backwards-compatible and additive only. The old keys (`scenes`,
`total_scenes`, `total_frames`, `request_id`, …) are unchanged; the result
gains `planning`, `pages`, `briefs`, `total_panels`, `total_pages`,
`style_preset`, `volume`. Two new optional payload fields:

- `project_slug` — when given, planning comes from the stored Bible
  (`plan_from_project`, with the episode cast merged in as extras for
  anyone named in the episode who is not in the Bible); when the project
  is unknown, it falls back to episode-level planning and logs a warning.
- `episode_number` — used for the volume lookup and foreshadowings.

Without either field the command behaves exactly as before, plus the
composed pages from the episode cast.

## What is intentionally NOT built

- **No image generation.** Every panel's `image_status` is
  `"not_generated"`. The drawing briefs are the handoff to a later
  drawing step (Flow, by hand, or the AI Manga Studio app).
- **No AI Manga Studio connector calls.** The account's 7 free
  generations are never spent by this layer.
- **No Bible writes.** Planning only reads the Bible. Characters named
  in an episode but missing from the Bible (e.g. Mak Iyem in Bab 1) are
  carried as `source: "episode_text"` extras — they are never written
  into the Bible, and canon changes still need Tuan's approval via
  CanonProposal.
- **No new DB schema.** The composed output is JSON (mirror doc /
  `out/*.json`); nothing is persisted to the episodes/panels tables.
- **No location invention.** DIMENSI has zero Location rows (the
  locations live only in the Bible lore). Locations are taken from the
  Bible style block's "Lokasi kunci" list (source-tagged `bible-style`)
  plus the episode's own extracted locations. The empty `locations`
  table is a known gap, not something this layer papers over.
- **No layout geometry rendering yet.** `LAYOUTS` rows carry a `rows`
  grid for the row-based layouts (mappable to `composer.gen_rows`);
  `tall-side` / `spread` / `free` geometries are recorded but have no
  renderer — the existing `composer.py` templates already cover the
  actual image assembly path.

## Verification

- `tests/rooms/manhwa/test_studio_composition.py`: layout selection,
  effect choice, brief completeness, bubble shapes, volume grouping,
  end-to-end composition, Frame dialogue ownership, bridge key compat.
- `pytest tests/rooms/manhwa/ tests/rooms/novel/` — full suites.
- Demo: `demo-manhwa-dimensi-bab1.py` runs the real Bab 1 draft through
  cast extraction + Agent 1 script (2 Lebrel calls — the only paid calls
  in this build; per-call cost is not measurable because the Lebrel
  adapter discards the usage field, a known worker gap) and verifies the
  saved JSON by reading it back.
