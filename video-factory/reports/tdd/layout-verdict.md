# Layout verdict — portrait text geometry, coverage honesty, pilot number grounding

Runtime: Hermes Agent, macOS 27.2.1, provider custom, model deepseek-v4.1-flash (primary session runtime, not a
fallback), CLI session 2026-12-12 15:24–15:55 EST. Repo /Volumes/Auxilary/Hermes/video-factory, shared main,
uncommitted worker contributions present. No commit, no staging, no reset/checkout/stash.

## What was wrong (measured, then fixed)

Reproduced on a fresh scratch copy built from the episode's own measured `build/timings.json` and
`build/captions.json` (39.9 s, 1197 frames), not synthetic cue grids:

- KineticText portrait: `line-height: 1.18` at 84/104/132 px gives a 99.12 px line advance while the glyph box
  is 104.54 px tall. Any display line that wraps onto a second visual line bleeds 1.96 px into it.
  Owners: `vf-c--ktext vf-ktext--n3` — `At`/`freezes`, `8pm`/`freezes`, `while`/`reads`.
- TerminalPanel portrait: `.vf-term-line` was pinned to `calc(100% / 5)` = 139.20 px while a log bullet that
  wraps needs 174 px, so the second visual line ran 34.8 px into the next bullet.
  Owner: `vf-c--term` — `only one radio can talk at a time` / `your turn waits for the queue to drain`.
- Busy legacy composition: TEXT_OVERLAP ×38 at 0.5 s sampling (26 kinetic, 12 terminal), ×20 at 1.0 s.

Fix, both minimal and font-size preserving (no shrinking, no masking, no padding, no hidden labels, no gate or
threshold change):

1. `.vf-ktext-line` leading 1.18 → 1.28 (111.28 px advance against the 104.54 px glyph box, 6.75 px clearance).
2. `.vf-term-line` fixed fraction height → `flex: 1 1 auto` so each bullet owns the height its wrapped text
   needs; the unused `--vf-lines` inline variable was removed with it.
3. Research-backed number grounding extended to TerminalPanel (counter target, counter label, log lines) and
   MetricLineChart (title, axis label, note, series names, points) through the existing single bounded repair.
   Legacy and non-research episodes keep their old behaviour, so the shipped terminal/chart contract tests stand.
4. `reports/tdd/visual-proof-build-fixture.py`: E401/E402 repaired and the `shutil.rmtree` of an existing proof
   path replaced with a fail-closed guard — it can no longer delete or reuse `.cache/visual-proof`.

## Before / after

| composition | before | after |
|---|---|---|
| busy legacy Wi-Fi, step 0.5 (147 samples, max 28 fragments) | FAIL, TEXT_OVERLAP ×38 | PASS, 0 failures |
| busy legacy Wi-Fi, step 1.0 (74 samples, max 28) | FAIL, TEXT_OVERLAP ×20 | PASS, 0 failures |
| clean short phrases, fitted (`--min-text 1`) | PASS, 15 fragments | PASS, 15 fragments |
| clean short phrases, floor 20 | FAIL, COVERAGE only (15 < 20) | FAIL, COVERAGE only (15 < 20) — never padded |
| 16:9 landscape, both components | PASS, 0/31 samples | PASS, 0/31 samples |
| control `collision-fixtures/overlap` | FAIL TEXT_OVERLAP ×5 | unchanged (gate untouched) |
| control `collision-fixtures/clip` | FAIL TEXT_CLIPPED + OWNER_OVERFLOW | unchanged (gate untouched) |

The clean storyboard is geometrically clean in both states: its remaining red is the 20-fragment coverage floor
on a 15-fragment screen, reported separately rather than satisfied with invented text.

## Evidence

- reports/tdd/layout-red.txt — RED: 7 failed, 7 passed, exact command and raw assertions (layout-red.txt header).
- reports/tdd/layout-green.txt — 128 passed across the visual/render/storyboard suites.
- reports/tdd/layout-collision-summary.txt — coverage table, named owners, box model, controls.
- reports/tdd/layout-collision-*.json, reports/tdd/layout-negative-*.json, reports/tdd/layout-geometry-*.txt.
- reports/tdd/layout-full-suite.txt, layout-make-test.txt, layout-review.txt.
- Fixtures: `.cache/layout-proof-20261212T1525` (before), `.cache/layout-proof-20261212T1540` (after and
  landscape), builders `reports/tdd/layout-build-fixture.py` and `reports/tdd/layout-geometry-probe.mjs`.

## Tests run

- `env -u PYTHONPATH python3 -m pytest tests/test_cf_visual_layout.py -o addopts='' -q` → RED 7 failed/7 passed,
  then GREEN 14 passed.
- `env -u PYTHONPATH python3 -m pytest tests/test_cf_visual_layout.py tests/test_cf_visual_direction.py
  tests/test_render_components.py tests/test_render_compose.py tests/test_render_preset.py
  tests/test_render_motion.py tests/test_cf_stages_write.py tests/test_cf_flow_portrait.py -o addopts='' -q`
  → 128 passed, rc 0.
- `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` → 889 passed, 0 failed (90.35 s, final run at
  20:52Z). Earlier in the same session the shared tree showed 70 failures in the concurrent scout/factcheck work
  (20:39Z) and one transient failure while `src/contentfactory/pilot.py` was being edited mid-run (20:52Z); both
  cleared without any change from this worker, and this worker's modules appear 0 times in those logs.
- `make test` → rc 2, only the known pre-existing `FAIL profile: plugins empty`; collision gate PASS on its
  fixture composition (206 samples) with both negative controls biting.
- `~/.hermes/hermes_protocol.sh review` → verdict pass; its `pytest -x -q --tb=short` passed in 87.6 s. Its lint
  step is false because `ruff check .` reports 22 pre-existing findings across the repo; the only finding in a
  file touched here is the pre-existing F401 `CAPTION_MIN_PX` in components.py (present in HEAD, not introduced
  by this work, outside the permitted E401/E402 repair).

Reuse: `. scripts/env.sh; export TMPDIR=$PWD/.cache;`
`VF_LAYOUT_PROOF=$PWD/.cache/<new-dir> env -u PYTHONPATH python3 reports/tdd/layout-build-fixture.py`
then `node verification/collision_gate.mjs <composition>/index.html --step 0.5 --out <file>`.

## Remaining blockers and known gaps (not healthy)

- Nothing open inside this worker's scope. The shared tree is green at 889 passed / 0 failed, but two other
  workers were landing changes during this session (70 failures at 20:39Z and one mid-run transient at 20:52Z,
  all in their files), so this suite's state is only as fresh as the last run.
- The `hermes_protocol.sh review` lint step stays false on 22 pre-existing repo-wide ruff findings; none of them
  were introduced here.
- The gate's GSAP duration is 73.333 s while the delivered timeline is 39.9 s, so samples past 39.9 s re-examine
  the last section; every measured collision lay inside the delivered window.
- The legacy TerminalPanel still displays invented log numbers; the new grounding rule applies to
  research-backed episodes only, by design (legacy contract preserved). A new pilot emitting that terminal
  would be rejected after one bounded repair.
- No frame inspection was permitted or used; legibility is proven by the gate's text-fragment geometry only.
- `reports/tdd/visual-proof-build-fixture.py` now refuses to rebuild when `.cache/visual-proof` already exists;
  the historical proof and the reuse command in visual-proof.md remain valid, the script can no longer overwrite.
- A stray `.cache/layout-proof` created by a mis-targeted test run at 15:35 was removed in the same session; it
  held no prior evidence.

## Exact changed files

- src/videofactory/render/components.py — `.vf-ktext-line` leading (237), `.vf-term-line` rule (138),
  `.vf-term-body` markup without `--vf-lines` (351).
- src/contentfactory/stages/storyboard.py — `_display_error(..., grounded=False)` (167), TerminalPanel and
  MetricLineChart grounding branches (199–214), both call sites pass `grounded=bool(research)` (421, 444).
- src/contentfactory/prompts/storyboard.md — one sentence: research-backed counters/logs/chart points are
  checked like display text.
- tests/test_cf_visual_layout.py — new, 14 tests (geometry contract, headless gate, negative control, coverage,
  landscape, four storyboard grounding cases, two builder guards).
- reports/tdd/visual-proof-build-fixture.py — E401/E402 and the destructive reuse guard.
- reports/tdd/layout-build-fixture.py, reports/tdd/layout-geometry-probe.mjs and reports/tdd/layout-* evidence.
