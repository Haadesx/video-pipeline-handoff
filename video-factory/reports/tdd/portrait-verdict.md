# Portrait QA pilot — verdict

Runtime banner: Hermes Agent, provider custom, model deepseek-v4.1-flash (primary session runtime; not a fallback runtime).
Date: 2026-12-12 (EST). Repo: /Volumes/Auxilary/Hermes/video-factory, HEAD 0fad56c.
Owned files changed: src/contentfactory/stages/verify.py (modified), tests/test_cf_portrait_qa.py (new).
Evidence: reports/tdd/portrait-*. No commits, no staging, no changes to unrelated files. Originals untouched.

## What changed

1. Contact sheet FFmpeg 9.1 fix — `-vsync 0` no longer exists in FFmpeg 9.1
   ("Unrecognized option 'vsync'"); replaced with `-fps_mode passthrough` in
   `contact_sheet()`. Verified: 3x2 tile of 360-wide portrait frames encodes to
   1080x1280 JPEG on ffmpeg 9.1 (was `StageError: contact sheet failed`).
2. Collision gate actually runs — `collision_check()` executes the existing
   `verification/collision_gate.mjs` headlessly (node + cached chrome-headless-shell)
   whenever `build/composition/index.html` is present; `--out qa/collision-gate.json`,
   `--min-text 20`. Stale result file deleted before each run ("no old evidence").
   Fails on: gate error/timeout, missing/empty/invalid result, any failure code
   (collisions or COVERAGE), status != PASS, samples <= 0, or
   max_text_fragments < 20 (empty coverage). Skips honestly, naming the renderer,
   only when no HyperFrames composition exists (ffmpeg/remotion episodes).
3. `video_sha256` — sha256 of exactly `artifacts/final.mp4` is written into
   qa/report.json (top level).
4. Subtitle sidecar — `export_srt()` writes qa/captions.srt from the captions IR
   using frame offsets (`start_frame/fps`, absolute timeline). Scene-relative
   cue documents are normalised via timings `start_frame` and reported in
   `relative_scenes`. Refuses (StageError -> failing `subtitle_sidecar` check,
   no file) on: overlap, end <= start, negative start, cue beyond total_frames,
   empty text, missing cues, and frame-vs-seconds disagreement > 0.05 s.
   Old sidecar is unlinked before each attempt, so a refusal can never leave a
   stale passing artifact. StageResult outputs include qa/captions.srt only on success.

## Cue-offset investigation (real captions documents)

- build/captions.json stores absolute `start_s` and absolute `start_frame` for
  every scene; timings scene `start_frame` equals the first cue's start_frame.
- Frame and seconds agree within 16.7 ms everywhere (wifi-airtime max drift
  0.015875 s; retry-loop-pilot 0.016667 s). The residual is the documented
  audio clamp: `end_s` is min(frame_end, audio_end), so `end_s` can precede
  `end_frame/fps` by up to one frame. The SRT therefore uses frame offsets as
  the authoritative times; with the 0.05 s consistency gate both documents pass.
- wifi-airtime SRT: 19 cues, 00:00:00,000 -> 00:00:39,867 (last frame 1196),
  0 overlaps, 0 mismatches against the 19 caption cues (frame-exact).

## TDD evidence (RED -> GREEN)

- RED (baseline reproduction): reports/tdd/portrait-red-verify-baseline.txt —
  `env -u PYTHONPATH python3 -m pytest tests/test_cf_verify.py -o addopts='' -q`
  -> 2 failed, 1 passed, rc=1. Both failures: `assert 'fail' == 'pass'` /
  `assert 'fail' in {'pass','pass_with_skips'}` from
  `StageError: verify: contact sheet failed: Unrecognized option 'vsync'.`
- RED (new tests, no implementation present): reports/tdd/portrait-red.txt —
  14 failed, rc=1 (contact-sheet StageError; missing export_srt/collision_check;
  missing video_sha256).
- GREEN (targeted): reports/tdd/portrait-green.txt —
  `pytest tests/test_cf_portrait_qa.py tests/test_cf_verify.py -o addopts='' -q`
  -> 17 passed, rc=0. Ruff on both owned files: All checks passed.
- Full suite (final tree snapshot): reports/tdd/portrait-full-suite.txt —
  `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q`
  -> 773 passed, 0 failed, rc=0 (historical brief baseline was 618 collected /
  2 failed; the tree gained concurrent worker suites meanwhile).
- Canonical gate: reports/tdd/portrait-make-test.txt — `make test` -> all gates
  PASS except the pre-existing `FAIL profile: plugins empty` (unrelated profile
  plugin install; brief says leave it), rc=2 before pytest runs. Collision gate
  inside gates: retry-loop-pilot composition PASS, 0 failures over 206 samples;
  both negative controls fail for the right codes.
- Protocol review: reports/tdd/portrait-review.txt — later run: tests passed,
  11 files changed by concurrent workers; repo-wide ruff reports 24 pre-existing
  findings outside the owned files (owned files clean).

## Pilot re-verification on a scratch COPY (wifi-airtime, portrait 1080x1920)

Copied episodes/wifi-airtime -> .cache/portrait-pilot-copy/wifi-airtime
(final.mp4 sha256 identical before/after; originals untouched). Stage run log:
reports/tdd/portrait-pilot-wifi-airtime.txt.

- report overall: FAIL, 12 pass / 1 fail / 0 skipped, failed = ['text_collisions'].
- video_sha256 in qa/report.json: a1ab7a45df4358f5c88856877cbc1e63fabbce9b0f1f4f8fedfdb440afcbc6bc
  = exact encoded file (matches the original copy's final.mp4).
- All non-collision gates pass: duration 39.879 s, 1080x1920, 30 fps, yuv420p,
  48 kHz aac, loudness -14.67 LUFS, true peak -2.17 dBTP, av offset 0.012 s,
  caption coverage 1.0, black runs none, contact sheet qa/contact-sheet.jpg.
- subtitle_sidecar: pass, 19 cues, duration 39.867 s, relative_scenes [].
- text_collisions: FAIL — 252 TEXT_OVERLAP over 734 samples, max 26 text
  fragments (result qa/collision-gate.json). All 252 hits lie inside the
  delivered video window (t 0.8-33.4 s). Breakdown, cross-checked with
  extracted frames of the delivered MP4:
  - GENUINE VISUAL DEFECT (confirmed on frame at 30.0 s, path
    .cache/portrait-frames/wifi-30.0.png): two SVG annotations print at the
    same anchor — "waits its turn" and "buys position, not speed" both at
    y=582.9, x 599.2/514.5 -> 6,673 px^2 full overlap, 72 samples,
    26.3-33.4 s (7.1 s continuous). Visible double-print in the encoded file.
  - Terminal panel (60 hits, 19.0-24.9 s): the 3-line wrapped bullet "only one
    radio can talk at a time" runs into the next bullet's line box (19.4 px
    rect overlap, 560-2071 px^2). Frame at 22.0 s shows letters separated but
    crowded (no blank-line gap); real layout tightness, not illegible glyphs.
  - Kinetic text (120 hits: At/freezes 145-169 px^2, 8pm/freezes 303-353 px^2,
    while/reads 294-411 px^2, 0.8-4.8 s): rect intersections are ~2 px of
    line-box bleed at h=104.5 px line boxes (y 567.65..672.19 vs
    670.23..774.76). Frame at 3.0 s is clean — line-height artifact of the
    existing gate, not a delivered-video collision.
  Gate not relaxed and not modified (verification/collision_gate.mjs is outside
  this pilot's ownership); verify reports the gate's own result and detail.

## Known gaps

- The gate's measured composition duration is 73.333 s while the delivered
  video is 39.879 s (GSAP global timeline longer than the sum of section
  durations, 39.9 s). Samples beyond 39.9 s re-examine the final section; no
  failure originated outside the delivered window, but the oversampling is a
  gate quirk, not investigated further (out of ownership).
- Only wifi-airtime was re-verified on a copy. retry-loop-pilot was exercised
  only through `make test` gates (collision PASS, 0/206 samples).
- SRT scene-relative normalisation is covered by a synthetic fixture; the two
  real documents in-tree are absolute (`relative_scenes: []`). Bad offsets are
  negative-tested for overlap, frame-vs-seconds disagreement, and stage-level
  refusal with no sidecar file.
- make test's pytest half never ran because the unrelated `profile: plugins
  empty` gate failure stops make before pytest; the full pytest suite was run
  directly (773 passed) as instructed.

## Exact tests run

- env -u PYTHONPATH python3 -m pytest tests/test_cf_verify.py -o addopts='' -q (RED, 2 failed / 1 passed)
- env -u PYTHONPATH python3 -m pytest tests/test_cf_portrait_qa.py -o addopts='' -q (RED, 14 failed)
- env -u PYTHONPATH python3 -m pytest tests/test_cf_portrait_qa.py tests/test_cf_verify.py -o addopts='' -q (GREEN, 17 passed)
- env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q (773 passed)
- make test (gates: 1 unrelated profile failure; pytest not reached)
- ruff check on the two owned files (clean)
