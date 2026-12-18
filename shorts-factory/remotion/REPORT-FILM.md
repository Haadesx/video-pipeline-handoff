# REPORT-FILM — Remotion "Film" composition (overnight stage R4, 2026-12-17)

**Deliverable:** `remotion/out/touch-film-remotion.mp4` — the 9-shot touch-display episode
rebuilt as a single Remotion composition, cut frame-exact to the episode's narration clock,
with word-synced captions and the narration track.

- Episode: `episodes/20261217-0206-how-touch-displays-work` ("Why won't your phone read ski gloves?")
- Output: 1080x1920 @ 30 fps, 1565 frames = 52.17 s, H.264 + AAC (narration.wav)
- Sources: `script.json` (9 shots), `clock.json` (word-level timing), `words.json` (title card),
  `narration.wav` (48 kHz mono PCM, 52.166667 s — matches 1565 f @ 30 fps exactly)
- v1 pipeline untouched (hard constraint, `docs/OVERNIGHT-20261217.md`); this is a parallel cut.

## What was built

| File | Role |
|---|---|
| `remotion/src/shots/Film.tsx` | The composition: 9 shot scenes + title card + caption layer + audio |
| `remotion/src/shots/filmData.ts` | Derives shot bounds, caption chunks and title-card timing purely from the episode JSON (no hand-typed frames) |
| `remotion/src/kit/SyncCaption.tsx` | NEW kit component — narration-synced karaoke captions (per-word spoken frames) |
| `remotion/src/kit/Chip.tsx` | NEW kit component — chip package with read-flash / scan cadence (shots 5, 7) |
| `remotion/src/kit/GridSweep.tsx` | NEW kit component — scan bars + node sparkle sweeping the lattice (shots 2, 7) |
| `remotion/src/kit/Glass.tsx` | EXTENDED — optional `clear` prop: bright faint sheet for "the top sheet's clear" (shot 3) |
| `remotion/src/Root.tsx` | Registers `Film` (1565 f, 1080x1920, 30 fps) |
| `remotion/src/data/{clock,script,words}.json` | Episode data copied into the project |
| `remotion/public/narration.wav` | Narration track (`<Audio>` via `staticFile`) |
| `remotion/package.json` | `render:film` script |

Everything else reuses the R2 shot kit: `Stage`, `Camera` (cameraAt/Parallax), `Grid`
(ElectrodeGrid), `Glass` (GlassSlab), `Glow` (ChargeGlow), `Ripple` (SurfaceRipples), `Finger`
(+ fingerGeometry), `Particles`, `KitDefs`, `theme`/`motion` tokens.

## Shot map (script.json → scene, clock.json frames)

| # | Frames | Tone | Scene (kit components) |
|---|---|---|---|
| 1 | 0–129 | hook | Fingertip descends in motion at f0 (hook rule), lands f24, crossing flickers (seeded), charge blooms, glow drains into skin via rim ramp + sparks (Finger, Glass, ElectrodeGrid, ChargeGlow, SurfaceRipples, Particles) |
| 2 | 129–320 | — | Glass slab lifts away and fades (wrapper transform), lattice revealed, GridSweep bars cross "again and again" (period 34 f) |
| 3 | 320–438 | — | Bright photo panel (sunset gradient + sun + hills) under hairline white wires, `clear` glass sheet, color beams shining up through crossings |
| 4 | 438–638 | — | Camera push-in (wrapper scale → 1.42 about the crossing), explicit hairline wires, stored charge waits at CROSS pulsing 1 Hz → 2.1 Hz as the finger nears, finger hovers without contact |
| 5 | 638–836 | — | Press at CROSS, charge shifts 2 cells right (Glow shift), comet pulse travels the read-out route to the chip (dash-offset walk, clamped), Chip read-flash |
| 6 | 836–1022 | reveal | Extreme close-up (scale 1.22): charge crawls from the crossing up into the finger (blob drawn ON the skin, fades only in the last 15% of the climb), rim lights the fingertip outline |
| 7 | 1022–1170 | — | GridSweep period 17 f (~2 scans/s/bar), Chip scanEvery 20 f, two crossings spring-on and HELD bright with 0.21 rad/f breathing |
| 8 | 1170–1326 | — | Two staggered fingertips land (f28/f32), two glows + ripple sets, the picture splits into two halves that translate apart and scale 1.2 about their own centers (`clear` sheet so the picture reads) |
| 9 | 1326–1565 | reveal | Gloved hand (CSS grayscale filter) presses — grid stays dim, dead grey pulse dies; glove lifts; bare finger presses the SAME spot — flash, wave, charge shifts, glow on top of the finger |

Global layers every frame: StageBackground (drifts on the global frame so the world stays
alive across cuts), SyncCaptionLayer, TitleCard (f8–94, words.json cover line), StageFinish
(grain 4.5% seeded, vignette).

## Timing derivation (no hand-typed frames)

`filmData.ts` computes everything from `clock.json`:
- shot bounds: `start = round(seg.start*30)`, `end = round(next seg start*30)` →
  [0,129] [129,320] [320,438] [438,638] [638,836] [836,1022] [1022,1170] [1170,1326] [1326,1565]
  (durations 129/191/118/200/198/186/148/156/239 f; total 1565 f = 52.1667 s = narration length)
- captions: 39 chunks; a chunk opens at its first word's spoken frame, each word rises at its
  own frame (RISE 13 f, landSoft, no overshoot), chunk exits 7 f before the next opens
  (exitFast). Constraints verified: every chunk ≤ 4 words, ≤ 20 chars, single line at 76 px.
- accents (yellow): only `electricity|charge|grid|gloves` inside hook/reveal shots
  (shots 1, 6, 9) — 6 accented words total (verified by assertion run).
- title card: words.json cover line "Your Finger Leaks Electricity", f8–94, two lines,
  payoff word accented; decelerate in / accelerate out.

## Standards compliance (docs/ANIMATION-STANDARDS.md citations)

- §2.6 contact-before-squash: every press springs the tip down first (`SPRING.press`), shaft
  squash follows 4 f later (`SPRING.late`).
- §2.9–2.10 nothing stops all at once: shot 8 fingers staggered (f28/f32), shot 9 glove-then-
  bare sequential, held nodes in shot 7 staggered (f30/f62).
- B C3: entrances decelerate (landSoft), exits accelerate (exitFast); text never overshoots.
- §7: per-shot camera dolly 3–8% via `cameraAt(local, dur)`; shot 4's push-in is the scripted
  exception ("the camera pushes in") at +42% about the crossing.
- §4/C 4.1–7 holds keep living: every hold carries ambient motion (bg drift, grain, particles,
  breathing charge, spec sweeps) — no static frame anywhere.
- Emissive pulses 0.5–1.5 Hz: shot 4 charge 1→2.1 Hz, shot 7 breathing 0.21 rad/f (~1 Hz).
- Determinism: seeded `rnd` only (flicker, grain, particles); all motion is a pure function of
  the frame number — byte-for-byte re-renderable.
- Caption stability (REPORT.md finding 2): SyncCaptionLayer is unpromoted DOM text — no
  willChange, translate/opacity only.

## QC process (vision-inspected stills, 2 rounds, 21 frames)

`out/qc-film/fXXXX.png` stills at key beats of all 9 shots, inspected with vision_analyze.
Bugs found and fixed:

1. Shot 8: the dark `kitGlass` slab fill hid the split picture → `clear` sheet.
2. Shot 5: trace dash-offset math parked the dash past the path end (twice: unclamped, then
   over-clamped) → comet dash on a faint route, clamped at -(pathLen-140).
3. Shot 4: resting lattice read as a blank sheet at push-in → explicit hairline wire overlay.
4. Shots 5/6/9: glow/crawl blobs drawn UNDER the opaque finger → re-ordered after the finger;
   shifted charge moved to 2 cells so it clears the fingertip silhouette.
5. Shots 2/7: GridSweep bars too dim under the slab fill → brighter bars (op 0.8/0.55, w5),
   shot 7 sweep re-ordered on top of the glass.
6. Shot 6: crawl blob fully faded by mid-shot → opacity holds at 0.85 until 85% of the climb.
7. Title card: weak separation over the finger → deepened shadow scrim.

Verified clean after fixes: shot 2 (bars + lattice), shot 3 (photo + beams + clear sheet),
shot 4 (wires + charge on crossing), shot 5 (comet mid-travel f734, arrived f760, shifted orb),
shot 6 (blob on skin), shot 7 (bars + 2 held nodes + chip), shot 8 (split halves separated),
shot 9 (grey glove/dim grid → bare finger/shifted node), captions on every sampled frame.

## Verification

- `tsc --noEmit`: clean (strict, noUnusedLocals/Parameters).
- `remotion compositions`: Film — 1565 frames, 52.17 s, 1080x1920 @ 30 fps.
- Render: 1565/1565 frames encoded, 4 m 57 s wall (`--concurrency=4`).
- `ffprobe out/touch-film-remotion.mp4`: h264 1080x1920 30/1, nb_frames=1565,
  duration 52.166667 s (= clock.json end, exact); aac 48 kHz stereo, 52.181 s;
  23,913,858 bytes, 3.67 Mbps.
- `volumedetect` on the audio stream: mean -24.4 dB, max -6.2 dB — narration rides the file.
- Contact sheets: `out/film-contact-shots.jpg` (3x3, one frame per shot midpoint) and
  `out/film-contact-dense.jpg` (8x7, 1 fps). Vision review: all 9 tiles match their
  scripted scenes; no black/blank/broken tiles; captions present in the lower area of
  sampled tiles; two low-res "susppect" tiles (f120, f1320) re-extracted from the MP4 at
  full size and confirmed correct (finger + contact glow + accented "leaking electricity."
  / two fingers + split picture + "both.").
- Frame-exactness: shot boundaries in the render match clock.json-derived bounds
  (0/129/320/438/638/836/1022/1170/1326/1565) because `filmData.ts` derives them from
  the same JSON the narration was clocked against.
- Ad-hoc assertion run (not a suite — the repo has no test framework): the real
  `filmData.ts` was esbuild-bundled and asserted against the episode source JSONs —
  shot bounds/tones, 109/109 spoken words captioned, every chunk ≤4 words/≤20 chars,
  contiguous handovers, accent placement, title-card timing: ALL PASS. Temp script
  removed after the run.

## Re-render

```bash
cd /Volumes/Auxilary/Hermes/shorts-factory/remotion
./node_modules/.bin/tsc --noEmit
./node_modules/.bin/remotion render src/index.ts Film out/touch-film-remotion.mp4
# contact sheets:
ffmpeg -y -i out/touch-film-remotion.mp4 -vf "fps=1,tile=8x7" -frames:v 1 out/film-contact-dense.jpg
# per-shot sheet (one frame per shot midpoint):
for f in 64 224 379 538 737 929 1096 1248 1445; do ... done  # see out/film-contact-shots.jpg
```

## Open questions (not rules)

- The v1 pipeline cut (`episodes/.../out/how-touch-film...mp4`, scored 8.0 "I would stay") and
  this Remotion cut are parallel; which one ships is an operator decision, not made here.
- Shot 4's +42% push-in exceeds the §7 3–8% dolly band by script ("the camera pushes in");
  if the standards committee wants strict §7, cap it at ~15% and let the charge scale carry it.