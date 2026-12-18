# Remotion motion-graphics pilot — TouchHero

**Status: PROOF LANDED. Not wired into the pipeline** (per brief: nothing under
`factory/`, `stage/`, `prompts/`, `config.json`, `check.py`, `episodes/` was touched;
no git commit). This directory is self-contained: `.gitignore` covers `node_modules/`
and `out/`.

## What it is

One hero shot proving what Remotion (React-driven, frame-pure motion) can do versus the
current flat SVG + GSAP stage: a fingertip descends onto a glass slab, the electrode
grid under the glass lights up in a wave from the contact point, charge blooms and
shifts, ripples expand, the camera dollies in, and a caption lands.

- **Spec:** 1080x1920, 30 fps, 150 frames (5.000 s), h264 — verified by ffprobe.
- **Stack:** remotion 4.0.548 + @remotion/cli 4.0.548 + react 18.3.1 (node_modules
  APFS-cloned from `/Volumes/Auxilary/Hermes/video-factory/remotion`, chrome-headless-shell
  included). No three.js needed — pure React + SVG + CSS 3D transforms.
- **Typecheck:** `./node_modules/.bin/tsc --noEmit` → clean.

## Files

```
experiments/remotion-proof/
  package.json            pinned deps + render/typecheck scripts
  tsconfig.json           strict, bundler resolution
  .gitignore              node_modules/, out/
  src/index.ts            registerRoot
  src/Root.tsx            Composition "TouchHero" (150f, 30fps, 1080x1920)
  src/TouchHero.tsx       the whole shot (~600 lines, layered components)
  node_modules/           cloned (971 MB, APFS clone — no download)
  out/shot.mp4            2.7 MB — the deliverable
  out/contact-sheet.jpg   fps=2,tile=5x2
  out/frame-52.png, frame-76.png, wave-strip.png, descent-strip.png  QC evidence
  REPORT.md               this file
```

## Render

```bash
cd /Volumes/Auxilary/Hermes/shorts-factory/experiments/remotion-proof
./node_modules/.bin/remotion render src/index.ts TouchHero out/shot.mp4
# equivalent via npx: npx remotion render src/index.ts TouchHero out/shot.mp4
```

**Wall time: 12.8 s for 150 frames (~0.085 s/frame)** on the cached bundle
(first bundle ~5 s; three renders measured 13.3 / 12.9 / 12.8 s). Output 2.7 MB
(4.25 Mbit/s). Compare: the film's chrome-headless-shell SVG capture runs
~0.44 s/frame for three.js content — Remotion's per-frame React render + ffmpeg
encode pipeline is faster *and* declarative.

## ffprobe (final render)

```
codec_name=h264
width=1080
height=1920
r_frame_rate=30/1
duration=5.000000
nb_frames=150
```

## Motion beats (12 distinct, all frame-derived)

1. **Continuous camera drift** — sinusoidal x/y wander + 6.2% dolly-in over the full
   150 frames; every layer carries it at a different depth factor (0.3 bg / 0.93 grid /
   0.97 glass / 1.0 fx / 1.05 finger / 1.12 particles / 0.92 caption) → real parallax,
   never frozen.
2. **Fingertip descent** (f4–42) — eased entry with velocity-based motion-ghost trails
   while |v| > 18 px/frame; measured tip-y decelerates 96→5 px/2f (smooth ease-out,
   no slam).
3. **Impact press spring** (f42+) — `spring({damping:10, stiffness:160})` ≈26% overshoot:
   the tip pushes ~8 px past the surface, rebounds, settles by ~f66; finger squash
   (scaleY 0.93) rides the same press value; glass dimple + contact shadow scale with
   proximity.
4. **Contact flash** (f46) — quick radial bloom, 16-frame decay.
5. **Electrode lighting wave** (f48+) — 13x13 grid, ring-stagger 0.54 f/ring ≈ 18 ms
   (spec 10–25 ms); each node ignites with its own overshoot spring (scale pop), near
   nodes get a white flare that decays in 18 f; lit nodes then breathe/flicker on
   per-node phase. Pixel-verified centre-out propagation: annulus luminance at f52 is
   159 (centre) vs 48 (outer), each ring crosses baseline in ring order f46→f56.
6. **Wavefront annulus** — a blurred ring rides exactly with the stagger radius, so the
   propagation reads even in stills.
7. **Charge bloom + shift** (f50 bloom spring w/ overshoot; f70 shift spring) — glow
   travels +118/-52 px to a neighbouring node with comet-trail ghosts during transit.
8. **Secondary reaction spring** (f86) — smaller, bouncier spring (`damping:5.5,
   stiffness:240`) pulses the glow +16% then decays — the "reaction" beat.
9. **Three expanding ripple rings** (f52/64/76) — ease-out-cubic radius 26→560 px,
   opacity 0.75→0, stroke thins 5→1.2 px, dual-stroke (cyan + white core).
10. **Specular sweep** (f88–132) — skewed gradient band crosses the glass, clipped to
    the slab, opacity ramps in/out; glass edge glow brightens with wave energy.
11. **Caption word-spring** (f86+) — 7 words rise on individual springs
    (`damping:11, stiffness:130`, 3-frame stagger), "charge" in yellow with glow;
    underline accent sweeps in at f134. Full caption holds ~1.5 s (verified).
12. **Ambient life** — background grid plane drifts (two counter-moving layers), 30
    dust motes float on sine paths, 14 charge sparks launch from contact, animated
    film grain (feTurbulence seed = frame/2), vignette.

Everything is a pure function of `useCurrentFrame()` — deterministic, re-renderable
byte-for-byte, no clocks, no randomness at render time (seeded `rnd()` only).

## QC

- Contact sheet + full-res frames reviewed with vision: descent gradual, wave
  centre-out, caption legible with hold, no blank/broken tiles, no clipping, layers
  aligned. (Two early "pop" complaints were 0.5 s-sampling artifacts — disproved by
  the per-frame pixel measurements above.)
- `ffprobe` matches spec exactly (above).
- `tsc --noEmit` clean; `remotion compositions` lists TouchHero 30fps 1080x1920 150f.

## What Remotion bought over the SVG/GSAP stage

The current stage animates ~3 flat tweens per shot (`S.to()` with fixed durations and
sine eases) on one 2D canvas — the owner's "terrible" verdict is structural: GSAP
tweens are duration-based, so nothing can overshoot, settle, or react; there is no
camera (the stage fakes one with `S.cam` keyframes on a single plane), no depth
ordering beyond z-index, and every frame is hand-scripted JS that the critic must
guess at before seeing it. Remotion inverts that: motion becomes *declarative state*
(a pure function of the frame), so springs with real overshoot-and-settle are one
config object away, parallax depth is a per-layer multiplier on one camera value,
the 13x13 electrode wave is a 6-line ring-stagger map instead of 169 hand-tuned
tweens, and the whole shot is type-checked, diffable, and re-renderable deterministically
— 150 frames in 12.8 s end to end. The cost is a Node/webpack toolchain beside the
python factory and ~0.085 s/frame of React rendering, which is *cheaper* than the
existing chrome capture path; the real integration question is not render speed but
whether the animate stage should emit Remotion TSX instead of SVG+GSAP strings —
that is the decision this pilot exists to inform, and it is deliberately not made here.
