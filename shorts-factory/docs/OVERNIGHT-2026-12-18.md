# Overnight report, Dec 18 2026

Branch: `overnight-explainers` (off `cutaway-kit`). Nothing on `main` changed. No uploads, no posts, no money spent.

## What the pipeline can do now

1. **New style `machine-3d`.** This is a code-built 3D explainer: a "cutaway machine" whose parts actually move. Pistons pump, refrigerant flows along the tubes and changes colour from hot to cold, frost grows, doors open and hands reach in. It has 16–20 camera setups per minute with pushes, spins and punch-ins, and callouts anchored to the 3D parts.
   - It renders on a CPU with no image model, so it runs in the cloud and on the Mac.
   - Code: `cutaway-kit/src/machine/`. Scene schema: `cutaway-kit/docs/MACHINE-FILM.md`.
2. **The model step is swappable by config.** The text model, vision critic, voice, image, video and depth steps each go through a backend picked in the settings:
   - `openai_compat` (any base_url/model, with the key taken from an env var)
   - `command` (any shell command, e.g. ComfyUI/Krea2 or Qwen3-TTS on the rig)
   - `replay` (recorded answers, no model at all)
   - `piper`
   - `none`

   No host or model name is in the Python. A test enforces that. Profiles: `profiles/cloud.json`, `rig.json`, `rig-flash.json`, `rig-litellm.json` and `openai.json`. Doc: `docs/BACKENDS.md`.
3. **The whole chain runs as one command.** `./sf make --style machine-3d` does all of it:
   - the model writes the machine plan
   - the kit's checker validates it, and its errors go back to the model
   - the plan is synced to the narration's word times
   - render
   - mixdown: a continuous music + room-tone bed, narration, and SFX for the compressor, valve hiss, door and whooshes
   - package (mp4, cover, report)
4. **Sound:** zero silent gaps, −14 LUFS, true peak ≤ −1 dBTP.
5. **Captions:** 2–4 word uppercase chunks with an outline and one yellow keyword, in the Battle Physics / NoMargin style. This is now the default for the 2.5D style too.
6. **Camera beats:** 2–4 moves per shot in the 2.5D style.

## The sample film

`/mnt/project-files/video-pipeline/overnight/machine-3d-v3/fridge-v3.mp4`: "How a fridge keeps food cold", 56.9 s, 1080×1920. Its contact sheet and a before/after image are next to it.

The same film was then made by the pipeline itself, from a single command with the cloud profile and no model. The text model was replayed and Piper re-spoke the narration. The run produced the mp4, cover, captions.srt, sources.md and youtube.json in 49 min. Output: `/mnt/project-files/video-pipeline/overnight/pipeline-run/`.

Checking that film frame by frame turned up a camera fault. It had about 0.5 s of one-colour frames (at 9.9 s and 13.3 s) where the planned camera path ran through a jar lid, the door slab or a cabinet wall. A new lens guard now handles this the way game cameras do:
- it hides small props and thin parts the lens is inside of
- it pulls the camera past solid parts in the line of sight

On that stretch this took one-colour frames from 15 to 0. It is on by default; `render.lensGuard: false` turns it off.

The whole film was then made again through the pipeline with the guard on (47 min). Output: `/mnt/project-files/video-pipeline/overnight/pipeline-run-v2/`. The new one-colour check finds no stretches in it, and its contact sheet has no blank frames. This is the film to watch.

## Measured against the references

All numbers come from the same script. Motion is the mean absolute frame difference at 90×160 grey.

| | Motion mean / median | Near-still frames | Distinct images per 10 s | Cuts | Loudness | Silent gaps |
|---|---|---|---|---|---|---|
| Battle Physics (3D reference) | 5.73 / 4.06 | 1.7% | 9.7 | ~16 setups | −16.0 | 1 |
| NoMargin (2.5D reference) | 1.48 / 1.09 | 14.0% | 2.8 | 0 | −14.0 | 0 |
| Ink reel | 17.9 / 6.1 | 23.7% | 12.8 | 79 | −14.0 | 1 |
| Our touch film (yesterday) | 4.20 / 2.48 | 4.5% | 3.3 | 3 | −14.0 | 18 |
| Fridge v2 (first 3D pass) | 5.10 / 1.79 | 7.5% | 9.1 | 9 | −21.3 | 24 |
| Fridge v3 (kit render) | 6.21 / 4.05 | 0.4% | 13.4 | 20 | −14.2 | 0 |
| **Fridge, pipeline run v2 (tonight)** | **6.31 / 4.13** | **0.2%** | **14.6** | **20** | **−14.3** | **0** |

## What still falls short

- **It looks like a polished toy, not a studio render.** Food and parts are still built from simple shapes. Edge density is 6.5% against NoMargin's 23.6%.
- **No real bloom or depth of field.** These were dropped because they cost +50% render time on a CPU. On the Mac's GPU they are worth turning back on.
- **The evaporator close-ups (shots 3–5) still look abstract.** The coil grids can shimmer.
- **In shot 17 the hand slightly clips the door handle.**
- **Nothing in the pipeline watches the film when the vision backend is `none`.** On the rig, the critic model does it. The package step now checks every film for one-colour frames with no model; it would have marked the first pipeline film weak. A wrong-looking shot that is not blank still needs the critic.
- **The voice is a stand-in.** It is Piper (CC0), clear but synthetic. Use Qwen3-TTS or Kokoro on the rig for real films.
- **Render time:** 44 min on 4 cloud CPUs. A Mac GPU should be much faster.
- **Only tested on one topic.** The model-written plan path has only been proven with the replay fixture. The rig model has not written a machine plan yet, because the cloud can't reach the rig.
- **Views are not measured.** Nothing here proves a few hundred thousand views. These are quality numbers against reels that did get views.

## On your Mac

```sh
cd video-pipeline-handoff && git fetch && git checkout overnight-explainers
cd shorts-factory/cutaway-kit && npm install && cd ..
export RIG_KEY=...            # the router key from ~/.hermes/config.yaml (after you rotate it)
SF_CONFIG=profiles/rig.json ./sf make --style machine-3d "How a microwave heats food"
# faster model:
SF_CONFIG=profiles/rig-flash.json ./sf make --style machine-3d "How a microwave heats food"
# 2.5D style with Krea2 art from ComfyUI on the rig (copy the graph once):
scp hermes-linux:/srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json ~/.hermes/krea2_txt2img.json
SF_CONFIG=profiles/rig.json ./sf make --style cutaway-2.5d "How a touch screen knows where you tapped"
# render the 3D sample alone:
cd cutaway-kit && npx remotion render src/index.ts MachineFilm out/fridge.mp4
```

- On a Mac, leave out the cloud render flags (`--gl=swangle`). `profiles/rig.json` already does.
- To make it the default without `SF_CONFIG`, run `echo '{"extends": "profiles/rig.json"}' > config.local.json`. That file is gitignored.

## Security: still on you

- The router access token is still in `shorts-factory/config.json` and the four `config.json.bak-*` files on public `main`. Rotate it on the rig.
- After rotating, keep the new key only in `RIG_KEY`. Then delete the token from those files and from the git history, or make the repo private.
- I did not open or change those files.
