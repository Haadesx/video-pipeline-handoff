# Blender lab (2026-12-17) — contained 3D experiment

Everything this experiment creates lives under ONE directory on the rig:

    /srv/ai/blender-lab-20261217/          (1.7 GB)

Nothing else was touched: no apt packages, no system dirs, no user config.
Blender's user config is redirected into the lab via `HOME=$LAB/home`
(verified: `~/.config/blender` does not exist on the rig — HOME_CLEAN).

## What is in the lab (rig)

| path | size | what |
|---|---|---|
| `blender-5.3.1-linux-x64/` | ~1.2 GB | official portable Blender 5.3.1 (tarball, NOT installed system-wide) |
| `blender-5.3.1-linux-x64.tar.xz` | 387 MiB | the download (sha256 3294992532…82fe, checked) |
| `mcp-for-blender/` | clone | ahujasid/mcp-for-blender repo (GPL-3.0; addon.py + server) |
| `venv/` | ~300 MB | python venv with `mcp-for-blender 2.6.7` (PyPI) |
| `home/` | — | Blender's redirected HOME (config/cache it writes) |
| `out/` | — | renders |
| `setup_blender_lab.sh`, `pilot_shot.py`, `teardown.sh` | — | the experiment scripts |

## How it runs

```bash
ssh hermes-linux 'cd /srv/ai/blender-lab-20261217 && \
  HOME=$PWD/home ./blender-5.3.1-linux-x64/blender -b --factory-startup \
  -P pilot_shot.py -- --mode still --samples 64'
```

GPU: Cycles OptiX on the RTX 5090 (devices listed: 5090 CUDA + OPTIX, 9950X3D CPU).
The 5090 is normally owned by qwen4-basalt — stop it before a render, start it after:

```bash
systemctl --user stop qwen4-basalt   # free the 5090
systemctl --user start qwen4-basalt  # give it back
```

## Measured (2026-12-17)

- Blender 5.3.1 headless starts and renders: **2.5 s** for one 1080×1920 still,
  64 samples, denoised, Cycles GPU (OptiX).
- Pilot scene (pilot_shot.py): phone slab + glass sheet + 23 emissive grid bars +
  a 10-ball metaball "finger" + 3 area lights, 50 mm camera.
- First still: `pilot_still.png`. Vision read: **4.5/10** — the slab and lighting
  read (6/10) but the metaball finger is a chain of blobs (2/10) and the grid bars
  read as side LEDs (4/10). A real hand needs a proper mesh asset, not metaballs.
- Speed is not the problem: at 2.5 s/frame a 4 s (120 f) shot ≈ 5 min on the 5090.

## Teardown (no repercussions)

```bash
ssh hermes-linux 'bash /srv/ai/blender-lab-20261217/teardown.sh'   # rm -rf the lab
```
Then on the Mac: delete this folder (and `git revert` its commit if it was
committed). Nothing else exists outside the lab directory.
