# Three.js (WebGL) hero-shot proof — result

Status: **PASS** — `check.py` 6/6, mp4 rendered, deterministic, WebGL confirmed inside the recorder.
Date: 2026-12-16/17 (EST). Scope: `experiments/three-proof/` only — nothing else in shorts-factory modified.

## Verdict

three.js inside the shorts-factory recorder is **viable** for hero shots. A 4 s / 120-frame 1080×1920
WebGL shot renders end-to-end through the existing `stage/camera.mjs` contract with no recorder
changes, no network, no page problems and an empty lint. Cost is **0.444 s/frame** — the whole
shot is 53 s of wall time, so speed is not a blocker for a 4 s insert, but it is 10–15× the cost
of a 2D SVG page and would dominate a 60 s film (≈13 min for 1800 frames). The renderer is
software (SwiftShader), not the Mac GPU.

## What was built

| file | size | role |
|---|---|---|
| `scene.js` | 18,787 B | three.js scene: V-groove cross-section (two walls + rippling striations), stylus (shaft, gold collar, cone tip), key + rim light, soft shadow, ACES tone mapping. `window.seek(t)` sets the whole visible state in seconds — no rAF, no clocks, no Math.random. |
| `page.template.html` | 599 B | 1080×1920 page shell: `<canvas id="gl">`, CSS vignette, one script slot. |
| `shot.html` | 583,666 B | the built artifact — esbuild IIFE bundle of `scene.js` + three 0.183.2 (`build/three.module.min.js`), inlined (570 KB), fully self-contained, no network. |
| `shoot.py` | 6,903 B | builds `shot.html`, sends one recorder job, encodes the mp4 with the pipeline flags (`libx264 -preset slow -crf 16`, bt709, yuv420p), writes `out/report.json` + contacts sheet. Flags: `--build-only`, `--probe`. |
| `check.py` | 8,328 B | the six acceptance checks below. Called "written first (RED)" in the plan; in this session its only edit was the determinism time list (see "bug found"). |
| `out/frames/` | 29 MB, 120 files | `00000.jpg … 00119.jpg`, 1080×1920 RGB, 30.43 MB total, mean 253,588 B (248 KB) per frame, smallest > 20 KB. |
| `out/proof.mp4` | 2,190,822 B (2.19 MB) | 4.000 s, 120 frames, 1080×1920, 30/1 fps, h264, yuv420p. Encode took 3.07 s. |
| `out/contact-sheet.jpg` | 214,056 B | 12 panels at t = 0.00, 0.37, 0.73, 1.10, 1.47, 1.83, 2.20, 2.57, 2.93, 3.30, 3.67, 3.97 s. |
| `out/probe-sheet.jpg` | 71,151 B | 4-panel composition probe (t = 0, 1.33, 2.67, 3.97). |
| `out/report.json` | 30,952 B | recorder report + `meta` block (the per-frame `parts()` trace, 120 entries: `gl`, `rendererInfo`, `three`, `stylusX`, `cam`). |

## Measured numbers

- Recorder wall time for 120 frames: **53.24 s** → **0.444 s/frame**; whole `shoot.py` run 57.0 s
  (build + render + encode + sheet). Encode: 3.07 s.
- `problems=[]`, `lint={}`, `sfx=[]`, `boxes={"root":[0,0,1080,1920]}`.
- WebGL context: `WebGL2RenderingContext`, renderer
  `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (LLVM 10.0.0) (0x0000C0DE)), SwiftShader driver)`,
  three revision `183`.
- Motion (0.5 s frame gap, 21 samples, 0–100 luma diff): min **1.09**, mean **1.47** — no still half-second.
- Environment: node v26.13.0; chrome-headless-shell `Google Chrome for Testing 152.0.7928.2`;
  ffmpeg 9.1; three 0.183.2 (offline copy in `worldmonitor_official/node_modules/three`); esbuild
  from the same `node_modules/.bin`.

## check.py — 6/6 PASS (exit 0)

```
[PASS] frames: 120 jpg at 1080x1920 (00000..00119) — count=120 names_ok=True dims_ok=True bad=[] bytes_total=30430598 (30.43 MB) mean=248 KB
[PASS] recorder report: problems empty and lint empty — problems=[] lint={}
[PASS] mp4: 1080x1920, 30 fps, 120 frames, ~4 s, h264 yuv420p — size=2190822 B {codec=h264, 1080x1920, fps=30/1, frames=120, pix_fmt=yuv420p, duration=4.000s}
[PASS] WebGL: page created a WebGL context (window.__gl via parts()) — __gl='WebGL2RenderingContext' renderer='ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (LLVM 10.0.0) (0x0000C0DE)), SwiftShader driver)'
[PASS] determinism: 5 sampled frames re-rendered byte-identical (sha256) — frames=[0:same, 30:same, 60:same, 90:same, 119:same]
[PASS] motion: no still half-second (0.5 s frame gap changes) — 0.5s-gap diff (0-100): min=1.09 mean=1.47 samples=21
SUMMARY: 6/6 checks passed
```

### Bug found and fixed this session (determinism check, not the render)

First run of `check.py` after rebuilding the shot: 5/6, with
`frames=[0:same, 30:same, 60:same, 90:same, 119:DIFF]`. Cause was the **check's time list**, not
nondeterminism: `shoot.py` renders `times = [round(i/FPS, 6)]` (so frame 119 = `3.966667`) while
`check.py` re-rendered `119/30 = 3.966666666666667` — and `stage/camera.mjs` interpolates the
number straight into `seek(<t>)`, so the two are different page states. Confirmed by a direct
probe: rendering `3.966666666666667` gives sha `56c6be8f…` (261,378 B), rendering `3.966667`
gives `ee6ca0cf…` (261,427 B) — byte-identical to `out/frames/00119.jpg`. Fix: `check.py` now
uses `round(i / FPS, 6)` for its samples, the same list the render used. Re-run: 6/6.

## Caveats

- **Renderer is CPU.** SwiftShader (LLVM 10.0.0) does the rasterisation; no Metal/GPU path in
  chrome-headless-shell here. 0.444 s/frame at 1080×1920 with antialias + PCFSoftShadowMap +
  shadow map + ACES. Extrapolations: 20 s shot = 600 frames ≈ 4.4 min; 60 s film = 1800 frames
  ≈ 13.3 min (plus ~3 s encode per 4 s). Fine for a hero insert, not for a whole episode unless
  the non-hero shots stay 2D.
- **`preserveDrawingBuffer` is NOT required** in this setup: I rebuilt the bundle with
  `preserveDrawingBuffer: false` into scratch and rendered t=0 — sha `b6aaaee5…`, 244,415 B,
  identical byte-for-byte to the `true` build's `00000.jpg`. `Page.captureScreenshot` reads the
  composited surface fine. `scene.js` keeps `true` anyway as belt-and-braces (no measured cost).
- **Build dependency:** `shoot.py` hard-codes the offline three.js + esbuild paths under
  `worldmonitor_official/node_modules`. It never fetches anything, but it does depend on that
  tree existing. A vendored copy under `experiments/three-proof/vendor/` would remove the coupling.
- **Recorder warm-up:** `camera.mjs` runs `seek(0), seek(1/30), …` up to `times[0]` before the
  real frames. With `times[0] = 0` that loop is a no-op, so the shot pays nothing; a job whose
  first time is large would pay it.
- `out/report.json` is 31 KB only because `parts()` returns per-frame geometry for all 120 frames
  (the plan allows `parts()` to be `{}`); harmless, but the pipeline's per-shot report would grow
  at the same rate.

## Rerun

```
cd /Volumes/Auxilary/Hermes/shorts-factory
python3 experiments/three-proof/shoot.py     # build shot.html, render 120 frames, mp4, sheet (~57 s)
python3 experiments/three-proof/check.py     # 6 checks, exit 0
python3 experiments/three-proof/shoot.py --probe    # 4-frame composition probe only
python3 experiments/three-proof/shoot.py --build-only
```

## Scene, as rendered (verified on the contact sheet)

12 panels, none blank. A V-shaped groove cut into a blue-grey slab: lilac micro-striated left wall,
glossy near-black right wall, dark warm background. Stylus assembly centred in the groove — bright
sphere cap, dark shaft, brass collar ring, tapered metal cone whose point meets the V vertex, with a
warm amber contact glint spilling onto the dark wall. Over the 4 s: continuous slow dolly-in with a
slight orbit (camera `[6.4, 2.3, 1.7]` → `[5.01, 1.904, 1.298]`, `stylusX` −2.05 → −0.463), a travelling wave along the lilac
ridges, the highlight tightening as the push-in closes. Same geometry and palette from first to last
frame; no cut, no text.

## Boundaries

Only `experiments/three-proof/` was written. Repo-root `history.jsonl` (modified) and
`config.json.bak-qwen4-35b-20261216T2033` / `config.json.bak-takes3-20261216T2147` (untracked) were
already in that state from the earlier factory runs and were left as found.
