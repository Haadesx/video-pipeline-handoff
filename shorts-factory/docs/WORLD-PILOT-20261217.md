# World pilot — 2.5D cutaway "world" (touchscreen), 2026-12-17

The NoMargin-style route (experiments/ref-reel-T05yxD8eE3M) built end to end for one
10-second proof: ONE illustrated set → depth-split layers → a camera path → callouts,
captions, pulse FX.

## What exists

| piece | path |
|---|---|
| world illustration (Krea2, seed 41, 1152×2048, 2.6 MB) | `experiments/world-pilot-touch/world.png` (+ prompt_world.txt, world_grid.png) |
| depth → layer builder (Depth Anything V2 Small, MPS, tts-top venv) | `experiments/world-pilot-touch/build_layers.py` |
| 6 RGBA depth-band layers + depth.png + layers.json | `remotion/public/world/touch/` |
| the world description (layers, 3 shots, cameras, callouts, captions, fx) | `remotion/src/data/world-touch.json` |
| callout tag (box + leader line + dot, springs) | `remotion/src/kit/Callout.tsx` |
| the renderer (parallax layers, camera, FX, captions, StageFinish) | `remotion/src/shots/WorldFilm.tsx` (Root: `id="WorldFilm"`, 300 f) |
| proof render | `remotion/out/world-touch-proof.mp4` (10.0 s, 300 f, 1080×1920, 30 fps, 15.0 MB) |
| contact sheet | `remotion/out/world-touch-proof-contact.jpg` |

Run: `./experiments/tts-top/venv/bin/python experiments/world-pilot-touch/build_layers.py`
then `cd remotion && ./node_modules/.bin/remotion render src/index.ts WorldFilm out/world-touch-proof.mp4 --concurrency=4`.

## How the world works

- **Layer split by depth quantile.** depth = Depth Anything V2 Small (24.8 M params),
  normalised p2–p98, split into 6 bands by depth quantiles; each layer = the full RGB
  image with an alpha window over its band (soft edge 35 % of band width). Sort order
  far → near (layer_0 … layer_5); `layers.json` keeps `center` = mean depth per band.
- **Parallax.** k = 0.45 + 0.85·center (≈0.46 far … 1.11 near). One shared zoom
  `s = 1.03·z·z^(0.10·(k−0.8))` + a depth-scaled pan (`px·k`, `py·k`): the pan is the
  main depth cue (shot 2 pans 36 → 64 px, ≈40 px relative between far and near).
  (An earlier per-layer zoom `z^(0.6+0.5k)` was dropped — 12 % differential
  doubled the art's edges and read as ghosting.)
- **Camera.** Each shot is a look-at: `{cx, cy, z, px, py}` from → to, eased with
  `EASE.sweep` (inOutQuad); shot n's `to` equals shot n+1's `from` → one continuous
  10 s move (wide → electrode layer → contact).
- **Anchor projection.** Callout anchors are world pixels (the 1152×2048 image);
  `project()` maps them through the same layer transform each frame, so the dot
  rides its layer; label boxes are screen-fixed.
- **FX.** warm contact pulse (radial gradient, screen blend) + cyan ring, 2 cycles
  at period 26 f in shot 3, both anchored at the contact.
- **Type.** Callout tag: dark rounded box, 3 px border, Helvetica Neue 800 34 px,
  leader line draws over 10 f, dot pops (spring), fades over the last 8 f of the shot.
  Caption: 58 px 800 Helvetica Neue, white with black text-shadow, `em` substring in
  #ffd84d, in 8 f / out 6 f, bottom 232 px.
- **Finish.** reuse `kit/Stage.tsx` StageFinish (animated grain 4.5 % + vignette).

## Measured (vision reads)

- still @f150 (shot 2, electrode callout) — 8.5/10: "polished, broadcast-ready
  science/tech explainer frame".
- still @f60 (shot 1) — callout + caption intact, no seams.
- still @f262 (shot 3, contact) — 7.5/10; caption was reading "…the grid feels where" → fixed to "knows where".
- 12-frame sequence read — 5.5/10 first cut → **6.5/10** after: captions continuous
  (17 of 300 frames captionless, all in the in/out fades or ≤4-frame boundaries),
  callout fade-out, depth-scaled pan, light differential zoom.

## What still reads weak (next pass)

- **The mechanism isn't shown**: the grid "knows where" but no cell lights, no
  row/column readout, no charge moving to a controller. Needs a selected-cell FX
  (grid-cell highlight + trace to a chip) and a 4th shot.
- Art limits from the Krea2 image: the electrode layers are wavy "ribbons" not a
  clean orthogonal grid; the finger hovers slightly above the glass; the science
  caption "TOUCH = CHARGE" is loose (capacitance change, not charge).
- Callouts could track a highlight; one callout per shot is thin vs the reference's
  5; add "DISPLAY", "BOARD", "GLASS" blows in later.
- No narration / SFX in this proof (drawn captions only); a real episode would take
  the TTS pass and cut to the clock like IllustratedFilm.
