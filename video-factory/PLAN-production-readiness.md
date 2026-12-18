# Production readiness plan — faceless technical explainer factory

Written 2026-11-09. Every number below is measured, not estimated. Sources:
`research/faceless-video-20261106/lanes/01..08` (8 research lanes, artefacts on disk),
`verification/results/kai-metrics.json` (our render, same instrument as the reference),
`verification/results/{collision-gate,motion-density,G5}.json`.

## 1. The reference channel, measured (Kai Explains, 8 videos, 18,590 frames)

| Property | Measured value |
|---|---|
| Content type | **99.4–100 % flat motion graphics, 0 % footage, 0 % AI video, 0 % screen recording** |
| Background | `#080808` in **100 %** of sampled frames, all 6 long videos |
| Colour | top 8 colours = 93–95 % of pixels; saturation 0.20–0.22; frame luma 19.6–23.4 |
| Text density | median **3–7 words** on screen; p90 13–18 |
| Type scale | largest glyph **4–7 % of frame height** (43–76 px cap at 1080p); single number may own 47–50 % |
| New visual state (element level and above) | **11.4–16.7 per minute** (one every 3.6–5.3 s) |
| Micro changes | **128–168 per minute** |
| Frames still | **69–76 %** |
| Hold durations | median **1.2–1.4 s**, p90 4.6–5.2 s, **longest 11–13 s** |
| Hard cuts | 0.4–0.74 per minute (one every 80–150 s) |
| Layout-level rebuilds | **1.2–2.25 per minute** (full-width rows appearing, 9–11 % of frame) |

The structural signature: **a stack of full-width rows, each row one claim.** A row appears, its
elements build inside it in ~300 ms bursts, the frame then *holds*. The frame is still most of the
time and the stillest moments last 11–13 s.

## 2. Where our render actually sits (same instrument, `final.mp4`, 63.5 s)

| Metric | Kai | Ours | Meaning |
|---|---|---|---|
| element+ changes / min | 11.4–16.7 | **51.0** | we are 3–4× busier than the reference |
| micro changes / min | 128–168 | **172.0** | at or above |
| frames still | 69–76 % | **62.8 %** | we move more |
| median hold | 1.2–1.4 s | 1.6 s | fine |
| p90 hold | 4.6–5.2 s | **2.1 s** | we never let the viewer settle |
| longest hold | 11–13 s | **3.4 s** | same |
| layout-level changes / min | 1.2–2.25 | **0.0** | **missing entirely** |
| hard cuts / min | 0.4–0.74 | **0.0** | **missing entirely** |

Verdict: **motion is not the problem — structure is.** The render is already denser than the
reference. What it lacks is the reference's ability to *rebuild the frame*: every one of our
changes happens inside a fixed layout, so it reads as twitching text rather than as an argument
being built. The `<2.5 s static run` target proposed by the consultant is **wrong for this
reference** and is retired (Kai holds 11–13 s).

## 3. How the work is actually done in this niche (confirmed)

- The viral "made with Claude" cluster is **code, not a video model**: Claude/Codex write an HTML +
  animation timeline, a headless browser captures frames, ffmpeg encodes. Confirmed by the
  creators' own captions and reels that show the source code (lane 6).
- **MCPs are plumbing** (file access, asset search, browser control), not the source of quality.
  No channel in the 25-channel sweep credits an MCP-based video generator (lane 2).
- The tools are commodity; the differentiator is **editorial grammar**: claim rows, type scale,
  colour discipline, hold rhythm, and sound design (lanes 1, 3, 6).
- Lane 3: our stack (HTML + seekable GSAP + headless Chrome + ffmpeg) is the same architecture the
  commercial tools ship. Recommended pin: **HyperFrames 0.9.26** (determinism seeded from 0.9.25;
  we run 0.7.63, which predates the seeding fix).

## 4. Readiness by stage (honest)

| Stage | Status | Evidence |
|---|---|---|
| Deterministic render (HTML/GSAP/Chrome/ffmpeg) | **100 %** | byte-identical re-renders, `make test` |
| Transcript + captions + timing | **95 %** | whisper.cpp, caption anchoring, G3 gate |
| Voice (Kokoro) + loudness | **90 %** | −15.24 LUFS / −2.37 dBTP; prosody is the known weakness |
| Composition / scene layout | **70 %** | three components work; layout is fixed per scene |
| Visual grammar (claim rows, type scale, colour) | **25 %** | 0 layout-level changes vs 1.2–2.25/min |
| Motion system | **70 %** | shot plan + camera; density already above reference |
| Sound design / music | **10 %** | no music bed decision, no cue sheet |
| End-to-end automation (`vf run`) | **30 %** | stages raise NOT_IMPLEMENTED, no runners.py |
| QA gates | **55 %** | collision gate, G5, motion; G7/G8/G9 absent |
| Publishing / distribution | **5 %** | none |

Aggregate ≈ **58 %**. The remaining 42 % is concentrated in visual grammar, sound, and the
automation spine — not in the renderer.

## 5. Plan

### P0 — Instrument (done)
`verification/kai_metrics.py` grades any render against the reference on the reference's own
instrument. Every phase below is accepted or rejected by this file plus the collision gate.

### P1 — Claim-row layout engine (the actual fix)
Replace per-scene fixed layouts with a **row stack**: each claim is a full-width row that enters
with its own build sequence, pushing/reflowing the ones above. Acceptance:
- layout-level changes **≥ 1.2 / min**
- element+ changes **11–17 / min** (down from 51 — fewer, bigger, meaningful)
- frames still **≥ 0.69**
- p90 hold **4.5–5.5 s**, longest hold **≤ 13 s**
- collision gate 0 failures

### P2 — Type and colour conformance
Render-time checks against the measured envelope:
- median words on screen 3–7, p90 ≤ 18
- largest glyph 4–7 % of frame height; one "hero number" per video may reach 45–50 %
- background `#080808`; three accents; top-8 colour share ≥ 0.90; saturation 0.18–0.25
- 0 % photographic frames (no b-roll, no stock, no AI video — matches the reference exactly)

### P3 — Renderer pin
Move to HyperFrames **0.9.26** (never < 0.9.25), lockfile-pinned, changelog read before each bump.
Keep HTML + GSAP authorship; adopt the free GSAP plugins (SplitText, DrawSVG, MorphSVG, MotionPath).

### P4 — Sound design
Voice: keep Kokoro (Apache-2.0, inline IPA — the phoneme control is what makes technical terms
survive). Add: a music bed decision, a cue sheet driven by the beat grid, and measured loudness
per section. Acceptance: music present through ≥ 90 % of runtime, ducked −12 dB under narration,
no section louder than the reference's −15 LUFS profile.

### P5 — Automation spine
`vf run` executes topic → script → scenes → voice → compose → gates → render → master, resumable
per stage, with a per-video cost ledger and a fail-closed budget guard. Acceptance: one command
produces a finished episode from a topic string with no manual step, and re-running it reuses
completed stages.

### P6 — QA gate set
Add the missing gates: offline behaviour (G8), budget guard (G7), handoff (G9), and a
"reference-conformance" gate that runs `kai_metrics.py` and fails the build outside the envelope
from P1/P2.

## 6. Sequence and cost

P1 → P2 → P6 (conformance gate) are one arc and produce a visibly different video. P3 is a
half-day risk item that should land before P5 (the automation should not be written against a
renderer version we are about to replace). P4 is independent. P5 is last because it multiplies
whatever quality exists.

No phase is accepted on "it looks better". Each is accepted on the numbers in §5, produced by a
file on disk.

## 7. Consult review, 2026-11-09 (ChatGPT, adversarial pass)

Verdict: **"Your measurements justify investigating variation in visual structure and hold duration.
They do not justify a claim-row engine."**

### 7.1 What the consult corrected in this document

- **Over-interpreted zero.** At the reference's measured layout rate, a 63.6 s clip expects
  **1.27–2.39 layout events**; under a Poisson sanity check P(0) is 9–28 %. Zero hard cuts is
  expected 46–65 % of the time. Absence of layout changes is *interesting, not decisive*.
- **The real signal is the hold distribution, not raw motion.** Median hold is already longer than
  the reference (1.6 s vs 1.2–1.4 s); what is missing is the upper tail — p90 **2.1 s vs 4.6–5.2 s**,
  longest **3.4 s vs 11–13 s**. Translation: the pilot is *uniformly* busy, with a narrow temporal
  vocabulary, rather than simply too fast.
- **Numerical contradiction in P1.** The reference rebuilds the layout roughly once every 27–50 s.
  A row engine that reflows on every claim beat (4–6 s) would produce 10–15 layout changes per
  minute — several times the reference. Row reflow is not inherently storytelling.
- **Replacement pacing principle:** "A frame should change when the viewer's mental model needs to
  change, not because a timer has expired." The <2.5 s static rule is retired as a universal
  constraint; the hold distribution stays as a diagnostic.
- **Cargo-cult flags accepted:** a music bed is not inherently an improvement; a fixed −12 dB duck
  is not an intelligibility specification; the HyperFrames 0.9.26 pin is a compatibility decision,
  not a quality prerequisite (0.9.25 seeded render randomness on 8 Nov; 0.9.26 is filenames/Studio).
- **Cargo-cult flag rejected on evidence:** the consult warned that "47–50 % of frame height" might
  be width or bounding-box area. Lane 1's OCR table records *largest glyph, % of frame height*
  explicitly, so the reading stands.

### 7.2 Revised mechanism list

| # | Mechanism | Status after review |
|---|---|---|
| 1 | Claim sheet | **KEEP, with changes** — claims and narration from the writer |
| 2 | Claim-row layout engine | **DELETE as a mandate** — rows become one optional composition |
| 3 | Hero-number moments | **KEEP, selective** — only when the figure is the narrative focus |
| 4 | Reference-conformance gate | **DEMOTE** to diagnostic/regression, never a hard fail on histogram noise |
| 5 | Sound design | **DEFER** until the visual prototype wins a blind comparison |
| 6 | Automation spine + pin | **DEFER** (pin is compatibility, not quality) |
| — | **Semantic storyboard** | **ADD** — a visual-planning pass per claim: comparison, progression, transformation, causal diagram, hero number, or held text |

### 7.3 Revised order

1. Freeze a golden evaluation set and calibrate the instrument against it.
2. **Three-way ablation, no new architecture** — same 40–60 s excerpt, identical narration, type,
   palette and sound: A = current composition, B = manually authored claim rows,
   C = two or three deliberately authored semantic compositions (one comparison/diagram, one
   meaningful layout transition). Blind review, no variant labels.
3. Only if C wins does the semantic storyboard become a component. Only if B wins do rows become a
   controlled primitive, re-tested on a second topic.
4. Everything else waits for that result.

Acceptance for the ablation: 4–5 of 5 reviewers prefer C over B → do not build the row engine.
