# Blender scene-writing guidelines for a local LLM (qwen4)

Researched 2026-12-17. Every rule below is either from a published source (linked) or
marked **MEASURED** (our own render on the rig). Purpose: give a 35B model enough
structure to write a `bpy` script that renders a believable 3D shot on the first or
second try.

---

## 0. The job contract

- Output: ONE self-contained Python script (`scene.py`) run headless by:
  ```
  HOME=/srv/ai/blender-lab-20261217/home /srv/ai/blender-lab-20261217/blender-5.3.1-linux-x64/blender \
      -b --factory-startup --python-exit-code 1 -P scene.py -- --mode still --out /srv/ai/blender-lab-20261217/out/x.png
  ```
  `--factory-startup` = clean prefs; `--python-exit-code 1` = non-zero exit if the
  script raises (without it Blender exits 0 on errors and CI never notices)
  [src: TerminalSkills blender-scripting; Blender manual CLI].
- Args after `--`, read with `sys.argv[sys.argv.index("--")+1:]`.
- Script must: reset to an empty scene, build geometry, materials, lights, camera,
  set render settings, render ONE still (or frames if `--frames N`), print a
  `DONE ...` line with timing.
- No file/network access outside the lab dir; no `pip`; no add-ons.

## 1. Why LLM-written Blender fails (read this first)

- BlenderLLM (arXiv:2412.14203) and BlenderGym (arXiv:2504.01786) both measure that
  general LLMs / VLMs are bad at writing correct, visually-correct Blender scripts:
  "existing models demonstrate significant limitations in generating accurate CAD
  scripts"; even SOTA VLM systems "struggle with tasks relatively easy for human
  Blender users". Inference-time self-checking ("verifier") is what moves the number.
  → **Write, render a cheap preview, inspect the numbers/image, fix. Do not trust
  the first draft.**
- Blender's own "Gotchas" docs: operators (`bpy.ops.*`) depend on UI context and
  fail with `poll() failed, context is incorrect` in headless scripts
  [https://docs.blender.org/api/current/info_gotchas_operators.html]; edit-mode
  mesh data is out of sync until `bmesh.to_mesh()`/mode switch
  [https://docs.blender.org/api/current/info_gotchas_meshes.html].

## 2. Code rules (hard)

1. **Prefer the data API over operators.** Create things with `bpy.data.*` +
   `bmesh` + modifiers. Use `bpy.ops.mesh.primitive_*_add` only if you immediately
   grab `bpy.context.active_object` (it is reliable in `-b --factory-startup`).
2. Geometry from scratch → `bmesh` (verts/faces) then `bm.to_mesh(mesh)`; never
   build faces via `mesh.from_pydata` with ngons > 4 unless necessary (bmesh handles
   faces one at a time) [gotchas_meshes].
3. Smooth things with **modifiers, not loops**: `SUBSURF` (levels 2-3),
   `BEVEL` (width 1-4 % of object size, segments 2-4), `MIRROR`, `SOLIDIFY`,
   `ARRAY`; apply only if you need the resulting mesh.
4. **Bevel every hard edge** — "no edge is perfectly sharp … a perfect right-angled
   edge makes a model look artificial at once" [geturna photoreal guide].
5. Real-world units, in metres: phone slab ≈ 0.72 × 1.34 × 0.055 m, glass sheet
   0.006 m thick, electrode wires 4-5 mm wide; finger diameter ≈ 0.016 m.
   "Wrong scale: a three-metre door or a giant mug gets noticed" [geturna].
6. Name objects and materials meaningfully (`phone_slab`, `glass_sheet`, `grid_vx_03`).
7. `shade_smooth` + `use_auto_smooth`/weighted normals for rounded things; keep
   flat shading for boxy machined parts only if edges are bevelled.
8. Deterministic: no `random` unless seeded; no time-dependent values.

## 3. Organic shapes (the finger problem — MEASURED)

- **Do not use metaballs for a finger.** MEASURED 2026-12-17: 10 metaballs along an
  arc rendered as "a chain of pinched blobs — like beads or a vertebra chain"
  (vision 2/10). Metaball resolution is per-element and never gives a nail, pad,
  crease or taper.
- Use the **Skin modifier** instead: build a vertex/edge skeleton (one vertex per
  joint: fingertip, DIP, PIP, knuckle), set per-vertex `skin_vertices[i].radius`
  (float or (rx, ry)) to taper the finger, add `SKIN` modifier then `SUBSURF`
  (levels 2) → a smooth organic limb
  [https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/skin.html].
- Anatomy proportions to respect (same numbers as docs/ANIMATION-STANDARDS.md):
  a finger is ≈ 5 widths long; three bones ≈ 1 : 1.3 : 2.3; nail = ½–⅓ of the last
  segment. A fingertip seen touching glass is a **flattened pad** (squash ~10 %),
  not a sphere.
- Skin material: Principled BSDF with `Subsurface Weight` 0.15-0.3, radius
  (0.08, 0.03, 0.015) scaled to the object; roughness 0.5-0.6; base colour
  warm (0.72, 0.36, 0.26) — never pure red/saturated.

## 4. Materials (Principled BSDF is the whole game)

[src: geturna photoreal guide + Blender manual Principled BSDF]

- One `Principled BSDF` per material; set `Base Color`, `Metallic`, `Roughness`,
  optional `Emission Color`/`Emission Strength`, `Subsurface Weight` for skin.
- **Imperfection sells realism**: "no real surface has perfectly uniform roughness
  … a slight variation in roughness, fingerprints on a glass, dust in the crevices
  does more for realism than an 8K texture". Add a Noise Texture → ColorRamp →
  Roughness (subtle, ±0.05) on glass/metal; a `Voronoi`/`Noise` bump for skin.
- Never pure black (0,0,0) or pure white (1,1,1) — "reality almost never produces
  them": use 0.01-0.03 for dark bodies, 0.85-0.9 for white.
- Our palette (episode look, MEASURED acceptable): world dark navy
  (0.006, 0.010, 0.030); phone body (0.010, 0.012, 0.022) metallic 0.85 rough 0.22;
  glass (0.02, 0.03, 0.05) rough 0.04; emissive cyan (0.0, 0.8, 1.0) strength 8-16;
  skin (0.72, 0.36, 0.26) sss 0.25.
- Emissive "grid wires" should be real geometry (thin bevelled bars or bevelled
  curves), not a flat plane with an emission pattern, and give them a bit of bloom
  via a slightly larger, dimmer halo object or the compositor.

## 5. Lighting

[src: geturna photoreal guide, "Light the scene as in real life"]

- **Area lights sized like real light sources** (a 1.5 m softbox gives soft shadows;
  a 0.1 m lamp gives hard ones). Add `size` ≥ 0.5 for soft fills.
- One lighting logic: key (warm, upper left, ~140 W at 1.6 m, size 1.6) + rim
  (cyan, opposite, ~90 W, size 0.9) + weak fill (~25 W, cool). Don't scatter ten
  lights to fill corners.
- If an HDRI is available use it for the world (not in the lab today — optional).
- Beware floating objects: "without contact shadows, nothing looks like it is
  resting on anything" → put a dark ground plane 1-2 mm under the object or an
  explicit shadow-catcher so the object is grounded.
- Total light balance: keep the dark navy world ~0.004-0.01 so emissives read.

## 6. Camera

- Focal length 35-50 mm for a natural look (50 mm on a 9:16 frame reads like a
  product shot); longer = flatter.
- Camera height near object eye level, slight downward tilt; aim with
  `(target - cam.location).to_track_quat('-Z', 'Y').to_euler()`.
- Slight depth of field (f/2.8-4, focus on the subject) is fine; overdone blur is
  worse than none.
- Frame 1080×1920; keep the subject in the middle 60 % so word-captions at the
  bottom don't cover it.

## 7. Render settings (Cycles, 5090)

```python
scene.render.engine = 'CYCLES'
scene.cycles.device = 'GPU'
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'; prefs.get_devices()
for d in prefs.devices: d.use = (d.type == 'OPTIX')
scene.cycles.samples = 64          # 64 is clean with denoise for this look
scene.cycles.use_denoising = True
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
```

- `MEASURED`: 1080×1920, 64 samples, denoise, OptiX on the RTX 5090 = **2.1-2.5 s
  per frame** for a simple scene (works even while the 26 GB qwen4 engine is loaded).
- Preview loop for the model: 540×960, 16 samples, denoise → ~0.6 s per still.
- Light bounces: default 12 is fine; don't touch unless noise.
- View transform AgX (default in 4.x/5.x); exposure 0 unless the image is muddy.

## 8. The loop the model must run (non-negotiable)

1. Write `scene.py` → run the preview (`--mode still --samples 16 --scale 0.5`).
2. Read the printed stats the script must emit:
   `objects=N lights=N mats=N render_s=…`, plus a quick pixel check
   (`mean_luma`, `max_luma` between 20 and 240, not all-black / all-white).
3. If the script errored → read the traceback, fix, re-run (max 3 errors).
4. Only when the preview passes, render the final 1080×1920 still.
5. Report: paths, seconds, samples, and what the picture shows.

## 9. Failure modes to avoid (from today's pilot = MEASURED, plus docs)

| symptom | cause | fix |
|---|---|---|
| finger = chain of beads | metaballs | Skin modifier skeleton + Subsurf |
| grid = side LED ticks | bars placed wrong axis / hidden under glass | put wires at z just below the glass top, read camera angle |
| floating object | no ground / no contact shadow | shadow-catcher plane or ground plane |
| washed-out emissive | emission strength too high (>20) | 8-16, with halo object |
| plastic-y skin | no subsurface, roughness 0.9 | sss 0.2, roughness 0.55, bump noise |
| operator poll error | bpy.ops in wrong context | use data API / set active object + mode |
| exit code 0 on a broken script | forgot `--python-exit-code 1` | always pass it |

## 10. Sources

- Blender Python API — Best Practice: https://docs.blender.org/api/current/info_best_practice.html
- Blender Python API — Gotchas: https://docs.blender.org/api/current/info_gotcha.html
  (operators: info_gotchas_operators.html; meshes: info_gotchas_meshes.html)
- Principled BSDF manual: https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html
- Skin modifier manual: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/skin.html
- Cycles sampling manual: https://docs.blender.org/manual/en/latest/render/cycles/render_settings/sampling.html
- Set of photoreal rules (Cycles, HDRI, PBR imperfections, bevel, camera, mistakes):
  https://geturna.com/en/guides/photorealistic-rendering-blender (2026-10-24)
- BlenderLLM — LLMs for CAD/Blender, CADBench: https://arxiv.org/abs/2412.14203
- BlenderGym — VLM benchmark for code-based 3D reconstruction: https://arxiv.org/abs/2504.01786
- Community blender-scripting skill (headless flags, bmesh, modifiers): https://github.com/TerminalSkills/skills/blob/main/skills/blender-scripting/SKILL.md
- Our earlier animation research (proportions, timing): docs/ANIMATION-STANDARDS.md
