# NovelOS v2 Build Log — manhwa → video pivot

**Date:** 23 Nov 2026 (WIB)
**Ordered by:** Tuan — "Langsung eksekusi saja"
**Source:** Gemini v2 files (schemas.py, pipeline.py, composition.py) + SYNC-NOTES.md, verified against the real v1 code before applying.
**Environment:** `~/workspace/novelos-v2/venv` (Python 3.12.3; pydantic, sqlalchemy, fastapi, PIL, pytest, edge-tts). Run tests with `./venv/bin/python -m pytest tests/ -q`. ffmpeg/ffprobe 8.1.2 installed; filters `zoompan`, `xfade`, `subtitles` available.

## 1. Files placed (Gemini v2, as-is)

- `novelos/models/schemas.py` — v2 schemas (Script/Scene/Shot, NarrationLine, ShotDirection, Storyboard, Verdict). Verified import OK, `aspect_ratio` defaults to `16:9`.
- `novelos/pipeline.py` — v2 9-step workflow (script → storyboard → narrative QA → TTS audio → render + QC → FFmpeg assembly → human gate → export). One bug found and fixed during testing, see §4.
- `novelos/engine/composition.py` — **MERGE, not replace**: all v1 PIL code kept (`WIDTH=800`, `Composition`, `draw_dialog`, `compose`) so the PNG/PDF export path and `test_units.py` still work, plus the v2 FFmpeg video assembler (`ShotClip`, `VideoComposition`, `build_srt`, `compose_video`). The two gaps Muse found in Gemini's v2 composition are fixed here (see §3).

## 2. Contract sync (per SYNC-NOTES.md)

- `novelos/agents/writer.py` — SYSTEM prompt requests JSON with `shots`/`lines` (kinds `narration`/`dialogue`/`sfx`, `emotion_tone` for TTS), "10 to 15 shots", lines under 400 chars; `check_semantics` iterates `scene.shots`, messages say "shot N".
- `novelos/agents/director.py` — rewritten: SYSTEM prompt requests `{"directions": [...]}`; `plan(text, shots)` returns `Storyboard` with `directions` (validates length, falls back to deterministic directions); `default_layout` replaced by `default_direction(camera)` (wide/establishing → `zoom_out`, close-up → `zoom_in`, else `zoom_in`; `min_duration_sec` 3.0; `subtitle_style` `bottom_box`; `transition` `cut`).
- `novelos/models/adapters.py`
  - `MockText._script` returns v2 shape (`shots` + `lines`; kinds mapped speech/thought → `dialogue`, narration → `narration`, sfx → `sfx`; `emotion_tone` from the beat).
  - `MockText._storyboard` returns `{"directions": [...]}` (camera → motion mapping).
  - NEW `TTSAdapter` — Microsoft Edge TTS (`edge-tts`, 100% free, no API key), `synthesize(text, voice_id) -> tuple[bytes, float]`; duration via ffprobe, fallback length estimate; lazy `edge_tts` import so the module survives without the package. **NOT verified live** (needs network to Microsoft's endpoint).
  - NEW `MockTTS` — offline deterministic: real silent MP3 rendered with ffmpeg (duration = max(1.0, len(text)/13.0) s), so the assembler decodes it exactly like real TTS.
  - NEW `_ffprobe_duration()` helper and `make_tts(settings)` (`mock` → MockTTS, `edge-tts` → TTSAdapter). Existing MockText/MockImage/Gemini/OpenRouter untouched.
  - One mock-data fix found by testing: beat 9 (extreme close-up) had empty `lines: []`, but v2 `ScriptShot.lines` requires `min_length=1` — gave it one `sfx` line (`DEG`) so the beat stays a silent visual beat while satisfying the schema.
- `novelos/engine/storage.py` — added `Storage.full_path(rel_path) -> Path` (same `_safe` traversal guard as read/write).
- `novelos/engine/publishing.py` — `export()` is dual-mode: `VideoComposition` → copies `.mp4` + `.srt` into the versioned export dir, manifest gains `video_sha256` + `total_duration_sec`; v1 `Composition` → unchanged PNG/PDF path.
- `novelos/agents/artist.py` — removed the `WIDTH` import from composition (kept as a module constant anyway); `panel_size()` now returns a video frame size (1280×720 / 720×1280); prompt wording "Vertical-scroll manhwa panel" → "Video frame for a narrated story video".
- `novelos/agents/reviewer.py` — `narrative_issues` handles v2 kinds: only `dialogue` lines are checked (speaker must be in cast and present in the shot); `narration`/`sfx` are skipped; messages say "shot N". CHECKLIST wording "manhwa panel" → "video frame".
- `novelos/config.py` — added `tts_provider` (default `mock`), `tts_voice` (default `id-ID-ArdiNeural`), `est_cost_tts` (default 0.0) + env `NOVELOS_TTS_PROVIDER` / `NOVELOS_TTS_VOICE` / `NOVELOS_EST_COST_TTS`.
- `novelos/studio.py` — `build()` now passes `make_tts(s)` to `Pipeline` (new `tts` argument).
- `novelos/cli.py` — new subcommand `edit-narration`; `edit-dialog` kept as a deprecated alias.
- `novelos/api.py` — new `PUT /shots/{pid}/narration` → `edit_narration`; `PUT /panels/{pid}/dialog` kept as a deprecated alias; `GET /episodes/{eid}/panels` unchanged (table is still `panels`).
- `novelos/db.py` — no schema change (Panel table fields are generic JSON, confirmed: `spec`/`dialog`/`layout` hold shots fine). Only the status comment updated (`voiced` step added).
- `pyproject.toml` / `.env.example` — `edge-tts` as optional dep (`tts = ["edge-tts>=6"]`); env vars documented.

## 3. The two composition.py gaps — FIXED (verified by tests)

a. **`transition` was stored but never used (all joins were hard cuts).** Now implemented for real:
   - `_timeline(clips)` computes effective start times + crossfade overlaps once, shared by `build_srt` and the assembler so subtitles and video agree.
   - `crossfade` → real `xfade` (transition=fade) + `acrossfade` join, re-encoded with the same codec parameters as the segments so later concat-copy joins keep working.
   - `fade_black` → `fade=t=in/out` (video) + `afade` (audio) baked into each segment; durations unchanged (fade length `min(0.5, dur/2)`).
   - `cut` → concat demuxer stream copy, as before.
b. **`motion == "ai_video"` silently fell back to `zoom_in`.** Now explicit: `_render_segment` records a warning (`"motion 'ai_video' is not implemented yet — falling back to zoom_in"`) and `_motion_filter` documents the same. No fake video is claimed.

## 4. Bug found by testing (Gemini's v2 pipeline.py)

`edit_narration` called `_step_audio` BEFORE checking `ep.status in ("awaiting_approval", "approved", "exported")` — but `_step_audio` sets `ep.status = "voiced"` when it generates audio, so the re-assemble branch never triggered and an approved episode got stuck at `voiced` with approval still set. Fixed in `novelos/pipeline.py`: the pre-edit state is captured in `was_past_gate` before `_step_audio` runs. Test `test_narration_edit_does_not_touch_art_and_cancels_approval` failed before the fix, passes after.

## 5. Test results

Baseline v1 (before the pivot): **21 passed**.

Final v2 run (23 Nov 2026, after all fixes):
```
26 passed, 1 warning in 226.98s (0:03:46)
```
(The 1 warning is a Starlette deprecation notice about `httpx` + `TestClient`; unrelated to the build.)

- `tests/test_pipeline.py` — updated to v2 contracts: `r["shots"]` (was `r["panels"]`), preview `previews/ep001.mp4`, export checks `video`/`srt`/`manifest` + MP4 `ftyp` magic + `total_duration_sec > 0`, `test_dialog_edit_...` renamed to `test_narration_edit_...` (uses `edit_narration`, kind `narration`), `BadWriter`/`Ghost` rewritten in v2 shape (shots/lines, `directions`, kind `dialogue`).
- `tests/test_api.py` — uses new route `PUT /shots/{pid}/narration` with kind `dialogue`, 500-char text → still 422 (max_length 400).
- `tests/test_units.py` — **unchanged** (v1 PIL composition kept working).
- `tests/test_video.py` — **NEW** (5 tests): SRT timing with crossfade overlap (3s + 4s − 0.5s = 6.5s; 2nd entry starts 00:00:02,500), `compose_video` produces a playable .mp4 (ffprobe duration > 0), crossfade shortens total duration (3+3 → 5.5s), fade_black keeps duration (3+3 → 6.0s), ai_video warns + falls back.
- Full mock produce takes ~43 s per episode (12 shots × 1280×720 zoompan @ 24fps, `veryfast` preset). Do not lower the resolution to make tests faster.

## 6. Mock end-to-end produce (CLI, verified live)

```
NOVELOS_HOME=/tmp/novelos-e2e
python -m novelos init            -> {"project": "sample-manhwa", ...}
python -m novelos new --project sample-manhwa "<premise>" -> {"episode_id": 1}
python -m novelos produce 1      -> status "awaiting_approval", shots 12, passed 12, failed 0,
                                    first_attempt_pass_rate 1.0, renders 12, qc_reports 12,
                                    estimated_cost_usd 0.0, seconds_this_run 42.57
ffprobe previews/ep001.mp4       -> duration=36.041016, size=825438 bytes (playable)
python -m novelos approve 1      -> {"approved": 1}
python -m novelos export 1       -> version 1, exports/ep001/v1/episode.mp4 (825438 B) +
                                    episode.srt + manifest.json (video_sha256, total_duration_sec 36.0)
ffprobe exports/ep001/v1/episode.mp4 -> duration=36.041016
```

Warnings on the exported video (by design, not errors): shots 5, 9, 10 use a silent audio track — they are sfx-only shots (no narration/dialogue text), so `_step_audio` leaves `audio_path` empty and the assembler substitutes silence. Their duration is `min_duration_sec` (3.0 s).

Human gate intact: `export` without `approve` raises `StateError`; `edit_narration` resets approval and re-assembles. BudgetGuard intact (budget test passes with the same 4-render / $0.40 math as v1; `est_cost_tts` is 0.0 on the free tier).

## 7. Remaining gaps (honest list)

1. **`ai_video` motion is a documented fallback, not real video.** A shot with `motion="ai_video"` renders as `zoom_in` with a warning. Real AI video clips (Veo/Kling/Wan) need a new render path — not implemented.
2. **Real TTS never tested live.** `TTSAdapter` (edge-tts) is installed and imports, but no live call to Microsoft's endpoint was made (network-dependent, untested here). `MockTTS` is what all tests and the sample run use. Voice selection per character reads `character.state["voice_id"]` — no character in the sample project sets one, so the default voice is used.
3. **Real image providers never tested live.** Gemini/OpenRouter adapters are still "not live-verified" (same as v1). All renders in tests use `MockImage` (gradient + noise).
4. **Character consistency still unproven.** Same as v1: reference images are placeholders; no proof the same character looks identical across shots.
5. **Transitions are implemented, but crossfade quality is unreviewed.** The xfade join is verified by duration math + ffprobe only; nobody has watched the output video end-to-end.
6. **Performance:** a 12-shot 720p episode takes ~43 s of FFmpeg rendering per produce run on this VM (no GPU). A 15-shot 9:16 episode will be slower. This is expected, not a bug.
7. **The exported MP4's subtitles are burned in** (`burn_subtitles=True` default) and the `.srt` is also exported; word-level highlight (`word_highlight` style) is accepted by the schema but rendered exactly like `bottom_box` (no per-word timing exists yet).

## 8. Zeno/Achilles run — first real episode (23 Nov ~20:56 WIB, proactive)

Tuan asked at 20:09 to try a Zeno/Achilles-paradox script. The first validation
failed only because v1 schemas were still in place (expected `panels`). After
the v2 build, the script was written fresh and run end-to-end.

- **Script:** `zeno-script.json` — "Zeno dan Achilles — Paradoks yang Tak
  Pernah Selesai", 3 scenes, 6 shots, Indonesian narration. Validates clean
  against v2 schemas (`Script.model_validate` OK).
- **Driver:** `run-zeno.py` — creates episode 1 in project `sample-manhwa`,
  injects the validated Script + Panel rows + per-shot layouts (motions
  zoom_in/pan_left/zoom_out/pan_right; transitions crossfade x4 + fade_black
  on shot 5 + cut on shot 6), then produce -> approve -> export.
- **Result:** produce `awaiting_approval`, 6 shots, 6 passed, 0 failed,
  first-attempt 1.0, cost $0.00, 49.56 s. Export v1: `episode.mp4` 1,324,711 B,
  45.95 s, h264 1280x720 + aac, no warnings. SRT timings respect the
  crossfade overlaps (e.g. shot 2 starts 0.5 s before shot 1 ends). Frames
  checked: subtitles burned in correctly, crossfade visible.
- **Narration audio:** NOT edge-tts. The pipeline's live TTS path was tested
  and is blocked in this VM (see below), so narration was made with Muse TTS
  (`/opt/hatch/bin/tts`, language id, voice Helio) — 6 clips, 5.28–12.41 s
  each, ~48 s total — and injected via the pipeline's own skip logic
  (`_step_audio` skips panels that already carry audio_path + duration_sec).
- **Visuals:** MockImage gradients ("MOCK PANEL refs=0" label visible) — real
  image providers still not live (same gap as v1). The video is a real
  pipeline product with a real voice; only the imagery is placeholder.

### edge-tts live test — why it fails in this VM (diagnosed 23 Nov 20:53)

1. Direct connection fails: local DNS returns a fake IP (198.18.4.253) for
   speech.platform.bing.com, so the TLS handshake gets WRONG_VERSION_NUMBER.
   Real IPs via Google DoH: 150.171.28.10 / 150.171.27.10.
2. With the egress proxy passed explicitly to `Communicate(proxy=...)`, the
   connection reaches Microsoft but TLS verification fails: edge-tts pins
   its SSL context to certifi's Mozilla bundle, which lacks the VM's egress
   CA (`hatch-egress-ca.crt`, in the system bundle
   `/run/hatch/egress-tls/ca-bundle.pem`). curl works because it uses the
   system bundle. /etc/hosts is read-only, so no DNS override is possible.
3. With proxy + system-CA context, TLS succeeds but Microsoft returns **403**
   on the WebSocket handshake (SkewAdjustmentError: no Date header). VM clock
   is correct (4 s off Google), so this is not clock skew — likely the
   egress IP / proxy is rejected by Microsoft's edge. No code fix in the
   adapter would change this; it is environmental.
4. Consequence: `TTSAdapter` (edge-tts) remains "not verified live" — it
   needs a network path to Microsoft that this VM does not have. On a normal
   network (Tuan's laptop, a VPS without this proxy) it should work
   unmodified. A future fix could pass the proxy + system CA bundle, but it
   would not clear the 403 here.

## 9. Zeno/Achilles run — REAL images (23 Nov ~22:42 WIB, on Tuan's order)

Tuan generated 6 frames with Gemini (from the per-frame prompts in
`~/workspace/your_files/zeno-achilles-prompt-per-frame.txt`) and asked Muse
to put them into the video. This run replaces the MockImage gradients with
those real frames; narration and script are unchanged from §8.

- **Frames:** `~/workspace/your_files/zeno-frames/frame-01.jpg` .. `frame-06.jpg`
  (JPEG 1376x768, 16:9, ~122–181 KB each). Mapping, file order = shot order:
  01 garis start Achilles + kura-kura; 02 kura-kura di depan, Achilles
  mengejar; 03 Achilles sprint mencapai titik awal kura-kura; 04 lintasan
  panjang, kura-kura foreground; 05 garis emas tak berujung; 06 garis finis,
  penonton bersorak. Note: frames 02 and 03 are both sprint scenes — the
  mapping above is the parent agent's read of the image contents; the driver
  uses file order as-is and never re-guesses.
- **Adapter:** NEW `novelos/models/file_image.py` — `FileImage` (name
  `file-image`), `generate(prompt, references, size)` returns
  `normalize_image(frame_bytes, size)` (cover + centre crop to 1280x720 PNG).
  Mapping is by shot description (the prompt embeds
  `Scene: {description}`, unique per shot), NOT by call order, so a pipeline
  retry for a panel can never serve the wrong frame; an unmatched prompt
  raises ProviderError instead of failing silently. `review()` returns None,
  like MockImage. No frozen code touched (schemas/pipeline/composition
  unchanged).
- **Driver:** NEW `run-zeno-real.py` (run-zeno.py untouched). Builds the
  Pipeline exactly like `studio.build()` but injects FileImage in place of
  `make_image(s)`; same DIRECTIONS (crossfade x4, fade_black shot 5, cut
  shot 6), same produce -> approve -> export flow.
- **Narration:** the /tmp/zeno-narration clips from §8 were wiped by a VM
  reset, so narration was RE-SYNTHESIZED with Muse TTS
  (`/opt/hatch/bin/tts`, language id, voice Helio — resolves to
  avocado_v2:MAI_03) into a permanent dir `zeno-narration-real/` (not /tmp):
  s01 7.97 s, s02 5.47 s, s03 8.04 s, s04 5.83 s, s05 7.44 s, s06 10.51 s
  (~45.26 s total). edge-tts was NOT retried — the §8 diagnosis still stands
  (environmental 403), so real-voice narration here is Muse TTS again, not
  edge-tts. No MockTTS fallback was needed.
- **Run incident (fixed, driver only):** first run of run-zeno-real.py
  crashed with `NameError: session_scope` (missing import) AFTER creating an
  empty episode 2 but BEFORE injecting panels. Fixed the import, re-ran; the
  second run created episode 3 and completed. Episode 2 stays in the DB as
  an empty row (no panels) — harmless, left as-is.
- **Result:** produce `awaiting_approval`, episode 3, 6 shots, 6 passed,
  0 failed, first-attempt 1.0, cost $0.00, 87.65 s. FileImage calls logged
  in order, exactly 6, no retries: shot 1 -> frame-01 ... shot 6 ->
  frame-06. Export v1: `episode.mp4` 4,535,604 B, 43.26 s, no warnings.
  Copied to permanent location:
  `~/workspace/your_files/zeno-achilles-ep001-real.mp4`
  (sha256 e2b0b0b4a81928173ba83034384c9600b938a36f737aa6ae3e3335afc6e094cf).
- **Verification (ffprobe + visual frame check):** h264 1280x720 @ 24 fps +
  aac, duration 43.46 s, playable. Frames extracted at t=2 s (shot 1) and
  t=40 s (shot 6) and inspected: real Gemini imagery (Achilles at the start
  line; Achilles crossing the finish rope, crowd cheering), subtitles burned
  in with the correct narration per shot, no "MOCK PANEL" label anywhere.
  SRT timings respect crossfade overlaps (shot 2 starts 0.5 s before shot 1
  ends). Manifest `total_duration_sec` 43.26, `video_sha256` present.
- **Remaining gaps (unchanged from §7, plus one new):** ai_video still
  fallback-only; edge-tts still not verified live; character consistency
  across frames is Gemini's, not the pipeline's (Achilles' face/kit visibly
  changes between frames — e.g. helmeted in frame-03 vs bare-headed in
  frame-01); crossfade quality still only verified by duration math +
  frame stills, not a full watch-through; the video is 16:9 (43 s) while
  the Shorts/TikTok format is 9:16 — a vertical cut is a separate step.

## 10. v1 manhwa episode run — vertical PNG + PDF (23 Nov ~22:52 WIB, on Tuan's order)

Tuan asked to run NovelOS v1 (the original manhwa path) to compare against
Google Flow. The pipeline underneath is now v2, so this is an honest hybrid,
not pure v1 — see the gaps below.

**What ran:** new driver `run-v1-episode.py` (run-zeno.py pattern). It calls the
real MockText writer for the sample project ("Regresi Sang Pedang", premise:
Kael wakes 3 years before the destruction), injects the script with
`aspect_ratio="9:16"` (a legitimate Script field, default 16:9) so renders
come out portrait 720x1280, creates the 12 panels, then runs the real
pipeline produce (storyboard, QA, MockTTS audio, render, assemble) -> approve.
The v1 export itself uses the untouched v1 code: PIL `compose()` (vertical
stack + dialog bubbles) and `publishing.export()` (episode.png + episode.pdf
+ manifest). No frozen file was modified.

**Result:** episode 4, 12 panels, 12 passed, 0 failed, first-attempt 1.0,
cost $0.00, 25.35 dtk. Composed 800x17208 px, 12 panels, warnings=[].
- `~/workspace/your_files/novelos-v1-episode.png` — 491.084 byte, 800x17208 RGB.
- `~/workspace/your_files/novelos-v1-episode.pdf` — 519.417 byte, 12 pages
  (pdfinfo: 576 x 1023.84 pts/page, PDF 1.4, not encrypted).
- Storage originals: `data/storage/exports/ep004/v1/` (episode.png/.pdf/manifest.json).
- Verified visually: panel 5 (SFX "ZZZRRT" in big yellow letters over the mock
  gradient), panels 1-2 (narration box "Semuanya dimulai di sini." + speech
  bubble "Ini tidak seharusnya terjadi."), and PDF page 1 rendered via pdftoppm
  (same panel 1). No panel is cut in half in the PDF (build_pdf packs whole panels).

**Honest gaps (what is NOT v1 murni):**
1. The pipeline is v2: Shot schemas, video assembly also runs as a by-product
   (previews/ep004.mp4 exists but was not delivered); the v1 part is only the
   compose + export step.
2. Dialog kinds: v2 collapsed v1 speech+thought into "dialogue", so the driver
   maps every "dialogue" line to a v1 "speech" bubble — there are no thought
   clouds in this episode (the original v1 mock had them).
3. Art is MockImage gradients with character placeholders (KAEL_001/VORN_001)
   and a "MOCK PANEL refs=N" label — same as v1 mock, not real art.
4. Panels are 800x1422 (9:16) — this matches the v1 design (publishing.py notes
   the tallest allowed panel is 1.8 x 800 = 1440), but the v1 original's exact
   render size was never recorded; 9:16 was chosen because the bible style says
   "vertical webtoon framing".
5. MockTTS audio was generated (silent) by the pipeline but is unused by the
   v1 PNG/PDF export.

---

## 2026-11-27 — Refactor "rooms" langkah 1-2 (disetujui Tuan 27 Nov 2026)

Struktur baru: `core/` (pintu) + `libs/` (alat) + `rooms/manhwa/` (ruangan pertama).
Backup lengkap tree sebelum refactor: `~/workspace/novelos-v2-backup-2026-11-27/`
(dicek: diff kosong, 2374 file identik, kecuali `__pycache__`).

**Langkah 1 — pindah tanpa ubah perilaku (26/26 hijau, 237.47s):**
- `models/` -> `libs/models/` (adapters, file_image, schemas)
- `engine/budget.py` -> `core/budget.py`, `engine/storage.py` -> `core/storage.py`
- `agents/` -> `rooms/manhwa/agents/` (writer, director, artist, illustrator, reviewer)
- `engine/composition.py` di-split: v1 (Composition/compose/draw_dialog) ->
  `rooms/manhwa/composition.py`; v2 (ShotClip/compose_video/build_srt, FFmpeg) ->
  `libs/media/video.py`
- `engine/publishing.py` -> `rooms/manhwa/publishing.py`,
  `engine/characters.py` -> `rooms/manhwa/characters.py`,
  `engine/quality.py` -> `rooms/manhwa/quality.py`; `engine/` dihapus
- Tes: `test_pipeline/video/api.py` -> `tests/rooms/manhwa/`; `test_units.py`
  di-split: budget+storage -> `tests/core/test_budget_storage.py` (2),
  sisanya -> `tests/rooms/manhwa/test_units.py` (8). `projects/` sudah ada, tak diubah.

**Langkah 2 — contract + runner, manhwa sebagai ruangan pertama (33/33 hijau, 226.27s):**
- Baru: `core/contract.py` (StepSpec + ProjectRoom), `core/runner.py` (Runner),
  `core/registry.py` (lazy load by key, `manhwa` terdaftar),
  `core/approval.py` (check_approvable/check_exportable/mark_approved),
  `core/manifest.py` (build_manifest, pure function),
  `rooms/manhwa/room.py` (ManhwaRoom, key `manhwa`),
  `tests/core/test_import_rules.py`, `tests/core/test_runner.py` (6 tes).
- `BudgetGuard.check()` baru (pre-check non-mutating); `charge()` memakainya, pesan error sama.
- `Pipeline` pindah ke `rooms/manhwa/pipeline.py`; `produce()` jalan lewat
  Runner + registry; `approve()`/`export()` lewat `core.approval`/`core.manifest`.
  `novelos/pipeline.py` tinggal shim re-export (CLI/API/studio/tes tak berubah).
- Estimasi langkah = satu unit kerja, 0 bila langkah sudah selesai — jadi resume
  dan jeda anggaran berperilaku persis seperti sebelumnya (tes budget
  `passed == 4` lalu resume tetap lolos).
- Smoke CLI langsung (NOVELOS_HOME=/tmp/novelos-smoke, mock): init -> new ->
  produce `awaiting_approval` 12/12 -> approve -> export v1 (mp4 828.109 byte,
  36.0s) -> status `exported`. API: `test_full_flow_over_http` (termasuk 409
  sebelum approve) lolos di suite.

**Tidak dikerjakan (langkah berikut):** langkah 3 (`project_type` di tabel
Project), langkah 4 (`rooms/explainer`). "Satu Soal, Tiga Cara" tidak disentuh.
Tidak ada dependensi baru, tidak ada push GitHub.

---

## 2026-11-27 — Refactor "rooms" langkah 3-4 (subagent, selesai)

**Koreksi soal contoh (verifikasi materi 25 Nov, BUKAN asumsi tugas):** tugas
menyebut cara ke-3 "grafik", tapi materi Tuan yang terverifikasi — 6 keyframe
`~/workspace/satu-soal-tiga-cara/`, naskah + narasi
`~/workspace/satu-soal-tiga-cara/build-narration.sh`, dan memori 25 Nov —
menyatakan metode episode 1 adalah **substitusi, eliminasi, MATRIKS** (adegan
5 = matriks, narasi: "Cara tiga, matriks"). Soal: bagi 5 permen, Doni 3,
Dina 2 → sistem x + y = 5, x − y = 1, solusi x = 3, y = 2. Narasi 6 adegan
dipakai verbatim dari naskah 25 Nov. Room memakai matriks; ganti ke grafik
hanya atas perintah Tuan.

**Langkah 3 — `project_type` di tabel Project:**
- `novelos/db.py`: kolom `Project.project_type` (String(40), default
  "manhwa") + `ensure_project_type_column(engine)` — ALTER TABLE idempotent
  yang dipanggil `init_db` setelah `create_all` (create_all saja tidak
  menambah kolom di DB lama). Terverifikasi di DB produksi
  `data/novelos.db`: kolom bertambah, `sample-manhwa` terbaca "manhwa",
  4 episode utuh, tidak ada baris berubah selain backfill default.
- `novelos/sample.py`: `load_project(..., project_type=...)` (dari JSON atau
  override CLI; mismatch dengan proyek yang sudah ada → ValueError) +
  `ensure_project(factory, slug, project_type, ...)` (buat proyek kosong).
- `novelos/core/registry.py`: `"explainer"` terdaftar di `_LOADERS`.
- `novelos/rooms/manhwa/pipeline.py`: `produce()`/`export()` merutekan
  berdasarkan `project_type` episode (bukan lagi hardcode "manhwa");
  `produce` kini juga menangkap ValueError → `needs_attention` (dipakai
  room explainer untuk verifikasi matematika yang gagal);
  `edit_narration` menolak episode non-manhwa dengan StateError.
- `novelos/core/errors.py` (BARU): `StateError` pindah dari pipeline manhwa
  ke core — explainer butuh error yang sama (CLI/API menangkapnya by
  identity) dan room tidak boleh mengimpor room lain (aturan impor juga
  menghitung impor `TYPE_CHECKING`, jadi room explainer tidak mengimpor
  `Pipeline` manhwa bahkan untuk anotasi tipe). Identitas diverifikasi:
  `novelos.pipeline.StateError is novelos.core.errors.StateError`.
- CLI: `init --type {manhwa,explainer}`, `new --type ...` (buat proyek bila
  belum ada; mismatch → error, exit 1), `projects` (daftar + tipe).
  API: `POST /projects`, `GET /projects`, `POST /episodes` terima
  `project_type` opsional (hanya bila proyek belum ada).
- `projects/sample-explainer/project.json` (BARU): proyek contoh explainer
  ("Satu Soal, Tiga Cara", genre education).
- Tes: `tests/core/test_project_type.py` (5 tes: default manhwa, migrasi DB
  lama + idempotent, unknown type ditolak, room explainer terdaftar +
  bentuk steps, mismatch type ditolak).

**Langkah 4 — `rooms/explainer/` (ruangan kedua):**
- `bible.py`: gaya stickman (Doni oranye bertopi, Dina biru berkuncir dua,
  permen pink, kertas off-white), soal SPLDV + solusi + 6 adegan + narasi
  verbatim 25 Nov.
- `schema.py`: pydantic `LinEq/Relation/RowOp/MathStep/Method/LinearSystem/
  ExplainerScene/ExplainerScript` — validasi bentuk + urutan metode
  (substitusi, eliminasi, matriks) dan adegan (hook, soal, substitusi,
  eliminasi, matriks, kesimpulan). Matematika TIDAK dicek di sini.
- `math_verify.py`: verifikasi NYATA (Fractions eksak, aturan Cramer):
  menyelesaikan sistem sendiri, lalu menurunkan ulang tiap langkah tiap
  metode dari persamaan sistem (given/rearrange proporsional, substitusi
  simbolik, add/subtract, scale, read-off, row_op matriks) + tiap persamaan
  harus dipenuhi solusi + hasil tiap metode harus sama dengan solusi.
  Menolak: jawaban akhir salah, langkah substitusi/eliminasi salah,
  read-off salah, row_op salah, matriks bukan sistem, relasi palsu, sistem
  singular (determinan 0).
- `writer.py`: `default_script()` = naskah episode 1 terverifikasi (dicek
  sendiri saat dibangun — gagal berarti AssertionError); `write_script()`
  memakai adapter teks bila mendukung task `explainer_script`, dan naskah
  provider lain tetap divalidasi skema + diverifikasi matematikanya
  (gagal → ValueError → episode `needs_attention`, tidak ada video salah
  yang terbit). MockText → naskah default deterministik.
- `stickman_draw.py`: PIL saja (matplotlib TIDAK terinstal — tidak ada
  dependensi baru sama sekali). Frame 720×1280: judul, papan tulis berisi
  rumus, Doni/Dina, tumpukan permen sesuai jumlah (soal: 3 vs 2 —
  diverifikasi dengan menghitung piksel pink per sisi). Deterministik.
- `assemble.py`: `clips_for_episode` + `assemble_preview` (compose_video
  libs/media, 9:16, motion static agar rumus tetap terbaca) + export
  berversi lokal (duplikasi bentuk export manhwa yang disengaja — room
  tidak boleh mengimpor room lain).
- `room.py`: `ExplainerRoom` (key "explainer") — steps `script → verify →
  audio → draw → assemble` (human_gate di assemble), memakai core
  (contract/runner/registry/budget/approval/manifest) + libs (media/ffmpeg,
  MockTTS). Verifikasi diulang di step `verify`; gagal → run berhenti →
  `needs_attention` sebelum frame digambar. State di tabel Episode/Panel
  yang sama (1 Panel per adegan: spec = adegan, dialog = narasi, layout =
  metadata audio). `export()` memakai approval + manifest core.
- Tes: `tests/rooms/explainer/` — schema (7), math_verify (9, termasuk
  semua penolakan di atas), writer (4, termasuk provider dengan sistem
  SPLDV kedua yang benar (3x+y=10, x−y=2 → 3,1) diterima + yang salah
  ditolak), stickman (3), assemble (2), room (6: e2e produce→approve→
  export, export ditolak sebelum approve + berversi, matematika salah
  berhenti sebelum frame, manhwa + explainer berdampingan, CLI, API).

**Smoke CLI (NOVELOS_HOME=/tmp/novelos-explainer-smoke, mock):**
init → new → produce `awaiting_approval` 6/6, 58.9 dtk → approve → export v1.
`episode.mp4` 788.104 byte, 720×1280 h264+aac, 76,18 dtk (ffprobe) +
`episode.srt` + `manifest.json`. Disalin ke
`~/workspace/your_files/explainer-satu-soal-tiga-cara-ep001.mp4`
(sha256 50be04067de17be0886ac5010c3ad02de2532fc40e85200feb44dd3275d60bcd)
dan frame soal ke `explainer-satu-soal-tiga-cara-frame-soal.png`.

**Jujur — yang TIDAK terverifikasi / batasan:**
1. Durasi smoke 76 dtk, bukan 63,3 dtk narasi asli: MockTTS mengestimasi
   durasi dari panjang teks (~13 karakter/detik), jadi totalnya lebih
   panjang dari narasi rekaman 25 Nov. Audio mock adalah sunyi (silent
   MP3), bukan suara. Dengan TTS asli durasi ≈ 63 dtk. edge-tts tetap
   belum terverifikasi live di VM ini (diagnosis 23 Nov masih berlaku).
2. Frame stickman digambar kode (PIL), BUKAN keyframe AI 25 Nov — gaya
   disamakan (warna/karakter/permen), tapi bukan gambar yang sama. Keyframe
   asli tidak dipakai sebagai aset room (belum ada jalur impor aset).
3. Kualitas visual video hanya dicek via frame stills (2 frame dilihat)
   + ffprobe — tidak ada tontonan penuh dari awal sampai akhir.
4. `produce` kini menangkap ValueError → needs_attention: perilaku baru
   untuk error ValueError di langkah manhwa juga (sebelumnya ValueError
   lolos ke CLI sebagai error exit 1; kini episode jadi needs_attention).
   Tes manhwa tetap hijau; dicatat sebagai perubahan perilaku yang
   disengaja.
5. Tidak ada dependensi baru, tidak ada push GitHub, tidak ada perubahan
   perilaku room manhwa (tes manhwa hijau).

## 2026-11-27 — Perbaikan subtitle video (bug "tulisan segede gaban", laporan Tuan 20:42 WIB)

**Bug (terverifikasi dari frame v1, detik 12 dan 40):** subtitle narasi menutupi
SELURUH layar — teks putih raksasa 11 baris di kotak hitam, stickman + papan
tidak kelihatan. Frame still (stickman_draw) baik-baik saja; masalahnya di
pembakaran subtitle di `novelos/libs/media/video.py` `compose_video`:
- `build_srt` menulis SATU event panjang per clip (seluruh narasi sekaligus).
- Tidak ada header PlayRes, jadi libass mengasumsikan PlayRes 384x288 dan
  FontSize=20 ter-skala jadi ~4x lipat di video 720x1280. BorderStyle=3
  (kotak opaque) membuatnya jadi tembok hitam.

**Perbaikan (satu file, dipakai bersama manhwa + explainer):**
- `novelos/libs/media/video.py`:
  - `_wrap_lines` / `_split_cues`: narasi tiap clip dipecah jadi cue-cue
    pendek (maks 2 baris, maks 40 karakter/baris, dibagi rata sepanjang
    durasi clip; bila itu membuat cue < 1 detik, baris per cue naik s.d. 4).
  - `build_srt` kini menulis cue-cue pendek itu (file .srt tetap dihasilkan
    sebagai deliverable, format dan timeline sama).
  - `build_ass` (baru): file .ass untuk pembakaran, header PlayResX/PlayResY
    = ukuran output (720x1280 untuk 9:16, 1280x720 untuk 16:9), style
    Default DejaVu Sans, FontSize 26 (9:16) / 14 (16:9), BorderStyle=1
    (outline saja, tanpa kotak hitam), Alignment 2 (bawah-tengah), MarginV 78
    (9:16) / 44 (16:9). MarginV dipilih supaya blok subtitle duduk di celah
    ~60px antara label nama (~baris 1110-1136) dan footer "Satu Soal, Tiga
    Cara" (~baris 1202-1229) pada frame explainer — diverifikasi pada still
    frame sebelum render penuh.
  - `compose_video` membakar dari .ass (bukan .srt lagi); `VideoComposition`
    mendapat field `ass_path`. Tidak ada dependensi baru.
- `tests/rooms/manhwa/test_video.py` (+4 tes): pemecahan narasi panjang jadi
  cue pendek (tiap cue ≤ 2 baris, tiap baris ≤ 40 karakter, cue menutupi
  durasi clip tanpa jeda), teks pendek tetap satu cue, header PlayRes +
  style .ass waras (FontSize 26-32 di 1280, BorderStyle=1, Alignment 2,
  MarginV ≥ 30), dan tes render end-to-end — frame yang dibakar harus
  menyisakan gambar terlihat (fraksi piksel hitam < 0,25) dan teks subtitle
  tetap ada (piksel putih > 0,001).

**Verifikasi — render ulang episode explainer end-to-end (mock,
NOVELOS_HOME=/tmp/novelos-subfix2):** init → new → produce 6/6
`awaiting_approval` (47,25 dtk) → approve → export v1, mp4 720×1280, 76,16
dtk, sha256 cdc774da9dc8c5b312fb8df8e896dc337dbd5f7cb23d1f034cebbd8bae2db44b.
16 cue subtitle (dulu 6 event raksasa). Frame diekstrak dan DILIHAT di
t=2 (Hook), 12 (Soal), 25 (Substitusi), 40 (Eliminasi), 55 (Matriks), 70
(Kesimpulan): papan + stickman kelihatan penuh di semua adegan, subtitle
tinggal 1-2 baris kecil di bawah. Video + frame contoh disalin ke
`~/workspace/your_files/explainer-satu-soal-tiga-cara-ep001-v2.mp4` dan
`explainer-v2-frame-contoh.png` (frame t=40).
**Suite penuh: 74 passed, 1 warning (deprecation httpx lama) dalam 469,12
dtk** (`./venv/bin/python -m pytest tests/ -q`) — 70 lama + 4 baru. Jalur
video manhwa terverifikasi lewat tes videonya (burn subtitle via kode baru,
16:9, hijau) + suite penuh; tidak ada smoke render CLI manhwa terpisah.

**Jujur — batasan:** baris ke-2 subtitle masih menyentuh tipis bagian atas
teks footer "Satu Soal, Tiga Cara" (celah antara label nama dan footer hanya
~60px, sementara subtitle 2 baris butuh ~65px — tidak ada posisi yang
sempurna; MarginV 78 dipilih karena menyentuh footer dekoratif, bukan nama
atau isi adegan). Video belum ditonton penuh awal-akhir, hanya 6 frame still.
Audio masih MockTTS sunyi; edge-tts belum terverifikasi live. Tidak ada push
GitHub untuk perbaikan ini.

---

## 2026-11-27 — Rework explainer ke prompt-based image generation + 3 contoh naskah baru (perintah Tuan 21:22 WIB)

**Alasan (Tuan):** frame PIL yang digambar kode itu "jelek" bila semuanya
sama — desain harus DIKUNCI dari image-generation prompt; output narasi
harus langsung berbentuk prompt gambar per adegan/frame; gambar AI itu
nanti yang dianimasikan jadi video. Pola sama dengan illustrator manhwa
(prompt per scene).

**Bagian 1 — rework room explainer (PIL keluar dari jalur produksi):**
- `rooms/explainer/bible.py`: `DESIGN_LOCK` — deskripsi desain TERKUNCI
  (hand-drawn stickman, flat colours, off-white paper #FDF6E3, 9:16
  720x1280, Doni oranye + topi oranye kecil, Dina biru + dua kuncir biru,
  permen pink, whiteboard persamaan, centang hijau) + `build_image_prompt(scene)`
  (lock + judul/aksi/papan/narasi-sebagai-konteks; 6 adegan → 6 prompt unik).
- `rooms/explainer/schema.py`: `ExplainerScene.image_prompt` WAJIB non-kosong.
- `rooms/explainer/writer.py`: tiap adegan keluar narasi + image_prompt;
  SYSTEM meminta provider menulis image_prompt, tapi writer MENURUNKAN
  ULANG prompt dari lock setelah validasi + verifikasi — provider tidak
  bisa menghilangkan desain. Provider MockText → naskah default.
- `rooms/explainer/room.py`: langkah "draw" → "image" (est_cost_image,
  resume-aware: panel yang sudah punya gambar dilewati). Provider nyata →
  `engine.image.generate(prompt, [], (720, 1280))` per adegan, aset
  disimpan; tanpa provider → job per adegan status "prompts-only",
  episode `prompts_ready`, produce False — TIDAK ada video, TIDAK ada
  substitusi PIL diam-diam.
- `rooms/explainer/assemble.py`: ValueError jujur ("prompts-only — render
  the image prompts first") bila adegan belum punya gambar render; impor
  `draw_scene` yang tak terpakai dihapus.
- `rooms/manhwa/pipeline.py`: "stopped" tidak lagi menimpa `prompts_ready`
  (manhwa tidak pernah mengesetnya — perilaku manhwa tidak berubah).
- `rooms/explainer/stickman_draw.py`: DIHAPUS (tidak ada lagi yang
  mereferensikannya setelah rework).
- `libs/models/adapters.py`: adapter BARU `PollinationsImage` (gratis, tanpa
  kunci; GET `image.pollinations.ai/prompt/...?model=flux&nologo=true`),
  terdaftar di `make_image` + `config.py`. Gemini image tetap diblokir
  free tier (tidak dicoba ulang); OpenRouter image tidak dicoba (butuh
  kunci/kuota — tidak diminta ke Tuan).
- `math_verify` TETAP: naskah diverifikasi dulu (Fractions eksak) sebelum
  image prompt dipakai. Urutan pipeline tetap script → verify → audio →
  image → assemble.
- Tes: `test_stickman.py` DIHAPUS (3 tes); `test_image_prompts.py` BARU
  (6 tes: lock ada di tiap prompt, prompt unik per adegan, baris papan
  terbawa, writer menurunkan ulang lock dari draf provider yang kacau,
  image_prompt kosong/hilang ditolak); `test_room.py` diperbarui (mock →
  `prompts_ready`, 0 passed, tanpa mp4, jobs prompts-only; FakeImage →
  awaiting_approval + mp4; matematika salah → needs_attention + 0 aset;
  manhwa + explainer berdampingan dengan explainer di prompts_ready);
  `test_assemble.py` memakai placeholder PIL polos + tes assemble menolak
  episode prompts-only; `tests/core/test_project_type.py` — nama langkah
  "draw" → "image" (tes bentuk room).

**Bagian 2 — 3 contoh naskah baru "Satu Soal, Tiga Cara" (SPLDV, 3 cara:
substitusi, eliminasi, matriks; konteks BERBEDA dari Doni/Dina permen;
Doni/Dina tetap pemeran terkunci):**
- Driver `/tmp/build_explainer_examples.py` (bukan bagian repo): tiap
  episode diverifikasi `math_verify` (assert, tidak pernah dilewati),
  dijalankan lewat room dengan FakeText, ditulis `.txt` + `project.json`.
  Satu bug driver diperbaiki saat jalan: `NOVELOS_IMAGE_PROVIDER` harus
  masuk dalam dict `load_settings` (bila hanya `NOVELOS_HOME`, defaultnya
  mock).
- ep002 Tiket Bioskop: 2 tiket + 1 popcorn = 55rb; 1 tiket + 1 popcorn =
  35rb → tiket x=20, popcorn y=15. Sistem 2x+y=55, x+y=35.
- ep003 Buku & Pensil: 3 buku + 2 pensil = 46rb; 1 buku + 2 pensil = 22rb
  → buku x=12, pensil y=5. Sistem 3x+2y=46, x+2y=22.
- ep004 Jus & Roti: 1 jus + 2 roti = 14rb; 2 jus + 1 roti = 13rb → jus
  x=4, roti y=5. Sistem x+2y=14, 2x+y=13.
- Tiap episode 6 adegan (hook, soal, substitusi, eliminasi, matriks,
  kesimpulan), narasi lengkap + image_prompt per adegan (dengan lock).
- File: `~/workspace/your_files/satu-soal-tiga-cara-ep002-tiket-bioskop.txt`
  (9.507 byte), `...-ep003-buku-pensil.txt` (9.380 byte),
  `...-ep004-jus-roti.txt` (9.230 byte); proyek
  `~/workspace/novelos-v2/projects/ep002-tiket-bioskop/project.json`,
  `ep003-buku-pensil/project.json`, `ep004-jus-roti/project.json`.

**Status render gambar — Pollinations (gratis, tanpa kunci), JUJUR:**
- Adapter terverifikasi live: prompt pendek 256×256 → HTTP 200, JPEG
  asli, ~6 dtk. Jalur render end-to-end TERBUKTI: 10 dari 18 frame
  berhasil di-render (ep002 4/6, ep003 1/6, ep004 5/6), disimpan sebagai
  PNG di storage tiap episode; resume antar-attempt bekerja (jumlah
  passed naik tiap percobaan: ep004 2→4→5).
- TAPI layanan gratisnya FLAKY: request yang sama kadang HTTP 404, kadang
  402 Payment Required (rate limit anonim), lalu normal lagi setelah jeda
  — 3 episode berakhir `needs_attention` setelah 3× percobaan resume
  (driver `/tmp/resume_explainer_examples.py`). Tidak ada video AI yang
  selesai.
- Kualitas frame BURUK (dilihat langsung, frame ep002 s001): gumpalan
  abstrak oranye-biru, BUKAN Doni/Dina stickman di depan papan tulis —
  model flux gratis tidak mengikuti prompt multi-constraint dengan baik.
  Watermark "pollinations.ai" tetap muncul di pojok kanan bawah meski
  `nologo=true`. Kesimpulan: room-nya benar, RENDERER-nya yang jadi
  bottleneck. Frame yang lebih setia butuh provider lebih baik (mis. Tuan
  generate frame di aplikasi Gemini seperti frame Zeno, lalu masuk lewat
  FileImage — jalur itu sudah ada dan teruji) atau kunci berbayar —
  keduanya TIDAK dicoba/diminta di tugas ini.

**Suite penuh: 79 passed, 1 warning dalam 419,77 dtk**
(`./venv/bin/python -m pytest tests/ -q`) — 74 lama + 5 baru (explainer
32→37) − 0; satu kegagalan sementara di tengah jalan
(`test_explainer_room_registered_and_shaped` menegaskan nama langkah lama
"draw") diperbaiki dengan memperbarui tes ke "image", lalu suite diulang
penuh dan hijau. Room manhwa tidak diubah (tes manhwa hijau). Tidak ada
dependensi baru, tidak ada push GitHub.

**Jujur — yang TIDAK terverifikasi:**
1. Tidak ada satu pun video dari 3 contoh baru yang selesai (frame AI
   tidak lengkap) — video end-to-end dengan frame AI belum pernah
   terbukti; yang terbukti hanya frame tunggal + assembly dengan
   FakeImage di tes.
2. Kualitas image prompt hanya dinilai dari 1 frame yang dilihat (s001
   ep002) + 9 frame lain yang tidak dibuka satu per satu.
3. Audio 3 contoh masih MockTTS sunyi; edge-tts belum terverifikasi live
   (diagnosis 23 Nov masih berlaku).
4. Konsistensi karakter antar frame AI belum terbukti (Pollinations tidak
   mengikuti lock dengan setia — lihat butir kualitas di atas).
5. File `.txt` contoh mencatat status room terakhir (`needs_attention`
   dari percobaan Pollinations) — isi naskah + prompt-nya final dan
   terverifikasi, status itu hanya catatan render.

---

## 2026-11-27 — Render 3 episode explainer via Lebrel (perintah Tuan 21:56 WIB)

**Hasil JUJUR: 0 dari 18 frame berhasil di-render.** Bukan karena adapter
atau endpoint gagal — karena akun Lebrel tidak punya saldo prabayar yang
membayar gambar. Adapter + jalur room sudah jadi dan siap dipakai begitu
ada dana; tidak ada video Lebrel yang selesai.

**Endpoint yang akhirnya dipakai (terverifikasi dari dokumen + live):**
- `POST https://attested.lebrel.ai/v1/images/generations` — host attested
  (sudah terdaftar di konektor custom.lebrel; `api.lebrel.ai` TIDAK dipakai
  karena tidak terdaftar — dan saldonya sama, jadi tetap 402).
- Format OpenAI: `model=lebrel/chroma1-hd`, `size=720x1280` (dibaca dari
  proporsi → portrait, hd = 1216x1792), `quality=hd`, `n=1`,
  `response_format=b64_json` (satu-satunya yang diterima), header
  `Idempotency-Key` per request. Prompt max 4.000 karakter (prompt adegan
  kita max 1.157 — aman). Harga flat **$0,009/gambar**; 18 gambar =
  **$0,162** bila ada dana.
- Bukti live: probe `POST` dengan kunci terdaftar → **HTTP 402**
  `{"error":{"code":"insufficient_quota","message":"Insufficient prepaid
  credit","type":"insufficient_quota"}}` (2,1 dtk). Chat text dengan kunci
  yang sama di jendela gratis → **HTTP 200** ("OK") — kunci hidup, yang
  kosong saldonya. Dokumen Lebrel (lebrel.ai/docs, "Images"): "Images by
  the API are always paid: neither the free daily requests nor a free
  trial's credit cover them" — jendela gratis 22:00–02:00 WIB hanya untuk
  teks uncensored, dan kredit trial $100 (yang statusnya memang belum
  terverifikasi) TIDAK membayar gambar. Yang membayar gambar: kredit
  bulanan paid plan dulu, lalu saldo prabayar. 402 = request tidak
  diterima = tidak ada tagihan (docs: "charged when the request is
  accepted"). Tidak ada retry spam: 1 probe + 1 percobaan integrasi,
  keduanya 402, lalu berhenti.

**Adapter baru + perubahan:**
- `libs/models/adapters.py`: `LebrelImage` (nama `lebrel/chroma1-hd`) —
  POST di atas via surrogate konektor custom.lebrel (host attested saja,
  NoRedirect; kunci tidak pernah di kode/env/argumen/log), WebP b64 →
  `normalize_image` ke 720x1280 PNG. Retry: 429 hormati `Retry-After`
  (kunci sama → ditagih sekali), 503/network backoff (kunci sama), 409
  pakai kunci baru; terminal tanpa retry: 401/403 (cek kredensial), 402
  (topping up, bukan retry), 404 (model/path salah), 400
  (content_policy_violation — tetap ditagih menurut dokumen).
- `config.py`: `lebrel_image_model` (env `LEBREL_IMAGE_MODEL`, default
  `lebrel/chroma1-hd`), `lebrel_image_quality` (`LEBREL_IMAGE_QUALITY`,
  default `hd`); `image_provider` kini menerima `lebrel`.
  `make_image` mendaftarkan `"lebrel"`.
- `tests/libs/test_adapters.py` BARU (10 tes, offline — HTTP + kredensial
  di-stub): bentuk request, model/quality dari config, prompt >4000
  ditolak tanpa HTTP, 402/401/404 terminal tanpa retry, 429 retry kunci
  sama, 503 retry, 409 kunci baru, registrasi `make_image`, quality
  invalid ditolak.

**Percobaan integrasi (satu kali, ep002, driver `/tmp/render_lebrel_once.py`):**
- Room memanggil adapter untuk panel pertama yang masih pending (s005;
  s001–s004 sudah passed via Pollinations dan dilewati) → 402
  `insufficient_quota` tercatat jujur sebagai job `provider: failed`,
  episode tetap `needs_attention`, passed tetap 4/6, TIDAK ada aset
  parsial yang ditulis, TIDAK ada tagihan. ep003/ep004 tidak dicoba ulang
  (jalur kode sama — mengulang hanya menambah 402 yang identik).
- Frame Pollinations lama TIDAK dihapus/di-reset: ep002 4/6, ep003 1/6,
  ep004 5/6 tetap utuh di `/tmp/novelos-examples-*/storage/frames/`.
  Tidak ada frame Lebrel untuk diverifikasi visual — perbandingan dengan
  frame ep001 tidak bisa dilakukan; kualitas Lebrel/chroma1-hd terhadap
  DESIGN_LOCK (Doni/Dina/papan) BELUM teruji sama sekali.

**Video: tidak ada.** Tidak ada mp4 `satu-soal-tiga-cara-ep00X-lebrel.mp4`
yang dibuat — frame tidak lengkap, dan video tidak dipaksakan. Audio
masih MockTTS sunyi (sudah ada dari sesi sebelumnya); edge-tts tetap
belum terverifikasi live.

**Yang harus dilakukan Tuan supaya render jalan:** isi saldo prabayar /
aktifkan paid plan Lebrel (cek saldo di dashboard lebrel.ai — tidak ada
endpoint API saldo yang terdokumentasi, jadi tidak bisa dicek dari sini),
lalu jalankan ulang produce dengan `NOVELOS_IMAGE_PROVIDER=lebrel`
(resume otomatis melewati panel yang sudah passed; estimasi 18 × $0,009
= $0,162). Alternatif tanpa dana: generate frame di aplikasi Gemini
seperti frame Zeno, lalu masuk lewat FileImage.

**Suite penuh: 89 passed, 1 warning dalam 441,48 dtk**
(`./venv/bin/python -m pytest tests/ -q`) — 79 lama + 10 baru (adapter
Lebrel). Satu run suite pertama terputus oleh restart runtime tanpa hasil
terkonfirmasi (log kosong) — diulang penuh dari awal, hasilnya di atas.
Tidak ada push GitHub.

**Jujur — yang TIDAK terverifikasi:**
1. Tidak ada satu pun gambar Lebrel yang pernah berhasil dibuat dari akun
   ini — decode WebP asli Lebrel + `normalize_image`-nya belum terbukti
   (tes memakai WebP buatan PIL); kualitas chroma1-hd terhadap lock
   desain belum teruji.
2. Saldo akun tidak bisa dicek via API (hanya dashboard via browser);
   yang diketahui hanya 402 "Insufficient prepaid credit" dari endpoint
   gambar — apakah kredit trial $100 ada tapi tidak mencakup gambar, atau
   memang $0, tidak bisa dibedakan dari sini.
3. Biaya $0,009/gambar dan total $0,162 adalah tarif dokumen, bukan
   tagihan yang terlihat dari respons (tidak ada respons sukses).

## 27 Nov 2026 ~22:40 — Desain karakter 2D ilustrasi (DRAF isi bebas, menunggu koreksi Tuan)

Perintah Tuan 22:35: gaya dipatok 2D ilustrasi, sisanya Muse isi bebas dulu
— Tuan akan koreksi sebelum prompt dilempar ke Gemini. DESIGN_LOCK lama
(stickman oranye + topi kecil / stickman biru + dua kuncir) terlalu tipis:
tidak ada pakaian, wajah, umur, atau setting.

**Definisi baru (DRAF):**
- Gaya: 2D flat illustration, clean dark outlines, flat colours, no
  gradients, no 3D, not anime, not stickman; kertas off-white #FDF6E3;
  9:16 720x1280.
- Doni, anak laki-laki ~10 tahun: rambut hitam pendek spiky di bawah topi
  oranye kecil yang dipakai agak miring; wajah bulat ramah, mata besar
  gelap, senyum kecil; kaos oranye lengan pendek berbintang putih, celana
  pendek navy gelap, kaos kaki putih, sneakers oranye sol putih; kepala
  besar ~1/3 tinggi badan, lengan-kaki pendek; ekspresi khas penasaran dan
  antusias, sering menunjuk papan.
- Dina, anak perempuan ~10 tahun: dua kuncir biru diikat pita oranye kecil;
  wajah bulat, mata besar gelap, senyum kecil + pipi merona; gaun biru
  berkerah putih dan polkadot putih, legging putih, sepatu biru sol putih;
  proporsi sama dengan Doni; ekspresi khas berpikir dan ceria, sering
  menjelaskan dengan jari terangkat.
- Setting: sudut belajar yang nyaman — meja kayu terang + whiteboard di
  atas stand di belakang mereka. Properti tetap: permen pink, whiteboard
  persamaan, centang hijau.

**Perubahan kode:**
- `rooms/explainer/bible.py`: CHARACTERS jadi dict kaya (hair/face/
  clothes/proportions/expression/age) + DESIGN_LOCK baru lengkap; docstring
  diperbarui (stickman -> 2D flat illustration).
- `rooms/explainer/writer.py`: SYSTEM prompt "stickman style" ->
  "2D flat illustration style".
- `projects/{ep002,ep003,ep004,sample-explainer}/project.json`: string
  bible.style diperbarui ke 2D illustration.
- Tes: `test_image_prompts.py` — tiap prompt wajib memuat "2D flat
  illustration", baju Doni ("orange short-sleeve t-shirt"), baju Dina
  ("blue dress"), dan larangan frasa gaya lama ("hand-drawn stickman");
  tes baru `test_character_definitions_are_complete` (CHARACTERS lengkap
  + baju ada di lock + "not anime"/"not stickman" ada di lock). Explainer:
  37 -> 38 tes.
- 3 file contoh `.txt` diregenerasi (skrip /tmp/regen_explainer_prompts.py,
  bukan bagian repo): 18 prompt adegan dari lock baru; narasi + soal +
  jawaban + papan TIDAK berubah (dijaga skrip: konten non-prompt harus
  byte-identik sebelum tulis; board matriks "[2  1 | 55]" di-parse ulang
  dengan re-merge dan dicek round-trip). Satu jebakan saat pengerjaan:
  frasa "not stickman" di lock membuat asersi naif "stickman tidak ada di
  prompt" gagal — diperbaiki jadi larangan frasa gaya lama saja.

**Suite penuh: 90 passed, 1 warning dalam 437,63 dtk**
(`cd ~/workspace/novelos-v2 && ./venv/bin/python -m pytest tests/ -q`) —
89 lama + 1 baru (test_character_definitions_are_complete). Explainer
sendiri 38/38.
Tidak ada push GitHub. Narasi + matematika tidak disentuh.

**Jujur — yang TIDAK terverifikasi:** kesetiaan model gambar (Gemini/
Lebrel) terhadap lock baru belum teruji — belum ada satu frame pun yang
di-render dari lock ini; Doni/Dina versi 2D ini adalah DRAF isi bebas dan
menunggu koreksi Tuan sebelum dipakai produksi.

---

## 2026-11-29 — Fase 1: backend otonom (perintah Tuan 19:20 WIB)

Spesifikasi terkunci 29 Nov 17:57; Fase 0/0.5 selesai sebelumnya. Fase 1 =
backend saja (worker + API + antrean + gerbang Owner + mailbox + Drive).
Room novel + 3 agent (Architect/Writer/Editor) adalah Fase 2 — TIDAK
dibangun di sini.

**Yang dibangun (paket baru `novelos/autonom/`, zona "top" — aturan impor
tetap hijau, core/libs/rooms tidak berubah perilakunya):**
- `db.py`: tabel baru `jobs` (antrean: queued|running|paused|paused_budget|
  awaiting_approval|needs_attention|done|failed|cancelled; `command_id`
  unik = dedup perintah mailbox), `job_steps` (guard idempoten per langkah,
  unique (job_id, name)), `budget_charges` (ledger biaya persisten),
  `canon_proposals` (proposed|approved|rejected). `make_engine` kini
  menyetel SQLite WAL (`journal_mode=WAL`, `synchronous=NORMAL`) — worker
  dan API menyentuh DB yang sama secara bersamaan.
- `config.py`: field Fase 1 — `api_token`, `cap_chapter_usd` ($1),
  `cap_day_usd` ($5), `firebase_project` (gen-lang-client-0936734513),
  `firebase_key_path` / `drive_key_path` (secrets/, default repo),
  `mailbox_collection`/`mirror_collection` (novelos_mailbox/novelos_mirror),
  `drive_folder` ("NovelOS"), `drive_folder_id`, `worker_poll_seconds` (5).
- `autonom/jobs.py`: create (idempoten via command_id), claim atomik
  (queued→running), `requeue_interrupted` (running→queued saat start),
  `record_step`/`step_done` (guard), pause/resume/stop.
- `autonom/budget_ledger.py`: `reserve()` — satu titik penegakan: cek
  batas bab DAN batas hari (pakai core.BudgetGuard yang sudah ada) lalu
  catat charge; gagal = tidak ada yang tercatat, tidak pernah overshoot.
- `autonom/worker.py`: loop polling + `run_one`; handler `selftest`
  (3 langkah deterministik, kendaraan uji resume/budget) dan
  `produce_chapter` (buat draf episode + cek budget, lalu parkir di
  `needs_attention` — Writer adalah Fase 2, jadi tidak pura-pura selesai).
  Langkah yang gagal dicatat "failed" tapi TIDAK dianggap selesai: retry
  menghapus baris failed lalu menjalankan ulang (bug ini ketahuan tes,
  diperbaiki sebelum lapor). Pause owner dicek antar langkah.
- `autonom/server.py`: FastAPI `create_app(factory, settings)` — token
  X-Token (env `NOVELOS_API_TOKEN` atau `secrets/api-token`; tanpa token
  server menolak request terautentikasi, fail-closed). Endpoint: /health
  (publik), /projects, /production/start, /jobs(+/log/pause/resume/stop),
  /chapters/{id} (+/approve|reject|export), /canon/{slug},
  /canon/{slug}/propose, /canon/proposals/{id}/approve|reject.
  OpenAPI di /openapi.json + /docs.
- `autonom/owner.py`: gerbang Owner murni (DB saja) — approve bab (hanya
  dari awaiting_approval, pakai core/approval), reject → needs_attention,
  propose/decide canon (hanya field lore/style/world_rules/timeline yang
  diterapkan; kunci lain diabaikan + dicatat), export bab (tolak tanpa
  approval, file teks berversi di storage/exports/).
- `autonom/mailbox.py`: polling Firestore `novelos_mailbox` (aksi
  start/approve/reject/pause; id dokumen = id perintah unik; dieksekusi
  sekali; perintah gagal tetap ditandai processed + error supaya tidak
  meracuni antrean) + cermin ke `novelos_mirror`. Impor google lazy.
- `autonom/drive_export.py`: auto-save Drive (satu file per bab + satu
  Story Bible; file lama di-update, bukan diduplikasi). Impor google lazy.
- `autonom/notify.py`: satu update mengisi dua tempat (Drive + cermin) —
  best-effort, tidak pernah melempar; tanpa kunci hasilnya "skipped".
- `autonom/secrets.py`: token dari env/file; `redact()` menutupi pola
  kredensial di log/error; `key_status()` cek keberadaan tanpa membaca isi.
- `deploy/bootstrap.sh` (idempoten) + `deploy/novelos-worker.service` /
  `deploy/novelos-api.service` (systemd, EnvironmentFile proxy egress
  opsional, NOVELOS_HOME absolut). Token dibuat sekali (secrets/api-token,
  chmod 600, tidak pernah ditimpa/dicetak).
- `pyproject.toml`: dep baru `google-cloud-firestore`, `google-api-python-
  client` (terinstal: firestore 2.34.1). `.gitignore`: `secrets/`.
  `.env.example`: semua var Fase 1 terdokumentasi.

**Verifikasi (perintah + hasil, semua 29 Nov WIB):**
- Tes baru `tests/autonom/` (22 tes): `22 passed` —
  `./venv/bin/python -m pytest tests/autonom -q` (1,08 dtk).
- Aturan impor + core: `8 passed` (test_import_rules, test_budget_storage,
  test_project_type).
- Bootstrap 2× (idempoten): `./deploy/bootstrap.sh` exit 0 dua kali;
  token tidak berubah (mtime sama), service tetap active, tabel baru ada,
  episode lama utuh (1–6), `journal_mode=wal`.
- Resume worker LIVE: service dihentikan; job selftest (sleep 3 dtk/
  langkah) dibuat; worker manual jalan, langkah step_a tercatat, lalu
  `kill -9` di tengah step_b; service di-start ulang → journal:
  "requeued 1 interrupted job(s)", "step step_a already ok — skip",
  "job 1 -> done"; DB: 3 langkah, step_a tepat 1 baris (detail asli).
- API LIVE (`/tmp/live_api_test.py`, 17 cek, semua PASS): health 200 +
  mailbox/drive unavailable (tanpa kunci); tanpa token 401; buat proyek;
  start production → job needs_attention (alasan Fase 2); export sebelum
  approve → 409; approve → 200; export sesudah approve → 200 + file ada
  (`data/storage/exports/novel-live-test/novel-live-test-bab-01.txt`);
  canon propose→approve→lore diterapkan; job estimasi $10 vs cap $1 →
  paused_budget. Notify Drive/mirror selalu "skipped" (tanpa kunci).
- Suite penuh: **120 passed, 1 warning dalam 458,83 dtk**
  (`./venv/bin/python -m pytest tests/ -q`, 29 Nov) — 98 lama + 22 baru
  (Fase 1). 0 gagal. 1 warning = deprecation httpx lama (Starlette
  TestClient), tidak terkait.

**Jujur — yang TIDAK terverifikasi / batasan:**
1. Firebase mailbox dan Drive auto-save BELUM teruji live — tidak ada
   kunci service account di VM. Kodenya jadi; tanpa kunci keduanya
   "skipped" dengan warning. Tes live butuh kunci dari Tuan (Firebase:
   roles/datastore.user saja; Drive: service account terpisah).
2. Service account Drive mengunggah ke Drive-nya SENDIRI, bukan Drive
   Tuan — folder target harus dibagikan ke email service account itu,
   atau isi NOVELOS_DRIVE_FOLDER_ID. Ini batasan desain Google, bukan bug.
3. `produce_chapter` berhenti di needs_attention (Writer Fase 2 belum
   ada) — produksi bab penuh belum bisa jalan end-to-end.
4. Data uji live tertinggal di DB produksi: proyek `novel-live-test`
   (episode 7 approved + diekspor; episode 8? tidak — job 3 paused_budget
   tanpa episode), proyek `novel-resume-test` (job 1 done). Bukan data
   sample; dibiarkan sebagai bukti uji (jangan hapus tanpa perintah).

## Konsolidasi repo (29 Nov 2026, ~12:40–13:00 WIB) — Novel.os (lama) → novelos-v2
- Repo lama `novelos-push/Novel.os` (v1, beku 14 Nov, 40 file, 23 tes, tanpa
  Lebrel) digabung ke repo kanonik ini. Backup dulu (wajib):
  `~/workspace/backups/novelos-push-20261129-1240.tar.gz` (30,6 MB;
  3856 file + 4 symlink terverifikasi identik dengan sumber).
- Yang di-port dari repo lama:
  1. `config.py`: default Gemini `gemini-2.5-flash` → `gemini-3.8-flash`,
     `gemini-2.5-flash-image` → `gemini-3.1-flash-image` (model 2.5 pensiun,
     404 sejak 14 Nov); field baru `pollinations_model` (default `flux`,
     env `POLLINATIONS_MODEL`). Setting Lebrel + TTS + Fase 1 tidak diubah.
  2. `libs/models/adapters.py`: `PollinationsImage` pakai model dari setting,
     seed stabil per prompt (retry/regenerasi dari seed yang sama), retry
     429/5xx via helper baru `_http_bytes` (header `User-Agent: NovelOS/2.0`
     dipertahankan); docstring digabung (watermark meski `nologo=true`,
     referensi tidak dikirim; verifikasi live 14 Nov + 27 Nov).
  3. `.env.example`: nama model 3.x + catatan pensiun + `POLLINATIONS_MODEL=flux`.
  4. README: tabel "Status jujur" digabung — 5 baris live-test 14 Nov
     (Gemini teks/gambar, Pollinations, OpenRouter teks/gambar); klaim usang
     "Gemini/OpenRouter Belum teruji live" dihapus.
  5. Tes: 2 tes Pollinations di-port ke `tests/libs/test_adapters.py`
     (seed stabil + tolak byte tak terbaca; fixture PNG dibuat noise acak
     supaya lolos guard `<1000` byte yang dipertahankan).
  6. `_templates/manga/AGENT3_IMAGE_PROMPT_COMPOSITOR.md` disalin dari
     `~/workspace/analysis/novelos/NovelOS/_templates/` (sha256 cocok).
  7. Bukti `pollinations-panel-1.png` (14 Nov) disimpan di `docs/`.
  8. `.gitignore`: `data/` + `*.db` SUDAH ada (bukan celah lagi) — tidak diubah.
- Yang TIDAK di-copy: bentuk mock v1 lama, layout flat agents/engine/models,
  `pipeline.py` v1, `venv/` repo lama, `.pytest_cache/`.
- Verifikasi (semua lolos):
  - Suite penuh: **122 passed, 1 warning dalam 474,91 dtk**
    (`venv/bin/python -m pytest tests/ -q`, 29 Nov) — 98 lama + 22 Fase 1
    + 2 Pollinations (baru). 0 gagal. 1 warning = deprecation httpx lama.
  - `tests/core/test_import_rules.py`: 1 passed.
  - `NOVELOS_TEXT_PROVIDER=lebrel` → `make_text` mengembalikan `LebrelText`;
    `selftest-live` teks=lebrel live: `{"text_ok": {"ok": 23, "message": "pong"},
    "image_bytes": 4615}` (respons JSON asli dari model Lebrel; isi "pong"
    karena prompt-nya "ping" — model tidak deterministik).
  - DB produksi utuh: 8 episode, 2 proyek, 3 job, 1 canon, 7 job_steps —
    isi logis identik sebelum/sesudah merge (checksum byte berubah karena
    checkpoint WAL, bukan karena merge; merge tidak pernah menulis ke DB).
  - Repo lama BELUM dihapus — menunggu persetujuan Tuan setelah membaca
    gerbang verifikasi ini.
- Insiden selama kerja: VM reboot ~12:40 WIB (uptime 2 menit pasca-reboot);
  unit systemd Fase 1 di `/etc` ikut terhapus (ephemeral) — dipulihkan
  dengan `./deploy/bootstrap.sh` (idempoten): worker + API active,
  22 tes autonom lolos, `/health` ok. Ini bukti nyata bootstrap bekerja
  sebagai jalur pemulihan pasca-restart.

## 2026-11-29 — Fase 2: room novel + 3 agent (Architect/Writer/Editor)
- Yang dibangun (`novelos/rooms/novel/`):
  - `agents/architect.py` — `outline_arc`: outline arc jadi daftar bab (goal, beats,
    tokoh); validasi tokoh/lokasi harus ada di Story Bible (ValueError kalau tidak);
    jalan sekali per arc.
  - `agents/writer.py` — `draft_chapter` / `revise_chapter`: draf bab (panjang target
    = setting per proyek `Project.chapter_target_words`, default 1500 kata) +
    proposal canon SEPARAT (diff Story Bible: lore/style/world_rules/timeline saja),
    tidak pernah diterapkan langsung.
  - `agents/editor.py` — `check_draft` (cek deterministik: tokoh/lokasi tak dikenal,
    perubahan nama, panjang vs target ±25%) + `critique` (kritik LLM via provider)
    + `review` (gabungan → pass/fail + daftar masalah).
  - `pipeline.py` — `NovelPipeline`: ensure_project / ensure_arc / write_draft /
    edit_loop (max_regen default 2; lewat itu `needs_attention` dan berhenti) /
    propose_canon (idempotent) / run_chapter; charging per panggilan teks via callback.
  - `room.py` — `NovelRoom` (kunci `"novel"`, langkah architect/write/edit/
    propose_canon, ekspor via `owner.export_chapter`).
  - `bible.py` — `load_bible_context` (lore/style/world_rules/timeline + tokoh +
    lokasi + ringkasan bab yang disetujui); `has_usable_bible` (perlu ≥1 tokoh;
    tidak pernah mengada-adakan bible).
  - `texting.py` — `complete_novel_json`: dispatch mock deterministik bila
    `text.name == "mock-text"` (tugas arc_outline/chapter_draft/chapter_revise/
    editor_critique, flag kendali `mock_draft`, `mock_draft_words`,
    `mock_unknown_name`, `mock_revise_fixes`, `mock_critique`,
    `mock_critique_fail`); selain itu delegasi ke `complete_json` provider asli.
    `adapters.py` TIDAK disentuh.
  - `novelos/db.py` — model baru `ArcOutline` (unique per proyek+arc) + kolom
    `Project.chapter_target_words` (migrasi idempotent dari `init_db`).
  - `novelos/core/registry.py` — `"novel": "novelos.rooms.novel.room"` di `_LOADERS`.
  - `novelos/autonom/worker.py` — `_handle_produce_chapter` ditulis ulang: menjalankan
    pipeline penuh sebagai langkah tercatat (prepare → budget_check → architect →
    write → edit → propose_canon); hasil `awaiting_approval` bila lolos,
    `needs_attention` bila loop habis; flag mock + `max_regen` dibaca dari payload
    job; charging per panggilan via `budget_ledger.reserve`.
- Perbaikan bug selama tes: session staleness — pipeline menulis lewat session
  sendiri sementara path Runner memegang episode di session lama, sehingga
  `produce` membaca status "draft" yang usang. Diperbaiki dengan expire episode
  di session pemanggil setelah tiap panggilan pipeline (helper `_run` di room).
- Tes (`tests/rooms/novel/`, semua mock text — TIDAK ada panggilan API berbayar):
  `test_agents.py` 13, `test_pipeline.py` 8, `test_worker.py` 5, `test_room.py` 3
  = 29 tes, semua lolos. Mencakup: loop terbatas di max_regen=2 → needs_attention;
  canon tidak berubah tanpa approve (approve menerapkannya); ekspor ditolak tanpa
  approve lalu ok setelah approve; resume tidak mengulang langkah; budget di atas
  cap → paused_budget tanpa draf; Architect sekali per arc (bab ke-2 memakai
  outline lama); target kata per proyek; bible kosong gagal keras; bab di luar
  outline gagal. Smoke test `/tmp/smoke_novel.py` lolos (bab 1 + 2, outline dipakai
  ulang, bible tidak berubah).
- Verifikasi:
  - Suite penuh: **151 passed, 1 warning dalam 495,81 dtk**
    (`venv/bin/python -m pytest tests/ -q`, 29 Nov) — 120 (98 lama + 22 Fase 1)
    + 29 Fase 2 novel + 2 Pollinations (dari konsolidasi). 0 gagal.
    1 warning = deprecation httpx lama (Starlette TestClient).
  - `tests/core/test_import_rules.py` tetap hijau (bagian dari suite penuh).
- Yang BELUM teruji live: produksi bab asli dengan Lebrel live (Fase 3); mailbox
  Firebase + Drive auto-save (butuh kunci dari Tuan — kode selesai, belum ada kunci).
  Semua tes Fase 2 memakai mock text; tidak ada panggilan Lebrel dalam tes.
- Fase 3 TIDAK dimasuki. Repo lama (`novelos-push/Novel.os`) TIDAK disentuh.

## 2026-11-29 ~20:20 — Firebase mailbox LIVE + perbaikan EnvironmentFile systemd
- Kunci SA novelos-vm dibuat (roles/datastore.user saja), JSON di
  secrets/firebase-service-account.json (chmod 600) + backup Drive.
- API Firestore di-enable; database (default) Native, asia-southeast2, dibuat.
- Tes tulis-baca-hapus Firestore LULUS. Mailbox end-to-end TERBUKTI: worker
  polling Firestore dan mengeksekusi perintah (tes 'ping-test' ditolak
  unknown action + ditandai processed, 0 error SSL).
- BUG DIPERBAIKI: systemd MENGABAIKAN EnvironmentFile yang path-nya tidak
  ternormalisasi. `@REPO@/../fase0a-proxy.env` mengandung `..` sehingga worker
  TIDAK pernah dapat proxy vars dan gRPC Firestore gagal SSL
  WRONG_VERSION_NUMBER (journal: "EnvironmentFile= path is not normalized,
  ignoring"). Perbaikan: unit pakai `@PROXY_ENV@` (path absolut
  ternormalisasi /home/hatch/workspace/fase0a-proxy.env); bootstrap.sh
  `install_unit` kini substitusi @PROXY_ENV@ juga. JANGAN pakai `..` di
  EnvironmentFile systemd.
- Drive auto-save MASIH nonaktif (butuh kunci Drive terpisah — belum ada).
- Fase 3 TIDAK dimasuki (butuh Story Bible asli dari Tuan).

## 2026-11-29 ~22:30 — Gerbang konsistensi + composer (22 template) DISAMBUNG ke pipeline manhwa
- Gerbang karakter kini berlaku di jalur produksi: `_step_render` mengoper `s`
  ke `artist.render` (karakter tanpa referensi approved -> ValueError ->
  produce() mencatat needs_attention di langkah "gate", bukan "provider");
  `scene_frame_prompts` mengoper `s` ke `scene_frame_batches` (ValueError
  yang sama). Keputusan desain (Opsi A): gerbang TETAP ketat — sample
  Kael/Vorn/Lyra dibuat lolos dengan cara placeholder-nya di-approve di
  `sample.py` saat seed (bukan dengan melemahkan gerbang). Opsi B (gerbang
  hanya bila karakter punya referensi) DITOLAK: karakter tanpa referensi
  akan generate tanpa referensi sama sekali, diam-diam menggagalkan gerbang.
- Composer DISAMBUNG ke pipeline (baru: `novelos/rooms/manhwa/pages.py`):
  `_step_assemble` kini selain video MP4 juga merakit HALAMAN KOMIK per
  adegan dan menyimpannya ke storage (`pages/epNNN/sceneNN.jpg`).
  Template dipilih dari jumlah panel adegan: 1 photo-full, 2 manga-2v,
  3 manga-3, 4 manga-4, 5 grid-32, 6 manga-6, 8 manga-8, 9 photo-grid-9;
  7 dan 10+ TIDAK ada template -> fallback tumpuk vertikal lama
  (`composition.compose`, TIDAK dihapus). Rasio kanvas dipilih per template
  supaya crop seminimal mungkin (uniform -> crop 0%; grid-32 worst <35%).
  Lettering: balon narasi/dialog (sfx dilewati di template, digambar
  fallback) via auto_lettering/render_lettering; width_frac 0.6 + size
  16/20 agar kata utuh (pelajaran Gambit: 0.24 terlalu sempit, kata
  terpotong di tengah).
- Proof end-to-end (episode sample, mock): produce -> awaiting_approval,
  12/12 shot lolos; halaman template scene1 manga-4, scene2 grid-32,
  scene3 manga-2v, scene4 photo-full; halaman fallback (7 panel) tumpuk
  vertikal + dialog/SFX digambar kode lama. Semua halaman DILIHAT dan
  diverifikasi: kata utuh, balon di dalam slot. Catatan jujur: balon di
  slot mock (landscape, kecil) terlihat besar menutupi sebagian figur
  tengah — itu sifat renderer hasil ekstrak (padding elips 1.32x) +
  artefak mock (figur di tengah); di art portrait asli (Gambit) balon
  muat lebih baik (terbukti di 4 halaman Gambit). SFX tidak jadi balon
  di template (sesuai aturan Agent 3) tapi tetap digambar di fallback.
- Tes: `tests/rooms/manhwa/test_pages.py` 21 tes baru (template choice,
  canvas crop 0%, lettering, fallback, gerbang di pipeline, halaman
  assemble). Suite manhwa penuh: **77 passed**. Suite repo penuh:
  **185 passed, 3 failed** — ketiganya tes autonom yang berasumsi "tidak
  ada kunci Firebase" (mailbox/drive skipped), padahal kunci SA sudah ada
  di VM sejak 29 Nov 20:08 sehingga mailbox available=true; KEGAGALAN
  LINGKUNGAN yang sudah ada, bukan regresi (tidak ada kode autonom yang
  disentuh).
- Halaman proof: ~/workspace/your_files/novelos-pipeline-hal-template.jpg
  (scene2 grid-32) + -scene1/3/4 + novelos-pipeline-hal-fallback.jpg.
- Yang BELUM: DB produksi belum punya kolom status (baru via init_db
  berikutnya); approve di produksi adalah aksi Owner terpisah; tidak ada
  QC wajah otomatis (tidak satu pun repo yang diteliti punya); Fase 3
  novel (bab asli Lebrel live + Story Bible asli) masih menunggu Tuan.
