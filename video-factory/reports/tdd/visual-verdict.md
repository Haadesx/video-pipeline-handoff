# Visual verdict — Video Factory portrait animation

Runtime: Hermes on macOS, deepseek-v4.1-flash (custom provider), CLI session, 2026-12-12.
Repo: /Volumes/Auxilary/Hermes/video-factory, branch main, base 0fad56c (shared tree; other workers
were landing scout/pilot/QA changes concurrently — see counts).

Verdict: DONE. All new behavior is covered by tests that failed first, the full suite is green on the
final tree, and the headless Wi-Fi composition shows vertical illustrated stages, a legible frame 0,
and zero flow/edge-label collisions.

## Files changed (only owned paths)

- `src/contentfactory/stages/storyboard.py` — visual direction now reaches props; research.json
  opening_visual/hook/payoff fed to the first/last beat; display-phrase gate (≤ 8 words, no copied
  paragraph); invented-number gate for KineticText and FlowDiagram display text; component-variation
  rule (third identical scene is retried once, then refused); portrait node-label length gate.
- `src/videofactory/render/components.py` — portrait FlowDiagram rewritten as three large vertical
  cards with original inline vector symbols, arrow packets that travel the real cubic paths, side
  routing for cycles/skips, no-stop-word badge/styling on plain sinks; opening scene enters from 90 %
  opacity so frame 0 is legible (TerminalPanel, MetricLineChart title, FlowDiagram, KineticText);
  portrait connector contrast bump. Landscape layout untouched (guarded by test).
- `src/contentfactory/prompts/storyboard.md` — display-phrase, first-frame, no-invented-number and
  variation rules.
- `tests/test_cf_visual_direction.py` — 21 new tests (positive and negative).
- `reports/tdd/visual-*` — RED/GREEN/review/proof evidence and sampled frames.

No other file was edited; no commits, no staging, no episode changes.

## TDD evidence

| Step | Artifact | Result |
|---|---|---|
| RED before implementation | `reports/tdd/visual-red.txt` | `pytest tests/test_cf_visual_direction.py`: **17 failed, 4 passed**, exit 1; failures are real assertions (missing visual direction in props prompt, research ignored, long narration accepted, invented "40%" accepted, no variation rule, no portrait label gate, horizontal layout, no symbols, colliding labels, no packets, bogus stop badge, hidden first frame). Guards that already held passed (landscape layout). |
| GREEN after implementation | `reports/tdd/visual-green.txt` | `pytest tests` → **775 passed**, 0 failed, exit 0 (all other workers quiet at that moment). |
| Reversal (terminal modifier assertion added after first GREEN) | `reports/tdd/visual-red-2.txt` | Implementation forced back to "sink is terminal": the test **fails** on `vf-flow-node--terminal`; file restored (sha256 identical), test passes again. This proves the assertion bites; it is not claimed as a test written first. |
| Final tree | `reports/tdd/visual-final-run.txt` | Direct `pytest tests` on the final tree → **780 passed**, 0 failed, process exit 0 (54.4 s). Earlier same-session runs on this code: 775 and 778 passed, 0 failed. A 14:52 rerun briefly caught one failure in `tests/test_cf_scout.py` (scout worker's untracked in-flight file, never touched here); it passed in isolation and the suite is green again after that file settled. My scope: 21/21 new tests, 142/142 across the 10 storyboard/render modules, both exit 0. Fixture rebuilt after the final clamp yields byte-identical proof PNGs (sha256). |

Before/after: my measured baseline at session start was **618 collected, 616 passed, 2 failed**
(`tests/test_cf_verify.py` contact-sheet `-vsync` option, unrelated FFmpeg errors being fixed by the
QA worker) — `reports/tdd/visual-baseline.txt`. Final: **778 passed, 0 failed**. The +160 tests are 21
of mine plus other workers' concurrently landed tests and the two FFmpeg fixes; the raw counts are in
the evidence files.

## Exact commands and exit codes

```sh
. scripts/env.sh; export TMPDIR=$PWD/.cache
env -u PYTHONPATH python3 -m pytest tests/test_cf_visual_direction.py -o addopts='' -q   # RED exit 1, GREEN exit 0
env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q                             # exit 0 (775 / 778 passed)
env -u PYTHONPATH python3 -m pytest tests/test_cf_flow_portrait.py tests/test_cf_storyboard_portrait.py \
  tests/test_render_components.py tests/test_cf_stages_write.py \
  tests/test_cf_storyboard_budget.py tests/test_cf_prompts.py -o addopts='' -q          # 72 passed
make test                                                                              # exit 2: only "FAIL profile: plugins empty" (preexisting profile plugins gate, not touched)
~/.hermes/hermes_protocol.sh review                                                    # verdict pass, tests pass; lint failures are in other workers' files
env -u PYTHONPATH python3 -m ruff check src/contentfactory/stages/storyboard.py \
  src/videofactory/render/components.py tests/test_cf_visual_direction.py               # exit 1: one pre-existing unused import (CAPTION_MIN_PX, present at HEAD), no new lint errors
```

Final hashes: storyboard.py `6db47bf7…`, components.py `bea48916…`, test file `94afdb86…` (sha256,
2026-12-12 14:51 EST).

`make test` evidence: the repo collision gate passes with 0 failures over 206 samples and both
negative controls bite; the gates stop only at the pre-existing "profile: plugins empty" failure the
brief told us not to change (`reports/tdd/visual-make-test.txt`). `make test` therefore did not reach
its pytest step; the direct pytest commands above are the suite evidence.

Headless proof: `reports/tdd/visual-proof.md` (+ frames, frame stats, collision JSONs). Summary: 8
sampled frames at 0–27 s, all non-blank (YMAX 208–229); frame 0 legible; portrait stages vertical with
inline symbols and travelling signal dots; the three old horizontal edge-label collisions
("waits its turn" vs "buys position, not speed", 6.6–7.1k px²) are gone; flow-only collision gate =
0 overlaps, 0 clipped. Remaining overlaps in the fixture are the old episode's KineticText and
TerminalPanel, identical before and after.

## Behavior delivered

- Portrait FlowDiagram: three large stacked full-width stages (972 px wide on 1080), 44 px labels,
  a meaningful original inline vector symbol per stage chosen from its id/label (router, neighbours,
  channel, queue, listen, pause, voice, phone, device, pipe, gauge, signal, play, stop, generic),
  curved arrows that carry a moving packet dot along the real cubic path, side-channel routing for
  cycles and non-adjacent edges, edge labels on opposite sides of bidirectional pairs, focus/dim and
  callouts driven by the existing speech-cue reveal times. Non-linear graphs (converge, diverge,
  cycle) keep every declared edge and node.
- A plain sink is no longer badged or styled as a STOP; only a stage whose id/label names stopping
  keeps the badge (explicit `terminal` keeps the endpoint styling, never the badge).
- Opening scene (start_s = 0) enters from 90 % opacity with a small settle, so frame 0 shows content
  in TerminalPanel, MetricLineChart, FlowDiagram and KineticText; later scenes keep the old entrance.
- Storyboard: `on_screen` + `visual` now appear in the props prompt; `research.json`
  opening_visual/hook/payoff anchor the first/last beat; KineticText lines over 8 words or copying the
  whole narration are rejected once with the rule quoted; numbers not present in the narration are
  rejected for KineticText and FlowDiagram labels; a third consecutive identical component gets one
  explicit variation retry and then fails the stage; portrait FlowDiagram labels over 18 characters
  are rejected.
- Landscape FlowDiagram layout is unchanged (CSS, positions, marker, pulses); only the stop badge is
  now semantic and opening entrances start legible.

## Known gaps

- The new storyboard gates were exercised with a fake LLM only (no network, no paid calls in this
  brief), so prompt-following by a real model is unverified until the pilot runs.
- Variation is enforced as: one corrective retry, then a hard StageError on a third identical
  component. There is no silent auto-substitution.
- The invented-number gate is scoped to KineticText and FlowDiagram display text. TerminalPanel log
  lines and MetricLineChart series are exempt by design (illustrative log/data, and existing tests
  require counter/log numbers the narration does not speak); the chart carries its "illustrative
  data" note.
- The proof fixture reuses the old Wi-Fi `scenes.json` verbatim, so its beat-01 still carries the old
  duplicated kinetic narration. That is the pre-existing content the brief forbids changing; the new
  gate that would reject it is proven in unit tests instead.
- Portrait FlowDiagram still accepts 3 nodes through the storyboard gate (existing contract); the
  renderer itself lays out 1–5 nodes safely but 4–5 portrait compositions are not reachable through
  the stage.
- A short video render was not produced; proof is sampled stills, pixel stats, vision inspection and
  the text-geometry collision gate.
- Shared-tree noise: one intermediate full run hit
  `tests/test_cf_scout.py::test_authoritative_lookup_grounds_when_web_search_finds_nothing` (another
  worker's file). It passed in isolation and in the final full run; it is unrelated to these files.
- `make test` stops at the known "profile: plugins empty" profile gate (pre-existing; not changed per
  the brief). The ruff warning for unused `CAPTION_MIN_PX` in components.py is pre-existing.
