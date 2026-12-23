# Rias Visual QA v0.1
Python 3.11+, Pillow >=10 (already a NovelOS dependency). No API, no network, no render, no paid services.

`python -m pip install -r requirements.txt` if Pillow is absent.
`python -m unittest -v`
`python qa.py demo/manifest.json demo-report` (expected exit 2: human review pending).

For real production: export the locked script, sentence timings from narration alignment (not guessed from word count), actual planned shot intervals, SRT, asset credit manifest and all quote occurrences into the JSON format demonstrated in demo/manifest.json. Paths are relative to the manifest directory. Keep input untouched; output directory must be new. Use adapter.from_clips in NovelOS to reuse its crossfade timeline and SRT builder, writing SRT to a NEW staging path. Do not call compose_video before QA. No changes to existing repository or Rias revision.

Open index.html and contact-*.jpg on mobile (keep thumbnails in same folder). For every sentence inspect ALL shown assets, literal/metaphorical fit, subject, context, continuity, subtitle timing and quote evidence. Record a human decision keyed by the hash printed on each card, e.g. {"HASH":{"decision":"approve","reviewer":"human name","reason":"specific evidence"}} in reviews.json. Reject with decision reject. Run again with a new output directory and --reviews reviews.json. Exit 0 = PASS or PASS_WITH_WARNINGS (review warnings before render); 2 = FAIL/PENDING; 3 = invalid input. Approval is self-attested, not authenticated. Founder approval still applies. No automatic publishing.

Defaults chosen for pilot: 1–8s shots, max 3 uses per identical file, 40 chars/line, 2 lines, 20 chars/sec, 99% sentence visual coverage. Adjust shot thresholds in manifest. Quote list must be exhaustive, including speaker, source, locator, overlay_text, verified_by. Source/license metadata must be manually checked against originals; policy PD/CC0/CC BY from Rias. This is a metadata gate, not legal verification. Exact file hash only, not perceptual duplicate detection. SRT comparison ignores punctuation/case; no speech recognition, burned subtitle inspection, or actual quote overlay verification. Sentence timing and quote inventory are supplied by Rias, not independently extracted. Contact sheet is planned shots, not rendered frames. No live production assets were provided/tested.

## Source audit
- agents/rias.json blob e87cc5baaf691d897b2cea15b4fbd186759d1bb5: existing daily asset research/contact sheet/credit manifest; reuse them. Do not redo definition-of-human revision.
- novelos/libs/media/video.py blob 0b29ee35687a5fde01219aa09e5e16da921d8a12: reuse _timeline/build_srt; evenly spaced cues are not speech alignment; crossfade may overlap subtitles.
- novelos/rooms/explainer/assemble.py blob c94ccc3a5b33ad7a69391db29512ad71f4261b7d: one clip per panel; insert external gate before compose_video.
- novelos/rooms/manhwa/quality.py blob 4da34bb42b6c6f666a0d4074b0ad96bb1cd3c4d3: existing flat/size/previous-byte checks; new gate covers timeline and cross-episode-plan reuse within one video.
- pyproject.toml blob 9b2514a66c5049a1af4d6542a0192fc228b39c3a: Pillow dependency already present.
Adapter inspected against source, not executed against installed NovelOS. Full repo regression not run. Standalone tests in TESTS.txt.
