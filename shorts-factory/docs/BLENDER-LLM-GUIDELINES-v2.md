# Blender scene-writing rulebook v2 — for a local LLM writing `bpy` (qwen4)

2026-12-17. **Supersedes v1** (v1 §3/§7 corrections are marked ⚠). Evidence files:
`docs/research/blender-A-hard-surface.md`, `-B-hands-skin.md`, `-C-light-glass-render.md`,
`-D-llm-codegen-research.md` (all sourced, URLs inside). Rule IDs: A=hard-surface,
B=hands/skin, C=glass/light/render, D=LLM-loop. MEASURED = our own render on the 5090.

---

## 0. Workflow contract (do this, in this order)

1. **Plan table FIRST** (D7/D8): before any code write a table of every object —
   name, real-world dimensions in **metres**, world position, what it touches — plus
   the camera, light and contact points. No code until the table exists.
2. **Then one script** `scene.py` with a `--plan`, `--samples N`, `--scale F`,
   `--out PATH`, `--mode still|anim` CLI (args after `--`), run headless:
   `blender -b --factory-startup --python-exit-code 1 -P scene.py -- …`
3. **Preview cheap, 2 cameras** (D6/D13): 540×960 @ 16 samples, render **two views**
   (hero + a second angle, e.g. top-down or 90° side) → inspect numbers (below) →
   fix by **targeted edits** to the same script (D9: never rewrite from scratch).
4. Final: 1080×1920, 64 samples, denoise. Print
   `DONE <path> seconds=<t> objects=<n> lights=<n> mats=<n> mean_luma=<x>`.
5. **Verify, don't self-report** (D3/D4): after each fix round re-render and re-check
   every critique item; a "fixed" claim without a new render is not a fix.
6. **Blender 5.3.1 API facts** (each cost a crash once):
   - `scene.node_tree` is GONE → compositor: `scene.compositing_node_group` (group
     with a `NodeGroupOutput`) or the 5.3 effects stack `scene.compositor_effects`
     (C9/C10). `scene.render.use_compositing = True` or it is skipped.
   - `use_auto_smooth` / `auto_smooth_angle` are GONE (removed 4.1) → use
     `bpy.ops.object.shade_auto_smooth(angle=…)` (adds Smooth-by-Angle modifier),
     `shade_smooth_by_angle(angle=…, keep_sharp_edges=True)`, or the `sharp_edge`
     attribute (A9/A16).
   - `MeshEdge.crease`/`bevel_weight` are GONE (4.0) → generic attributes
     `crease_edge`, `crease_vert`, `bevel_weight_edge` (A10).
   - `bmesh` verts are Vectors: `bm.verts.new(v)`, not `v.co`.
   - `Glare` node options are **input sockets** on 5.x: `glare.inputs['Type']`,
     `['Quality']`, `['Size']`, `['Threshold']` (C11). `glare_type`/`quality`/`size`
     properties are 4.x — dead on 5.x.

---

## 1. Code rules (unchanged from v1 §2, + tests)

- Data API (`bpy.data`, `bmesh`, modifiers) over `bpy.ops`; operators depend on UI
  context and fail with `poll() failed, context is incorrect` in `-b` scripts.
  In `-b --factory-startup`, `bpy.ops.mesh.primitive_*_add` + `bpy.context.active_object`
  is fine.
- Modifiers before loops: BEVEL, SUBSURF, WEIGHTED_NORMAL, BOOLEAN, MIRROR, SOLIDIFY,
  ARRAY. Name every object and material. Deterministic (seeded or none).
- Script must print its own sanity: object count, `mean_luma` in [20, 240],
  and time. If `mean_luma` < 10 or > 245, the shot is black or blown — fix before judging.

## 2. Scale — one convention: TRUE metres

**A14:** real render physics makes scale physical — light falloff, shadow softness,
DOF and texture scale all follow it; a 30 cm bottle modelled at 30 m renders as a
toy. Use the real numbers:
phone 0.075 × 0.155 × 0.008 m; screen glass 0.5–1.0 mm (0.0005–0.001 m) — for a hero
close-up, modelling it **2–6 mm thick** is acceptable and helps glass read (C2);
electrode wire 0.04–0.05 mm real (0.00004 m) — at hero framing use ~0.0004–0.0006 m
(0.4–0.6 mm) so they resolve; finger diameter 0.016 m; nail 3/5–3/4 of finger width.
**Check**: print each object's dimensions and confirm the table matches (D8).
If a dimension must be exaggerated to read (wire, glass thickness), say so in the
plan table row (e.g. "wire 0.5 mm — exaggerated 10× to resolve at this framing").

## 3. Hard-surface (A)

- Bevel every visible hard edge; radius from the manufacturing process: moulded
  plastic 0.25–0.5 mm, machined metal ~0.1 mm → in a 0.15 m-wide phone, that is
  **~0.0003–0.0008 m** bevel width (A1).
- `Bevel` modifier: `limit_method='ANGLE'` (never wholesale), `angle_limit` default
  30°, `width` = **1–4 % of the object's largest dimension** (API default 0.1 m —
  absurd here), `segments` 2–4 for close-ups, `use_clamp_overlap=True`,
  `harden_normals=True` on smooth-shaded meshes (A2–A5).
- Stack order for cuts: **Boolean → Bevel(ANGLE) → Subsurf → WeightedNormal (bottom)
  → Smooth by Angle last**. `shade_smooth()` removes Smooth-by-Angle modifiers, so
  tag smooth first, apply smooth-by-angle last (A7).
- WeightedNormal: `mode='FACE_AREA'`, `keep_sharp=True`, `weight=50` (A8).
- Under Subsurf: quad-dominant; n-gons only on flat, looped regions (A12). Support
  loops decide edge sharpness — tighter loop = sharper; a bevel is a pair of
  support loops (A11). `use_creases=True` by default; `crease_edge` attribute
  (0–1) for selective sharpness (A10).
- Booleans: `solver='EXACT'` default (or `'MANIFOLD'` on closed manifold meshes);
  bevel the cut after; add support geometry around cut-outs (A13).
- "Real phone" cues (A15): screen face **recessed** into the frame (inset + extrude
  inward, modelled as part of the same surface), real gaps 0.2–0.5 mm between
  body/glass/button, buttons as separate inset pieces with a rim, a camera bump
  with a metal ring, corner radius ~2.5–4 mm. Real gaps cast tiny shadows;
  painted lines don't.
- Bevel the shader node is for distant shots only (~20 % slower, breaks on
  silhouettes) — for hero close-ups model real fillets (A17).
- QC table (A18): paper edges = no bevel; hovering = no contact shadow; toy surface
  = uniform roughness; giant/tiny = wrong scale.

## 4. Hands & skin (B) — the v1 finger failed because of this section

**The anatomy the skeleton must encode (A1–A6 → B):**
- Halving method: wrist→middle-fingertip = 1; knuckle (MCP) at ½; PIP at ¾; DIP at
  ⅞; nail centred in the last unit. Bone lengths, not skin creases, place the joints.
- Finger ≈ **5 of its own widths** long, tip→knuckle. Radii must taper **20–40 %**
  from knuckle to tip (per finger: middle ~1/5, ring ~1/3, index/little ~2/5).
  Constant radius = the "sausage/probe" defect.
- Segments unequal: proximal longest (D:M:P ≈ 1 : 1.3 : 2.3); knuckle joint radius
  ≥ PIP > DIP > tip.
- Knuckles sit on an **arc** peaking at the middle finger; fingers converge
  slightly toward the middle finger; palm is hollow.
- Fingertip = **flat terminal plane over a soft pad** (a small flat-ended radius,
  not a sphere). The **thumb is rotated** (nail faces outward), 2 phalanges.
- **A hand in frame enters from a frame edge, cropped mid-forearm** (A6): build
  2–3 skeleton vertices past the wrist so the limb continues off-frame. A lone
  digit floating in frame *is* the "detached club" failure.
- Nail (B6) = **modelled geometry**: a small curved plate (4-vert patch, solidify
  + slight subsurf) on the dorsum of the terminal 25–50 % of the distal phalanx;
  width 3/5–3/4 of finger width, W/L ≈ 0.9–1.05 (near-square), own material:
  slightly pinker, roughness 0.15–0.3, no SSS, no pore bump.

**Skin modifier mechanics (B1–B4):**
- Skeleton = one vertex per joint, edges between; skin ignores faces. Modifier
  `SKIN` → `SUBSURF(2)` → smooth shading ("the documented organic combo").
- `obj.data.skin_vertices[0].data[i].radius = (rx, ry)` in **Object mode**; radii
  live in the mesh data and die with the modifier. `use_root = True` on the wrist
  vertex; `use_loose = True` on the palm branch vertex; raise palm radius to
  compensate branch-smoothing shrink.
- Joint reads come from radius pinching (ball at knuckle), NOT crease-only joints.
- **Never metaballs for a finger** (B5): "clay-like merging" is exactly the
  bead-chain defect (MEASURED 2/10, v1 pilot).
- On press: squash the pad vertically ~4–8 % and spread it laterally
  (volume-conserving); anchor the contact at the glass and add the contact shadow.

**Skin shading (B C1–C5):**
- ⚠ v1's SSS was wrong: `Subsurface Radius (0.08, 0.03, 0.015)` = 8/3/1.5 **cm** —
  bigger than the finger → whole digit turns to jelly. Use **effective scatter
  radius 1–4 mm, red-dominant**: `Subsurface Weight` ≈ 0.3–1.0, `Radius` =
  (1.0, 0.3, 0.15), `Scale` = 0.002–0.004 (metres) — i.e. radius×scale ≈ 1–4 mm.
- Blender 5.3 has **Random Walk (Skin)** SSS method — prefer it; verify the enum
  string at runtime.
- Roughness must vary: base 0.45–0.6 + noise → ±0.05–0.1; single value = plastic.
- Two bump scales: pores (noise scale 300–800, bump strength 0.05–0.15) + a
  low-frequency noise (scale 5–15) tinting roughness.
- Keep the v1 warm base colour (0.72, 0.36, 0.26)-ish and a rim/back light to
  show SSS (C6). Over-glossy skin is listed as a negative by photo references.

## 5. Glass, emissives, bloom (C)

**Glass that reads as glass (C1–C8):**
- Principled BSDF: Transmission Weight 1.0, Base Color WHITE (a grey base tints
  and darkens — or 0.85–0.95 grey if you want a darker tint), Metallic 0,
  Roughness 0.01–0.05, IOR 1.45–1.52.
- Real thickness: a single plane has no exit face → model the glass as a **solid
  slab (box + bevel)** — 2–6 mm (exaggerated) for the hero look. (5.2+ has
  "Thin Wall" only for zero-thickness panes — do not use it on a solid slab.)
- Normals outward (flipped normals silently kill refraction).
- Bounces: `scene.cycles.transmission_bounces = 16`, `glossy_bounces = 8`
  (default 12/4 loses light through thick glass).
- **The "emissive neon on top of the glass" cause (C5/R5):** default
  `sample_clamp_indirect = 10.0` and `blur_glossy = 1.0` clamp exactly the
  indirect light that has passed through glass. Set `sample_clamp_indirect = 0.0`
  (or 2–4 if fireflies), `blur_glossy = 0.2`; raise samples to 128–256 if needed.
- Emitter under glass should be **dimmer** than you think: strength just above the
  Glare threshold (≈ 1.0); a blown emitter reads as "on top", a dim one as
  "inside". Put the emitter behind the glass (not coplanar), optionally exclude
  the glass from shadow/diffuse rays with a Light Path "optimized glass" shader.
- 5.3 Dispersion ≤ 0.05 if used at all.

**Bloom (C9–C12):** easiest working recipe on 5.3 — build the group, assign
`scene.compositing_node_group` + `scene.render.use_compositing = True`, `NodeGroupOutput`
node; Glare node: `inputs['Type'] = 'Fog Glow'`, `inputs['Quality'] = 'High'`,
`inputs['Size'] = 0.3–0.5` (0–1), `inputs['Threshold'] = 1.0` (must be **below**
the emitter's emission strength), `inputs['Strength']` ≤ 1.0. If that errors,
skip bloom gracefully (print WARN) — do not fail the render. Debug: Threshold
above the brightest emission removes the halo.

## 6. Lighting (C13–C15)

- Three-point product rig: key = big rectangular area ~45° off camera axis,
  30–45° elevation, panel 1–1.5 m; fill opposite side, larger panel (1.5–2 m),
  25–50 % of key power; rim behind and above, small panel (0.5–0.8 m), 1.2–1.5×
  key power, out of frame.
- The governing rule is **panel-to-distance ratio**: a big panel close to the
  subject = soft wrapping shadow; light size also dims the light (power spreads) —
  recheck wattage after resizing (`Normalize` is on by default).
- Our dark navy look (v1 §5: warm key ~140 W size 1.6; cyan rim 90 W size 0.9;
  cool fill 25 W; world ~0.006, 0.010, 0.030) is a deliberate low-key deviation —
  keep it, but keep key panel ≥ ~0.9 m at ~1.6 m (soft).
- Exposure check: False Color view — lit face 55–80 %; 80–97 % = clipping.

## 7. Camera & colour (C16–C18)

- 50 mm, 1080×1920, `sensor_fit='VERTICAL'` or 'AUTO' (AUTO keys off the larger
  dimension = height in portrait). Subject in the middle 60 % (captions bottom).
- DOF: `camera.data.dof.use_dof = True`, `aperture_fstop ≈ 2.8–4`, and use
  `focus_object` (an empty at the contact point — focus uses its ORIGIN), not
  `focus_distance` (default 10 m).
- AgX view transform (default), look `'AgX - Medium High Contrast'` (names are
  prefixed). **Blown contact point fix order: exposure first** (`view_settings.exposure`
  −0.5 … −1.0 stops or lower the light), **look second**, **emitter strength
  third** — restore perceived glow with Glare, never with saturation.
- 64 samples + denoise is clean for this look (MEASURED 2.1–2.5 s/frame @1080×1920,
  OptiX 5090, works while qwen4 is loaded). Lower clamp/blur_glossy → raise samples.

## 8. Review rubric (D15) — score each line on the render, with evidence

1. Geometry validity (no holes, normals, n-gons on curved surfaces)
2. Layout & contacts (touching, grounded, no floating/interpenetration)
3. Scale plausibility (dimension table vs real numbers, all objects consistent)
4. Materials (glass reads, skin reads, roughness variation, no plastic)
5. Lighting (key/fill/rim balance, no blown highlights, contact shadows)
6. Camera (framing, DOF, focal length, subject in middle 60 %)
7. "Would a viewer believe this?" — one sentence, the strongest remaining tell.

Fix loop rules: 1–2 fix rounds budgeted; edit the current script for the specific
rubric failures; re-render both preview views after each round; keep a diff of what
changed (D4/D9). Decompose big scenes into stages (blockout → materials → lights →
camera) — mcp-for-blender itself says "complex operations might need to be broken
down into smaller steps" (D10).

---

## 9. Where the detail lives

| file | content |
|---|---|
| `docs/research/blender-A-hard-surface.md` | 18 rules, 8 LLM mistakes, 5.x snippets (bevel, subsurf+creases, weighted normal, smooth-by-angle, boolean, phone slab assembly) |
| `docs/research/blender-B-hands-skin.md` | 20 rules, fake-finger checklist (14 rows), skeleton + skin-material snippets, hand assets with licences (human base meshes, etc.) |
| `docs/research/blender-C-light-glass-render.md` | 18 rules, troubleshooting table, glass/emissive/glare/DOF/AgX snippets, 32 URLs |
| `docs/research/blender-D-llm-codegen-research.md` | 21 sources (BlenderLLM, BlenderGym, SceneCraft, 3D-GPT, LL3M, HoloCode, BlenderAlchemy, blender-mcp), 15 prompt/review-loop rules |
| v1 (this file supersedes parts) | `docs/BLENDER-LLM-GUIDELINES.md` |
