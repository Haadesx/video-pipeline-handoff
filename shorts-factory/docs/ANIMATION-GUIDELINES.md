# Animation quality guidelines (draft v1, 2026-12-17) — SUPERSEDED

> **Superseded the same night by `docs/ANIMATION-STANDARDS.md` + `docs/research/animation-{A,B,C,D}*.md`.**
> This v1 draft was written from memory before the research; the standards file cites where each
> rule is actually published. Kept because the four evidence files map their findings to this
> file's section numbers (§1–§10).

Written after the owner rejected two things: the SVG/GSAP films ("animation is really terrible")
and the first Remotion pilot ("the finger looks like a fucking sausage"). The point of this file is
to stop guessing: every rule below is something an animator can obey and a critic can check.

Sources: the 12 principles (Thomas & Johnston, *The Illusion of Life*, 1981 — widely restated for
motion design in 2026 roundups), hand-anatomy drawing guides (Proko, Clip Studio tips, graphite guide),
and Remotion's own API (`spring`, `interpolate`, `Easing`).

## 0. Two separate bars — never trade one for the other

1. **Craft** (does it move like a real thing?) — easing, weight, follow-through, arcs, squash.
2. **Appeal** (do you want to look at it?) — clear idea, warm design, a consistent world, a little
   humour. A technically smooth shot with no appeal is still mediocre; a charming shot with linear
   tweens is still amateur. Both are pass/fail.

## 1. The twelve principles, translated to a Remotion shot

| # | Principle | Rule for this channel | Remotion implementation |
|---|---|---|---|
| 1 | Squash & stretch | Whatever touches something deforms: the fingertip pad flattens on the glass (~4–8 % height), the glass gives a hairline ring; volume preserved (width grows as height shrinks) | `interpolate(frame, [contact, contact+4, contact+10], [1, 0.93, 1])` on a wrapper; never scale non-uniformly on a bitmap |
| 2 | Anticipation | Before a big move, a short opposite move: finger dips 6–10 px up before the press; glow fades up 3 frames before the ripple | place the pre-move 3–6 frames before the beat word |
| 3 | Staging | One idea on screen at a time. Exactly one element leads; background dims or holds; nothing else moves in the same window | only one `spring()` per beat is in flight; others hold or drift < 2 % |
| 4 | Pose to pose | Author key poses first, then interpolate — never "wander" from a formula | key frames list `[t0, t1, …]` per element |
| 5 | Follow-through / overlap | Parts stop at different times: glass ring keeps expanding after finger stops; charge settles a few frames later; caption word highlight lags the word by 2–3 frames | stagger offsets 2–6 frames; separate springs per sub-part |
| 6 | Slow in / slow out | **No linear tween anywhere.** Every move is eased or spring-driven | `Easing.out(Easing.cubic)` for entries; `spring({fps, frame, config:{damping: 14–22, stiffness: 120–220, mass: 0.6–1.2}})`; `interpolate` with `easing:` always set |
| 7 | Arcs | Anything that travels a distance moves on a curve, not a straight line: a charge hops node to node along a slight arc; the finger approaches on a 3–6° tilt | two-axis interpolate with different easings, or quadratic bezier sampled per frame |
| 8 | Secondary action | A supporting motion: a small shadow deepens as the finger comes; a dust mote drifts; the highlight shifts when the camera moves | 2–4 low-amplitude loops (`Math.sin(frame/… )`) that never compete with the lead |
| 9 | Timing | Snaps 4–8 frames (press, crack), moves 10–18 frames, reveals 20–36 frames; a hold never exceeds 12–15 frames except the final landing | convert to frames at 30 fps and write them in the plan |
| 10 | Exaggeration | The reaction is slightly bigger than life: the ring is 1.6× the contact width; glow saturates for 2 frames | in the plan, state how much bigger |
| 11 | Solid drawing | Every drawn object keeps its volume and perspective: glass has thickness, grid is a plane in perspective, finger has 3 segments | draw side faces/edges; one-point perspective grid; no flat stickers |
| 12 | Appeal | One warm shape in a cool field, a clear silhouette, a consistent palette, and one small human touch per film | see §3 |

## 2. Anatomy — the sausage test (why the pilot read as "terrible")

A finger drawn as a uniform rounded rectangle fails immediately. Reference facts (drawing guides
agree on all of these):

- A finger is about **five of its own widths long** from tip to knuckle; it **tapers** toward the
  tip — the tip is ~20–40 % narrower than at the knuckle.
- **Three segments**, lengths about **3 : 3 : 4** (tip : middle : base). The joints sit where the
  segments meet; the creases follow them: one straight crease at the tip joint, an oval/double
  crease at the middle joint, faint lines at the knuckle.
- **The nail** is ½–⅓ of the last segment, on the **back** face (not the tip), **narrower than the
  finger** (≈ 3/5–3/4 of its width), and **rounded** (a cylinder section), never a flat rectangle.
- **Palm side is convex** (fat pads, soft curves), **back side is straight and bony**.
  When a finger presses, the pad **compresses and widens** (squash), and the skin bunches at the joint.
- The fingertip **widens again slightly into the pad** before the nail.
- **Never invent a hand from scratch**: draw from a reference photo or a measured sheet
  (`library/fingertip.json` history; when a reference is unavailable, write the numbers above into
  the code as comments and place points from them).

A rectangle + a circle highlight is not a finger; it is a sausage. If a viewer could describe the
subject as a food, the anatomy is wrong.

## 3. What makes it likeable (appeal), not just correct

- **One warm subject in a cool world.** Skin tone is the only warm body colour in a cyan/blue field;
  that contrast is the eye's anchor.
- **Clear silhouette at phone size**: the subject fills at least a third of the frame's width when
  it acts (`if you can't tell what it is from a paused frame at 30 % size, it's too small`).
- **A consistent world**: same palette, same light direction, same grid/background, every shot.
- **One surprise per film** (a glow, a tiny wobble, a word in colour) — not per shot.
- **Generosity**: the material reacts (glass shines, grid breathes); nothing is a dead flat fill.
- **Rhythm**: constant slow drift plus discrete beats — never perfectly frozen (that reads as a
  stall) and never everything at once (that reads as noise).

## 4. Camera and depth

- Every shot has a **slow continuous camera move** (a 3–8 % push or 1–2 % drift over the shot,
  eased at the ends) — the frame never sits still.
- **Depth layers** at different speeds: background (0.25×), mid (0.6×), subject (1.0×), foreground
  particles (1.3×). Parallax is what makes 2D look expensive.
- **Focus**: blur the layer behind (2–4 px) and/or in front (3–6 px) of the subject.
- One **camera beat** may arrive on the narration word: a 6–10 % punch-in or a quick settle.
- No cuts inside a shot; shot-to-shot transitions should be motivated (a wipe along a grid line, a
  zoom out to a wider view) rather than a hard cut.

## 5. Light and material

- **One light direction per film**; a rim highlight on the subject's edge facing it.
- **Contact** shows: soft dark contact shadow where the finger meets the glass + a specular
  highlight where it presses.
- **Glass** = translucent body + 1–2 px bright edge + a diagonal sheen band + a faint reflection
  of the finger; none of those is optional.
- **Glow is layered**: core (white, small) → halo (tinted, blurred 10–30 px) → bloom spill
  (very low opacity, large). Cheap glow is one blurred circle; good glow is three.
- **Grain ~3–5 % and a vignette**: removes the flat digital look.
- **Emissive things pulse at 0.5–1.5 Hz** and never linearly ramp.

## 6. Captions & typography

- Caption lands **≥ 1.0 s before** the shot's end; never cut by the shot boundary.
- Word-level reveal tied to the narration clock; 1 highlighted word per cue max, warm colour.
- Size at 1080×1920: **≥ 72 px**; line height 1.15; max 2 lines, ≤ 18 characters per line.
- Keep text inside the bottom 20 % but above the platform safe area; never overlap the action.

## 7. Pacing arithmetic (30 fps)

- A 5 s shot = **≥ 8 distinct beats** (a beat = something arrives, lands, changes state or reacts)
  with no gap between beats ≥ 0.6 s (except the deliberate final hold, ≤ 0.5 s).
- Beat placement: 0.0–0.3 s something moves; the main action on the narration word(s);
  the reaction 0.1–0.4 s later; the settle in the last 0.6 s.
- Holds are for comprehension, not emptiness: while holding, the camera still drifts and one
  secondary motion (glow pulse / grain) is alive.

## 8. The critic's checklist (pass/fail, written to be measurable)

Frames are rendered per shot and reviewed as a **sequence**, not a contact sheet:

1. **Stillness**: longest window with < 0.5 % pixel change ≤ 0.5 s. (Frame-diff on consecutive frames.)
2. **No linear**: grep the source for tweens without an ease/spring; a `linear` easing is a fail.
3. **Anticipation present**: at least one reverse pre-move before each major beat.
4. **Settle**: after the main move, one overshoot-and-return (spring or manual) is visible.
5. **Overlap**: ≥ 2 elements finish at different frames (stagger).
6. **Squash on contact**: the subject's silhouette changes shape at impact (measurable: bounding-box
   aspect ratio changes ≥ 3 % at the contact frame).
7. **Anatomy**: the subject passes §2 (taper, segments, nail, pad compression). Ask a blind reader:
   "what is this a drawing of?" — a wrong or food answer fails.
8. **One lead**: at no frame do two independent large moves overlap.
9. **Depth**: at least 3 parallax layers with different speeds, plus one blurred layer.
10. **Light**: one light direction; contact shadow + rim highlight present.
11. **Caption timing**: appears ≥ 1 s before end; ≥ 72 px; one highlight.
12. **Appeal**: a stranger (blind to the script) says what is happening and stays to the end.

A shot ships only when it passes 12/12. The owner is the final judge — these are the pre-checks that
stop the obvious failures from reaching him.

## 9. Remotion notes (what the pilot taught us)

- `spring({ frame, fps, config: { damping, stiffness, mass } })` for anything with weight;
  `interpolate(frame, [a,b], [x,y], { easing: Easing.out(Easing.cubic), extrapolateRight: 'clamp' })`
  for timed moves; **never** use the default linear easing.
- `useCurrentFrame()` only renders; all state must be a pure function of the frame
  (`Math.random()` → seed it; `Date.now()` never).
- `Sequence` for elements that arrive later; `AbsoluteFill` layers + CSS `perspective`/`translateZ`
  for depth; `filter: blur()` on a layer for depth of field.
- Duration: 150 frames at 30 fps took 12.8 s to render (0.085 s/frame) — cheap enough to iterate.
- Keep components small and named after what they draw (`Finger`, `Glass`, `ElectrodeGrid`);
  anatomy and proportions live in one file (`anatomy.ts`) so the numbers are reviewable.

## 10. Next steps this unlocks

1. Rewrite the TouchHero pilot as **v2** against this file: proper three-segment finger with nail and
   pad squash, node-to-node charge hop on an arc, layered glass, caption timing rule, 12-point critic
   pass.
2. Then the animator contract for the pipeline: a component kit (`Finger`, `Glass`, `Grid`, `Glow`,
   `Caption`) + TSX output, the prompt carries §1–§7, and the critic scores §8.
