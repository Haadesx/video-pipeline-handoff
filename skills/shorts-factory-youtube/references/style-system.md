# Style system and the ink-silhouette pipeline (shorts-factory)

Design doc: docs/STYLE-SYSTEM.md. This file is the operating manual.

## The style bible - styles/<id>.json

One file per look; an episode only names the id. Fields:
id, name, medium, renderer, reference, palette{}, motif, prompt_suffix, negative,
type{captions, callout, pills, caption_bottom_px}, motion{grammar[], cut_every_s[min,max],
step_fps, i2v}, shots{min, max, grammar[]}, world{layers, split}.

- prompt_suffix is appended to EVERY image prompt - it is what makes independent
  Krea2 generations read as one world (no LoRA, no fine-tune needed).
- renderer = the Remotion composition that cuts the episode.
- Shipped styles: cutaway-2.5d (renderer WorldFilm), ink-silhouette (renderer InkFilm).
  cgi-3d is not built (needs a CC0 asset pack + scene builder).

## Shot budgets from the owner's references

| style | shots / duration | cuts | in-shot motion | type |
|---|---|---|---|---|
| cutaway-2.5d | 10-14 / 71 s | none - one continuous camera | parallax camera moves | caps + callout tags |
| cgi-3d | 16 / 61 s | mix | mechanisms, sparks, prop spin | caps + name/date pills |
| ink-silhouette | 25-30 / 43 s | hard cuts every 0.5-1.5 s | stepped AI-i2v (~12 fps feel) | none |

A factory episode was 9 shots / 52 s - the ink and 3D styles need 2-3x more shots.

## Ink-silhouette pipeline - four steps (plan, stills, animate, render)

1. Plan (qwen4 writes the shot list):
   python3 tools/style_plan.py --style ink-silhouette --topic "<topic>" --shots 8 \
       --out experiments/ink-pilot/world-ink.json        # or --script episodes/<dir>/script.json
   Reads styles/<id>.json, calls factory.llm.ask_json (usual ledger/token plumbing),
   asks for {title, shots:[{n, beat, kind, seconds, prompt}]} where kind comes from the
   style's shot grammar, appends prompt_suffix to every prompt and sets
   frames = round(seconds*24). It exits if the model returns a different count than
   --shots (temperature 0.8, just re-run).

2. Build stills (Krea2 batch + GPU flip):
   python3 tools/ink_episode.py experiments/ink-pilot/world-ink.json
   Writes prompt files, scp -r to the rig (deletes the remote dir first - scp -r into
   an existing dir nests a subfolder), then one ssh: systemctl --user stop
   qwen4-basalt -> ai-comfy-start -> poll :8188 -> krea_illustrate.py --seed 500+n
   --width 1152 --height 2048 --steps 8 --prefix ink_ep_N per shot -> ai-comfy-stop
   -> systemctl --user start qwen4-basalt. Results land in remotion/public/ink/sN.png
   and remotion/src/data/world-ink.json.
   The rig's Krea2 helper path is /srv/ai/projects/shorts-illustrate/krea_illustrate.py
   (a copy of repo tools/krea_illustrate.py; re-copy if the dir is missing).

3. Render:
   cd remotion && ./node_modules/.bin/tsc --noEmit
   ./node_modules/.bin/remotion render src/index.ts InkFilm out/ink-film-proof.mp4 --concurrency=4
   InkFilm.tsx = hard cuts, no transitions, no in-frame type, fps 24 (not FRAME.fps 30),
   2.5 % hold push per still, multiply grain. In Root.tsx the Composition takes
   durationInFrames={INK_TOTAL_FRAMES} (exported from the data) and fps={24}.

4. Animate the shots - without this it is a stills cut, and the owner rejects that
   ("These are static images. Where's the animation?"):
   - Motion prompts: experiments/ink-pilot/wan_prompts/sN_pos.txt (one action sentence
     per shot, ending "Camera locked off, ... no camera movement.") + neg.txt (adds
     color shift, grey tones, gradient, 3d render, morphing, camera shake, cuts).
   - Stage: copy the stills to /srv/ai/comfy/input/ink_sN.png and the prompts plus
     tools/ink_wan_batch.py to /srv/ai/projects/shorts-ink/.
   - Full-stack ComfyUI: sudo -n /usr/local/bin/ai-comfy-stop, then
     bash /srv/ai/migration/wan-bootstrap/run_comfy.sh start /tmp/wan_full_run.log and
     run_comfy.sh wait. ai-comfy-start's instance runs --disable-all-custom-nodes and
     answers HTTP 400 missing_node_type WanVideoModelLoader - that error means the
     wrong ComfyUI is up.
   - Batch on the rig: python3 -u ink_wan_batch.py s1 ... s8 - one submit_sakshi_wan.py
     per shot (--image ink_sN.png --motion-file sN_pos.txt --neg "$(cat neg.txt)"
     --frames 49 --block-swap 20 --no-1080 --prefix shorts/ink/sN --seed 7000+n);
     outputs /srv/ai/comfy/output/shorts/ink/sN/delivery_00001.mp4 (720x1280, 16 fps,
     3.06 s), status in wan_batch_status.json; measured 100-115 s a shot.
   - Bring clips back to experiments/ink-pilot/wan/sN.mp4, then
     python3 tools/ink_animate.py experiments/ink-pilot/world-ink.json: it measures the
     frame-diff motion curve (90x160 gray), picks the argmax window of
     round(shot.frames/24*16) source frames (Wan holds still then acts, so the action
     is usually late in the clip), ffmpeg-pretrims that window into
     remotion/public/ink/clips/sN.mp4 (-ss start/16 -frames:v need -c:v libx264 -crf 16
     -pix_fmt yuv420p -an), sets clip + clipStart 0 in the render data, and adds the
     missing `file` field (the planner's world.json has none; staticFile(undefined)
     crashes the render).
   - InkFilm.tsx: a clipped shot plays inside its own
     <Sequence from={shotStart} durationInFrames={shotFrames}> child component; stills
     keep the 2.5 % push.

## Longer shots, 32 fps, cross-dissolves — InkLongFilm (coded; first render stopped)

The hard-cut ink film (0.56–1.44 s shots, 16 fps clips in a 24 fps timeline) drew:
"whats up with only 3 or 4 frames being animated, why cant be do any longer
animation or transitions that are smoother?". The cause is measurable in the
rendered mp4 — a 16 fps source in a 24 fps timeline repeats every third frame
(per-frame diff profile 0.0 / step / step) and a 14-frame shot has only ~9 distinct
source frames. The source clips themselves move through almost all 48 steps
(frame diff > 2 on 45–48 of 48 for 7 shots; s6 only 13 — its motion prompt was
nearly static): what is missing is duration per shot, frame rate and transitions.

Built (commit 748ae26; stopped before the first render — picture unverified):
- **32 fps RIFE tier per ink clip**: `python3 /srv/ai/projects/wan22/tools/post_1080.py
  --master /srv/ai/comfy/output/shorts/ink/sN/master_00001.mp4 --prefix shorts/ink/sN
  --tiers 32` → `instagram_1080x1920_32fps_00001.mp4` (1080×1920, 32 fps, 98 f).
  The VHS post graph wedges the worker — restart the full-stack ComfyUI before every
  shot's post (tools/ink_post_long.py does that; measured 9 s a shot). Copy the tiers
  to `experiments/ink-pilot/wan32/sN.mp4`.
- **`tools/ink_long.py --src experiments/ink-pilot/wan32`** → copies the clips to
  `remotion/public/ink/clips32/`, writes `remotion/src/data/world-ink-long.json`
  (`fps: 32`, `crossfade: 8`, per-shot `frames` from ffprobe = 98) → 8 shots,
  728 f @ 32 fps = 22.75 s. `InkLongFilm.tsx` (Root id `InkLongFilm`, fps 32) reuses
  `inkSequences` / `inkTotal` exported from `InkFilm.tsx`.
- **Cross-dissolve**: every shot after the first starts `crossfade` frames before the
  previous ends (`from = acc − fade`; `acc = from + frames`), the incoming child ramps
  opacity 0→1 over that overlap, total = sum(frames) − fade·(n−1). No `crossfade` key
  = the original hard cut (199 f, unchanged).
- **Whole-clip shots**: play the full 49-frame clip (3.06 s) instead of the max-motion
  trim — 98 frames per shot at 32 fps.
- **Longer clips**: `submit_sakshi_wan.py` accepts `--frames 161` (10 s at 16 fps); the
  161-frame ink test on s7/s8 was killed before rendering — untested for ink stills.

## Measured (2026-12-17)

- Rendered ink film per-shot frame diff (90×160 gray, 24 fps): s1 4.58 · s2 2.47 ·
  s3 3.55 · s4 9.43 · s5 4.65 · s6 1.40 · s7 7.13 · s8 2.61 — every shot shows the
  0.0 duplicate frame on each third frame (16→24 fps cadence).
- Krea2 + suffix style test: experiments/ink-pilot/ink1.png style-match 9/10 (demon
  king, red sun disc), ink2.png 8/10 (worm's-eye giant foot; red accent lost).
- Full pipeline run, topic "How a war elephant carried a tower into battle" ->
  THE TOWER WALKS, 8 shots / 199 frames / 8.29 s -> remotion/out/ink-film-proof.mp4.
  Vision on the 8-frame sheet: 7.5/10 - style consistent, clear montage arc, final
  howdah tableau the strongest frame. Weak: two adjacent shots both a fortress gate
  (planner gave consecutive payoff tableau kind beats), harness insert ambiguous,
  one shot lost the red accent.
- 8 stills ~2.5 min incl. Comfy startup on the 5090; InkFilm 199 f renders in well
  under a minute at concurrency 4.
- Ink i2v (shot 8, seed 7008, 115 s): the trunk raises and the sun pulses; the flat
  cream/black/red ink look survives. Artefacts: ink lines boil, gate/tower details
  flicker, and a photographic yellow-white bloom appears on the red sun late in the
  clip (the max-motion window includes it). Clips play the 720x1280 delivery upscaled
  in Remotion - the post_1080.py tier is not run for ink clips.

## Pitfalls

- Sample the contact sheet against the frame ranges (world-ink.json frames per shot)
  before calling a round a duplicate - evenly spaced fps sampling can land twice in
  one shot.
- Two adjacent shots with the same kind read as a repeated beat. In the planner prompt,
  require each shot to differ from its neighbours (subject / scale).
- remotion/out/ is gitignored - commit src/, public/<style>/, docs/; the proof mp4
  stays on disk only.
- Vision reading of a proof: contact sheet
  ffmpeg -i out/<film>.mp4 -vf "fps=N/<dur>,scale=270:480,tile=4x2" -frames:v 1 x.jpg
  then vision; remotion/qc.py is tuned to the vector Film's beat clock and will FAIL a
  silent style proof.
- Style test is cheap and decisive: before building anything, run 1-2 Krea2 stills with
  a candidate prompt_suffix and score style-match with vision. The ink suffix hit 9/10
  on the first try; the 3D look would need an asset library instead.
- **OffthreadVideo frozen at the LAST clip frame.** A <OffthreadVideo> returned directly
  for the current shot (shot picked by the global useCurrentFrame) takes its time from
  the composition frame: past the 1.4 s clip it clamps and freezes on the last frame,
  and a frozen clip looks exactly like the poster - no error. Wrap each shot in
  <Sequence from={shotStart} durationInFrames={shotFrames}> and render a child component
  inside (frame is shot-relative, the clip plays from 0). Verified: shot-8 mean frame
  diff 0.05 frozen -> 2.69 playing. trimBefore was NOT the cause (removing it changed
  nothing).
- **Prove motion numerically in the rendered file, not by eye.** Per shot: ffmpeg -ss t0
  -t dur -i out.mp4 -vf scale=90:160 -f rawvideo -pix_fmt gray - -> numpy mean abs diff
  of consecutive frame pairs. Baselines at 1080x1920 / 24 fps: frozen video ~0; still +
  2.5 % push ~0.7; a Wan clip filling the shot ~2.7. For an exact check, nearest-match
  each output frame to the clip frames (mean abs diff) - that is how the clamp was
  found.

## Still TODO
- Wire style_plan.py / ink_episode.py / ink_wan_batch.py / ink_animate.py / ink_long.py /
  InkFilm / InkLongFilm into factory/run.py as a STYLE stage (style picker -> renderer
  switch) so ./sf make can emit a style film.
- Render InkLongFilm and vision-read it (the 32 fps + cross-dissolve variant is coded,
  never rendered); decide shot length from the result (whole 3.06 s clip vs 161-frame
  10 s clips).
- Per-style vision QC gates; cgi-3d asset pack.
