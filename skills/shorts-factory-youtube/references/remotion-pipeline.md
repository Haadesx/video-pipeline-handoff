# Remotion pipeline + Krea2 illustration recipe

Depth for the "Remotion pipeline" section of SKILL.md. Paths are relative to
`/Volumes/Auxilary/Hermes/shorts-factory` unless absolute.

## 1. Project, commands, timings

- `remotion/` — Remotion 4.0.548 + React 18.3.1 + TypeScript. `node_modules` was
  APFS-cloned (`cp -cR`) from `/Volumes/Auxilary/Hermes/video-factory/remotion`
  (which already carries the matching `chrome-headless-shell`); a fresh
  `npm install remotion@4.0.548 @remotion/cli@4.0.548 react@18.3.1 react-dom@18.3.1`
  also works (registry reachable).
- Typecheck: `./node_modules/.bin/tsc --noEmit`.
- Render: `./node_modules/.bin/remotion render src/index.ts <CompId> out/<name>.mp4 --concurrency=4`
  - 5 s / 150 f shot: **12.8 s** (0.085 s/frame).
  - 52.18 s / 1565 f film at concurrency 4: **4 m 23–27 s**, ~24 MB.
- Compositions are registered in `src/Root.tsx` (`TouchHeroV2`, `AnatomySheet`,
  `Film`, `IllustratedFilm`, `AnimatedFilm`).
- Contact sheet for a vision check:
  `ffmpeg -y -v error -i out/<f>.mp4 -vf "fps=0.2,scale=432:-1,tile=5x2" -frames:v 1 out/<f>-contact.jpg`
  then look at it with the vision tool before showing the owner.

## 2. Remotion facts worth remembering

- `staticFile("x")` resolves in `public/` only — images/audio used by a
  composition must be copied into `remotion/public/` (`public/illustrations/sN.png`,
  `public/narration.wav`). `staticFile(undefined)` throws `TypeError: undefined was
  passed to staticFile()` — make sure the JSON data has every path field before
  rendering (planner-generated data may lack `file`).
- **A shot's `<OffthreadVideo>` belongs inside its own
  `<Sequence from={start} durationInFrames={len}>` child.** Returned inline for the
  "current shot" it takes its time from the composition frame: past the clip's length
  it clamps and freezes on the LAST frame (no error; frame-diff of the render 0.05
  frozen vs 2.69 after the wrap). Inside a Sequence `useCurrentFrame()` is shot-local
  and the clip plays from 0. `trimBefore` was not the cause.
- Images use `<Img src={staticFile(...)} />`; audio `<Audio src={staticFile("narration.wav")} />`.
- Inside `<Sequence>`, `useCurrentFrame()` returns the local frame — drive every
  animation from it; all motion must be a pure function of the frame (seed any
  randomness; never `Date.now()`).
- Every `interpolate` gets an `easing`; weighted moves use `spring({frame, fps, config})`.
  Linear tweens are a QC failure (the standards forbid them).
- Parallax/push pattern used in `IllustratedFilm.tsx`: `interpolate(EASE_OUT_CUBIC(p), [0,1], [1.05, 1.16])`
  scale, lateral drift ±18 px, plus a 4.5 % spring punch at 42 % of the shot.
- Reuse `SyncCaptionLayer` (`src/kit/SyncCaption.tsx`) with `CAPTION_CHUNKS` from
  `src/shots/filmData.ts` (word-level karaoke timed by `clock.json`) and
  `StageFinish` for grain/vignette; audio is `public/narration.wav`.

## 3. Motion QC — `remotion/qc.py`

```
python3 remotion/qc.py out/<film>.mp4            # → out/qc-report.json, exit 0/1
python3 remotion/qc.py out/<film>.mp4 --scan-all
```

Automates what can be measured: stillness (frame-diff), beat count, caption
landing, silhouette/aspect change on contact, un-eased tween scan (grep for
`interpolate(` without `easing` / linear keywords). It prints
`PASS (with warnings)` when only the un-eased-tween heuristic fires (e.g. an
intensity ramp). It does not judge art/anatomy — that still takes a vision read.

## 4. Krea2 illustrations on ai-rig (the working art route)

**Why:** LLM-drawn vector fingers read as carrots in every attempt; a generated
illustration + Remotion motion scored 8.5/10 from the vision critic.

**GPU swap (qwen4-basalt is a `systemctl --user` unit; `sudo -n systemctl` refuses):**
```
ssh hermes-linux 'systemctl --user stop qwen4-basalt'
ssh hermes-linux 'ai-comfy-start'          # releases Ollama VRAM, starts ComfyUI :8188
... run the generator (below) ...
ssh hermes-linux 'ai-comfy-stop'
ssh hermes-linux 'systemctl --user start qwen4-basalt'
```

**Graph edit (LoRA-free):** start from
`/srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json` and
remove node `15` (LoraLoaderModelOnly — the Sakshi LoRA), then point KSampler's
`model` input at `["10", 0]` (UNETLoader `krea2_turbo_fp8_scaled.safetensors`).
The rest: node 11 CLIPLoader `qwen3vl_4b_fp8_scaled` type `krea2`, node 12
VAELoader `qwen_image_vae.safetensors`, 6/7 CLIPTextEncode, 5 EmptyLatentImage,
3 KSampler **euler / simple, 8 steps, cfg 1.0, denoise 1.0**, 8 VAEDecode,
99 SaveImage (`filename_prefix`).

**Tools in the repo:** `tools/krea_illustrate.py` (one prompt → one PNG:
`--prompt --negative --seed --width --height --steps --prefix`, defaults
768×1365, drop-LoRA rewiring built in), `tools/run_illustrations.py` +
`tools/illustration_prompts.json` (all shots at once; `--seed 41`, 1080×1920),
`tools/run_redo.py` + `tools/illustration_redo_prompts.json` (regenerate picked shots).
Run from the rig with the ComfyUI venv python:
```
scp tools/krea_illustrate.py hermes-linux:/tmp/
ssh hermes-linux '/srv/ai/venvs/comfyui/bin/python /tmp/krea_illustrate.py \
  --prompt "..." --width 1080 --height 1920 --seed 41 --prefix tsf_s1'
# prints {"path": "/srv/ai/comfy/output/tsf_s1_00001_.png", ...}
scp hermes-linux:/srv/ai/comfy/output/tsf_s1_00001_.png remotion/public/illustrations/s1.png
```
Measured: **~10 s per 1080×1920 image** (8 steps, seed 41), ~1.4–2.4 MB PNG.

**Prompt shape (per shot, from `script.json` → `shot.show`):** a concrete scene
sentence + the shared style suffix, e.g.
`"Stylized 3D clay-render tech explainer illustration, dark navy background, glowing cyan accents, warm coral skin tones, soft rim light, clean forms, subtle gradients, cinematic, high detail, vertical composition, no text, no labels, no interface icons"`.
Negative default in the tool: `text, watermark, logo, blurry, low quality, deformed, extra fingers, bad anatomy, cropped`.

**Redo loop:** check each image with vision; the common failures and their fix in
the prompt — stray label/status-bar glyphs (add "plain dark screen, no status bar,
no icons"), wobbly wire grid (add "perfectly regular lattice, straight evenly
spaced"), glossy fingertip (drop to "smooth skin"). Re-run only the shots that
fail, then re-render the film (4.5 min).

**After generation:** `ai-comfy-stop` then `systemctl --user start qwen4-basalt`
so the chat model is warm again (the router also reloads on demand).

## 5. What was built, in order

1. `remotion/` kit (R2): Finger/Glass/Grid/Glow/Ripple/Particles/Caption/Camera/Stage
   + `TouchHeroV2` (5 s) + `src/qc/anatomy-check.ts` → `out/touch-v2.mp4`.
2. `remotion/qc.py` (R3).
3. `Film` (R4): 9 shots cut to `clock.json`, `SyncCaptionLayer`, `narration.wav`,
   title card → `out/touch-film-remotion.mp4` (52.18 s).
4. `IllustratedFilm` (R5): the same film with Krea2 illustrations in place of the
   vector scenes → `out/touch-film-illustrated.mp4` (52.18 s, 24 MB).
5. `docs/ANIMATION-STANDARDS.md` + `docs/research/animation-{A,B,C,D}*.md` — the
   sourced rulebook the pictures are judged against; `docs/OVERNIGHT-20261217.md`
   keeps the stage log.

## 6. One-command stills episode — `tools/illustrated_episode.py`

```
python3 tools/illustrated_episode.py --episode episodes/<slug>   # prompts -> Krea2 on rig -> copy -> render
    --reuse-images     # skip generation, reuse remotion/public/illustrations/*.png
    --no-render        # only copy the episode data (script/clock/words.json + narration.wav)
    --prompts <json>   # override per-shot prompts: {"style": str, "shots": {"s1": ...}}
```

Default prompt = the shot's `show` from the episode `script.json` + the shared STYLE suffix.
The tool uploads `tools/krea_illustrate.py`, flips the GPU
(`systemctl --user stop qwen4-basalt` -> `ai-comfy-start` -> generate -> `ai-comfy-stop` ->
`systemctl --user start qwen4-basalt`, in a `finally`), writes 1080x1920 PNGs to
`remotion/public/illustrations/sN.png`, copies `script.json`/`clock.json`/`words.json` into
`remotion/src/data` and `narration.wav` into `remotion/public`, renders `IllustratedFilm` to
`out/<slug>-illustrated.mp4` and builds the contact sheet. Verified end to end: 24,226,268 B,
1565 frames, 52.181 s.

## 7. Where this stands

The owner rejected the illustrated stills film ("sticked together images") — stills + push is
not animation. All 9 shots are now Wan 2.2 I2V clips (49 f @ 16 fps native each): prompts in
`tools/wan_prompts/`, hover keyframes in `/srv/ai/comfy/input/tsf_hover_s{1,2,5,9}.png`, batch
runner `tools/wan_batch.py` (rig copy `/srv/ai/projects/shorts-tsf/wan_batch.py`, per-shot
status in `wan_batch_status.json` — ok / seconds / bytes, a failed shot is logged and the loop
continues). Key finding: an illustration showing the finished action animates only its glow —
generate the pre-action (hover) keyframe and submit Wan from that to get the subject to move.
The animated cut is `AnimatedFilm` (§8).

## 8. AnimatedFilm — cutting the Wan clips

- Per-shot 1080 tier: `python3 /srv/ai/projects/wan22/tools/post_1080.py --master
  /srv/ai/comfy/output/shorts/tsf/sN/master_00001.mp4 --prefix shorts/tsf/sN --tiers 32` →
  `instagram_1080x1920_32fps_00001.mp4` (1080×1920, 32 fps, 98 f, 3.0625 s) → copy to
  `remotion/public/wan/tsf/sN-1080.mp4`.
- **Restart ComfyUI before every post job.** The VHS post graph wedges the worker after one
  job (queue_running, GPU idle, no new files); `run_comfy.sh stop` → `start` → `wait` then
  `post_1080.py`, per shot — ~9 s each for s3..s9 with `tools/post_batch2.py`. Without the
  per-shot restart the second job hung 10+ min. The `Output #0, f32le … does not contain any
  stream` line from `VHS_LoadVideoPath` is benign (Wan clips are silent).
- Composition: same clock / `SyncCaptionLayer` / title / `StageFinish` / `narration.wav` as the
  other films; per shot `<OffthreadVideo src={staticFile('wan/tsf/sN-1080.mp4')} muted
  playbackRate={CLIP_SECONDS / shot.dur} />` with `CLIP_SECONDS = 49 / 16` (= 3.0625 s) — a
  3.06 s clip fills its narrated slot at 0.38–0.78× slow-mo (the 32 fps tier keeps the cadence
  ~15 fps). `OffthreadVideo` needs `muted`.
- `tsc --noEmit` flags unused `useVideoConfig` / `fps` destructures in the new TSX — remove
  them before rendering.
- Render: `./node_modules/.bin/remotion render src/index.ts AnimatedFilm
  out/touch-film-animated.mp4 --concurrency=4`; contact sheet + ffprobe as for the other films.
- Check each clip on a 5 fps contact sheet before cutting it in:
  `ffmpeg -y -v error -i sN.mp4 -vf "fps=5,scale=270:-1,tile=5x3" -frames:v 1 sN-sheet.jpg` —
  the hover-start s1 clip reads: descend → contact flash → ripple → lift away.
