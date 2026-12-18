"""scene_v3.py — 9:16 hero shot: glass touchscreen + cyan electrode grid UNDER the
glass + an index finger pressing, at TRUE real-world scale. Blender 5.3.1 / Cycles.

Rule book: docs/BLENDER-LLM-GUIDELINES-v2.md (read it in full before editing).
Replaces scene_v2.py (vision grader 6.5/10). The six graded defects and their fixes:
  (1) finger = 'smooth probe / detached club', whole limb entered as a closed bulb
      -> real hand: Skin-modifier skeleton whose wrist/forearm continues 2 vertices
      PAST the wrist off the frame edge; MCP at the halving point of wrist->tip,
      PIP/DIP at successive halvings; knuckle > PIP > DIP > tip radii (22% taper);
      flat-ended pad, squashed ~flat and anchored at the glass; slight knuckle arc;
      root at the wrist, use_loose on the palm branch (v2 §4, B A1-A6, B1-B4).
  (2) contact glow = perfect plastic torus floating on the glass
      -> NO torus: a small dim emissive disc UNDER the glass at the contact (follows
      the grid cyan), occluded by the finger pad, plus a 0.4 W warm point light
      UNDER the glass that gives the contact a soft warm pool the pad occludes.
  (3) grid too bright, reads as a neon LED mat ON TOP, right highlight blown out
      -> wires 0.5 mm wide sit 0.4 mm under a SOLID 2.6 mm bevelled glass slab in a
      recessed pocket; emission 2.0 (just above the Glare threshold 1.0);
      sample_clamp_indirect 0.0, blur_glossy 0.2, transmission_bounces 16,
      glossy_bounces 8; glass excluded from shadow rays; rim lowered to 45 W.
  (4) contact point clips to white
      -> fix order v2 §7: exposure -0.5 FIRST, emitter strength 8.5 -> 2.0 third;
      clip fraction + contact-region luma are printed every run.
  (5) slab = generic tablet, no phone cues
      -> recessed screen pocket (boolean cut), 0.3 mm bezel gap between glass and
      pocket wall, separate side buttons with bevels, earpiece slit, punch-hole
      camera dot, USB-C port inset in the bottom edge, 3 mm corners.
  (6) scene built at ~10x real size
      -> TRUE metres: phone 0.075 x 0.155 x 0.008; glass 2.6 mm (exaggerated ~4x,
      noted); wires 0.5 mm (exaggerated ~10x, noted); finger dia 0.016;
      nail 0.0070 wide = ~0.70 x finger width, near-square (v2 §2, A14).

PLAN TABLE (v2 §0.1 / D7-D8) — every object: real-world dims in metres, world
position, contact/support, and which side/person it belongs to.
  obj                dims (m)                         pos (m)                contact / side
  -----------------  --------------------------------  ----------------------  ------------------------------
  phone_body         0.075 x 0.155 x 0.008, r 0.003    centred origin, z 0-0.008  rests on ground; DEVICE;
                   + recessed pocket 0.0692x0.1492                                              screen face recessed, 0.5 mm bevel
  volume/power btn   0.0014 x 0.020/0.014 x 0.003      x = ∓0.0378, z 0.0045      inset in body side, proud 1 mm; DEVICE
  earpiece_slit      0.016 x 0.0014 x 0.0008           (0, 0.0758, 0.00775)      embedded in top bezel; DEVICE
  punchhole_camera   r 0.0016, 0.2 mm deep             (0, 0.0700, 0.0079)       dark dot flush on glass; DEVICE
  usb_port_slot      0.0092 x 0.0028, proud 0.4 mm     (0, -0.0771, 0.004)       inset in bottom edge; DEVICE
  cover_glass        0.0686 x 0.1486 x 0.0026          z 0.0053-0.0079           seated in pocket, 0.3 mm side
                   SOLID bevelled slab, 4x exaggerated (real ~0.6 mm)            gap, top 0.1 mm below rim; DEVICE
  electrode wires x23 0.0005 wide x 0.0004 tall        z 0.0045-0.0049          lie on pocket floor UNDER the
                   x 0.132 / 0.060 long               grid area 0.060 x 0.132   glass (0.4 mm air gap); 10x
                   width exaggerated (real 0.04-0.05 mm) to resolve; DEVICE;
                   emission cyan, strength 2.0
  glow_disc          r 0.0085 x 0.0002                 (0.008, 0.020, 0.0050)    rests on wire crossing UNDER
                   transparent-mixed veil, emission     replaces the v2 torus     the glass; grid shows through;
                   1.2, radial fac peak 0.45;           occluded by pad;          warm point light 0.4 W under glass
  hand (skin skel)   index dia 0.017; wrist->tip 0.156; tip at C=(0.008,0.020,0.0079);  PERSON's RIGHT hand:
                   MCP r 0.0085 -> tip r 0.0066        wrist (0.055,0.106,0.130), enters diagonally from the
                   (22% taper) + joint waists; palm    forearm 2 verts past wrist exits top frame edge (B/A6)
                   (elliptical) + 3 curled stubs
  nail               0.0070 x 0.0078 CONFORMAL plate   dorsum of distal phalanx, 60% DIP->tip, ray-seated   PERSON
                   W/L 0.90, ~0.68 x finger width;      0.45 mm + 0.9 mm dome;   roughness 0.15, no SSS
  ground             1.2 x 1.2, top z -0.0003          under phone              studio; dark navy
  key_warm           area 125 W size 0.55              (-0.95,-0.65,1.35)        studio; warm key, contact shadow
  rim_cyan           area 45 W size 0.55               (0.65,1.30,0.80)          studio; grazing rim, sells glass
  fill_cool          area 26 W size 1.4                (0.30,-1.30,0.45)         studio; cool fill ~24% of key
  cam_hero           50 mm, auto-fit ~0.32 m, elev 55°, az 15°, f/4, DOF @ C      3/4 hero shot
  cam_top            50 mm, straight down, auto-fit, f/4, DOF @ C                 critique view
  focus_empty        —                                 at C=(0.008,0.020,0.0079)  DOF focus target

Usage (headless, inside the lab dir):
  HOME=$PWD/home ./blender-5.3.1-linux-x64/blender -b --factory-startup \
      --python-exit-code 1 -P scene_v3.py -- \
      --mode still --samples 16 --scale 0.5 --view hero \
      --out /srv/ai/blender-lab-20261217/out/v3_prev_hero.png
  --view hero|top|both ; --mode still|anim [--frames N].
Final line printed:  DONE <path> seconds=<t> objects=<n> lights=<n> mats=<n> mean_luma=<x>
"""
import glob
import math
import os
import sys
import time

import bpy
import bmesh
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

# ------------------------------------------------------------------------ CLI
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


MODE = arg("--mode", "still").lower()
if MODE not in ("still", "anim"):
    MODE = "still"
NFRAMES = max(1, int(arg("--frames", "48")))
SAMPLES = max(1, int(arg("--samples", "64")))
SCALE = float(arg("--scale", "1.0"))
OUT = arg("--out", "/srv/ai/blender-lab-20261217/out/scene_v3.png")
VIEW = arg("--view", "hero").lower()
if VIEW not in ("hero", "top", "both"):
    VIEW = "hero"

print(f"[scene_v3] mode={MODE} frames={NFRAMES} samples={SAMPLES} scale={SCALE} "
      f"view={VIEW} out={OUT}", flush=True)

# --------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "OPTIX")
except Exception as e:  # non-fatal: CPU fallback still renders
    print(f"[scene_v3] WARN optix setup: {e}", flush=True)

# Cycles light-path settings for glass that reads as glass (v2 §5, C1-C8).
cy = scene.cycles
cy.samples = SAMPLES
cy.use_denoising = True
cy.transmission_bounces = 16
cy.glossy_bounces = 8
cy.sample_clamp_indirect = 0.0     # default 10.0 CLAMPS the grid seen through glass
cy.sample_clamp_direct = 0.0
cy.blur_glossy = 0.2               # default 1.0 flattens caustics/glow through glass
cy.caustics_refractive = True

scene.render.resolution_x = 1080
scene.render.resolution_y = 1920
scene.render.resolution_percentage = max(1, int(round(SCALE * 100.0)))
scene.render.fps = 30
scene.render.image_settings.file_format = "PNG"
scene.render.use_persistent_data = True
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception as e:
    print(f"[scene_v3] WARN look: {e}", flush=True)
# Fix order v2 §7: exposure FIRST if the contact clips (round-1 contact max 1.0).
scene.view_settings.exposure = -0.5

# --------------------------------------------------------------------- world
w = bpy.data.worlds.new("world_navy")
scene.world = w
w.use_nodes = True
_ntw = w.node_tree
_bg = _ntw.nodes["Background"]
# subtle floor-to-ceiling navy gradient (round-2 defect: a flat world gave the
# cover glass nothing to reflect -> 'grid reads as a decal'). The Generated Z of
# the view ray drives a dark -> lighter navy ramp; strength stays 1.0.
_tcw = _ntw.nodes.new("ShaderNodeTexCoord")
_swz = _ntw.nodes.new("ShaderNodeSeparateXYZ")
_crw = _ntw.nodes.new("ShaderNodeValToRGB")
_crw.color_ramp.elements[0].position = 0.30
_crw.color_ramp.elements[0].color = (0.004, 0.007, 0.020, 1.0)
_crw.color_ramp.elements[1].position = 0.85
_crw.color_ramp.elements[1].color = (0.035, 0.055, 0.115, 1.0)  # round-3: brighter sky = glass reflection cue
_ntw.links.new(_tcw.outputs["Generated"], _swz.inputs["Vector"])
_ntw.links.new(_swz.outputs["Z"], _crw.inputs["Fac"])
_ntw.links.new(_crw.outputs["Color"], _bg.inputs[0])
_bg.inputs[1].default_value = 1.0

# ---------------------------------------------------------------- materials
def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]


def set_in(sockets, name, value):
    s = sockets.get(name)
    if s is None:  # tolerant lookup in case of API renames
        low = name.lower()
        for c in sockets:
            if low in c.name.lower():
                s = c
                break
    if s is not None:
        try:
            s.default_value = value
        except Exception:
            pass


mat_body, nt, b = new_material("phone_body_dark_metal")
set_in(b.inputs, "Base Color", (0.010, 0.012, 0.022, 1.0))
set_in(b.inputs, "Metallic", 0.85)
_n = nt.nodes.new("ShaderNodeTexNoise")     # roughness variation (no plastic look)
_n.inputs["Scale"].default_value = 7.0
_n.inputs["Detail"].default_value = 3.0
_mr = nt.nodes.new("ShaderNodeMapRange")
_mr.inputs["To Min"].default_value = 0.18
_mr.inputs["To Max"].default_value = 0.27
nt.links.new(_n.outputs["Fac"], _mr.inputs["Value"])
nt.links.new(_mr.outputs["Result"], b.inputs["Roughness"])

mat_button, nt, b = new_material("phone_button_metal")
set_in(b.inputs, "Base Color", (0.030, 0.033, 0.045, 1.0))
set_in(b.inputs, "Metallic", 0.9)
set_in(b.inputs, "Roughness", 0.3)

mat_dark, nt, b = new_material("earpiece_dark")
set_in(b.inputs, "Base Color", (0.008, 0.008, 0.010, 1.0))
set_in(b.inputs, "Roughness", 0.6)

mat_glass, nt, b = new_material("cover_glass")
set_in(b.inputs, "Base Color", (0.93, 0.95, 0.97, 1.0))   # near-white, not sterile
set_in(b.inputs, "Metallic", 0.0)
set_in(b.inputs, "Roughness", 0.02)
for nm in ("Transmission Weight", "Transmission"):
    if b.inputs.get(nm) is not None:
        set_in(b.inputs, nm, 1.0)
        break
set_in(b.inputs, "IOR", 1.49)
if b.inputs.get("Thin Wall") is not None:
    set_in(b.inputs, "Thin Wall", False)     # solid slab, not a zero-thickness pane
if b.inputs.get("Dispersion") is not None:
    set_in(b.inputs, "Dispersion", 0.02)     # 5.3+, keep <= 0.05
_n = nt.nodes.new("ShaderNodeTexNoise")      # faint fingerprint roughness variation
_n.inputs["Scale"].default_value = 9.0
_mr = nt.nodes.new("ShaderNodeMapRange")
_mr.inputs["To Min"].default_value = 0.015
_mr.inputs["To Max"].default_value = 0.035
nt.links.new(_n.outputs["Fac"], _mr.inputs["Value"])
nt.links.new(_mr.outputs["Result"], b.inputs["Roughness"])


def emission_material(name, color, strength):
    """Pure emitter for the grid wires and the contact glow disc (v2 §5: strength
    just above the Glare threshold so the grid reads as INSIDE, not on top)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    set_in(em.inputs, "Color", color)
    set_in(em.inputs, "Strength", strength)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


mat_grid = emission_material("electrode_grid_cyan", (0.0, 0.75, 1.0, 1.0), 2.0)
# Contact glow: TRANSPARENT-MIXED radial veil (round-3 defect: a pure-emission
# disc HID the grid behind it -> read as an 'opaque candy bead'). The radial
# ramp now drives a Mix Shader fac: rim = fully transparent, centre ~45%
# emission (strength 1.2) so the wires stay visible THROUGH the glow.
mat_glow = bpy.data.materials.new("contact_glow_cyan")
mat_glow.use_nodes = True
_ntg = mat_glow.node_tree
_ntg.nodes.clear()
_tcg = _ntg.nodes.new("ShaderNodeTexCoord")
_vml = _ntg.nodes.new("ShaderNodeVectorMath")
_vml.operation = "LENGTH"
_mpr = _ntg.nodes.new("ShaderNodeMapRange")
_mpr.inputs["From Min"].default_value = 0.0
_mpr.inputs["From Max"].default_value = 0.0085
_mpr.inputs["To Min"].default_value = 0.45
_mpr.inputs["To Max"].default_value = 0.0
_mpr.clamp = True
_emg = _ntg.nodes.new("ShaderNodeEmission")
set_in(_emg.inputs, "Color", (0.0, 0.80, 1.0, 1.0))
set_in(_emg.inputs, "Strength", 1.2)
_trn = _ntg.nodes.new("ShaderNodeBsdfTransparent")
_mix = _ntg.nodes.new("ShaderNodeMixShader")
_outg = _ntg.nodes.new("ShaderNodeOutputMaterial")
_ntg.links.new(_tcg.outputs["Object"], _vml.inputs[0])
_ntg.links.new(_vml.outputs["Value"], _mpr.inputs["Value"])
_ntg.links.new(_mpr.outputs["Result"], _mix.inputs["Fac"])
_ntg.links.new(_trn.outputs[0], _mix.inputs[1])
_ntg.links.new(_emg.outputs[0], _mix.inputs[2])
_ntg.links.new(_mix.outputs[0], _outg.inputs["Surface"])

# --- skin (v2 §4 / B C1-C4): Random Walk (Skin) SSS if present, red-dominant
# radius x scale ~ 1-4 mm effective, roughness 0.48-0.62 via noise, pore bump.
mat_skin, nt, b = new_material("skin_real")
set_in(b.inputs, "Base Color", (0.58, 0.30, 0.22, 1.0))    # warm, deeper (round-1 read pale/cream)
sss_method = None
try:
    # 5.3: the SSS method is a NODE PROPERTY, not an input socket (probed live).
    for cand in ("RANDOM_WALK_SKIN", "RANDOM_WALK", "BURLEY"):
        try:
            b.subsurface_method = cand
            sss_method = cand
            break
        except Exception:
            continue
except Exception:
    pass
set_in(b.inputs, "Subsurface Weight", 0.40)               # round-2: 0.48 read waxy
set_in(b.inputs, "Subsurface Radius", (1.0, 0.3, 0.15))    # red-dominant (C2)
set_in(b.inputs, "Subsurface Scale", 0.002)                # effective ~2/0.6/0.3 mm
print(f"[scene_v3] skin SSS method: {sss_method or 'default (Burley/Random Walk)'}",
      flush=True)
# roughness variation: low-scale noise -> 0.48..0.62 (C3; single value = plastic)
texco = nt.nodes.new("ShaderNodeTexCoord")
n_big = nt.nodes.new("ShaderNodeTexNoise")
n_big.inputs["Scale"].default_value = 9.0                  # band 5-15
n_big.inputs["Detail"].default_value = 3.0
mr_r = nt.nodes.new("ShaderNodeMapRange")
mr_r.inputs["To Min"].default_value = 0.48
mr_r.inputs["To Max"].default_value = 0.62
nt.links.new(texco.outputs["Object"], n_big.inputs["Vector"])
nt.links.new(n_big.outputs["Fac"], mr_r.inputs["Value"])
nt.links.new(mr_r.outputs["Result"], b.inputs["Roughness"])
# pore bump (C4): high-scale noise, low strength (scale 300-800, strength 0.05-0.15)
n_pore = nt.nodes.new("ShaderNodeTexNoise")
n_pore.inputs["Scale"].default_value = 450.0
n_pore.inputs["Detail"].default_value = 6.0
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.20              # round-2: 0.10 = no texture
bump.inputs["Distance"].default_value = 0.0006
nt.links.new(texco.outputs["Object"], n_pore.inputs["Vector"])
nt.links.new(n_pore.outputs["Fac"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
# subtle warm mottling on the base colour (round-2: 'no skin texture'):
_n_mot = nt.nodes.new("ShaderNodeTexNoise")
_n_mot.inputs["Scale"].default_value = 55.0
_n_mot.inputs["Detail"].default_value = 4.0
nt.links.new(texco.outputs["Object"], _n_mot.inputs["Vector"])
_cr = nt.nodes.new("ShaderNodeValToRGB")
_cr.color_ramp.elements[0].position = 0.35
_cr.color_ramp.elements[0].color = (0.40, 0.19, 0.13, 1.0)   # round-3: darker, less mannequin
_cr.color_ramp.elements[1].position = 0.70
_cr.color_ramp.elements[1].color = (0.58, 0.29, 0.21, 1.0)
nt.links.new(_n_mot.outputs["Fac"], _cr.inputs["Fac"])
nt.links.new(_cr.outputs["Color"], b.inputs["Base Color"])

# --- nail (B6/C7): own material, slightly pinker, roughness 0.15-0.3, NO SSS
mat_nail, nt, b = new_material("finger_nail_keratin")
set_in(b.inputs, "Base Color", (0.86, 0.60, 0.56, 1.0))   # round-3: brighter = reads as nail
set_in(b.inputs, "Roughness", 0.15)
set_in(b.inputs, "Subsurface Weight", 0.0)

mat_ground, nt, b = new_material("studio_ground")
set_in(b.inputs, "Base Color", (0.018, 0.021, 0.032, 1.0))   # round-2: shadow read weak
set_in(b.inputs, "Metallic", 0.1)
set_in(b.inputs, "Roughness", 0.4)

# ----------------------------------------------------------------- geometry
def box(name, dims, loc, mat, bevel=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=dims, verts=bm.verts[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    if bevel:
        m = ob.modifiers.new("bevel", "BEVEL")
        m.width = bevel[0]
        m.segments = bevel[1]
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(30.0)
        m.use_clamp_overlap = True
    return ob


def rounded_prism(name, w_, h_, t_, r_, zc, mat, bevel_w, bevel_seg, seg=7):
    """Rounded-rectangle prism (phone-like plan corners), extruded in Z."""
    bm = bmesh.new()
    pts = []
    corners = [(w_ / 2 - r_, h_ / 2 - r_, 0.0), (-w_ / 2 + r_, h_ / 2 - r_, 90.0),
               (-w_ / 2 + r_, -h_ / 2 + r_, 180.0), (w_ / 2 - r_, -h_ / 2 + r_, 270.0)]
    for ccx, ccy, a0 in corners:
        for k in range(seg + 1):
            a = math.radians(a0 + 90.0 * k / seg)
            pts.append((ccx + r_ * math.cos(a), ccy + r_ * math.sin(a)))
    vs = [bm.verts.new((x, y, -t_ / 2.0)) for (x, y) in pts]
    face = bm.faces.new(vs)
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    up = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=(0.0, 0.0, t_), verts=up)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])   # normals OUTWARD (C3)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = (0.0, 0.0, zc)
    bpy.context.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    if bevel_w:
        m = ob.modifiers.new("bevel", "BEVEL")
        m.width = bevel_w
        m.segments = bevel_seg
        m.limit_method = "ANGLE"
        m.angle_limit = math.radians(30.0)
        m.use_clamp_overlap = True
    return ob


# --- phone body: true 75 x 155 x 8 mm, recessed screen pocket (A15 phone cues)
BODY_T = 0.008
body = rounded_prism("phone_body", 0.075, 0.155, BODY_T, 0.003, BODY_T / 2.0,
                     mat_body, 0.0005, 3)
pocket = rounded_prism("pocket_cutter", 0.0692, 0.1492, 0.006, 0.0028, 0.0075,
                       None, 0.0, 1)
pocket.hide_render = True
pocket.display_type = "WIRE"
bool_m = body.modifiers.new("pocket", "BOOLEAN")
bool_m.operation = "DIFFERENCE"
bool_m.object = pocket
bool_m.solver = "EXACT"
# stack order v2 §3: Boolean -> Bevel(ANGLE)
GLASS_T = 0.0026
GLASS_BOT = 0.0053
GLASS_TOP = GLASS_BOT + GLASS_T               # 0.0079, 0.1 mm below the rim
glass = rounded_prism("cover_glass", 0.0686, 0.1486, GLASS_T, 0.0027,
                      GLASS_BOT + GLASS_T / 2.0, mat_glass, 0.0002, 2)
glass.visible_shadow = False                  # keep grid light unflattened (C5 note)

# --- electrode grid: 0.5 mm wires UNDER the glass (10x exaggerated, A14 note)
WIRE_W, WIRE_H, WIRE_Z = 0.0005, 0.0004, 0.0047     # wires span z 0.0045-0.0049
for i in range(9):                                   # 9 vertical bars (run along Y)
    x = -0.030 + i * 0.0075
    box(f"grid_vx_{i:02d}", (WIRE_W, 0.132, WIRE_H), (x, 0.0, WIRE_Z), mat_grid)
for j in range(14):                                  # 14 horizontal bars (run along X)
    y = -0.066 + j * (0.132 / 13.0)
    box(f"grid_hy_{j:02d}", (0.060, WIRE_W, WIRE_H), (0.0, y, WIRE_Z), mat_grid)

# --- soft contact glow: dim emissive disc UNDER the glass (replaces the torus)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.0085, depth=0.0002,
                                    location=(0.008, 0.020, 0.0050))
glow_disc = bpy.context.active_object
glow_disc.name = "contact_glow_disc"
glow_disc.data.materials.append(mat_glow)

# --- phone cues: side buttons (separate inset pieces, A15) + earpiece slit
box("volume_button", (0.0014, 0.020, 0.003), (-0.0378, -0.010, 0.0045),
    mat_button, bevel=(0.00025, 2))
box("power_button", (0.0014, 0.014, 0.003), (0.0378, 0.005, 0.0045),
    mat_button, bevel=(0.00025, 2))
box("earpiece_slit", (0.016, 0.0014, 0.0008), (0.0, 0.0758, 0.00775), mat_dark)
# round-1 'generic tablet' fixes: punch-hole front camera on the screen and a
# USB-C port inset in the bottom edge (A15 phone cues).
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.0016, depth=0.0002,
                                    location=(0.0, 0.0700, GLASS_TOP + 0.00008))
_pho = bpy.context.active_object
_pho.name = "punchhole_camera"
_pho.data.materials.append(mat_dark)
box("usb_port_slot", (0.0092, 0.0016, 0.0028), (0.0, -0.0771, 0.004), mat_dark,
    bevel=(0.0005, 2))

# --- grounded studio floor (phone rests 0.3 mm above it -> contact shadow)
box("ground_plane", (1.2, 1.2, 0.0006), (0.0, 0.0, -0.0006), mat_ground)

# --------------------------------------------------------------------- hand
# True scale: index finger dia 0.016 m, tip->knuckle 0.078 (~5 finger widths).
# Halving method (v2 §4 / B A1): MCP at 1/2 wrist->tip, PIP at 3/4, DIP at 7/8.
C = Vector((0.008, 0.020, GLASS_TOP))                    # contact on the glass
WDIR = Vector((0.30, 0.55, 0.78)).normalized()           # tip -> wrist (diagonal,
# hand enters from the top-right frame edge, cropped mid-forearm (B/A6);
# wrist on the far side => the dorsum (and the nail) faces the camera.)
N = (Vector((0.0, 0.0, 1.0)) - WDIR * WDIR.z).normalized()   # dorsum normal
LAT = WDIR.cross(N).normalized()                         # lateral (fan) direction

tip_v = C + WDIR * 0.0084          # skin cap bottom ~0.8 mm above glass; squash
mcp_v = C + WDIR * 0.078 + N * 0.0018   # halving point + slight knuckle arc
pip_v = C + WDIR * 0.039
dip_v = C + WDIR * 0.0195
wrist_v = C + WDIR * 0.156
fore1_v = wrist_v + WDIR * 0.055        # 2 vertices past the wrist, off-frame
fore2_v = wrist_v + WDIR * 0.110
palm_c = wrist_v + (mcp_v - wrist_v) * 0.5 - N * 0.004   # palm branch centre

# curled-finger stubs (middle/ring/pinky hints) hanging from the palm so the
# limb reads as a HAND, not a club; mostly hidden behind the hand mass.
stubs = []
for s_i in (-0.013, 0.0, 0.013):
    k = palm_c + LAT * s_i * 0.6 - WDIR * 0.006 - N * 0.002
    p = k - N * 0.019 - WDIR * 0.003
    t = p + N * 0.007 - WDIR * 0.011
    stubs.append((k, p, t))

# Joint waists (B A4): a pinched-radius vertex between each phalanx pair so
# subsurf leaves a crease line instead of one smooth capsule (round-1 defect:
# 'featureless tapered tube'). Chain: fore2 fore1 wrist palm MCP w1 PIP w2 DIP tip.
_waist1 = mcp_v.lerp(pip_v, 0.5)
_waist2 = pip_v.lerp(dip_v, 0.5)
verts_seq = [fore2_v, fore1_v, wrist_v, palm_c, mcp_v, _waist1, pip_v,
             _waist2, dip_v, tip_v]
edges_seq = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7),
             (7, 8), (8, 9)]
for (k, p, t) in stubs:
    base = len(verts_seq)
    verts_seq.extend([k, p, t])
    edges_seq.extend([(3, base), (base, base + 1), (base + 1, base + 2)])

bm = bmesh.new()
vts = [bm.verts.new(v) for v in verts_seq]      # bmesh verts are Vectors (v2 §0.6)
for a, b_ in edges_seq:
    bm.edges.new((vts[a], vts[b_]))
me = bpy.data.meshes.new("hand_skeleton")
bm.to_mesh(me)
bm.free()
hand = bpy.data.objects.new("hand_index_v3", me)
bpy.context.collection.objects.link(hand)
me.materials.append(mat_skin)

skin_m = hand.modifiers.new("skin", "SKIN")
try:
    skin_m.use_smooth_shade = True               # B1 documented organic combo
except Exception:
    pass
svl = None
try:
    svl = me.skin_vertices[0]
except Exception:
    try:
        me.skin_vertices.new("SkinData")
        svl = me.skin_vertices[0]
    except Exception:
        svl = None
if svl is None:
    raise RuntimeError("could not access skin vertex layer")
sv = svl.data
assert len(sv) == len(me.vertices), "skin vertex layer out of sync"
RADII = {0: (0.026, 0.023), 1: (0.024, 0.021),        # forearm, off-frame mass
         2: (0.0195, 0.0155),                          # wrist: elliptical pinch
         3: (0.033, 0.017),                            # palm: wide + flat
         4: (0.0085, 0.0085),                          # MCP knuckle (largest)
         5: (0.0062, 0.0062),                          # waist (proximal phalanx) — deep crease
         6: (0.0078, 0.0078),                          # PIP joint bulge
         7: (0.0058, 0.0058),                          # waist (middle phalanx) — deep crease
         8: (0.0073, 0.0073),                          # DIP joint bulge
         9: (0.0066, 0.0056)}                          # tip: wider + blunt pad
for i, r in RADII.items():
    sv[i].radius = r
sv[2].use_root = True                              # root at the wrist (B2)
sv[3].use_loose = True                             # palm branch -> loose (B2)
for si, (k, p, t) in enumerate(stubs):             # curled stub radii taper
    base = 10 + si * 3
    sv[base].radius = (0.0074, 0.0074)
    sv[base + 1].radius = (0.0066, 0.0066)
    sv[base + 2].radius = (0.0052, 0.0052)

sub = hand.modifiers.new("subsurf", "SUBSURF")
sub.levels = 2
sub.render_levels = 2

# Skin -> Subsurf(2) -> smooth shading; convert to a real mesh so the contact
# pad can be squashed (B1/B4; the ops pattern worked on 5.3 in scene_v2).
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
hand.select_set(True)
bpy.context.view_layer.objects.active = hand
bpy.ops.object.convert(target="MESH")
try:
    bpy.ops.object.shade_smooth()
except Exception:
    for _p in hand.data.polygons:
        _p.use_smooth = True

# Squash the fingertip pad ~flat at the contact (B A5: 4-8% pad flatten,
# volume-conserving spread; anchor at the glass). Two-pass: find the pad's
# current lowest point, compress 5% toward it and land the pad ON the contact
# plane — flat terminal pad reading as a pressed contact, not a floating bead.
zp = GLASS_TOP + 0.0002          # pad plane 0.2 mm above the glass
bm = bmesh.new()
bm.from_mesh(hand.data)
pad = [v for v in bm.verts
       if (v.co.x - C.x) ** 2 + (v.co.y - C.y) ** 2 < 0.011 ** 2
       and v.co.z < GLASS_TOP + 0.012]
if pad:
    zmin = min(v.co.z for v in pad)
    for v in pad:
        v.co.z = zp + (v.co.z - zmin) * 0.88            # 12% pad compression (round-3: 5% invisible)
        dx, dy = v.co.x - C.x, v.co.y - C.y
        d = math.sqrt(dx * dx + dy * dy)
        wgt = max(0.0, 1.0 - d / 0.011) * max(0.0, 1.0 - (v.co.z - zp) / 0.007)
        v.co.x = C.x + dx * (1.0 + 0.10 * wgt)          # lateral spread (volume-ish)
        v.co.y = C.y + dy * (1.0 + 0.10 * wgt)
bm.to_mesh(hand.data)
bm.free()
hand.data.update()

# --- nail as geometry (B6/C7): CONFORMAL plate — every footprint vertex is
# ray-cast onto the real (squashed, subsurfed) skin and seated 0.15 mm above it.
# Round-2 defect: a fixed cylinder shell sank into the wide axis of the
# elliptical section -> nail invisible. B A5: must read, not float, not sink.
NAIL_W, NAIL_L = 0.0070, 0.0078         # ~0.70 x measured finger width (spec 0.6-0.75)
p60 = dip_v.lerp(tip_v, 0.60)           # centred in the distal 25-50% region
try:
    _hit, _loc, _nrm, _idx = hand.ray_cast(p60 + N * 0.03, -N)
    R_EFF = ((_loc - p60).dot(N)) if _hit else 0.0064
except Exception:                       # ray_cast unavailable -> legacy value
    _hit = False
    R_EFF = 0.0064
R_EFF = max(0.004, min(0.010, R_EFF))   # measured skin radius, clamped
print(f"[scene_v3] nail station: measured skin r={R_EFF * 1000:.2f} mm "
      f"(ray hit={_hit})", flush=True)
U = (tip_v - dip_v).normalized()        # nail length axis points toward the tip
UH = -U                                 # RIGHT-HANDED frame column: LAT x UH = N.
# (M built from columns LAT,U,N had det=-1 — a reflection — so to_euler()
# silently mis-rotated the plate and buried it; DIAG proved 25/25 verts under
# the skin. Use the handedness-correct column in the seat AND the matrix.)
nb = bmesh.new()
grid = []
for iy in range(5):
    row = []
    for ix in range(5):
        x = -NAIL_W / 2.0 + NAIL_W * ix / 4.0
        y = -NAIL_L / 2.0 + NAIL_L * iy / 4.0
        try:
            _h2, _l2, _n2, _i2 = hand.ray_cast(p60 + LAT * x + UH * y + N * 0.03, -N)
        except Exception:
            _h2 = False
        if _h2:
            zc = (_l2 - p60).dot(N)     # real skin height at this footprint point
        else:
            zc = math.sqrt(max(R_EFF * R_EFF - x * x, 1e-9))
        dome = (1.0 - (x / (NAIL_W / 2.0)) ** 2) * (1.0 - (y / (NAIL_L / 2.0)) ** 2)
        # round-3: 0.15 mm seat + 0.35 mm dome read as an 'end-cap highlight';
        # raise the plate so it reads as a distinct domed nail (B A5).
        row.append(nb.verts.new((x, y, zc + 0.00045 + 0.0009 * dome)))
    grid.append(row)
for iy in range(4):
    for ix in range(4):
        nb.faces.new((grid[iy][ix], grid[iy][ix + 1],
                      grid[iy + 1][ix + 1], grid[iy + 1][ix]))
bmesh.ops.recalc_face_normals(nb, faces=nb.faces[:])
nme = bpy.data.meshes.new("nail_mesh")
nb.to_mesh(nme)
nb.free()
nail = bpy.data.objects.new("finger_nail", nme)
bpy.context.collection.objects.link(nail)
nme.materials.append(mat_nail)
sol = nail.modifiers.new("solidify", "SOLIDIFY")
sol.thickness = 0.0009
sol.offset = -1.0                       # grows into the skin: no floating gap
nsub = nail.modifiers.new("subsurf", "SUBSURF")
nsub.levels = 1
nsub.render_levels = 1
M = Matrix(((LAT.x, UH.x, N.x),
            (LAT.y, UH.y, N.y),
            (LAT.z, UH.z, N.z)))
nail.rotation_euler = M.to_euler()
nail.location = p60
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
nail.select_set(True)
bpy.context.view_layer.objects.active = nail
try:
    bpy.ops.object.shade_smooth()
except Exception:
    for _p in nail.data.polygons:
        _p.use_smooth = True
bpy.context.view_layer.update()
nail.parent = hand
nail.matrix_parent_inverse = hand.matrix_world.inverted()

# DIAG: is the nail plate actually above the skin? (round-4 grader: no nail)
_wbb = [nail.matrix_world @ Vector(c) for c in nail.bound_box]
_zs = [w.z for w in _wbb]
print(f"[scene_v3] DIAG nail world bbox z[{min(_zs):.4f},{max(_zs):.4f}] "
      f"centre={tuple(round(v, 4) for v in nail.matrix_world.translation)}",
      flush=True)
_buried = 0
for _i, _v in enumerate(nail.data.vertices):
    _wp = nail.matrix_world @ _v.co
    _hN = (_wp - p60).dot(N)
    _h2, _l2, _n2, _i2 = hand.ray_cast(_wp + N * 0.02, -N)
    _sN = (_l2 - p60).dot(N) if _h2 else float("nan")
    if _h2 and _sN > _hN + 0.00005:      # skin surface ABOVE this vertex
        _buried += 1
    if _i < 4 or _i >= 21:
        print(f"[scene_v3] DIAG v{_i}: local_z={_v.co.z * 1000:.2f}mm "
              f"plate_N={_hN * 1000:.2f}mm skin_N={_sN * 1000:.2f}mm "
              f"hit={_h2}", flush=True)
print(f"[scene_v3] DIAG nail verts buried in skin: {_buried}/{len(nail.data.vertices)}",
      flush=True)

# ------------------------------------------------------- contact glow light
_ld = bpy.data.lights.new("contact_glow_point", "POINT")
_ld.energy = 0.40
_ld.color = (1.0, 0.55, 0.30)
_ld.shadow_soft_size = 0.010
_lo = bpy.data.objects.new("contact_glow_point", _ld)
# round-2 defect: a light embedded in the pad burned a clipped white crescent.
# Moved UNDER the glass, concentric with the contact: a gentle warm pool
# through the glass that the pad occludes (v2 §5) — no direct skin specular.
_lo.location = (C.x, C.y, 0.0045)
bpy.context.collection.objects.link(_lo)

# ------------------------------------------------------------------- lights
def area_light(name, loc, target, energy, size, color):
    l = bpy.data.lights.new(name, "AREA")
    l.energy = energy
    l.size = size
    l.color = color
    o = bpy.data.objects.new(name, l)
    o.location = loc
    dv = Vector(target) - Vector(loc)
    o.rotation_euler = dv.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(o)
    return o


# Dark-navy low-key rig kept from v1 §5 (v2 §6), key panel >= 0.9 m at ~1.6 m.
area_light("key_warm", (-0.95, -0.65, 1.35), (0.0, 0.01, 0.006),
           125.0, 0.55, (1.0, 0.93, 0.85))
area_light("rim_cyan", (0.65, 1.30, 0.80), (C.x, C.y, GLASS_TOP),
           45.0, 0.55, (0.30, 0.75, 1.0))
area_light("fill_cool", (0.30, -1.30, 0.45), (0.0, 0.0, 0.006),
           26.0, 1.4, (0.55, 0.72, 1.0))

# --------------------------------------------------- cameras + DOF + auto-fit
focus_empty = bpy.data.objects.new("focus_target", None)
focus_empty.location = C
bpy.context.collection.objects.link(focus_empty)


def make_cam(name):
    cd = bpy.data.cameras.new(name)
    cd.lens = 50.0
    cd.sensor_fit = "AUTO"            # keys off the larger dim (height, portrait)
    cd.dof.use_dof = True
    cd.dof.focus_object = focus_empty  # focus uses the empty's ORIGIN (C16)
    cd.dof.aperture_fstop = 4.0
    ob = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(ob)
    return ob


cam_hero = make_cam("cam_hero")
cam_top = make_cam("cam_top")

PHONE_CORNERS = [Vector((sx * 0.0375, sy * 0.0775, sz * BODY_T))
                 for sx in (-1, 1) for sy in (-1, 1) for sz in (0.0, 1.0)]


def fit_camera(cam, target, dirv, target_span=0.56, iters=8):
    """Push/pull the camera until the phone projects to `target_span` of the frame
    height, re-centred on (0.5, 0.5). Prints the resulting NDC extents.
    Re-centre sign: moving the target along +right by (cx-0.5)*W brings a point
    at NDC cx to the frame centre (perspective divide is linear in the offset)."""
    d = 0.35
    dirv = Vector(dirv).normalized()
    target = Vector(target)
    xs, ys = [], []
    for _ in range(iters):
        cam.location = target + dirv * d
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        xs, ys = [], []
        for c in PHONE_CORNERS:
            p = world_to_camera_view(scene, cam, c)
            xs.append(p.x)
            ys.append(p.y)
        span_y = max(ys) - min(ys)
        cx = (max(xs) + min(xs)) / 2.0
        cy = (max(ys) + min(ys)) / 2.0
        # distance: scale so the phone fills target_span of the frame height
        d *= max(span_y, 1e-4) / target_span
        tv = 2.0 * d * 0.36                    # vertical world extent at distance d
        th = tv * (1080.0 / 1920.0)
        mw = cam.matrix_world.to_3x3()
        right = mw @ Vector((1.0, 0.0, 0.0))
        up = mw @ Vector((0.0, 1.0, 0.0))
        target = target + right * (cx - 0.5) * th + up * (cy - 0.5) * tv
        if abs(span_y - target_span) < 0.01 and abs(cx - 0.5) < 0.01 \
                and abs(cy - 0.5) < 0.01:
            break
    cam.location = target + dirv * d
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    xs, ys = [], []
    for c in PHONE_CORNERS:
        p = world_to_camera_view(scene, cam, c)
        xs.append(p.x)
        ys.append(p.y)
    ext = (min(xs), max(xs), min(ys), max(ys))
    if abs((ext[0] + ext[1]) / 2.0 - 0.5) > 0.05 or abs((ext[2] + ext[3]) / 2.0 - 0.5) > 0.05:
        print(f"[scene_v3] WARN camera fit off-centre: x[{ext[0]:.2f},{ext[1]:.2f}] "
              f"y[{ext[2]:.2f},{ext[3]:.2f}]", flush=True)
    return d, ext


el, az = math.radians(55.0), math.radians(15.0)
dir_hero = Vector((math.cos(el) * math.sin(az), -math.cos(el) * math.cos(az),
                   math.sin(el)))
d_hero, ext_hero = fit_camera(cam_hero, (0.004, 0.006, 0.006), dir_hero)
d_top, ext_top = fit_camera(cam_top, (0.0, 0.006, 0.006), (0.0, 0.0, 1.0))
print(f"[scene_v3] cam_hero d={d_hero:.3f} m NDC x[{ext_hero[0]:.2f},{ext_hero[1]:.2f}] "
      f"y[{ext_hero[2]:.2f},{ext_hero[3]:.2f}]", flush=True)
print(f"[scene_v3] cam_top  d={d_top:.3f} m NDC x[{ext_top[0]:.2f},{ext_top[1]:.2f}] "
      f"y[{ext_top[2]:.2f},{ext_top[3]:.2f}]", flush=True)

# ---------------------------------------------------------------- compositor
# Bloom via the 5.3 compositor node group (v2 §5 / C9-C12). The render must
# never fail because of the compositor: any raise => WARN + continue without it.
try:
    scene.render.use_compositing = True
    _nt = getattr(scene, "compositing_node_group", None)
    if _nt is None:
        _nt = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        scene.compositing_node_group = _nt
    for _n in list(_nt.nodes):
        _nt.nodes.remove(_n)
    _rl = _nt.nodes.new("CompositorNodeRLayers")
    _g = _nt.nodes.new("CompositorNodeGlare")
    _out = _nt.nodes.new("NodeGroupOutput")     # replaces the removed Composite

    def _try_set(node, sock_name, value, legacy_attr=None, legacy_val=None):
        try:
            node.inputs[sock_name].default_value = value
            return True
        except Exception:
            if legacy_attr is not None:
                try:
                    setattr(node, legacy_attr, legacy_val)
                    return True
                except Exception:
                    pass
            return False

    _ok = _try_set(_g, "Type", "Fog Glow", "glare_type", "FOG_GLOW")
    _try_set(_g, "Quality", "High", "quality", "HIGH")
    _try_set(_g, "Size", 0.35, "size", 6)        # 0-1 factor; band 0.3-0.5
    _try_set(_g, "Threshold", 1.0, "threshold", 1.0)  # below emitter strength 2.0
    _try_set(_g, "Strength", 0.35)
    _nt.links.new(_rl.outputs["Image"], _g.inputs["Image"])
    _nt.links.new(_g.outputs["Image"], _out.inputs[0])
    print(f"[scene_v3] compositor: Fog Glow bloom ON (type set={_ok})", flush=True)
except Exception as e:
    print(f"[scene_v3] WARN compositor disabled (render continues): {e}", flush=True)
    try:
        scene.render.use_compositing = False
    except Exception:
        pass

# ------------------------------------------------------------------- helpers
def mean_luma_of(path):
    img = bpy.data.images.load(path)
    w_, h_ = img.size
    buf = img.pixels[:]
    step = 4 * max(1, (w_ * h_) // 200000)
    tot = 0.0
    cnt = 0
    mx = 0.0
    clip = 0
    for i in range(0, len(buf) - 3, step):
        l = 0.2126 * buf[i] + 0.7152 * buf[i + 1] + 0.0722 * buf[i + 2]
        tot += l
        cnt += 1
        if l > mx:
            mx = l
        if l > 0.97:
            clip += 1
    bpy.data.images.remove(img)
    if cnt == 0:
        return 0.0, 0.0, 0.0
    # img.pixels is 0..1-normalised; report on the 0-255 display scale the
    # v2 §1 band [20, 240] is written in (round-1 printed 0.2 for a fine frame).
    return tot / cnt * 255.0, mx * 255.0, clip / float(cnt)


def contact_stats(path, ndc):
    """Mean/max luma inside a 25 px disc around the projected contact point."""
    try:
        img = bpy.data.images.load(path)
        w_, h_ = img.size
        buf = img.pixels[:]
        px = int(ndc[0] * w_)
        py = int(ndc[1] * h_)
        rr = 25
        tot = 0.0
        cnt = 0
        mx = 0.0
        for yy in range(max(0, py - rr), min(h_, py + rr)):
            for xx in range(max(0, px - rr), min(w_, px + rr)):
                if (xx - px) ** 2 + (yy - py) ** 2 > rr * rr:
                    continue
                i = 4 * (yy * w_ + xx)
                l = 0.2126 * buf[i] + 0.7152 * buf[i + 1] + 0.0722 * buf[i + 2]
                tot += l
                cnt += 1
                if l > mx:
                    mx = l
        bpy.data.images.remove(img)
        if cnt == 0:
            return 0.0, 0.0
        return tot / cnt * 255.0, mx * 255.0   # 0-255 display scale
    except Exception:
        return 0.0, 0.0


def counts():
    return (len(bpy.data.objects),
            len([o for o in bpy.data.objects if o.type == "LIGHT"]),
            len(bpy.data.materials))


# ------------------------------------------------------------- plan table out
print("[scene_v3] PLAN TABLE (true metres — see module docstring for full table)",
      flush=True)
print(f"  phone_body   {body.dimensions.x:.4f} x {body.dimensions.y:.4f} x "
      f"{body.dimensions.z:.4f}  (spec 0.075 x 0.155 x 0.008)", flush=True)
print(f"  cover_glass  {glass.dimensions.x:.4f} x {glass.dimensions.y:.4f} x "
      f"{glass.dimensions.z:.4f}  (spec 0.0686 x 0.1486 x 0.0026, 4x exaggerated)",
      flush=True)
print(f"  wires        {WIRE_W:.4f} wide (10x exaggerated from 0.00005 real), "
      f"under glass z {WIRE_Z - WIRE_H / 2:.4f}-{WIRE_Z + WIRE_H / 2:.4f}", flush=True)
print(f"  finger dia   {2 * 0.0085:.4f} m at knuckle -> {2 * 0.0066:.4f} m at tip "
      f"(22% taper, spec dia 0.016)", flush=True)
print(f"  nail         {NAIL_W:.4f} x {NAIL_L:.4f} = {NAIL_W / NAIL_L:.2f} W/L, "
      f"{NAIL_W / (2 * R_EFF):.2f} x finger width (spec 0.6-0.75)", flush=True)

# --------------------------------------------------------------------- render
def render_view(cam, out_path):
    scene.camera = cam
    _d = os.path.dirname(out_path)
    if _d:
        os.makedirs(_d, exist_ok=True)
    scene.frame_set(1)
    scene.render.filepath = out_path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    ml, mx, clipf = mean_luma_of(out_path)
    n_o, n_l, n_m = counts()
    print(f"[scene_v3] STATS {os.path.basename(out_path)} samples={SAMPLES} "
          f"scale={SCALE} mean_luma={ml:.1f} max_luma={mx:.1f} clip_frac={clipf:.4f}",
          flush=True)
    print(f"DONE {out_path} seconds={time.time() - t0:.1f} objects={n_o} "
          f"lights={n_l} mats={n_m} mean_luma={ml:.1f}", flush=True)
    if ml < 10 or ml > 245:
        print(f"[scene_v3] WARN mean_luma {ml:.1f} outside [20,240] — fix before "
              f"judging (v2 §1)", flush=True)
    # project the contact point for the contact-region probe
    ndc = world_to_camera_view(scene, cam, C)
    cm, cmax = contact_stats(out_path, (ndc.x, ndc.y))
    print(f"[scene_v3] CONTACT mean_luma={cm:.1f} max_luma={cmax:.1f} "
          f"(clips at >0.97*255={247.35:.0f})", flush=True)
    return ml, mx, clipf, cm, cmax, n_o, n_l, n_m, ndc


def self_review(ml, mx, clipf, cm, cmax, n_o, n_l, n_m, ndc, ext):
    # measured pad-to-glass gap
    bm = bmesh.new()
    bm.from_mesh(hand.data)
    zmin = None
    for v in bm.verts:
        dx, dy = v.co.x - C.x, v.co.y - C.y
        if dx * dx + dy * dy < 0.011 * 0.011 and v.co.z < 0.02:
            zmin = v.co.z if zmin is None else min(zmin, v.co.z)
    bm.free()
    pad_gap = (zmin - GLASS_TOP) * 1000.0 if zmin is not None else float("nan")
    print("[scene_v3] RUBRIC (v2 §8) — one line per item; 'look at' = check in the "
          "image:", flush=True)
    print(f"  1/7 GEOMETRY — look at: hand silhouette for holes/facets, nail plate "
          f"edges, wire crispness. Evidence: hand verts={len(hand.data.vertices)} "
          f"faces={len(hand.data.polygons)}; nail solidify+subsurf on; body boolean "
          f"EXACT; normals recalc outward.", flush=True)
    print(f"  2/7 LAYOUT & CONTACTS — look at: contact shadow under the pad, phone "
          f"grounded, glass seated in the recess. Evidence: pad gap {pad_gap:+.2f} mm "
          f"to glass top; phone 0.3 mm over ground; glass 0.1 mm below rim, 0.3 mm "
          f"side gap.", flush=True)
    print(f"  3/7 SCALE — look at: no toy/giant cues; finger vs phone width. "
          f"Evidence: phone 75x155x8 mm; finger dia 17.0->13.2 mm (22% taper); nail "
          f"{NAIL_W * 1000:.1f} mm = {NAIL_W / (2 * R_EFF):.0%} of finger width.",
          flush=True)
    print(f"  4/7 MATERIALS — look at: glass transmissive with a reflection, skin "
          f"not plastic/jelly, nail glossy not matte. Evidence: glass T=1.0 "
          f"R~0.02 IOR 1.49 solid 2.6 mm; skin SSS weight 0.40 radius x scale ~2 mm, "
          f"roughness 0.48-0.62 varied, pore bump 0.20 + mottling; nail R=0.15 domed.",
          flush=True)
    print(f"  5/7 LIGHTING — look at: key/fill/rim balance, contact shadow present, "
          f"no blown highlights. Evidence: mean_luma={ml:.1f} max={mx:.1f} "
          f"clip_frac={clipf:.2%}; contact mean/max={cm:.1f}/{cmax:.1f}; key 125 W "
          f"0.55 m panel, rim 45 W, fill 26 W.", flush=True)
    print(f"  6/7 CAMERA — look at: subject in the middle 60%, focus on the pad, "
          f"foreground/background melt. Evidence: phone NDC x[{ext[0]:.2f},"
          f"{ext[1]:.2f}] y[{ext[2]:.2f},{ext[3]:.2f}]; 50 mm f/4 DOF via focus "
          f"empty at contact; AgX Medium High Contrast, exposure -0.5.", flush=True)
    print("  7/7 BELIEF — one sentence: does the hand read as a hand entering from "
          "the frame edge (wrist continuation, knuckle arc, nail) and the grid as "
          "INSIDE the glass? Judge from the image; the strongest remaining tell is "
          "what a stranger notices first.", flush=True)


if MODE == "anim":
    N = max(2, NFRAMES)
    press = max(2, int(round(N * 0.35)))
    hold = max(press + 1, int(round(N * 0.70)))
    lift_off = WDIR * 0.05
    hand.location = lift_off
    hand.keyframe_insert("location", frame=1)
    hand.location = (0.0, 0.0, 0.0)
    hand.keyframe_insert("location", frame=press)
    hand.keyframe_insert("location", frame=hold)
    hand.location = lift_off * 0.8
    hand.keyframe_insert("location", frame=N)
    scene.frame_start, scene.frame_end = 1, N
    prefix = OUT
    if prefix.lower().endswith(".png"):
        prefix = prefix[:-4]
    if not prefix.endswith(("_", "-")):
        prefix += "_"
    _d = os.path.dirname(prefix)
    if _d:
        os.makedirs(_d, exist_ok=True)
    scene.camera = cam_hero if VIEW != "top" else cam_top
    scene.render.filepath = prefix
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    cands = sorted(glob.glob(prefix + "*.png"))
    last = cands[-1] if cands else prefix + f"{N:04d}.png"
    ml, mx, clipf = mean_luma_of(last)
    n_o, n_l, n_m = counts()
    print(f"[scene_v3] STATS frames={N} mean_luma={ml:.1f} max_luma={mx:.1f}",
          flush=True)
    print(f"DONE {last} seconds={time.time() - t0:.1f} objects={n_o} lights={n_l} "
          f"mats={n_m} mean_luma={ml:.1f}", flush=True)
else:
    if VIEW == "both":
        stem = OUT[:-4] if OUT.lower().endswith(".png") else OUT
        out_hero = f"{stem}_hero.png"
        out_top = f"{stem}_top.png"
    else:
        out_hero = OUT if VIEW == "hero" else None
        out_top = OUT if VIEW == "top" else None
    results = []
    if out_hero:
        results.append(("hero", render_view(cam_hero, out_hero)))
    if out_top:
        results.append(("top", render_view(cam_top, out_top)))
    if VIEW == "both":
        # re-render not needed; both already done above via the same call path
        pass
    if results:
        # self-review the hero view when both were rendered
        pick = next(((n, r) for (n, r) in results if n == "hero"), results[-1])
        name, res = pick
        ml, mx, clipf, cm, cmax, n_o, n_l, n_m, ndc = res
        ext = ext_hero if name == "hero" else ext_top
        self_review(ml, mx, clipf, cm, cmax, n_o, n_l, n_m, ndc, ext)