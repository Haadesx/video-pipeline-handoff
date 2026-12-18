# Animation standards — sourced

Compiled 2026-12-17 from four evidence files (each with quotes, URLs and retrieval dates):

| File | Covers | Size |
|---|---|---|
| `research/animation-A-classic.md` | Disney's 12 principles (Thomas & Johnston, *The Illusion of Life*, 1981); Richard Williams, *The Animator's Survival Kit* (2001) — timing/spacing method | 302 lines |
| `research/animation-B-designsystems.md` | Material Design 3, Apple HIG Motion, IBM Carbon, Nielsen Norman Group, Adobe Spectrum | 446 lines |
| `research/animation-C-video-pacing.md` | givemotion, showtime, Manim refs, explainer pacing studies, measured Shorts retention | 439 lines |
| `research/animation-D-anatomy-appeal.md` | hand/finger anatomy (measured drawings, instructor consensus, clinical anthropometry), appeal research, studio practice | 383 lines |

**Rule of the house:** a rule here is only as good as its citation. Numbers marked **[project]**
are our choices, not published law. Anything without a citation is an open question, not a rule.
The v1 draft (`ANIMATION-GUIDELINES.md`) was written before this research and is superseded by
this file plus the evidence files.

---

## 1. The canon — twelve principles (Thomas & Johnston 1981)

Provenance (A §1.1): the material is chapter 3 of *The Illusion of Life* (pp. 47–69); the familiar
numbered list of twelve is a later distillation (Animation Toolworks) that the authors endorsed on
their own site (frankanollie.com, "Principles of Physical Animation"). Cite the book for content,
the authors' site for the list.

The twelve, with the authors' own one-liners (verbatim definitions in A §1.2):
squash and stretch · anticipation · staging · straight-ahead and pose-to-pose · follow-through and
overlapping action · slow-in and slow-out · arcs · secondary action · timing · exaggeration ·
solid drawing · appeal.

They supply the *direction* of every rule below; they contain no frame numbers and no pixel values
(A §1.4, §4.3).

## 2. Timing and spacing — Williams' method (A §2)

- **Timing** = how many frames an action takes; **spacing** = where the inbetweens fall inside
  those frames (A §2.2, ASK pp. 36–38). Same frames, different spacing = different weight.
- **Keys / extremes / breakdowns / inbetweens**; the spacing chart drawn beside the keys tells the
  assistant where each inbetween goes: tight marks = slow, wide gaps = fast (A §2.3).
- **Two ways to work**: pose-to-pose (keys first) or straight ahead; Williams recommends keys,
  then extremes (anticipations, contacts), then breakdowns, then inbetweens (A §2.4).
- **Arcs**: natural movement travels on curves (A §2.5).
- **Contact before squash** — the Preston Blair correction: the foot touches before the body
  squashes (A §2.6).
- **Nothing stops all at once**: parts finish at different times; overlap masses; stagger (A §2.9–2.10).
- **Anticipation** precedes the move (ASK pp. 274–275, in A §2.8).
- **Ones vs twos**: everything on ones is not automatically better; twos are a legitimate texture
  (A §2.11).

## 3. Motion parameters — what the published systems say (B)

**Easing** — all five sources agree linear motion reads mechanical (B §6 C1).
- Material Design 3 tokens: `standard` cubic-bezier(0.2, 0, 0, 1); `standard-decelerate` (0, 0, 0, 1);
  `standard-accelerate` (0.3, 0, 1, 1); `emphasized-decelerate` (0.05, 0.7, 0.1, 1);
  `emphasized-accelerate` (0.3, 0, 0.8, 0.15); legacy (0.4, 0, 0.2, 1) (B §1.3).
  **Status:** M3 Expressive moved to springs — the easing/duration system is "no longer maintained"
  (B §1.1) → cite as published-but-legacy; prefer springs in Remotion.
- IBM Carbon: productive `standard` (0.2, 0, 0.38, 0.9), `entrance` (0, 0, 0.38, 0.9),
  `exit` (0.2, 0, 1, 0.9); expressive `standard` (0.4, 0.14, 0.3, 1), `entrance` (0, 0, 0.3, 1),
  `exit` (0.4, 0.14, 1, 1) (B §3.2).
- Direction rule (B C3, §7.2-1): entrances decelerate and land soft; exits accelerate; something
  that stays on screen and moves uses in-out. NN/g: entrance ~300 ms vs exit 200–250 ms.

**Durations**
- NN/g: most animations 100–500 ms; simple feedback ~100 ms; modal 200–300 ms; 400 ms is "very slow",
  for large-screen moves; 500 ms+ feels like a drag (B §4.2).
- Carbon tokens: 70 / 110 / 150 / 240 / 400 / 700 ms by job; audit band 90–120 ms for micro
  interactions (B §3.3–3.4).
- M3 tokens: short 50–200, medium 250–400, long 450–600, extra-long 700–1000 ms, 50 ms steps (B §1.4).
- **Duration scales with distance/size** of the change (M3, Carbon, NN/g — B C2).
- **0.1 s causality rule** (NN/g): a response must start within 0.1 s of its cause (B C10).
- **Beats land on the narration** — our own application: any motion answering a beat word should
  begin within 100 ms of that cue (B §7.2-4) [project mapping of the 0.1 s rule to narration].

**Springs**: M3's spring migration is the current official direction (B C8); use Remotion
`spring()` for anything with weight; keep overshoot for playful registers, not text
(B §7.3 / §1.6).

**Apple HIG** (B §2): add motion purposefully; make it optional; brief and precise; avoid motion on
frequently repeated interactions; 30–60 fps for games; visionOS: sustained oscillation near
**0.2 Hz** is the sensitivity zone (keep pulses away from it — our emissive pulses at 0.5–1.5 Hz
are above that band).

## 4. Pacing numbers for video (C)

- **Hook** (C §4.1-1): something on screen at 0.0 s and moving by 0.1–0.3 s; first message readable
  by 0.3–1 s; first spoken word within 0.5 s; first cut/big change by 2.0 s; first frame informative,
  no black lead-in or logo sting.
- **Change-rate ladder** (C §4.1-3): element/beat-level every 0.4–1.5 s (vertical 0.4–0.8 s);
  shot/cut level in short-form every 2–4 s; explainer scene 3–6 s (~5 s, 12 scenes/min).
- **Stillness ceiling**: never >1 s without some motion (givemotion anti-pattern); showtime gates:
  >2.5 s still = WARN, >6 s = FAIL (C §4.1-3).
- **Reading hold**: ~1 s + 0.25–0.3 s per word (givemotion: 1 s + 0.25 s/word; showtime:
  `max(1.2, 0.3 × words)` s; label 0.8 s); diagrams/code need 1.5–2.5 s settled (C §4.1-4).
- **Word budget**: ≈ 2.5 words/s with 10–15 % slack → 60 s ≈ 128–150 words (C §4.1-5).
- **Length** (C §4.1-6): vertical short 15–45 s; 20–29 s Shorts keep the highest share of their
  length (45.0 %); <25 s Shorts take 68 % of views; feed placement 20–45 s is the supported band.
- **Holds keep living** (C §4.1-7): a hold is not a freeze — slow push 1.04–1.08, drift, or a live
  counter; one deliberate 1–2 s fully-still beat per video is the designed exception.
- **Transitions** (C §1.1/§1.2): 0.4–0.8 s, whip 0.3–0.5 s, morph 0.7–1.0 s; exits ~60–70 % of the
  entrance duration.
- **Stagger**: letters 15–25 ms, words 30–60 ms, items 60–100 ms (showtime) / 40–90 ms (givemotion);
  keep a group under 0.5–0.6 s; something over ~9 items = one wipe instead.
- **Overlap**: start the next move 0.1–0.3 s before the previous ends (C §1.1).
- **Reading speed ceiling**: ~3 words/s / 17 chars/s (C §1.2).
- **Sync**: place visual hits 1–2 frames (33–66 ms @30) before the beat or SFX transient; 60–70 % of
  motion on the beat grid feels musical, 100 % mechanical (showtime, C).
- **Retention, measured** (C §4.1-2): retention 0.93 at 5 s → 0.49 at 10 s; median half-audience
  point 9.9 s. The "first 3 seconds decide" claim is overstated by blogs; the collapse is 5–10 s.
  So the payoff machinery must start paying before second 10.

## 5. Drawing and anatomy (D)

Verdict table in D §0 — every claim checked against measured reference drawings, instructor
consensus, and clinical anthropometry (44 sources).

- **Length**: a finger is about **5 of its own widths** long tip→knuckle (D §0, D §1).
- **Taper**: measured per finger — middle ≈ 1/5, ring ≈ 1/3, index and little ≈ 2/5 narrower at
  the nail (D §1). (v1's "20–40 %" is fine as a range; outer fingers taper more.)
- **Segments**: drawing rule **3 : 3 : 4** (tip : middle : base) — use it for the drawn look; the
  bones measure ≈ 1 : 1.3 : 2.3, which answers a different question (D §2).
- **Creases** follow the joints: one to two short creases at the tip joint, an oval/double crease at
  the middle joint (D §3).
- **Nail**: ½–⅓ of the last segment (sources span ¼–½), on the **back** face, **narrower than the
  finger ≈ 3/5–3/4** of its width, **rounded** — near-square W/L ≈ 0.91–1.04, transverse curvature
  radius 5–11 mm (D §4).
- **Palm side convex (fat pads), back side straight/bony** (D §5).
- **On press the pad compresses and widens; skin bunches at the joint** (D §6). The **4–8 %**
  flatten is **[project]**, bracketed by UI precedent ("a few percent, not a cartoon's fifty") and
  a 13 % jelly-button squash; contact anchoring + overshoot-settle are the cited invariants.
- **Knuckle arc**: joints sit on curves peaking at the middle finger; straight parallel rows are
  the #1 stiffness tell (D §10-2).
- **The fingertip/pad is the only soft region**; width still narrows toward the tip (D §10-4 —
  replaces v1's "widens again into the pad").
- **Never invent a hand**: studio practice is a pose library + pre-authored corrective variants per
  joint angle (D §9) — which is what `library/*.json` already does; extend it with corrective poses
  rather than freehand per shot.

**The sausage test** (D §7): a uniform rounded rectangle fails — no taper, no segments, no nail,
no pad deformation.

## 6. Appeal (D §8)

- T&J's definition: appeal is charisma/readable design, not a style (A §1, #12; D §8).
- HCII 2025 experiment (n=22): **proportions dominate perceived appeal**; exaggeration was not
  significant; palette was negatively associated — flagged as a tension with v1's "warm subject in
  a cool world" claim, to be A/B'd rather than assumed (D §8).

## 7. What is [project], not sourced

From A §4.3, B §7.2, D §10:
- The specific frame counts (snaps 4–8, moves 10–18, reveals 20–36 @30 fps) — project translations
  of the ms bands; they sit inside the published windows except reveals (667–1200 ms) which use the
  expressive/long band (B §7.3).
- ≥8 beats per 5 s and "no gap ≥ 0.6 s" — our stricter rung of the element-level 0.4–1.5 s rule.
- Caption numbers (≥72 px, ≥1 s before end, ≤2 lines, ≤18 chars) — portrait layout from the
  pipeline's own preset, supported directionally by givemotion (≥56 px landscape) and showtime's
  17 chars/s ceiling (C §4.3).
- Camera/depth (3–8 % push, parallax 0.25/0.6/1.0/1.3×, blur 2–6 px) and light/material
  (single light, contact shadow + rim, 3-layer glow, grain 3–5 %) — modern practice, evidence
  is showtime/givemotion camera grammar; no classic source.
- Emissive pulse rate 0.5–1.5 Hz — ours; Apple's caution is only that it must not approach 0.2 Hz.

## 8. Conflicts and how they resolve (C §4.2, B §7.3)

- **Explainer length**: Wistia 1–5 min vs showtime 60–180 s vs agency 60–90 s → for feed placement
  with a cold audience the supported band is 20–45 s.
- **"First 3 s"**: Tier C/D blog consensus; the only measured curve says the drop is 5–10 s. Keep
  the sub-second hook rule; don't spend all attention on second 3.
- **NN/g's UI restraint vs an expressive film**: restraint applies to within-beat motion (short,
  one lead, unobtrusive), not to the film being expressive (B §7.3).
- **M3 easing is legacy** (springs now).
- **Zebracat/Galloway stats**: use for direction, never as gate thresholds (2023 data).

## 9. Open questions (C §4.4, D, A §5.4)

- No Tier-A audience data for animated code-driven Shorts specifically.
- 2023 VVSA bands vs the 2025 algorithm change.
- Loop-ending lift: no published number.
- Optimal length inside 20–45 s for a narrated animated explainer — format band only.
- Williams' page numbers are from the 2001-edition OCR capture; re-verify against the 2012
  Expanded Edition before quoting page numbers in public.
