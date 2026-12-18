# Blender C — Light, glass & render craft: sourced rules for an LLM writing `bpy` (Lane C)

Researched 2026-12-17 (access date for every source below). Companion to
`docs/BLENDER-LLM-GUIDELINES.md` (v1). This file **adds to** v1; it does not repeat it.
Target build: **Blender 5.3.1** (lab rig `/srv/ai/blender-lab-20261217`, headless Cycles/OptiX).

Lane scope: rendering craft for the 9:16 dark-navy studio look — glass/transmissive materials,
emissive content seen through glass, compositor bloom in Blender 5.x, studio lighting,
camera DOF, and AgX colour management. The v1 render's four failures this lane attacks:
glass "doesn't sell as under glass" (grid reads as neon on top), blown highlight,
emissive contact torus reads as a cheap plastic ring, contact point clips to white.

**What v1 already covers — do not re-derive:** render engine/samples/denoise block (§7),
the material palette (§4), the 3-light skeleton and camera focal/track-to code (§5–§6),
and the preview→check→fix loop (§8). Everything below is new for this lane.

Every rule carries a source URL actually loaded on 2026-12-17 plus a short quote or
paraphrase. My own synthesis is tagged **SYNTHESIS**.

---

## 1. Numbered actionable rules

### Glass & transmissive materials

**R1 — Glass is Principled BSDF with Transmission 1.0, Roughness ≈ 0, Base Color WHITE, Metallic 0, IOR 1.45–1.52.**
Set Transmission Weight to 1.0 and Base Color to white — the default 0.8-grey Base Color
tints and darkens the glass; Metallic must be 0 or transmission dies. Roughness 0 is perfect
glass; 0.01–0.05 kills the sterile CG look without frosting it. The manual's IOR tooltip:
*"The default value of 1.5 is a good approximation for glass."* Use 1.45–1.52 (window glass
≈ 1.5). Glass BSDF and Principled transmission render the same — prefer Principled because
it carries the extra controls (Dispersion, Thin Wall).
Sources: https://twirl.tools/blog/how-to-make-glass-in-blender (Principled step list;
"glass needs something to refract and reflect");
https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html
(IOR tooltip, quoted above).

**R2 — Cycles glass needs REAL thickness; a single plane has no exit face.**
*"In Cycles a single plane bends light entering but has no back face to let it out again, so
give panes and bottle walls real thickness, for example with a Solidify modifier."*
For the phone-slab look: model the glass as a solid 2–6 mm slab (box + bevel), not a plane.
Blender 5.2+ adds a **Thin Wall** switch on Principled BSDF — *"Switch the surface to
thin-walled mode. Useful for modeling thin structures, such as papers, leaves, and window
sheets"* — use it ONLY for zero-thickness panes; with a modelled slab keep it False.
Sources: https://twirl.tools/blog/how-to-make-glass-in-blender;
https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html (Thin Wall).

**R3 — Flipped normals silently wreck refraction.**
Check Face Orientation (blue = outward); recalculate outside before rendering. The accepted
StackExchange fix for glass that reads wrong: *"Fixing the normals of and adding thickness to
the glass are the best solutions."*
Sources: https://twirl.tools/blog/how-to-make-glass-in-blender;
https://blender.stackexchange.com/questions/207834 (answer 208553, accepted).

**R4 — Glass consumes the most transmission bounces; give it headroom.**
*"Glass needs transmission bounces, more than any other material according to the manual. If
Transmission or Total is too low, Cycles stops following rays before they get through the
glass and the light they would have carried is lost."* Defaults (4.5–5.3): Total 12,
Transmission 12, Glossy 4. For our shot (emitter under a slab): raise
`scene.cycles.transmission_bounces` to 16 and `glossy_bounces` to 8 — total internal
reflection paths through thick glass need them.
Sources: https://geturna.com/en/guides/blender-light-paths (defaults table, quoted);
https://blender.stackexchange.com/questions/219303 (answer 219957: *"raised Glossy and
Transmission bounces to avoid any issues with total internal reflection"*).

**R5 — The default Clamp Indirect (10.0) and Filter Glossy (1.0) erase caustics AND dim
light that passes through glass. For "emissive grid under glass", lower both and pay in samples.**
Verified 5.3 source defaults: *"Clamp Indirect defaults to 10.0 and Clamp Direct to 0.0
(off)"*; *"Filter Glossy: default 1.0"* — and the source description says *"Lower this value
to render caustics"*. The clamping warning from the manual (via fxrender): *"clamping dims
other bright lights and reflections too, so lower it gradually and compare."* Accepted SE
answer on exactly our failure: *"Unclamping Indirect Light and unchecking Filter Glossy both
gave interesting results… The downside is that it takes a lot of samples"* and *"The Blender
developers added these settings to clamp the light added to the scene, but unfortunately this
has caused an issue for your use"* (bright emitters seen through glass are pure indirect
paths). Python API names (verified against Blender source `properties.py`):
`scene.cycles.sample_clamp_indirect` (default 10.0), `scene.cycles.sample_clamp_direct`
(default 0.0), `scene.cycles.blur_glossy` (default 1.0). Recipe:
`sample_clamp_indirect = 0.0` (or 2–4 if fireflies explode), `blur_glossy = 0.2`,
samples up from 64.
Sources: https://fxrender.com/blog/blender-caustics (quoted);
https://geturna.com/en/guides/blender-light-paths (quoted);
https://github.com/blender/blender/blob/master/intern/cycles/blender/addon/properties.py
(API names + defaults, verified via loaded search snippet);
https://blender.stackexchange.com/questions/219303.

**R6 — Why emissive-under-glass reads as "neon sticker on top", and the fixes.**
It reads surface-like when (a) the pane has no thickness, (b) IOR is too high for a thin
pane so refraction is invisible, or (c) indirect clamping kills the transmitted light (R5).
Fixes in order: real thickness (R2); for near-zero-thickness panes the documented hack —
*"while a realistic IOR value would be around 1.5 for most types of glass, I personally find
an IOR of close to 1 helpful for rendering thin panes of glass"* — but the accepted answer
caveats it: *"setting the IOR value … to 1.0 or slightly larger… but it is not a physically
correct solution."* Then darken the glass tint slightly (transmission Base Color ≈ 0.85–0.95
grey instead of pure white) and LOWER emission strength — a dimmer emitter under glass reads
as "inside", a blown one reads as "on top".
Sources: https://blender.stackexchange.com/questions/207834 (answers 207837, 208553,
quoted); https://blenderartists.org/t/how-to-improve-realism-and-glass-and-emission/1451488.

**R7 — Control the glass shadow with the Light Path "optimized glass shader".**
The manual's documented pattern (quoted by fxrender): *"use a Glass BSDF when the surface is
seen directly, and a Transparent BSDF when it is seen indirectly, switched with the Light
Path node. The Transparent BSDF lets shadow rays travel straight through, which gives
'properly-colored shadows, but without the caustics'. A common variant mixes on the Is
Shadow Ray output."* For our navy-studio look the slab shadow should stay soft and dark —
this trick keeps it from becoming a black hole while preserving coloured transmission.
Source: https://fxrender.com/blog/blender-caustics (quoting the manual's light-path pattern).

**R8 — Blender 5.3 adds Dispersion to Principled BSDF (Transmission panel) — use it sparingly.**
*"The Principled BSDF now supports Dispersion, available in the Transmission panel… glass or
diamonds that split white light into rainbow colors"* (5.3 release notes; also *"Cycles gains
dispersion and roughness anisotropy for glass and transmissive materials"*). For a technical
product look keep Dispersion ≤ 0.05 — enough for edge fire, not a prism effect.
Sources: https://developer.blender.org/docs/release_notes/5.3/cycles (quoted);
https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html.

### Compositor bloom — Blender 5.x API (changed twice: 4.5 → 5.0 → 5.3)

**R9 — 5.0+: there is no `scene.node_tree`. Build the compositor tree as a node group and
assign `scene.compositing_node_group`; the output node is `NodeGroupOutput`, not `Composite`.**
`scene.node_tree` raises AttributeError on 5.x; `scene.use_nodes` survives only as a
deprecated flag (removal 6.0). The Composite node was removed — *"replaced by a Group Output
node whose first input needs to be a Color socket, and other inputs are ignored."* Set
`scene.render.use_compositing = True` or the final render skips compositing entirely.
Source: https://developer.blender.org/docs/release_notes/5.0/migration/compositor_migration
(quoted); https://github.com/TMHSDigital/Blender-Developer-Tools (examples/compositor-glare,
CI-tested example sets `scene.render.use_compositing`).

**R10 — 5.3: the compositor is an EFFECTS STACK (`scene.compositor_effects`); the legacy
`compositing_node_group` still works as a deprecated alias for the active effect.**
*"The compositor now uses an effects stack instead of a single compositor node group"*
(commit a45205780d, 5.3 release notes). Each effect exposes `name`, `node_group`,
`enable_for_render`, `enable_for_preview`, `properties`; effect inputs are stored **keyed by
socket identifier, not display name** — resolve identifiers via
`tree.interface.items_tree`. EL4CTEO migration table: *"Use `fx =
scene.compositor_effects.new("Grade")` and set `fx.node_group`. … The deprecated
`scene.compositing_node_group` can replace the active effect's group"* — and on 5.2/5.3
*"prefer capability checks such as `hasattr(scene, "compositor_effects")`"*. For an LLM
writing one script: the `compositing_node_group` path (R9) is the simplest code that still
runs on 5.3; the effects-stack path is the native one.
Sources: https://developer.blender.org/docs/release_notes/5.3/compositor (quoted);
https://github.com/EL4CTEO/blender-skills/blob/main/skills/blender-core/references/api-changes-5x.md
(quoted); https://fxrender.com/blog/blender-bloom-compositor-effects-stack (identifier-keyed
inputs, quoted in research notes).

**R11 — Glare node on 5.x: options are INPUT SOCKETS, not node properties.**
5.x (verified CI-tested pattern, TMHS): `glare.inputs['Type'].default_value = 'Fog Glow'`,
`glare.inputs['Quality'].default_value = 'High'`, `glare.inputs['Size'].default_value = 0.85`
(Size is a 0–1 factor; *"A value of 1 makes the effect cover the entire image"*),
`glare.inputs['Threshold'].default_value = <float>` — Threshold is an input socket on BOTH
4.x and 5.x (*"Minimum luminance required for a region to contribute to the glare effect"*).
4.x legacy (do NOT use on 5.x): `glare.glare_type = 'FOG_GLOW'`, `glare.quality = 'HIGH'`,
`glare.size = 6` (integer pixels). On 5.x the old `threshold` property is a dead shim.
Fog Glow choice: *"a more physically accurate version of Bloom, creating a softer, more
realistic glow at the cost of increased computation time."*
Sources: https://github.com/TMHSDigital/Blender-Developer-Tools
(examples/compositor-glare/compositor_glare.py, quoted);
https://docs.blender.org/manual/en/latest/compositing/types/filter/glare.html (quoted).

**R12 — Bloom recipe for the emissive grid: emitter strength must EXCEED the Glare
Threshold, and 5.3 ships a one-click built-in Bloom asset.**
TMHS's falsifiable setup: emission strengths 9–18 with Threshold 1.0 produces the halo;
raising Threshold above the brightest emission (1000.0) removes it entirely — use that as a
debug check. For our palette (emission 8–16, R-palette v1 §4): Threshold ≈ 1.0, Size
0.3–0.5 (tight halo around the grid, not full-frame haze), Strength ≤ 1.0 (*"<1 blend with
the original"*). 5.3: *"Bloom, the effect type in the Glare node, is now available as a
built-in asset. It can be added as an effect in the Compositor tab with just one click,
bringing back a feature that was previously exclusive to EEVEE (legacy)."*
Sources: https://github.com/TMHSDigital/Blender-Developer-Tools (quoted);
https://developer.blender.org/docs/release_notes/5.3/compositor (quoted).

### Studio lighting

**R13 — Three-point product rig, published ratios (Blender 5.3-tested guide).**
Key: rectangular area light ~45° off the camera axis, 30–45° elevation, Track-To an empty at
object centre; panel 1–1.5 m for small props; *"The rule that matters is not the wattage, it
is the panel-to-distance ratio: a big panel close to the subject gives a soft, wrapping
shadow"*; colour temperature 5500 K. Fill: opposite side at product height, LARGER panel
1.5–2 m, 25–50 % of key power (200 W vs 900 W ≈ 22 %). Rim: behind and above, aimed back at
camera, SMALL panel 0.5–0.8 m, 1.2–1.5× key power (reference: 2500 W on 0.8 m), kept out of
frame; light linking for the rim works in Cycles. Exposure check: False Color view — lit
face should sit 55–80 % (yellow/orange); 80–97 % red = clipping.
Source: https://quickpoly.com/blog/three-point-lighting-in-blender-studio-setup-for-product-renders
(quoted).

**R14 — Our v1 low-key rig is a deliberate deviation — keep it, but respect the
panel-to-distance rule. **SYNTHESIS****
v1's measured recipe (warm key ~140 W size 1.6 at 1.6 m; cyan rim ~90 W size 0.9; fill
~25 W; navy world 0.004–0.01) is a dark accent setup: the cyan rim is a style accent, not a
product-photo rim, so the 1.2–1.5× key ratio does not apply. What DOES apply from R13:
panel size ≥ ~0.9 m at ~1.6 m throw keeps shadows soft (ratio ≈ 0.55 is soft enough for
this look); *"bring World Strength to zero"* for light-only setups (blenderpro) — v1's
0.004–0.01 navy world is kept on purpose for tone, do not raise it.
Sources: https://blenderpro.net/studio-lighting-blender (via loaded search snippet: *"For a
light-only setup, bring World Strength to zero"*); https://quickpoly.com/blog/three-point-lighting-in-blender-studio-setup-for-product-renders;
v1 §5 (MEASURED).

**R15 — Light size controls softness AND brightness; HDRI is optional (Poly Haven, CC0).**
Manual: *"Lights with larger size have softer shadows and specular highlights, and they will
also appear dimmer because their power is distributed over a larger area."* Beware
`Normalize` (on by default): it holds total power constant when you change panel size, so
enlarging a light dims it — re-check wattage after resizing (quickpoly). Light Data
`Exposure` is in stops: *"+1 is exactly one stop."* If an HDRI is ever staged into the lab:
Poly Haven — *"All our assets are released under the CC0 license… commercial work… no credit
needed"* and *"All our HDRIs are unclipped, meaning you'll get realistic results
automatically and do not need to adjust the gamma or plug the image into the strength/intensity
input."* 2K–4K is plenty for lighting. NOT yet tested in the lab (no network in the lab
dir) — treat as optional.
Sources: https://docs.blender.org/manual/en/latest/render/lights/light_object.html (quoted);
https://quickpoly.com/blog/three-point-lighting-in-blender-studio-setup-for-product-renders
(quoted); https://docs.polyhaven.com/en/faq (quoted).

### Camera

**R16 — DOF: `focus_object` beats `focus_distance`; focus uses the object's ORIGIN.**
`camera.data.dof.use_dof` defaults to False. `focus_distance` defaults to 10.0 — far too
deep for a tabletop scene; always set it or link an object. *"Linking an object will
deactivate the distance parameter"* (manual) and focus is measured to the object's origin
along the camera's viewing axis (fxrender, citing camera.cpp) — so place an empty at the
glass contact point and link that. `aperture_fstop` defaults to 2.8; *"Lower values give a
strong depth of field effect."* Aperture radius = `(focal_mm × 0.001) / (2 × f-stop)`, so
scene scale matters (fxrender). For 9:16 set `sensor_fit` explicitly (`'VERTICAL'` or
`'AUTO'` — AUTO *"calculates a square sensor size based on the larger of the Resolution
dimensions"*, i.e. it keys off height in portrait); keep v1's 50 mm lens and subject-in-
middle-60 % composition.
Sources: https://docs.blender.org/manual/en/latest/render/cameras.html (quoted);
https://fxrender.com/blog/blender-depth-of-field (published 2026-11-25, quoted);
v1 §6.

### Colour management (AgX)

**R17 — AgX is the default transform; highlights clip because exposure/emission outrun its
roll-off. Fix order: EXPOSURE first, LOOK second, emission strength third.**
Manual: *"AgX offers 16.5 stops of dynamic range and desaturates highly exposed colors to
mimic film's natural response to light"*; Filmic is deprecated and superseded by AgX. SE
(accepted-style answer): *"Instead of abruptly clipping bright areas, AgX rolls them off
smoothly"* — so a pure-white clipped contact point means the value is beyond the roll-off,
not that AgX "failed". Exposure is multiplicative in stops: `output = render × 2^exposure`.
blenderdeluxe's order: *"Exposure first. Lower the light or the global exposure until the
histogram stops hugging the right edge… Look second."* For the blown contact point: drop
`view_settings.exposure` toward −0.5…−1.0 stops or cut the emitter's strength, and let the
Glare node (R12) restore perceived brightness — do not fight AgX with saturation. Look enum
strings are PREFIXED (`'AgX - Medium High Contrast'`, `'AgX - Punchy'`, …); v1's existing
setting is correct.
Sources: https://docs.blender.org/manual/en/latest/render/color_management/displays_views.html
(quoted); https://blender.stackexchange.com/questions/337884 (answer 337886, quoted);
https://blenderdeluxe.com/en/3d-design/blender-agx-explained-why-your-renders-look-washed-out-and-how-to-fix-it-without-touching-saturation-1340
(quoted via loaded search snippet); v1 §7.

**R18 — Denoise at 64 samples is clean for this look; caustics work trades noise for
accuracy.** v1 MEASURED: 1080×1920, 64 samples, denoise, OptiX RTX 5090 = 2.1–2.5 s/frame.
Keep `use_denoising = True`. When R5 lowers `blur_glossy`/clamp for real caustics, expect
fireflies: raise samples (128–256) rather than re-clamping, per SE 219303 (*"it takes a lot
of samples"*) and the caustics guides (*"treat it as a knob, not a fix"* — fxrender on
Filter Glossy).
Sources: v1 §7 (MEASURED); https://fxrender.com/blog/blender-caustics (quoted);
https://blender.stackexchange.com/questions/219303.

---

## 2. Troubleshooting table — blown highlights / fake glass / bloom

| Symptom | Likely cause | Fix (rule) |
|---|---|---|
| Grid reads as neon painted ON the glass, not under it | Flat pane (no thickness); IOR too high for thin pane; indirect clamp kills transmitted light | Solid slab or Thin Wall (R2); IOR ≈ 1.0–1.1 hack for near-zero thickness, labelled non-physical (R6); `sample_clamp_indirect = 0` + `blur_glossy = 0.2` (R5); darken glass tint, lower emission (R6) |
| Glass looks like grey plastic / no refraction | Flipped normals; no content behind glass to refract | Recalculate normals outward (R3); put grid/emitters behind the slab, not in front of a void (R1, R6) |
| Contact point clips to pure white | Emission × exposure beyond AgX roll-off; indirect clamp dimming everything else | Exposure first (−0.5…−1.0 stops), then look, then emitter strength (R17); unclamp/raise clamp so the emitter survives (R5); restore glow with Glare Strength ≤ 1 (R12) |
| Emissive torus reads as cheap plastic ring | Uniform emission, no bloom, no falloff | Fog Glow glare with Threshold below emission level, Size 0.3–0.5 tight halo (R11–R12); **SYNTHESIS:** drive emission with a radial gradient falloff so the ring is bright at contact and fades out — uniform-emission rings are the plastic tell |
| Black hole / hard black shadow under the glass slab | Refractive caustics off, or clamp+filter-glossy eating transmitted light | `caustics_refractive = True` (default, keep); lower `blur_glossy`, unclamp indirect (R5); Light Path Glass-direct/Transparent-indirect shadow trick for clean coloured shadows (R7) |
| Glare/bloom absent from the final render | `use_compositing` False; or 4.x-style node properties used on 5.x | `scene.render.use_compositing = True` (R9); on 5.x use `inputs['Type']`/`inputs['Threshold']` sockets, not `glare_type`/`threshold` properties (R11) |
| Fireflies everywhere after unclamping | `blur_glossy = 0` + `sample_clamp_indirect = 0` together | Raise samples 128–256; keep `blur_glossy` 0.2–0.5; or clamp indirect at 2–4 instead of 0 (R5, R18) |
| Render noisy under glass even at 64 samples | Transmission/glossy bounces exhausted; caustics unresolved | `transmission_bounces = 16`, `glossy_bounces = 8` (R4); then R18 sample bump |

---

## 3. Copy-paste `bpy` snippets — valid for Blender 5.3.1

```python
# --- Snippet 1: glass material that reads as glass (rules R1, R2, R3, R8) ---
# Sources: twirl.tools glass guide; docs.blender.org Principled BSDF manual;
#          5.3 cycles release notes (Dispersion).
import bpy

def make_phone_glass(name="PhoneGlass"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.92, 0.94, 0.96, 1.0)  # near-white; pure white can look sterile
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.02          # 0 = perfect; 0.02 kills the CG sterility
    bsdf.inputs["IOR"].default_value = 1.5                 # 1.45-1.52 for glass (manual: 1.5 "good approximation")
    # Transmission input name is version-dependent:
    for nm in ("Transmission Weight", "Transmission"):     # 4.x+/5.x, then <=3.x
        if nm in bsdf.inputs:
            bsdf.inputs[nm].default_value = 1.0
            break
    if "Dispersion" in bsdf.inputs:                         # Blender 5.3+ only; keep <=0.05 for product look
        bsdf.inputs["Dispersion"].default_value = 0.03
    if "Thin Wall" in bsdf.inputs:                          # 5.2+; True ONLY for zero-thickness panes
        bsdf.inputs["Thin Wall"].default_value = False      # we model a solid slab instead (R2)
    return mat

# The slab itself must be a SOLID object (box + bevel, 2-6 mm) with outward normals,
# NOT a single plane (R2, R3).
```

```python
# --- Snippet 2: emissive grid UNDER glass — clamps, bounces, ray visibility (rules R4, R5, R6) ---
# Sources: fxrender.com/blog/blender-caustics; geturna.com light-paths guide;
#          blender source properties.py (API names); SE 219303.
import bpy

sc = bpy.context.scene
cy = sc.cycles
cy.transmission_bounces = 16        # default 12; glass eats bounces (R4)
cy.glossy_bounces = 8               # default 4; TIR paths through thick glass (R4)
cy.sample_clamp_indirect = 0.0      # default 10.0 CLAMPS the grid seen through glass (R5)
cy.sample_clamp_direct = 0.0        # default 0.0 (off) — leave it
cy.blur_glossy = 0.2                # default 1.0; lower => real caustics, more noise (R5, R18)
cy.caustics_refractive = True       # default True — keep
cy.samples = 128                    # 64 was clean for opaque looks; caustics need more (R18)

# Emissive grid material (strength must exceed the Glare Threshold, R12):
mat = bpy.data.materials.new("GridEmit")
mat.use_nodes = True
nt = mat.node_tree
nt.nodes.clear()
em = nt.nodes.new("ShaderNodeEmission")
em.inputs["Color"].default_value = (0.0, 0.8, 1.0, 1.0)    # v1 palette cyan
em.inputs["Strength"].default_value = 12.0                 # v1 band 8-16; above Glare Threshold
out = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

# Glass cover object: keep it out of diffuse/shadow rays so the emitter isn't flattened
# (blenderartists 1451488: "Remove the diffuse and shadow visibility on that object").
# NOTE: ray-visibility props were renamed from obj.cycles_visibility.* in 3.0 — verify
# attribute names on the target build before relying on them.
# glass_obj.visible_diffuse = False
# glass_obj.visible_shadow = False
```

```python
# --- Snippet 3: compositor Glare (bloom) in Blender 5.3 — BOTH API paths (rules R9-R12) ---
# Sources: developer.blender.org 5.0 compositor migration; 5.3 compositor release notes;
#          TMHD Blender-Developer-Tools examples/compositor-glare (CI-tested 5.2/4.5);
#          EL4CTEO api-changes-5x.

def add_glare_compositing_node_group(scene, threshold=1.0, size=0.45, strength=0.8):
    """5.0-5.3 path: tree assigned to scene.compositing_node_group (deprecated alias on
    5.3 but functional). 5.x Glare options are INPUT SOCKETS, not properties (R11)."""
    scene.render.use_compositing = True                      # R9: otherwise skipped in final render
    tree = scene.compositing_node_group
    if tree is None:
        tree = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        scene.compositing_node_group = tree                  # NOT scene.node_tree (gone in 5.x)
    rl = tree.nodes.new("CompositorNodeRLayers")
    gl = tree.nodes.new("CompositorNodeGlare")
    out = tree.nodes.new("NodeGroupOutput")                  # replaces removed Composite node (R9)
    gl.inputs["Type"].default_value = "Fog Glow"             # 4.x legacy was gl.glare_type='FOG_GLOW'
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Size"].default_value = size                   # 0-1 factor; 1 = whole image (R11)
    gl.inputs["Threshold"].default_value = threshold         # input socket on BOTH 4.x and 5.x
    gl.inputs["Strength"].default_value = strength           # >1 boosts, <1 blends with original
    tree.links.new(rl.outputs["Image"], gl.inputs["Image"])
    tree.links.new(gl.outputs["Image"], out.inputs[0])       # Group Output first input = Color/Image
    return tree

def add_glare_effects_stack(scene, threshold=1.0):
    """5.3-NATIVE path: compositor effects stack. Capability-check first (R10).
    Effect inputs are keyed by socket IDENTIFIER, not display name."""
    if not hasattr(scene, "compositor_effects"):
        return add_glare_compositing_node_group(scene, threshold)   # fallback
    fx = scene.compositor_effects.new("Glare")               # built-in types include "Bloom" on 5.3
    tree = fx.node_group
    ids = {i.name: i.identifier for i in tree.interface.items_tree
           if i.item_type == "SOCKET" and i.in_out == "INPUT"}
    if "Threshold" in ids:
        fx.properties.inputs[ids["Threshold"]]["value"] = threshold
    fx.enable_for_render = True
    return fx
```

```python
# --- Snippet 4: camera DOF for 9:16 product shot (rule R16) ---
# Sources: docs.blender.org cameras manual; fxrender.com/blog/blender-depth-of-field; v1 §6.
import bpy

cam = bpy.data.objects["Camera"]
cd = cam.data
cd.lens = 50.0                       # v1 MEASURED: 50 mm on 9:16 reads as a product shot
cd.sensor_fit = "VERTICAL"           # explicit for portrait; AUTO keys off the LARGER dimension
cd.dof.use_dof = True                # defaults to False
focus = bpy.data.objects.get("FocusTarget")   # EMPTY placed at the glass contact point:
if focus is None:                            # focus uses the object's ORIGIN, not its surface
    focus = bpy.data.objects.new("FocusTarget", None)
    bpy.context.scene.collection.objects.link(focus)
    focus.location = (0.0, 0.0, 0.0)
cd.dof.focus_object = focus           # linking an object DEACTIVATES focus_distance
cd.dof.aperture_fstop = 3.5           # default 2.8; lower = stronger DOF; v1 band f/2.8-4
```

```python
# --- Snippet 5: AgX / exposure settings (rules R17, R18) ---
# Sources: docs.blender.org color management manual; blenderdeluxe AgX guide; v1 §7.
import bpy

sc = bpy.context.scene
sc.view_settings.view_transform = "AgX"                    # default since 4.0; Filmic deprecated
sc.view_settings.look = "AgX - Medium High Contrast"      # look strings are PREFIXED per view
sc.view_settings.exposure = 0.0                           # output = render x 2^exposure (stops)
sc.view_settings.gamma = 1.0
# Blown-highlight fix order (R17): exposure first, look second, emitter strength third.
# If the contact point clips: try exposure = -0.5 ... -1.0 BEFORE touching materials,
# and restore perceived glow with the Glare node (Snippet 3), not with saturation.
sc.cycles.use_denoising = True                            # v1 MEASURED clean at 64 samples
```

---

## 4. Sources (title — URL — accessed 2026-12-17)

- Blender 5.3 Manual — Principled BSDF node — https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html
- Blender 5.3 Manual — Cameras (DOF, sensor fit) — https://docs.blender.org/manual/en/latest/render/cameras.html
- Blender 5.3 Manual — Light object (size/softness) — https://docs.blender.org/manual/en/latest/render/lights/light_object.html
- Blender 5.3 Manual — Cycles Light Paths (bounces, clamping, caustics, Filter Glossy, Fast GI) — https://docs.blender.org/manual/en/latest/render/cycles/render_settings/light_paths.html
- Blender 5.3 Manual — Colour management: displays & views (AgX, exposure, looks) — https://docs.blender.org/manual/en/latest/render/color_management/displays_views.html
- Blender 5.3 Manual — Compositor: Glare node — https://docs.blender.org/manual/en/latest/compositing/types/filter/glare.html
- Blender 5.3 release notes — Compositor (effects stack a45205780d; built-in Bloom asset) — https://developer.blender.org/docs/release_notes/5.3/compositor
- Blender 5.3 release notes — Cycles (Dispersion, roughness anisotropy, DLSS denoiser) — https://developer.blender.org/docs/release_notes/5.3/cycles
- Blender 5.0 release notes — Compositor migration (node_tree → compositing_node_group; Composite → Group Output) — https://developer.blender.org/docs/release_notes/5.0/migration/compositor_migration
- Blender 4.5 release notes — Compositor (options → inputs, #137223) — https://developer.blender.org/docs/release_notes/4.5/compositor
- Blender source — `intern/cycles/blender/addon/properties.py` (Clamp Indirect 10.0 / Clamp Direct 0.0 / Filter Glossy 1.0 API names + defaults) — https://github.com/blender/blender/blob/master/intern/cycles/blender/addon/properties.py
- Blender Python API 2.80 — CyclesRenderSettings (property names, cross-check) — https://docs.blender.org/api/2.80/bpy.types.CyclesRenderSettings.html
- TMHD Blender-Developer-Tools — examples/compositor-glare (CI-tested 5.x Glare socket wiring; falsification test) — https://github.com/TMHSDigital/Blender-Developer-Tools
- EL4CTEO — blender-skills, api-changes-5x.md (5.3 effects stack, capability checks, deprecated aliases) — https://github.com/EL4CTEO/blender-skills/blob/main/skills/blender-core/references/api-changes-5x.md
- fxrender — Blender Caustics in Cycles: MNEE Settings and Noise Fixes (5.3 defaults; Light Path glass-shadow pattern) — https://fxrender.com/blog/blender-caustics
- fxrender — Blender depth of field (focus origin, aperture formula, defaults; 2026-11-25) — https://fxrender.com/blog/blender-depth-of-field
- fxrender — Blender bloom / compositor effects stack (identifier-keyed inputs) — https://fxrender.com/blog/blender-bloom-compositor-effects-stack
- geturna — Blender light paths: max bounces, clamping and Fast GI (4.5–5.3 defaults table) — https://geturna.com/en/guides/blender-light-paths
- QuickPoly — Three-point lighting in Blender: studio setup for product renders — https://quickpoly.com/blog/three-point-lighting-in-blender-studio-setup-for-product-renders
- twirl.tools — How to make glass in Blender (EEVEE + Cycles) — https://twirl.tools/blog/how-to-make-glass-in-blender
- Blender StackExchange — "Glass/emission looks flat" IOR-thin-pane thread — https://blender.stackexchange.com/questions/207834
- Blender StackExchange — glass shadows / clamping thread (answer 219957, accepted) — https://blender.stackexchange.com/questions/219303
- Blender StackExchange — emission lighter after append (AgX roll-off, answer 337886) — https://blender.stackexchange.com/questions/337884
- BlenderArtists — "How to improve realism? And glass. And emission." (thread 1451488) — https://blenderartists.org/t/how-to-improve-realism-and-glass-and-emission/1451488
- blenderdeluxe — Blender AgX explained (exposure-first fix order) — https://blenderdeluxe.com/en/3d-design/blender-agx-explained-why-your-renders-look-washed-out-and-how-to-fix-it-without-touching-saturation-1340
- blenderpro — Studio lighting in Blender (world strength zero) — https://blenderpro.net/studio-lighting-blender
- Poly Haven — FAQ (CC0, unclipped HDRIs) — https://docs.polyhaven.com/en/faq
- v1 rule book (MEASURED items) — `/Volumes/Auxilary/Hermes/shorts-factory/docs/BLENDER-LLM-GUIDELINES.md`
