# WorldFilm — the 2.5D cutaway world pipeline (pilot, 2026-12-17)

Companion to the SKILL.md section `2.5D cutaway world — WorldFilm`. One Krea2 cutaway
illustration becomes a depth-layered set; a world JSON drives a 3-shot camera path,
callouts, captions and FX; Remotion renders it. Pilot: touchscreen cutaway, 10 s.

## Files

| piece | path |
|---|---|
| world art (Krea2 seed 41, 1152×2048, 2.6 MB) + prompt + 100-px grid overlay + anchor crops | `experiments/world-pilot-touch/{world.png, prompt_world.txt, world_grid.png, crop_*.png}` |
| depth → layer builder | `experiments/world-pilot-touch/build_layers.py` |
| 6 RGBA layers + depth.png + layers.json | `remotion/public/world/touch/` |
| world description (layers, shots, cams, callouts, captions, fx) | `remotion/src/data/world-touch.json` |
| callout tag component | `remotion/src/kit/Callout.tsx` |
| renderer (Root: `id="WorldFilm"`, 300 f) | `remotion/src/shots/WorldFilm.tsx` |
| outputs | `remotion/out/world-touch-proof.mp4`, `world-touch-proof-contact.jpg` |
| write-up | `docs/WORLD-PILOT-20261217.md` |

## Step 1 — world art (Krea2 on the rig)

- 1152×2048 is exactly 9:16, so `baseScale = 1080/1152 = 0.9375` maps the art to 1080×1920
  with no crop. Generate two seeds and pick by vision (pilot: seed 41 = 7.5 vs seed 303 = 7.2).
- Rig command (the tool lives at `/srv/ai/projects/shorts-illustrate/krea_illustrate.py`, a copy of `tools/krea_illustrate.py`):
  `systemctl --user stop qwen4-basalt` → `ai-comfy-start` → `python krea_illustrate.py --prompt "$(cat /tmp/world_prompt.txt)" --negative "text, letters, words, watermark, logo, photorealistic photo, blurry, low quality, deformed, extra fingers, realistic human hand, signature, ui, screen" --seed 41 --width 1152 --height 2048 --steps 8 --prefix world_touch_41` → `ai-comfy-stop` → `systemctl --user start qwen4-basalt`. Output lands in `/srv/ai/comfy/output/world_touch_41_00001_.png`.
- Ask vision for: does it read as the subject; which layers are separable; parallax suitability.
- The cutaway prompt that worked: "Stylized cutaway illustration … exploded layers seen at a three-quarter angle: a thick clear glass sheet on top, beneath it a glowing cyan lattice of fine transparent electrodes, then a thin display layer, then a dark circuit board with tiny chips, … a single flat stylised index finger reaches in from the top right and presses the glass … Clean editorial explainer illustration, bold simplified shapes with painted texture … no text."

## Step 2 — depth map → layers

- `./experiments/tts-top/venv/bin/python experiments/world-pilot-touch/build_layers.py`
  (the tts-top venv already has torch 2.15 + transformers 4.57; model `depth-anything/Depth-Anything-V2-Small-hf`, 24.8 M params, MPS, loads in ~8 s).
- `AutoModelForDepthEstimation(...).predicted_depth` is disparity-like: **higher = closer**.
  Normalise p2–p98 to 0..1 and sanity-check: mean of a near patch (the hand) vs a far patch
  (background). In the pilot both came out ~0.5 — the check was inconclusive but the map was
  correct (eye-check `depth.png`: hand white, background black).
- Bands: `edges = quantile(dn, linspace(0, 1, 7))`; alpha window per band =
  `clip((d−lo)/w) · clip((hi−d)/w)` with `w = 0.35·band width`; each layer is the FULL RGB image
  with that alpha (RGBA PNG); order layer_0 (far) → layer_5 (near).
- `layers.json`: `{"size":[w,h],"n":6,"depth":"world/touch/depth.png","layers":[{"file","lo","hi","center","cover"}]}`
  where `center` = mean d inside the band (masked) → used for k.
- Layer sizes: ~2.9 MB each (6 = ~17 MB); depth.png 205 KB. Commit the layers (they live under `remotion/public/`).

## Step 3 — anchors (cheap, but do it properly)

- Overlay a 100-px grid with coordinate labels on the art (PIL) → ask vision for the centre
  pixels of each named part plus "a good empty dark area for a callout label".
- Then sample `depth.png` at the anchor → take the layer whose `center` is nearest → `k = 0.45 + 0.85·center`.
- Verify with a 520-px crop + magenta cross: the first "fingertip" guess sat ~22 px above the actual
  contact patch (vision returns the offset: "dx≈−8, dy≈+22") and the first "electrode" anchor
  sat on the glass lip, not the exposed lattice. Correct anchors matter — a wrong one reads as a bad callout.

## Step 4 — the world JSON contract

```json
{
 "id": "touch-cutaway", "fps": 30, "durationFrames": 300, "stage": [1080, 1920],
 "source": [1152, 2048], "baseScale": 0.9375,
 "layers": [{"file": "world/touch/layer_0.png", "center": 0.0123}, …],
 "shots": [{
   "n": 1, "from": 0, "to": 108,
   "cam": {"from": {"cx":540,"cy":960,"z":1.0,"px":0,"py":0}, "to": {…}},
   "callouts": [{"label": "COVER GLASS", "anchor": [550,705], "k": 0.75, "at": 30, "lx": 66, "ly": 470}],
   "captions": [{"from": 10, "to": 106, "text": "A touchscreen is a stack of glass and light", "em": "a stack"}]
 }],
 "fx": [{"type": "pulse", "anchor": [517,607], "k": 0.84, "from": 216, "to": 294, "period": 26}]
}
```

- `caption.from/to` and `callout.at` are **shot-local frames**. `shot[i].to == shot[i+1].from` and
  `cam.to == next cam.from` so the move is continuous.
- `em` is a substring rendered in #ffd84d. Keep captions complete sentences.
- The scene-cut test: `adjacent shots share the camera state, no cut.`

## Step 5 — the renderer (WorldFilm.tsx)

- k = `0.45 + 0.85·center`; `s = 1.03 * z * Math.pow(z, 0.10 * (k - 0.8))`;
  `tx = W/2 − cx·s + px·k`, `ty = H/2 − cy·s + py·k`; each layer is an `<Img>` at 1080×1920,
  `transformOrigin: "0 0"`, `translate(tx,ty) scale(s)`.
- `project(anchor, k)` for callouts/fx: `x = W/2 + (anchor.x·baseScale − cx)·s + px·k` (same for y).
- Per shot: `t = (frame−from)/(to−from−1)`, eased with `EASE.sweep` (inOutQuad from kit/motion).
- Caption: 58 px, 800, Helvetica Neue, white + black text-shadow, `em` #ffd84d; `bottom: 232`;
  in 8 f / out 6 f; `translateY((1−inP)·18px)`.
- Callout: box (rgba(6,10,24,0.9), 3 px border, radius 12, 34 px 800), leader line stroke 3
  drawing over 10 f (EASE outCubic), dot pop via spring (damping 14, stiffness 200, mass 0.6),
  accent ring; fade in 5 f, **fade out over the shot's last 8 f** (`end` prop) — otherwise it pops off.
- Pulse FX: phase `((frame−from) % period)/period`; opacity `sin(π·ph)·0.85`; scale 0.55→1.5;
  460-px radial gradient, `mixBlendMode: "screen"`; plus a thin cyan ring (border 5, boxShadow) expanding.
- Finish: reuse `kit/Stage.tsx` `StageFinish` (grain 4.5 % + vignette).

## Step 6 — render and judge

- `./node_modules/.bin/tsc --noEmit` → `./node_modules/.bin/remotion render src/index.ts WorldFilm out/world-touch-proof.mp4 --concurrency=4` → 300 f, 10.0 s, 1080×1920, ~15 MB.
- Contact sheet: `ffmpeg -i out/world-touch-proof.mp4 -vf "fps=12/<dur>,scale=270:480,tile=6x2" -frames:v 1 out/world-touch-proof-contact.jpg` → vision read.
- Frame stills: `remotion still src/index.ts WorldFilm out/x.png --frame=150`.
- **`remotion/qc.py` FAILs on a silent 10 s proof** (it wants beats from the episode clock) — ignore it here.
- `remotion/out` is gitignored: commit source + `remotion/public/world` + `experiments/world-pilot-touch` + `docs/`; the mp4 stays in out/ for viewing.

## Measured / verdict

- Still @f150 (electrode callout) 8.5/10 "polished, broadcast-ready explainer frame"; @f262 7.5.
- 12-frame sequence: 5.5/10 first cut → 6.5/10 after adding the callout fade-out, closing the
  caption gap at the cuts (17 captionless frames out of 300) and the depth-scaled pan.
- Earlier cut had a caption-free frame at every boundary (global vs shot-local frame bug) and
  callouts that popped off with no exit.

## Remaining weaknesses (next pass)

- The mechanism is **not shown**: the grid "knows where" but no cell lights, no row/column
  readout, no trace to a controller. Add a selected-cell FX (cell highlight + trace) and a 4th shot.
- Art limits from Krea2: electrode layers are wavy ribbons, not a clean orthogonal grid; the
  fingertip hovers slightly; post-hoc caption "TOUCH = CHARGE" is loose (capacitance change).
- One callout per shot (reference has ~5); add "DISPLAY", "BOARD" etc.
- No narration or SFX in this proof — a real episode needs the Qwen3-TTS pass and cut-to-clock.
