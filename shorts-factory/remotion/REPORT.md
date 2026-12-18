# Remotion Shot Kit v1 — REPORT (stage R2, 2026-12-17)

Owner brief: production-quality animated shorts pipeline, "on par with the big
YouTubers". This stage builds the reusable shot kit under
`/Volumes/Auxilary/Hermes/shorts-factory/remotion/` and renders the hero touch
shot, following `docs/ANIMATION-STANDARDS.md` (which cites research files D/E
and `library/*.json` — the house rule: a number is only as good as its
citation).

## Deliverables

| Artifact | Path | Verified |
|---|---|---|
| Touch hero video | `out/touch-v2.mp4` | ffprobe below |
| Contact sheet (5 s @ 2 fps, 5×2 tile) | `out/contact-sheet.jpg` | vision QC pass |
| Anatomy QC sheet | `out/anatomy-sheet.png` | 13/13 measured checks |
| QC stills | `out/qc-f000/046/056/084/148.png` | key beats |
| Kit source | `src/kit/*`, `src/shots/*`, `src/qc/anatomy-check.ts` | `tsc --noEmit` clean |
| This report | `REPORT.md` | — |

`out/`, `node_modules/`, `.qc-build/` are git-ignored (pilot convention).

### ffprobe — out/touch-v2.mp4

```
codec h264 (High), pix_fmt yuvj420p, 1080x1920, 30/1 fps, 150 frames,
duration 5.000000 s, 2,369,461 bytes (~3.8 Mbps)
```

Exactly the spec: 5 s, 1080×1920, 30 fps.

## Kit components (all in `src/kit/`)

- **`fingerGeometry.ts`** — pure (no React/Remotion) anatomy model: tapered
  three-segment silhouette with direction changes at DIP/PIP, palmar-pad vs
  dorsal asymmetry, curved inset nail (tapered plate, lunula, cuticle fold,
  free-edge shadow), joint creases, fingerprint arcs, press deformation
  localized to the pad. Exports `buildFingerGeometry()` + `measurements` so the
  QC harness can measure, not eyeball.
- **`Finger.tsx`** — renders the geometry; pad-local press deformation
  (compresses ~6.5%, widens — volume preservation — cap flattens and sinks,
  anchored at contact); late shaft squash via caller-driven spring; motion
  ghosts above |v|>18 px/2f; rim light from the glow below.
- **`Glass.tsx`** — slab body, edge light, contact shadow + press dimple,
  skewed specular sweep clipped to the slab.
- **`Grid.tsx`** — 13×13 electrode lattice; per-node spring ignition riding
  the wavefront (ring stagger 0.52 f ≈ 17 ms, inside the 10–25 ms spec);
  1 Hz idle breathing; bus lines clipped to slab.
- **`Glow.tsx`** — charge bloom (overshooting spring), contact flash (4 f ramp,
  16 f decay), shift to adjacent lattice node with comet ghosts, decaying
  secondary reaction pulse; three-layer halo/mid/core.
- **`Ripple.tsx`** — wavefront annulus + discrete ease-out-cubic surface rings
  (f52/62/72), thin, fading.
- **`Caption.tsx`** — word-by-word rise: stagger 1.6 f ≈ 53 ms (30–60 ms band),
  decelerate landings, **no overshoot on text**, accent glow pulse, underline
  sweep; ≥72 px, ≤2 lines, ≤18 chars/line.
- **`Camera.tsx` / `Stage.tsx`** — one deterministic camera (`cameraAt(frame)`:
  6.2% dolly push — 3–8% band — plus sinusoidal drift) read by every layer at
  its parallax depth (0.25/0.6/0.78/1.0/1.15/1.3); blurred far grid, ambient
  glow breathing 0.5–1.5 Hz, 4.5% animated grain (seed steps every 2 frames),
  vignette. **No layer is ever static, including the reading hold.**
- Supporting: `theme.ts` (palette unified with `library/fingertip.json`),
  `motion.ts` (easing/spring tokens), `KitDefs.tsx` (shared defs),
  `Particles.tsx` (seeded motes + ballistic sparks), `shots/AnatomySheet.tsx`.

## Beat sheet — TouchHeroV2 (150 f @ 30 fps)

Every beat cites `docs/ANIMATION-STANDARDS.md` (§1 arcs/overlap, §3 easing,
§4 timing/hook/holds, §7 project presets) and research D (§2.6–2.10, §6).

| Frames | Beat | Rule |
|---|---|---|
| f0–2 | hook: fingertip already on screen, drifting; entry move by 0.1 s | §4 hook |
| f2–8 | anticipation micro-lift before the commit | D §2.8; ASK pp.274-275 |
| f8–38 | descent decelerating into contact (land soft), motion ghosts while fast | B C3; §1 |
| **f38** | **CONTACT** — tip reaches the glass | first big change at 1.27 s < 2.0 s rule (§4) |
| f40 | flash ramps (peak f44, +67 ms causality band) | §4 0.1 s band |
| f41 | electrode wave leaves contact; ring stagger 0.52 f ≈ 17 ms | 10–25 ms spec |
| f42 | press spring — **contact before squash**; pad compresses 4–8% anchored at contact | D §2.6 (Blair correction), D §6 |
| f43 | charge bloom spring (overshoots — playful register) | §3 |
| f46 | late shaft spring — parts finish at different times (overlap) | D §2.9-2.10; §1 |
| f52/62/72 | surface ripple rings ×3, ease-out-cubic, thin, fading | §1 |
| f58–76 | caption words rise, 53 ms stagger, decelerate landings; lands 2.47 s before end (≥1 s + 0.25 s/word hold) | §4; C §4.1-4 |
| f68 | charge shifts to adjacent electrode node, comet ghosts | §1 overlap |
| f80–96 | underline sweep (ease-out) | §3 |
| f84 | secondary reaction pulse (bouncier, decaying envelope) | §3 |
| f86–130 | specular sweep across the glass (in-out, sustained motion) | §3 |
| all | camera drift, bg grid, motes, grain, 1 Hz node breathing — holds keep living | §4; C §4.1-7 |

12 distinct events in 5 s (≥8 required, §7). No gap ≥0.6 s without motion.
All motion is a pure function of the frame number (seeded `rnd`, no
`Math.random`) — deterministic re-renders.

## Anatomy evidence — `src/qc/anatomy-check.ts` (13/13 PASS)

Headless harness: compiles the pure geometry module, measures it, asserts each
rule with its citation. Run:

```
./node_modules/.bin/tsc src/qc/anatomy-check.ts src/kit/fingerGeometry.ts \
  --rootDir src --outDir .qc-build --module commonjs --target es2020 \
  --esModuleInterop --skipLibCheck
node .qc-build/qc/anatomy-check.js
```

Measured (W0=190, L=590): taper tip→knuckle 51.1% (≥15–20% [S1]); nail-zone
taper 39.4% (30–45%, index/little ≈2/5 [S1]); nail length 43.3% of distal
(≤½ [S1][S9][S12][S19][S40]); nail width 0.62× finger (3/5–3/4 [S1 verbatim]);
nail dorsal-only ✓; segments 0.3:0.3:0.4 ✓; L÷middle-width 4.98 (4.5–5.5
[S1][S39]); creases DIP×3 PIP×2 [S7][S11]; pad squash 6.5% at full press
(4–8% [project D §6]); outline-path taper 51.8% (parsed from the path string);
pad band 106.2→106.9 px on press (volume); tip cap sinks 0→8.8 px; nail plate
entirely inside the outline [S13].

`out/anatomy-sheet.png` renders the same component at press 0 / 0.65 / 1.15
with joint ticks, 3/3/4 segment labels, a cyan tip rest-plane (rest cap sits
~2 px above; full press sinks ~7 px below) and the measured numbers printed
from `buildFingerGeometry().measurements` — not hard-coded.

## Caption stability — measured, not assumed

Pixel-scan of every frame's bottom band (bright-px counts) after the render:

- rise f58–76: 0 → 1215 → 2087 → 2851 → plateau (~2830, words landing on the
  1.6 f stagger);
- hold f100–149: 3230–3342 bright px (±1.7%, camera-drift variation only);
- **zero sharp (>30%) frame-to-frame drops after f80**.

Getting there required diagnosing a real rendering defect — see below.

## Toolchain findings (important for R4/R5)

1. **chrome-headless-shell rAF stall.** Remotion 4.0.548's bundled CHS
   (158.0.8127.2-remotion-v3) rendered the pilot cleanly at 02:41 on 2026-12-17,
   then every render (pilot included, trivial compositions included) died with
   `delayRender "Waiting for root component to load" not cleared after 28000ms`:
   the page loads and `registerRoot` runs, but the rAF-gated `continueRender`
   in `@remotion/studio/renderEntry.mjs` never fires. Anti-throttling chrome
   flags did not help. `remotion.config.ts` therefore pins **system Google
   Chrome** (`Config.setBrowserExecutable`). If CHS recovers (reboot/display
   state), the pin can be removed — documented in the config file.
2. **DOM-text capture race (the caption flicker).** With system Chrome,
   sequential renders flickered the caption between three states (full /
   accent-word-only / empty) frame-to-frame, while single-frame renders were
   complete and all SVG layers were stable. Root cause: promoted
   (`willChange`) DOM-text layers cache glyph tiles that re-rasterize on async
   workers when the transform changes; headless capture races that
   re-rasterization. SVG layers re-render synchronously in the paint pass and
   are immune. Fix: the Caption layer is **unpromoted** (plain translate-only
   div, no `willChange` on spans) — measured stable afterwards (above).
   `--disable-partial-raster` and freezing the dolly scale alone were NOT
   sufficient; unpromoting the layer is. `Parallax` gained a documented
   `freezeScale` prop for the same reason. **R4/R5 rule: DOM text never goes
   inside a `willChange`-promoted, per-frame-transformed layer.**

## Visual QC (vision passes on final artifacts)

- Contact sheet: sequence reads approach → contact → wave → glow → caption;
  caption persists through the last tile; finger reads as a finger (tapered,
  nail) in every tile it appears; no garbled tiles.
- f046/f052/f056: flash/glow at contact, radiating rings, press rim visible.
  (Note: f040 is the flash *start* — flashOp is 0 at exactly f40 and peaks at
  f44; use f46+ for effect QC stills.)
- Anatomy sheet: header/labels/ticks legible, stubs fade into the background,
  rest-plane sink visible, nails tapered with lunula.

## Known limitations (by design or documented)

- Press deformation is deliberately in the 4–8% band [project D §6] — subtle
  at 1×; the sheet's rest-plane + printed measurements carry the evidence.
- The ¾ view shows nail (dorsum) and pad prints (volar) on one face — the
  convention established by `library/fingertip.json`.
- Sheet hand-stubs run off-frame and fade at the top (motivated: the scene's
  only light source is the glowing slab below).
- Pilot parity: `experiments/remotion-proof` still fails with CHS (finding 1)
  and flickers with system Chrome pre-fix (finding 2) — its `out/shot.mp4`
  (rendered 02:41 with CHS) remains the stable-capture reference.

## Re-render

```
cd /Volumes/Auxilary/Hermes/shorts-factory/remotion
./node_modules/.bin/tsc --noEmit                      # typecheck
./node_modules/.bin/remotion render src/index.ts TouchHeroV2 out/touch-v2.mp4
./node_modules/.bin/remotion still src/index.ts AnatomySheet out/anatomy-sheet.png --frame=0
ffmpeg -y -i out/touch-v2.mp4 -vf "fps=2,tile=5x2" -frames:v 1 out/contact-sheet.jpg
# anatomy checks: commands above; stability scan: crop bottom 520px, count
# bright px per frame, assert no >30% drops in the hold.
```