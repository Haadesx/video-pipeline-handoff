# Blender lab (ai-rig) — contained 3D trial

Owner instruction: *"Try it in a controlled way so that, once we are done with the experiment, if we should want to delete it, we should be able to do it without any repercussions."*
So the trial is one directory on the rig and nothing else.

## Layout (`/srv/ai/blender-lab-20261217/`, 1.7 GB)

| path | what |
|---|---|
| `blender-5.3.1-linux-x64/` | official portable Blender 5.3.1 (extracted tarball; NOT installed system-wide) |
| `blender-5.3.1-linux-x64.tar.xz` | 405,880,728 B; sha256 `32949925325bb85ee4273ea4c05841aa7abad81c5549c1543409f6824bc182fe` (matches blender.org's `.sha256` file) |
| `mcp-for-blender/` | source checkout of ahujasid/mcp-for-blender (GPL-3.0; `addon.py` is the Blender-side piece) |
| `venv/` | python venv with `mcp-for-blender 2.6.7` installed |
| `home/` | Blender's redirected HOME (it writes `.config/blender`, `.cache`, `.nv` there) |
| `out/` | renders |
| `setup_blender_lab.sh`, `pilot_shot.py`, `teardown.sh` | the experiment scripts (repo copies under `shorts-factory/experiments/blender-lab-20261217/`) |

## Containment checks

- `test -e ~/.config/blender` on the rig → must be absent (HOME override worked).
- No apt packages, no system dirs; uninstall is `teardown.sh`, which deletes the one lab directory and then checks the home config is clean.
- `teardown.sh` was behaviour-tested on a fake lab dir (it removed it, exit 0) before being trusted.
- GPU: `qwen4-basalt` is stopped for a render and started again after; confirm `systemctl --user is-active qwen4-basalt` and read `nvidia-smi --query-gpu=memory.used`. (Measured later: an ordinary 64 spp 1080×1920 still also renders in 2.1 s with qwen4-basalt loaded at 23.3 GB — no flip needed for previews.)

## Running Blender headless

```bash
cd /srv/ai/blender-lab-20261217
HOME=$PWD/home ./blender-5.3.1-linux-x64/blender -b --factory-startup \
  -P pilot_shot.py -- --mode still --samples 64     # or --mode anim --frames 60
```

Device check (one-liner, before the first render):

```python
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'; prefs.get_devices()
print([(d.name, d.type) for d in prefs.devices])
```
→ `NVIDIA GeForce RTX 5090 / CUDA`, `AMD Ryzen 9 9950X3D / CPU`, `NVIDIA GeForce RTX 5090 / OPTIX`.

## Measured

- Blender 5.3.1 (build 2026-12-08) headless still, 1080×1920, 64 samples, denoise on, Cycles GPU (OptiX) → **2.5 s** (2.1 s with qwen4 loaded).
- A 120-frame (4 s @30 fps) shot at that rate ≈ 5 min — speed is not the problem.
- When the *worker* is the 125B engine (flashnext) the engine holds ~31 GB of the 32.6 GB card → Cycles GPU segfaults (exit 139, OOM) → render with `--device cpu` (~26 s/frame).

## The pilot scene (`pilot_shot.py`)

`read_factory_settings(use_empty=True)` → Cycles GPU/OptiX → AgX view → dark-navy world →
bevelled phone slab (cube + bevel 0.045/4) + glass sheet + 9×14 thin emissive grid bars
(cubes, emission strength 14) + a metaball "finger" (10 elements converted to mesh, skin
material with subsurface) + key/rim/fill area lights + a 50 mm camera placed with
`(target - cam.location).to_track_quat('-Z','Y').to_euler()`.

Vision verdict on the first still: **4.5/10**. Slab/lighting read (≈6), the grid bars read as
side LEDs (4), and the metaball finger is a chain of beads (2). The fix is an asset problem,
not a render problem: use a proper hand mesh (a download → needs the owner's yes).

## The loop that was run (five rounds, one subject: glass touchscreen hero shot)

Rule book v1 → 4 sourced research memos (`docs/research/blender-{A,B,C,D}-*.md`) → rule book v2
(`docs/BLENDER-LLM-GUIDELINES-v2.md`) → scene_v2..scene_v5 (all in
`shorts-factory/experiments/blender-lab-20261217/`, outputs in `out/`).

| round | worker | what changed | vision score |
|---|---|---|---|
| pilot | assistant | metaball finger, bar-grid | 4.5 |
| v2 | qwen4 35B (via vision_analyze wrapper) | Skin-modifier finger, wires under glass, contact torus | 6.5 |
| v3 | qwen4 35B, rulebook v2 | true scale, nail geometry, solid glass, correct SSS, exposure −0.5 | 7.0 |
| v4 | qwen3.8-flash-next 125B, render **attached** | pad registration, cell-plate glow, glass stack, furrows, −1.15 exposure | 6.6 |
| v5 | qwen4 35B, both renders **attached** | AO annulus + 22 % pad squash, rim light-linked, glow tightened | 6.4 |

What actually moved the picture: true scale, solid glass slab with transmission bounces 16 /
glossy 8 and `sample_clamp_indirect` 0 / `blur_glossy` 0.2, `RANDOM_WALK_SKIN` SSS with a
1–4 mm radius, exposure-first highlight fixes, glow light clipped to cell plates.
What never moved: the **hand**. Skin modifier + subsurf always reads as a smooth mannequin
tube — "slime rod". Vision sees the defects correctly (v4/v5 critiques cite coordinates and
named the moat, the wash, the glow spill) and still cannot supply anatomy.

Plateau verdict: stop iterating a procedural finger. Either import a real CC0 hand mesh
(Blender Studio Human Base Meshes; Innerscene posable right hand) or drop hands from 3D
altogether — the owner's reference reel (NoMargin chimney short, `experiments/ref-reel-…`)
is a 2.5D illustrated cutaway explainer whose characters are flat 2D drawings.

## MCP server

`mcp-for-blender 2.6.7` is installed in the lab venv; the repo provides `addon.py` for Blender
plus a server entry point. The server/addon round trip has NOT been exercised — every round ran
through `blender -b -P script.py`, which needs no MCP at all. When wiring the MCP: the addon has
to be enabled inside Blender and its socket server started before a client can call tools; keep
Blender and the MCP client on the same host (the socket is local) unless it is tunnelled.

## If the owner continues with Blender

1. Get a hand mesh (or any real prop) — a download, needs approval — or design shots with no
   human in 3D (cutaway world, layers, labels, camera moves).
2. Compare a Blender hero still against the three.js shot (`experiments/three-proof`, 0.444 s/frame
   software WebGL) — Blender wins on lighting/materials, loses on iteration speed.
3. If it stays: turn `scene_v5.py` into a per-shot scene builder driven by the episode script.
