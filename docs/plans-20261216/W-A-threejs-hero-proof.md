# Workstream A — Three.js (WebGL) hero-shot proof in shorts-factory

Assigned to: sub-agent A (model: opencode-go / deepseek-v4.1-flash)
Repo: /Volumes/Auxilary/Hermes/shorts-factory (git)
Write ONLY inside: /Volumes/Auxilary/Hermes/shorts-factory/experiments/three-proof/

## Why

The pipeline renders 2D SVG+GSAP pages through a headless-Chrome frame recorder. The next
quality step toward "high-end YouTube CGI" is a WebGL/three.js stage (real depth, lighting,
materials). This task is the feasibility + quality proof for ONE hero shot — not an
integration.

## Verified facts (do not re-derive)

- Recorder: `stage/camera.mjs` (node). It reads ONE JSON job from stdin:
  `{page: <abs path to html>, times: [seconds...], out: <dir>, width: 1080, lint: false,
    first: 0, png: false, parts: false, chrome: <chrome binary>, deadline: 900}`
  (see `factory/film.py` `shoot()`: it builds exactly this and runs `node stage/camera.mjs`;
  `CHROME` in film.py is the binary path to reuse).
- The recorder does `Page.setDocumentContent` with the PAGE FILE'S TEXT injected into
  about:blank — the HTML must be fully self-contained (all JS/CSS inline). Network is
  blocked (`--host-resolver-rules=MAP * ~NOTFOUND`).
- Page contract the recorder requires:
  - `window.seek(t)` — sets the entire visible state for time t in SECONDS (deterministic;
    the recorder calls seek(0), seek(1/30), … up to times[0], then seek(t) for each frame
    and screenshots with Page.captureScreenshot — jpeg q96 by default, png if png:true).
  - `window.total` (seconds), `window.PROBLEMS` (array), `window.lint()` → array (may be []),
  - `window.boxes()` → object (may be {}), `window.parts()` → object (may be {}),
    `window.SFX` → array (may be []).
  `stage/runtime.js` + `stage/page.html` show the 2D implementation of the same contract.
- WebGL: a lead smoke test with the same chrome-headless-shell binary returned
  "WebGL 2.0 (WebKit WebGL)" (SwiftShader) — WebGL works headless.
- three.js on disk (offline): /Volumes/Auxilary/Hermes/worldmonitor_official/node_modules/three
  (v0.183.2, build/three.module.min.js). Bundle it into the page (e.g. esbuild IIFE or an
  equivalent self-contained approach). No network at render time.

## Deliverables (all under experiments/three-proof/)

1. `shot.html` — self-contained 3D hero shot (three.js inlined; canvas fills 1080×1920;
   deterministic `seek(t)`; no rAF state, no Math.random without a fixed seed, no clocks).
2. `shoot.py` — builds the job JSON, calls `node ../stage/camera.mjs`, converts frames to
   mp4 with ffmpeg (match the pipeline's encode: 1080×1920, 30 fps, h264, yuv420p), makes a
   contact sheet.
3. `check.py` — acceptance checks, written FIRST (RED) and run until GREEN:
   - 120 frames for t = 0..3.967 s (30 fps, 4 s) exist at 1080×1920 jpegs;
   - DETERMINISM: re-rendering 5 sampled times gives byte-identical files (same sha256);
   - recorder report `problems` is empty;
   - mp4 exists; ffprobe says 1080x1920, 30 fps, ~4 s, h264;
   - during the run, the page actually created a WebGL context (assert from inside the page:
     expose e.g. `window.__gl = renderer.getContext().constructor.name`, read via a small
     Runtime.evaluate through camera.mjs output or by lacing it into `parts()`).
4. `REPORT.md` — what was built; measured numbers (sec/frame, total wall time, frame count,
   file sizes); whether three.js inside the recorder is viable; caveats (SwiftShader speed,
   memory, screenshot path for WebGL canvases).

## Scene brief (the hero shot — vinyl-groove topic, ties to tonight's film)

One persistent 3D subject: a record groove cross-section cut open — two walls of a V-shaped
groove, a stylus (metal needle + cantilever) riding along it. 4 s, one continuous camera
move (slow push-in + slight orbit), one directional key light + rim, soft shadow, the groove
wall visibly waving (the wave IS the sound). Palette: near-black vinyl, cool metal, warm
amber accent. Motion: every 0.5 s the picture changes (stylus slides, wall bends, highlight
travels) — the pipeline's lint rule is "no still half-second". Text: none (the pipeline adds
narration/captions separately).

## Boundaries

- Do NOT modify stage/, factory/, prompts/, config.json, episodes/, or anything outside
  experiments/three-proof/. Do NOT run the factory or the LLM.
- Keep the iteration under ~40 minutes. If three.js cannot render through the recorder
  (e.g. captureScreenshot misses the WebGL canvas), record the exact evidence, try the
  documented alternative (e.g. renderer.preserveDrawingBuffer) and report the outcome.
- Report: paths, command to rerun, check results with numbers, the contact sheet path,
  and a one-paragraph verdict on viability.
