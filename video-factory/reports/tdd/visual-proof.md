# Visual proof — portrait mechanism animation, opening frame, edge labels

Runtime: Hermes on macOS, deepseek-v4.1-flash (custom provider), CLI session 2026-12-12 14:19–14:49 EST.

All artifacts below were produced locally, headless, from the repo's own Wi-Fi case. Nothing in
`episodes/` was modified. The temporary composition lives under `.cache/visual-proof/`.

## Fixture

- Episode copy: `.cache/visual-proof/episodes/wifi-airtime-visual/`
  - `scenes.json` copied verbatim from `episodes/wifi-airtime/scenes.json` (6 scenes, 9:16, 30 fps;
    old KineticText, four FlowDiagrams, one TerminalPanel).
  - Fixture-only `build/timings.json` and `build/captions.json` (5 s per scene, 6 short cues per flow
    scene so the composer's reveal/focus/callout timing is exercised; total 30 s).
- Composition: `.cache/visual-proof/episodes/wifi-airtime-visual/build/composition/` via
  `videofactory.render.compose.compose_episode` (pinned vendored GSAP + fonts; zero remote URLs).

## Sampled frames (headless, `hyperframes@0.7.63 snapshot`)

Frames at 0.0, 5.3, 6.6, 9.0, 12.0, 18.0, 22.8, 27.0 s, saved as
`.cache/visual-proof/frames/frame-NN-at-Ns.png`. Pixel stats (ffmpeg signalstats):

| frame | time | YAVG | YMAX |
|---|---|---|---|
| frame-00-at-0s | 0.0 | 34.14 | 208 |
| frame-01-at-5.3s | 5.3 | 32.19 | 229 |
| frame-02-at-6.6s | 6.6 | 35.07 | 229 |
| frame-03-at-9s | 9.0 | 34.70 | 229 |
| frame-04-at-12s | 12.0 | 34.86 | 229 |
| frame-05-at-18s | 18.0 | 36.26 | 229 |
| frame-06-at-22.8s | 22.8 | 35.22 | 229 |
| frame-07-at-27s | 27.0 | 34.92 | 229 |

The background is a near-black `#0B0D10` gradient (Y≈16); YMAX 208–229 proves lit text/vector
content on every sampled frame, including frame 0. No sampled frame is blank.

Copies for inspection: `reports/tdd/visual-frame-opening-0s.png`,
`reports/tdd/visual-frame-flow-converge-6.6s.png`, `reports/tdd/visual-frame-flow-cycle-22.8s.png`.

## Visual inspection (vision pass on the PNGs)

- Frame 0.0 s: the opening line is fully present and readable at frame one — "At 8pm your video call
  freezes while the speed test still reads full bars", "full bars" in accent blue. Not blank, not
  faded. (This scene's copy is the old episode's unchanged kinetic text; the new storyboard gate
  would reject that copy for a new episode — see the RED/GREEN tests.)
- Frame 6.6 s (converging graph, your router + neighbour routers → one channel): three full-width
  stage cards stacked vertically, each with its own cyan inline symbol (router with signal arcs,
  channel lane, two neighbour routers). Both "shares" labels readable, one on each side of the
  connector, no overlap, no clipping; all three cards neutral (no warning border, no STOP badge).
- Frame 22.8 s (cycle: streamer → queue → router and router → queue): all three edge labels present —
  "adds frames" (right of the upper connector), "buys position, not speed" (left side of the reverse
  connector), "waits its turn" (right side of the forward connector between the same two cards). No
  label-label or label-card overlap, no clipping, no STOP badge, neutral card borders. A cyan signal
  dot is visible travelling on a connector.
- Frame 27 s (divergent graph, bandwidth → queue and bandwidth → speed): three neutral cards, labels
  "buys" on the connector, moving cyan packet dot. No overlap, no clipping, no STOP badge.
- Frame 18 s (TerminalPanel from the old episode): renders as before; not part of this change.

## Collision gate (headless Chrome, text-fragment geometry)

Full 30 s composition, 1 s sampling, `verification/collision_gate.mjs`:

- Before this change (HEAD `components.py` in an isolated `.cache` copy): **19 TEXT_OVERLAP**, of
  which **3 are the old horizontal FlowDiagram edge labels colliding** ("waits its turn" vs
  "buys position, not speed", 6.6–7.1k px² at t=22–24 s) — the defect this brief names.
- After this change: **19 TEXT_OVERLAP**, **zero svg / zero flow overlaps**. The remaining 16 are
  pre-existing in the old episode and unchanged by design: 11–14 samples of the old 3-line
  KineticText (beat-01) and 5 samples of the old TerminalPanel (beat-04). The extra 3 samples at t=0
  are the same pre-existing KineticText geometry now *visible* on frame 0 instead of hidden behind a
  blank wipe-in.
- Flow-only composition (the four FlowDiagram scenes only, 71 samples at 0.5 s): **0 TEXT_OVERLAP,
  0 TEXT_CLIPPED, 0 OWNER_OVERFLOW**. The gate's only failure is `COVERAGE` (12 text fragments vs
  its 20-fragment floor), which is a whole-episode threshold, not a layout defect.

Raw results: `reports/tdd/visual-collision-full.json`, `reports/tdd/visual-collision-head.json`,
`reports/tdd/visual-collision-flowonly.json`.

`make test` also ran the repo's own collision gate on its fixture composition:
`PASS collision: composition has no text collision or clipped text [0 failure(s) [] over 206 samples]`
plus both negative controls (TEXT_OVERLAP, TEXT_CLIPPED) biting — see `visual-make-test.txt`.

## Reuse command

```sh
cd /Volumes/Auxilary/Hermes/video-factory
. scripts/env.sh
export TMPDIR=$PWD/.cache
env -u PYTHONPATH python3 .cache/visual-proof/build_fixture.py
npx --yes hyperframes@0.7.63 snapshot \
  .cache/visual-proof/episodes/wifi-airtime-visual/build/composition \
  -o .cache/visual-proof/frames \
  --at "0.0,5.3,6.6,9.0,12.0,18.0,22.8,27.0" --no-end --describe false
node verification/collision_gate.mjs \
  .cache/visual-proof/episodes/wifi-airtime-visual/build/composition/index.html \
  --step 1.0 --out .cache/visual-proof/collision-gate.json
```

The builder copy is at `reports/tdd/visual-proof-build-fixture.py`; it reads only the repo's
Wi-Fi `scenes.json` and writes only under `.cache/visual-proof/`.
