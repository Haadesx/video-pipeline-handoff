# Visual Art Direction Process (VF-FRESH-1301)

How the lead orchestrates competing art-direction studies and turns the winning direction into build-time constants for the renderer.

## Overview

The factory's visual quality depends on **object-level animation drawn from a tested parts library**, not on per-scene hand-authored pages. The art-direction process finds that library's look.

## Round 1: Three competing directions, same contract

- **Template:** `studies/_template/index.html` — self-contained HTML page, 1080×1920, 30 fps, 8 s, paused GSAP timeline registered as `window.__timelines["main"]`, two vendored links (`./vendor/fonts/local.css`, `./vendor/gsap.min.js`), no external assets, no `Math.random`, no CSS animation.
- **Contract:** `plan/visual/study-A.md` (dark studio), `study-B.md` (blueprint), `study-C.md` (warm flat) — same scene, timing, level numbers, safe areas; only palette and drawing style differ.
- **Render:** `bin/study_render.sh` → `studies/<X>/out/video.mp4` + `sheet-large.png` (4×3 contact sheet, 12 frames over 8 s).
- **Refusal control:** missing private package cache → exit 4, `cache=4` in `steps.txt`, no link created, no render. Verified by `make test` target `studyrender`.

## Round 1 judging: viewer-facing checklist (max 32)

**Part 0 — hard fails** (any disqualifies): frame one shows subject/charger/level; caption band empty except placeholder; nothing essential below y 1530; essential drawing inside x 54..1026; hero ≥ 0.4 frame height; ≥ 6 distinct visual states; final differs from first in object state; last 0.6 s holds; no fade-from-black/logo/intro; no external asset.
**Part 1 — owner's requirement** (0–2 each): recognisable subject; action (energy visibly moving); fast phase (12→80 % in 2.4 s); thinning (same stream narrows, not new graphic); creep (80→96 %); visible consequence (drawn change on battery); same object throughout; mechanism readable without words.
**Part 2 — creative bar** (0–2 each): palette discipline (≤ 3 accents, each one meaning); one dominant element + ≤ 5 words type at 360×640; text present and readable at frame one, held ≥ 2 s; motion physical/causal; no static stretch > 1.6 s before t=6.8; easing intentional; hero occupies frame above caption band; drawing quality (shapes look drawn, consistent strokes, clean at 1080 and 360).
**Part 3 — reproducibility** (tie-breaker): parameterised shapes for phone/battery/charger/cable/packets/gauge; states map to numeric channels (level 0–1, strength 0–1) + tone enum; no bespoke path art; glow/blur cost low; extends to ≥ 16 other objects.

**Decision rule:** drop hard fails → sum Part 1 + Part 2 (max 32) → require margin ≥ 3 → compare Part 1.2–1.8 row-by-row → Part 3.

## Round 1 result (VF-FRESH-1301)

| Study | Score | Strongest | Faults |
|-------|-------|-----------|--------|
| A dark studio | 23 | clear full end state | charger unrecognisable, hairline cable, symbol clipped by rising fill |
| B blueprint | 21 | consistent line style | reads as wireframe, gauge too small, weak ending |
| C warm flat | 26 | phone reads at a glance, looks designed | packets tiny specks, cable+charger merge into one lump |

**Decision:** object language = C's (chunky solid forms, two-tone flat shading, soft contact shadows, almost no thin outlines). B dropped. Shared faults in all three: moving energy too small; slowdown carried by title not picture; charger not recognisable alone.

**Turn the visual critique into testable properties.** Size the main subject by the active shape-aware rule below; keep motion cues, silhouettes, contrast and spacing independently testable.

## Round 2: field decision only

- **C2:** C's object language on warm daylight field.
- **D:** C's object language on dark dusk field (deep navy gradient, surface at y 1180).
- Both rendered clean. Reviewer score: C2 4.5/10, D 5/10.
- **Decision:** **C's object language on D's dark dusk field**, with lighter casing (#7C8FBE; D's #46557A sank into field) and field-tinted caption plate (#0B0F1C at 0.90).
- **No more free-hand scenes:** workers who cannot see output keep making same geometry faults. Renderer draws from library builders; nine properties hold by construction (tested on generated geometry). Storyboard model only picks objects, actions, numbers.
- **Every part reviewed by eye:** gallery tool renders each object kind and action to clip + contact sheet; lead reviews; corrections go back.

## Constants for the build (verdict-round2.md)

- **Field:** vertical gradient #1D2440 → #171D33 → #121729 → #0D111F; far band #232C4A@0.7; surface from y 1180 #1A2036 with 2 px edge #2E3960.
- **Object casing:** #7C8FBE / light #A3B3DA / shade #566690 (contrast ≥ 3:1 vs field).
- **Surfaces:** screen/paper cream #FBF3E6; empty container #D9C7B0; ink #243040.
- **Meaning colours (one each):** energy #FFC94D/#F2A93B; done #4FA36B/#2E7A4A; fault #E2574C; idle #8A93A8.
- **Display type:** Inter 700, cream #F7E9D8, ≤ 5 words, on screen from frame 1; numbers on cream, digits ≥ 120 px.
- **Contact shadow:** ellipse rgba(0,0,0,0.35), soft blur, under every grounded object.
- **Caption plate:** #0B0F1C@0.90, radius 16, x 96..872, y 1270..1530, text #AEB8CF.
- **Glow:** soft halo around packets/indicator lights only.

## Properties the renderer guarantees (each needs a geometry test)

1. Carriers generated ALONG link path at even spacing; none off-path, none overlapping (gap ≥ 0.4× carrier length); strong ≥ 34×56 px (≥ 6 visible), weak ≥ 24×40 px (1–2 visible, visibly slower); dark outline + tapering trail.
2. Rate change = three simultaneous cues on same objects: carrier count/size/speed; link inner stripe 14→4 px; rate indicator 5→1 marks.
3. Link ends in plug entering drawn port recess; never touches another object body.
4. Every object recognisable alone: charger = wall strip + socket plate + block with prongs in slots + indicator + link leaving block; min width 0.18 frame.
5. Symbol + rising fill never share colour or clip; symbol sits on badge above fill.
6. Level = fill + one large whole-number readout driven by same value.
7. Verify the main subject against the active object model, not a universal height floor: wide objects may overflow before reaching it. For a portrait layout using `object_lib`, evaluate `hero_measure(kind, size)` at full precision against the configured threshold. Center wide subjects horizontally and place supporting objects above or below them. Generate prompt and refusal ranges from `hero_min_size` rounded UP and `hero_max_size` rounded DOWN at the displayed precision. Revalidate both printed endpoints against the exact measure and safe box for every kind; ordinary rounding can recommend a size the renderer refuses. Test just outside the range too.
8. Frame 1 fully composed; last 0.6 s holds; final differs from first in objects, not just text/colour.
9. Nothing on screen without a job; no decorative shapes that could be mistaken for faults.

## Next: build-time packaging

`plan/visual/decision.md` → `architect-visual-build` writes packages:
- T1 object model (style-independent: `object_lib.py`, simulation, validation)
- T2 schema/registry (`scenes.schema.json`, `spec.py`)
- T5 storyboard contract/prompt/gate
- T3 object scene renderer (style-dependent, waits for decision)
- T4 statement scene (small, style-dependent)
- T6 compose integration + channel config + inline font faces
- T7 style guide

Each package: tests brief, impl brief, track.json (baseline = build suite count at launch). Run order T1 → T2 → T5 → T3/T4 → T6 → T7. Parallel where disjoint files.

---

*Recorded from VF-FRESH-1301 session, 2026-12-14. The process is reusable for any new visual mechanism the factory needs.*