---
name: blender-scene-lab
description: Use when a local LLM writes Blender scene scripts.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [blender, 3d, local-llm, shorts-factory]
    related_skills: [shorts-factory-youtube, local-model-qualification]
---

# Blender scene lab (qwen4 / flashnext on the 5090 rig)

## When to Use
Use when a local qwen4/flashnext worker is asked to write Blender bpy scene scripts on
the rig, when touching the blender-lab directory, or when a render loop needs images
fed back to a model.

## The contained lab (built 2026-12-17)
- Rig dir `/srv/ai/blender-lab-20261217` (1.7 GB): portable Blender 5.3.1 tarball (no apt), mcp-for-blender repo + venv, `home/` (redirected HOME), `out/`, `setup_blender_lab.sh`, `teardown.sh`.
- Run: `ssh hermes-linux 'cd /srv/ai/blender-lab-20261217 && HOME=$PWD/home ./blender-5.3.1-linux-x64/blender -b --factory-startup --python-exit-code 1 -P scene.py -- --mode still --samples 64 --scale 1.0 --view hero --out /srv/ai/blender-lab-20261217/out/x.png'`
- Teardown = `bash teardown.sh` deletes that one lab directory; the HOME redirect keeps `~/.config/blender` absent and nothing was apt-installed, so deletion leaves nothing behind.
- Mac side: `/Volumes/Auxilary/Hermes/shorts-factory/experiments/blender-lab-20261217/` (scripts + out/), rulebook `docs/BLENDER-LLM-GUIDELINES-v2.md`, research `docs/research/blender-{A,B,C,D}-*.md`.

## Render cost
- Cycles OptiX 5090: ~2–3 s/frame at 1080×1920, 64 spp, denoise — while qwen4-basalt is loaded (~23 GB).
- With flashnext (125B) loaded the engine holds ~31 GB → Cycles GPU segfaults (exit 139, OOM) → pass `--device cpu` (~26 s/frame).

## Blender 5.3 API traps (each cost a crash once)
- `scene.node_tree` is gone → compositor via `scene.compositing_node_group` (or `scene.compositor_effects`); set `scene.render.use_compositing = True`; Glare options are input sockets (`'Type'='Fog Glow'`, `'Quality'`, `'Size'`, `'Threshold'`, `'Strength'`), not properties.
- `use_auto_smooth` / `auto_smooth_angle` removed in 4.1 → `bpy.ops.object.shade_auto_smooth(angle=…)` or the `sharp_edge` attribute.
- `MeshEdge.crease` / `bevel_weight` are generic attributes now: `crease_edge`, `crease_vert`, `bevel_weight_edge`.
- `bmesh` verts are Vectors: `bm.verts.new(v)` not `v.co`.
- Skin SSS method is a node property: `b.subsurface_method = 'RANDOM_WALK_SKIN'`.
- A matrix built from column vectors that form a reflection (det = −1) makes `to_euler()` silently drop chirality — build right-handed frames and keep an in-script DIAG print to verify placement.

## Visual loop
- Give the worker its own eyes: `delegate_task(..., images=[png])` attaches images at spawn only; `hermes chat -m <model> --image PATH --oneshot -Q` for a one-shot look.
- `vision_analyze` is the profile's `vision.model` (deepseek-flash), NOT qwen4 — its text is a separate model's read, not the worker's own sight.
- Every worker round: preview two views at 540×960 / 16 spp → print a DONE line with object/light/mat counts + mean_luma → fix by targeted edits (no rewrites) → final 1080×1920 64 spp.

## What actually limits quality (MEASURED, 5 rounds)
- Scores: metaball pilot 4.5 → v2 6.5 → v3 7.0 → v4 6.6 (125B vision worker) → v5 6.4 (35B vision worker). The Skin-modifier finger never stops reading as a "slime rod": vision finds the defects but cannot supply anatomy. Next step is a real CC0 hand mesh (Blender Studio Human Base Meshes, Innerscene posable hand) to import/pose, or keep hands out of 3D.
- Emissive grid under glass: default `sample_clamp_indirect` 10 and `blur_glossy` 1 clamp the light passing through glass — set clamp 0, blur_glossy 0.2; a dim emitter reads "inside", a blown one "on top".
- **Contact glow must be light from inside the grid cells** (emissive plates clipped to cells), never a torus, disc or ring: a bright disc reads as a plastic ring, and a dark contact-veil annulus reads as a black "burn hole" ringed round a clipped white pad (v4). What works (v5): soft navy contact-AO annulus + 22 % pad compression / 20 % lateral spread + cell-plate emission with a 0.03 W bounce.
- **A highlight wash you cannot place: bisect it by light, not by eye.** Three cheap previews with rim off, key off, world off — in v4 the wash was the cyan rim's diffuse cone travelling through the pane stack (not a mirror lobe). Fix by light-linking the rim to hand/body/ground only (receiver collection excluding glass/diffuser/wires/plates/frame) and shrinking it, not by lowering exposure.
- **Register the contact by construction and print a DIAG line**: translate the baked pad so its true lowest vertex lands on the target cell centre before the squash, then print pad-centre vs cell-centre (0.15 mm in v4). A guessed radius/offset puts the glow beside the finger.
- **Score noise is about ±0.5.** A round that fixes three named defects can still grade 6.6 → 6.4; two flat rounds in a row means stop editing pixels and change the approach (asset, or a different style).
- **Owner's reference reel sets the target look** (NoMargin, "How People Hid Inside Working Chimneys in WWII", 828k views): a 2.5D illustrated cutaway explainer — layered diorama of ONE set, flat 2D illustrated characters, parallax camera moves, black callout tags with leader lines, day→night palette. In that look Blender's job is the cutaway world and its layers, never human anatomy. Analysis: `experiments/ref-reel-T05yxD8eE3M/REFERENCE-REEL.md` in shorts-factory. **3D counterpart** (Battle Physics, 61 s, 34.7 M views): stylized game-engine 3D explainer — ONE aircraft/terrain/workshop asset set, ~16 distinct camera setups in 61 s, animated mechanisms (prop, rod, sparks, muzzle flash), mannequin humans seen small, pill date labels. The bar is finished camera setups over one consistent asset set, not one hero frame: `experiments/ref-reel-q1Cc9TK05ao/REFERENCE-REEL.md`.
- Blown highlight fix order: exposure → look → emitter strength.

Detail: `docs/BLENDER-LLM-GUIDELINES-v2.md` §9 and the four research memos.