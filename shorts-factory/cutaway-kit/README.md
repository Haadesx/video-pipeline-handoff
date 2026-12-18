# cutaway-kit

The missing pieces for the 2.5D cutaway style (NoMargin-type Shorts), built as a
standalone Remotion 4.0.548 package so nothing in shorts-factory changes until
you merge it. Everything here is code; no paid APIs, no downloaded art or audio.

## What's in it

| piece | file | what it does |
|---|---|---|
| world.json format | `src/world/types.ts` | one persistent set (depth layers), named anchors on parts, shots with camera keys, callouts, FX, SFX, word timings |
| camera rig | `src/world/camera.ts` | per-layer parallax (WorldFilm's k and zoom rule), cut / move / whip transitions, eased keys, log-space zoom, seeded hand-held drift, speed blur on whips, `parallax: "worldfilm"` mode that reproduces WorldFilm.tsx exactly |
| callout kit | `src/kit/Callout.tsx` | black tag + yellow leader + dot (or a yellow pill); dot rides its layer, tag holds a fixed offset; any number per shot, fanned so they don't stack; kept inside a safe box (x 54-900, y 230-1440) |
| mechanism FX | `src/kit/fx/Fx.tsx` | glow, highlight (rect or 4-anchor quad), pulse rings, trace (draw-on path with glowing head), flow (dots along a path), particles (sparks, smoke, charge, dust); all drawn inside the part's layer, all deterministic |
| captions | `src/kit/Captions.tsx` | burned-in, chunked from word timings (<= 3 words, <= 16 chars, breaks at punctuation and pauses), spoken word + emphasis words in the accent colour |
| SFX hooks | `src/kit/Sfx.tsx`, `public/sfx/*.wav` | cues from on-screen events (move = whoosh, whip = whip, callout = pop, trace = zap, highlight/glow = tick, pulse = thud), 0.25 s minimum gap, explicit cues override; WAVs synthesised by `tools/synth_sfx.py` |
| renderer | `src/kit/WorldScene.tsx` | puts it together; `--props` takes any world.json |
| placeholder set | `src/sets/phoneStack.tsx` | exploded isometric phone stack drawn in code, so the kit can be proven in the cloud; real episodes use Krea2 depth-band PNGs (`layer.src`) instead |
| tools | `tools/` | `make_proof_world.py` (proof episode), `worldfilm_to_world.py` (convert a WorldFilm world), `check_world.py` (lint against the sourced targets), `render_world.py` (render any world.json), `motion_qc.py` (frame-diff, stills, jumps, LUFS, per-shot pacing), `synth_sfx.py` |
| research | `research/RETENTION-TARGETS.md` | sourced pacing/caption/audio targets with URLs and quotes |

## Run

```
npm install
python3 tools/make_proof_world.py
python3 tools/check_world.py src/data/world-touch-v2.json
npx remotion render src/index.ts WorldScene out/proof.mp4          # Mac: uses Remotion's Chrome
python3 tools/render_world.py some-world.json out/x.mp4             # any world.json
python3 tools/motion_qc.py out/proof.mp4 src/data/world-touch-v2.json --json out/qc.json
```

In a sandbox without Remotion's Chrome download, add
`--browser-executable=<chromium> --gl=swiftshader` (the cloud proof used
`@sparticuz/chromium` 158).

## Proof renders (1080x1920, 30 fps)

- `proofs/proof-touch-v2.mp4`: 22.6 s, 7 shots, placeholder procedural art and
  placeholder caption text (no narration audio), SFX on.
- `proofs/pilot-via-kit.mp4`: your 10 s WorldFilm pilot, converted with
  `worldfilm_to_world.py` and rendered on your Krea2 layers through the kit.

## Notes

- Defaults that are ours, not sourced: SFX mapping and gap, callout timing
  frames, safe box, caption size and position, speed-blur amounts.
- Parallax: the kit's default `depth` mode moves far layers less with the
  camera centre as well as the pan; `worldfilm` mode is the exact WorldFilm rule.
- No animated grain in the finish, so motion numbers measure real motion.
