# Style system — how the factory makes all reference looks (design, 2026-12-17)

The four owner references are four *styles* of the same shape: one script → a shot list →
strong stills → cheap motion → edit → type.  The difference between them is the **style
bible** (palette, medium, motif, composition grammar, type system, motion grammar), not
a different pipeline.  This note fixes the style vocabulary, maps each style to a
renderer, and says what is built vs. still missing.

## The four references as styles

| style id | reference | medium | world | motion | type | shots |
|---|---|---|---|---|---|---|
| `cutaway-2.5d` | NoMargin chimneys (828K) | 2.5D illustrated cutaway | ONE diorama set, 6+ depth layers | camera push/pull/tilt/truck through parallax; smoke | caps w/ yellow keyword; black callout tag + leader line; no pills | 10–14 / 71 s |
| `cgi-3d` | Battle Physics (34.7M) | stylized 3D CGI, game-engine look | one aircraft + terrain + workshop | 16 camera setups; prop spin; sparks; muzzle flash | caps + keyword; black name/date pills | 16 / 61 s |
| `ink-silhouette` | @codex_401 "Kaali ma" (259K) | flat 2D ink poster, tritone | one character design + one motif (red disc) | ~30 hard cuts; stepped AI-i2v motion (held frames, ~12 fps feel); no camera drift | none in frame | 25–30 / 43 s |
| `illustrated` | our Krea2 route v1 | flat illustration stills | unrelated | slow push per still | caps | 9 / 52 s |

Everything that felt "expensive" in all three references is **art direction**: one
palette, one silhouette language, one recurring motif, poster compositions, scale
contrast, cut rhythm.  None of them relies on expensive physics.

## The style bible — `styles/<id>.json`

One file per style; the episode only names the id.  Fields:

- `id`, `name`, `medium`, `renderer` — the Remotion composition that cuts the episode
  (`WorldFilm` for `cutaway-2.5d`, `InkFilm` for `ink-silhouette`, `ThreeFilm`/Blender
  for `cgi-3d`, `IllustratedFilm` legacy).
- `palette` — 3–5 hex colours + which is the accent.
- `prompt_suffix` / `negative` — the words appended to EVERY image prompt (Krea2/Wan);
  this is what makes 9 unrelated generations look like one world.
- `motif` — the recurring object (red disc / cyan glow / plume).
- `type` — `captions` (`keyword-bold` | `none`), `callouts` (`tag+leader` | `none`),
  `pills` (`name-date` | `none`), sizes, safe zone (bottom 232 px today).
- `motion` — `grammar` (push | pan | tilt | truck | orbit | cut | i2v-step),
  `cut_every_s` [min,max], `step_fps` (for stepped i2v), `i2v` true/false.
- `shots` — `min`, `max`, `grammar` — the shot-type bag the planner draws from
  (macro insert, icon poster, wide horde, action diagonal, payoff tableau, …).
- `world` — for `cutaway-2.5d`: layers, split method.  For `cgi-3d`: asset pack id.

## The pipeline shape

```
script.json ──► STYLE (pick style id) ──► WORLD PLAN (world.json: set, characters,
                                            motif, shot list w/ camera + captions)
            ──► ASSETS  Krea2 keyframes  (style.prompt_suffix on every prompt)
                         ├─ Wan 2.2 i2v (motion shots)   ──► stepped cadence
                         ├─ Depth-Anything layer split   ──► parallax layers
                         └─ Blender scene (cgi-3d only)
            ──► RENDER  remotion render <style.renderer>
            ──► QC      vision: reads as the style? hero reads? no text collision
            ──► PACKAGE captions / youtube.json
```

What the references say about the numbers to hit:

- **Shot count**: ink 25–30 / 43 s; 3d 16 / 61 s; cutaway 10–14 / 71 s.  Our current
  episode: 9 / 52 s.  `ink-silhouette` and `cgi-3d` need 2–3× more shots — short
  beats of 1.2–2.5 s each.
- **Cuts**: cutaway = continuous camera (no cuts); ink = hard cuts every 0.5–1.5 s,
  no camera moves; 3d = mix (16 setups, mostly cuts).
- **Motion in shot**: ink is stepped (frame diffs alternate 0 / 10–30 → held frames):
  render AI-i2v at ~12 fps cadence, hold between moves; no eased camera.
- **Type**: cutaway and 3d use caption + keyword emphasis (yellow/gold); cutaway adds
  callout tags (black box, 3px border, leader line, dot); 3d adds small black
  name/date pills; ink uses no in-frame text at all.

## Built vs. missing

| piece | status |
|---|---|
| `WorldFilm` renderer (layers, camera look-at, parallax pan, callouts, captions, pulse) | built — 10 s proof `remotion/out/world-touch-proof.mp4` |
| depth→layer builder (`build_layers.py`, Depth Anything V2 Small, MPS) | built |
| `Callout` kit (tag + leader + dot + fade) | built |
| `styles/cutaway-2.5d.json` | first cut written (this commit) |
| `styles/ink-silhouette.json` + Krea2 prompt-suffix proof | this commit (2 test stills) |
| `InkFilm` renderer (hard cuts + stepped i2v + no type) | TODO |
| Wan i2v hook for style shots (we have `tools/wan_batch.py` from the earlier route) | semi-built |
| `cgi-3d`: assets + Blender/three scene renderer | TODO — needs an asset pack (CC0 download) |
| STYLE stage in `factory/run.py` (pick style, write world.json, route to renderer) | TODO |
| per-style vision QC gates | TODO (rubric per style; "does it read as …?") |

## First step taken here

1. `styles/cutaway-2.5d.json` — the style files for the WorldFilm route (palette,
   callout/caption rules, prompt suffix that produced the touchscreen world).
2. `styles/ink-silhouette.json` — the codex_401 look as a prompt suffix + palette +
   motion/type rules; two Krea2 test stills rendered from it to see whether the local
   generator can hit the tritone-silhouette look.

## Ink-style proof (2026-12-17)

Krea2 (LoRA-free, 1152×2048, 8 steps, seed 401) with `styles/ink-silhouette.json`'s
`prompt_suffix` on two test shots:
- `experiments/ink-pilot/ink1.png` — demon king on a stepped dais, red sun disc,
  armies below → **style-match 9/10, quality 8.5/10** (three colours only, dry-brush
  woodcut edges, symmetric poster hierarchy).
- `experiments/ink-pilot/ink2.png` — worm's-eye giant foot slamming cracked ground →
  style-match 8/10, quality 7/10 (red accent almost lost; anatomy ambiguous).

Conclusion: the local generator can hit the codex_401 look from a prompt suffix alone —
no LoRA, no fine-tune. What is left for this style is the InkFilm renderer (hard cuts
+ stepped i2v + no in-frame type) and the shot-count planner (25–30 shots / 43 s).

## Build log — 2026-12-17 evening: the ink pipeline runs end to end

- `tools/style_plan.py` — the planner: style bible + topic (or episode script.json)
  → local model (qwen4 via factory.llm.ask_json) → `world.json` shot list: per shot
  `{n, beat, kind (from the style grammar), seconds 0.6–1.4, prompt}`; the style's
  `prompt_suffix` is appended to every prompt here. `--shots N`.
- `tools/ink_episode.py` — the asset step: prompt files → ai-rig Krea2 (LoRA-free,
  1152×2048, 8 steps, seed 500+n) with the documented GPU flip → `remotion/public/ink/sN.png`
  + `remotion/src/data/world-ink.json`.
- `remotion/src/shots/InkFilm.tsx` — the ink renderer: hard cuts, no transitions, no
  in-frame type, 24 fps, a 2.5 % hold push per still, multiply grain. Registered in
  Root as `InkFilm` (duration from the data).
- Test topic "How a war elephant carried a tower into battle" → title **THE TOWER
  WALKS**, 8 shots / 199 frames / 8.29 s → `remotion/out/ink-film-proof.mp4`.
- Vision read of the 8-frame sheet: **7.5/10** — style consistent across all shots,
  clear montage arc (macro eye → icon poster → horde → harness → climb → gate →
  breach), strongest frame the final howdah tableau. Weak: shot 6 and 7 are both
  "fortress gate" (near-duplicate beat), shot 4 (harness insert) is ambiguous,
  shot 5 has no red accent.
- Numbers: 8 Krea2 stills in ~2.5 min on the 5090 (8 steps each); InkFilm render
  199 f @ 24 fps in under a minute at concurrency 4.

Still TODO: wire `style_plan.py`/`ink_episode.py`/`InkFilm` into `factory/run.py` as
the STYLE stage (style picker + renderer switch); per-style vision QC; `cgi-3d`
(asset pack); i2v stepped motion for ink shots via Wan 2.2.

## Ink i2v — animation step added (2026-12-17 18:12)

The first InkFilm proof was stills only (hard cuts + 2.5 % push). Now every shot
plays a Wan 2.2 image-to-video clip:

- `tools/ink_wan_batch.py` (rig: `/srv/ai/projects/shorts-ink/`) — one clip per shot
  from the ink still, full-stack Comfy (WanVideoWrapper via the legacy bootstrap) —
  49 f, 720×1280, 16 fps, 8 steps, block-swap 20, seeds 7001–7008; **100 s per clip**,
  all 8 OK (~13.5 min total). Note: the baseline `ai-comfy-start` service runs with
  `--disable-all-custom-nodes` (no WanVideoModelLoader) — Wan needs
  `/srv/ai/migration/wan-bootstrap/run_comfy.sh start`.
- `tools/ink_animate.py` — per clip: frame-diff motion curve (90×160 grey) → take the
  window of the shot's own length (shot_frames/24·16 source frames) with the most
  motion → ffmpeg trim → `remotion/public/ink/clips/sN.mp4`. Chosen windows:
  s1@5(11f) s2@21(16f) s3@25(23f) s4@35(9f) s5@11(17f) s6@28(13f) s7@11(21f) s8@25(23f).
- `InkFilm.tsx`: each shot lives in a `<Sequence from=… durationInFrames=…>` and the
  clip plays there. **Bug found & fixed:** an OffthreadVideo rendered inline (no
  Sequence) uses the global frame for its time, so every frame clamped to the last
  frame of the clip (frozen picture, measured frame-diff 0.0); inside a Sequence it
  is shot-relative and plays (shot 8: 2.69 mean diff; also tried/removed
  `trimBefore`, which did not unfreeze it).

Measured motion after clip attach (mean frame-diff per shot, 90×160 grey):
s1 4.58 · s2 2.47 · s3 3.55 · s4 9.43 · s5 4.65 · s6 1.40 · s7 7.13 · s8 2.61
(overall 7.33). Vision on the 8-shot contact sheet: **8.0/10** (was 7.5 stills).
Vision on the shot-7 motion strip: reads as animated, but motion quality **5/10** —
door pop + line boil, elephant reads as a cutout, no stride/follow-through.
Weakest clips: s6 (1.40 motion — nearly static tower), s1/s2 (low).
Output: `remotion/out/ink-film-animated.mp4` — 199 f, 8.29 s, 1080×1920, 24 fps, 11 MB.
Clips are 720×1280 upscaled in CSS; the 1080 RIFE tier was not run.
