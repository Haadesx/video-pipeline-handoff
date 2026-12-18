"""scene_v2.py — 9:16 'hero shot' of a touchscreen, Blender 5.3 / Cycles (5090 OptiX).

Fixes over pilot_shot.py (vision 4.5/10):
  * finger: metaballs -> Skin-modifier vertex/edge skeleton + Subsurf 2, tapered
    radii (tip 0.008 m, shaft 0.010 m), contact pad flattened at the glass,
    warm emissive glow ring (thin torus) where it touches.
  * grid: the pilot's glass was an opaque dark solid, so the wires only peeked
    out at the edges ("side LED ticks"). Now the cover glass is a real
    transmissive sheet (Transmission Weight 1.0, roughness ~0.045) and the
    electrodes are 23 thin bevelled emissive bars (9 vertical + 14 horizontal,
    4.5 mm wide, cyan (0,0.8,1.0) strength 12) sitting in the gap UNDER the
    glass, fully inside the glass footprint, readable from the camera angle.
  * grounded object (dark ground plane 2 mm under the slab), imperfection on
    glass/metal roughness + skin noise bump, AgX Medium High Contrast.

Usage (headless, inside the lab dir):
  HOME=$PWD/home ./blender-5.3.1-linux-x64/blender -b --factory-startup \
      --python-exit-code 1 -P scene_v2.py -- \
      --mode still --samples 16 --scale 0.5 --out /srv/ai/blender-lab-20261217/out/scene_v2_preview.png
  --mode anim --frames N   renders a press animation (hover -> press -> hold -> lift).

Final line printed:  DONE <path> seconds=<t> objects=<n> lights=<n> mats=<n> mean_luma=<v>
"""
import glob
import math
import os
import sys
import time

import bpy
import bmesh
from mathutils import Vector

# ------------------------------------------------------------------------ CLI
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


MODE = arg("--mode", "still").lower()
if MODE not in ("still", "anim"):
    MODE = "still"
NFRAMES = max(1, int(arg("--frames", "1")))
SAMPLES = max(1, int(arg("--samples", "64")))
SCALE = float(arg("--scale", "1.0"))
OUT = arg("--out", "/srv/ai/blender-lab-20261217/out/scene_v2.png")

print(f"[scene_v2] mode={MODE} frames={NFRAMES} samples={SAMPLES} scale={SCALE} out={OUT}", flush=True)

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
    print(f"[scene_v2] WARN optix setup: {e}", flush=True)
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.resolution_x = 1080
scene.render.resolution_y = 1920
scene.render.resolution_percentage = max(1, int(round(SCALE * 100.0)))
scene.render.fps = 30
scene.render.image_settings.file_format = "PNG"
scene.render.use_persistent_data = True
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"

# --------------------------------------------------------------------- world
w = bpy.data.worlds.new("world_navy")
scene.world = w
w.use_nodes = True
_bg = w.node_tree.nodes["Background"]
_bg.inputs[0].default_value = (0.006, 0.010, 0.030, 1.0)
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
set_in(b.inputs, "Roughness", 0.22)
_n = nt.nodes.new("ShaderNodeTexNoise")
_n.inputs["Scale"].default_value = 7.0
_n.inputs["Detail"].default_value = 3.0
_mr = nt.nodes.new("ShaderNodeMapRange")
_mr.inputs["From Min"].default_value = 0.0
_mr.inputs["From Max"].default_value = 1.0
_mr.inputs["To Min"].default_value = 0.18
_mr.inputs["To Max"].default_value = 0.27
nt.links.new(_n.outputs["Fac"], _mr.inputs["Value"])
nt.links.new(_mr.outputs["Result"], b.inputs["Roughness"])

mat_glass, nt, b = new_material("cover_glass")
set_in(b.inputs, "Base Color", (0.86, 0.93, 1.00, 1.0))
set_in(b.inputs, "Metallic", 0.0)
set_in(b.inputs, "Roughness", 0.045)
set_in(b.inputs, "Transmission Weight", 1.0)
set_in(b.inputs, "IOR", 1.45)
_n = nt.nodes.new("ShaderNodeTexNoise")  # faint fingerprint roughness variation
_n.inputs["Scale"].default_value = 9.0
_mr = nt.nodes.new("ShaderNodeMapRange")
_mr.inputs["To Min"].default_value = 0.05
_mr.inputs["To Max"].default_value = 0.09
nt.links.new(_n.outputs["Fac"], _mr.inputs["Value"])
nt.links.new(_mr.outputs["Result"], b.inputs["Roughness"])

mat_grid, nt, b = new_material("electrode_grid_cyan")
set_in(b.inputs, "Base Color", (0.0, 0.25, 0.35, 1.0))
set_in(b.inputs, "Roughness", 0.4)
set_in(b.inputs, "Emission Color", (0.0, 0.8, 1.0, 1.0))
set_in(b.inputs, "Emission Strength", 8.5)

mat_skin, nt, b = new_material("finger_skin")
set_in(b.inputs, "Base Color", (0.64, 0.31, 0.23, 1.0))
set_in(b.inputs, "Roughness", 0.6)
set_in(b.inputs, "Subsurface Weight", 0.3)
set_in(b.inputs, "Subsurface Radius", (0.02, 0.008, 0.004))
_n = nt.nodes.new("ShaderNodeTexNoise")  # subtle pore bump
_n.inputs["Scale"].default_value = 120.0
_n.inputs["Detail"].default_value = 4.0
_bp = nt.nodes.new("ShaderNodeBump")
_bp.inputs["Strength"].default_value = 0.12
_bp.inputs["Distance"].default_value = 0.0012
nt.links.new(_n.outputs["Fac"], _bp.inputs["Height"])
nt.links.new(_bp.outputs["Normal"], b.inputs["Normal"])

mat_nail, nt, b = new_material("finger_nail_keratin")
set_in(b.inputs, "Base Color", (0.92, 0.72, 0.66, 1.0))
set_in(b.inputs, "Roughness", 0.12)
set_in(b.inputs, "Subsurface Weight", 0.15)
set_in(b.inputs, "Subsurface Radius", (0.01, 0.004, 0.002))

mat_ring, nt, b = new_material("contact_glow_ring")
set_in(b.inputs, "Base Color", (0.25, 0.12, 0.06, 1.0))
set_in(b.inputs, "Roughness", 0.5)
set_in(b.inputs, "Emission Color", (1.0, 0.40, 0.15, 1.0))
set_in(b.inputs, "Emission Strength", 4.5)

mat_ground, nt, b = new_material("studio_ground")
set_in(b.inputs, "Base Color", (0.012, 0.014, 0.022, 1.0))
set_in(b.inputs, "Metallic", 0.15)
set_in(b.inputs, "Roughness", 0.35)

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
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = (0.0, 0.0, zc)
    bpy.context.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width = bevel_w
    m.segments = bevel_seg
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(30.0)
    return ob


SLAB_W, SLAB_H, SLAB_T = 0.72, 1.34, 0.055
slab = rounded_prism("phone_slab", SLAB_W, SLAB_H, SLAB_T, 0.085, 0.0, mat_body, 0.0045, 3)
GLASS_T = 0.006
GLASS_ZC = 0.0375                       # glass spans 0.0345 .. 0.0405
GLASS_TOP = GLASS_ZC + GLASS_T / 2.0    # 0.0405
glass = rounded_prism("glass_sheet", 0.66, 1.26, GLASS_T, 0.06, GLASS_ZC, mat_glass, 0.0012, 2)

# electrode grid: taller thin emissive bars resting on the slab top, in the
# air gap under the glass (reads as a wired digitizer layer under cover glass)
GRID_Z = 0.0305                          # bars span 0.0275 .. 0.0335
for i in range(9):                       # 9 vertical bars (run along Y)
    x = -0.30 + i * 0.075
    box(f"grid_vx_{i:02d}", (0.0045, 1.14, 0.006), (x, 0.0, GRID_Z), mat_grid, bevel=(0.0006, 2))
for j in range(14):                      # 14 horizontal bars (run along X)
    y = -0.565 + j * (1.13 / 13.0)
    box(f"grid_hy_{j:02d}", (0.60, 0.0045, 0.006), (0.0, y, GRID_Z), mat_grid, bevel=(0.0006, 2))

ground = box("ground_plane", (14.0, 14.0, 0.002), (0.0, 0.0, -0.0305), mat_ground)

# -------------------------------------------------------------------- finger
CX, CY = 0.09, 0.04                      # contact point on the glass
TIP = Vector((CX, CY, GLASS_TOP + 0.016))
axis = Vector((0.2495, 0.4491, 0.8583)).normalized()   # tip -> base direction
joints = [TIP.copy()]
# distal, middle, proximal, stub — 1 : 1.3 : 2.3 bone ratios, ~5 finger-widths long
for _L in (0.065, 0.085, 0.140, 0.060):
    joints.append(joints[-1] + axis * _L)
# knuckle/hand hint: gentle bend back toward the viewer so the far end reads
# as a finger continuing into a hand, not a floating dowel
_dir2 = Vector((0.30, -0.20, 0.93)).normalized()
joints.append(joints[-1] + _dir2 * 0.080)
# taper: tip clearly thinner than the shaft (spec ratio kept, scaled to the slab)
radii = [0.030, 0.037, 0.045, 0.052, 0.060, 0.068]

bm = bmesh.new()
vts = [bm.verts.new(v) for v in joints]
for _a, _b in zip(vts[:-1], vts[1:]):
    bm.edges.new((_a, _b))
me = bpy.data.meshes.new("finger_skeleton")
bm.to_mesh(me)
bm.free()
finger = bpy.data.objects.new("finger_index", me)
bpy.context.collection.objects.link(finger)
me.materials.append(mat_skin)

finger.modifiers.new("skin", "SKIN")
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
for _i, _rr in enumerate(radii):
    sv[_i].radius = (_rr, _rr)
sv[len(radii) - 1].use_root = True

sub = finger.modifiers.new("subsurf", "SUBSURF")
sub.levels = 2
sub.render_levels = 2

# bake to a real mesh so we can shade-smooth and squash the contact pad
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
finger.select_set(True)
bpy.context.view_layer.objects.active = finger
bpy.ops.object.convert(target="MESH")
try:
    bpy.ops.object.shade_smooth()
except Exception:
    for _p in finger.data.polygons:
        _p.use_smooth = True

# flatten the fingertip pad where it presses the glass: compress the dome onto
# the glass plane AND spread it laterally (volume-conserving squash) so the
# pad reads as a broad pressed contact, not a bead (smooth falloff, no seam)
bm = bmesh.new()
bm.from_mesh(finger.data)
_plane_z = GLASS_TOP + 0.0005
_R = 0.060
_H = 0.045
for v in bm.verts:
    dx, dy = v.co.x - CX, v.co.y - CY
    d = math.sqrt(dx * dx + dy * dy)
    if d < _R and v.co.z > _plane_z:
        w = (1.0 - d / _R) * max(0.0, 1.0 - (v.co.z - _plane_z) / _H)
        v.co.z = _plane_z + (v.co.z - _plane_z) * (1.0 - 0.80 * w)
        _s = 1.0 + 0.28 * w
        v.co.x = CX + dx * _s
        v.co.y = CY + dy * _s
bm.to_mesh(finger.data)
bm.free()
finger.data.update()

# nail on the dorsal (camera-facing) side of the distal segment
_nail_dir = Vector((0.0, -0.886, 0.463)).normalized()
_nail_mid = (joints[0] + joints[1]) * 0.5
bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(0.0, 0.0, 0.0))
nail = bpy.context.active_object
nail.name = "finger_nail"
nail.scale = (0.030, 0.040, 0.008)
nail.rotation_euler = _nail_dir.to_track_quat("Z", "Y").to_euler()
nail.location = _nail_mid + _nail_dir * 0.046
nail.data.materials.append(mat_nail)
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
nail.select_set(True)
bpy.context.view_layer.objects.active = nail
bpy.ops.object.shade_smooth()
nail.parent = finger

# hand/knuckle mass at the far end so the finger reads as continuing into a
# hand instead of a floating dowel
bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(0.0, 0.0, 0.0))
hand = bpy.context.active_object
hand.name = "finger_hand_mass"
hand.rotation_euler = _dir2.to_track_quat("Z", "Y").to_euler()
hand.scale = (0.070, 0.076, 0.140)
hand.location = joints[-1] + _dir2 * 0.010
hand.data.materials.append(mat_skin)
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
hand.select_set(True)
bpy.context.view_layer.objects.active = hand
bpy.ops.object.shade_smooth()
hand.parent = finger

# ------------------------------------------------- contact glow ring + light
bpy.ops.mesh.primitive_torus_add(
    major_radius=0.065, minor_radius=0.009,
    major_segments=64, minor_segments=16,
    location=(CX, CY, GLASS_TOP + 0.0015),
)
ring = bpy.context.active_object
ring.name = "contact_glow_ring"
ring.data.materials.append(mat_ring)
for _o in bpy.context.view_layer.objects:
    _o.select_set(False)
ring.select_set(True)
bpy.context.view_layer.objects.active = ring
bpy.ops.object.shade_smooth()

_ld = bpy.data.lights.new("contact_glow_point", "POINT")
_ld.energy = 10.0
_ld.color = (1.0, 0.50, 0.25)
_ld.shadow_soft_size = 0.025
_lo = bpy.data.objects.new("contact_glow_point", _ld)
_lo.location = (CX + 0.008, CY - 0.075, GLASS_TOP + 0.012)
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


area_light("key_warm", (-1.10, -0.75, 1.60), (0.02, 0.00, 0.03), 140.0, 1.6, (1.0, 0.93, 0.85))
# rim sits behind-right on a grazing mirror angle: its reflection kisses the
# glass/bezel edge (sells cover glass) without washing out the grid
area_light("rim_cyan", (0.62, 1.30, 1.00), (0.02, 0.00, 0.05), 60.0, 0.5, (0.25, 0.75, 1.0))
area_light("fill_cool", (0.35, -1.50, 0.55), (0.00, 0.00, 0.02), 32.0, 1.2, (0.55, 0.72, 1.0))

# -------------------------------------------------------------------- camera
cam_data = bpy.data.cameras.new("cam_hero")
cam_data.lens = 50.0
cam = bpy.data.objects.new("cam_hero", cam_data)
bpy.context.collection.objects.link(cam)
scene.camera = cam
cam.location = Vector((0.05, -2.00, 1.85))
cam_target = Vector((0.02, 0.12, -0.10))
cam.rotation_euler = (cam_target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_data.dof.use_dof = True
cam_data.dof.focus_distance = (Vector((CX, CY, GLASS_TOP)) - cam.location).length
cam_data.dof.aperture_fstop = 2.8

# ---------------------------------------------------------------- compositor
# Blender 5.x: compositing lives in a node group assigned to the scene.
for _setter in (("use_nodes", True),):
    try:
        setattr(scene, _setter[0], _setter[1])
    except Exception:
        pass
try:
    scene.render.use_compositing = True
except Exception:
    pass
try:
    _nt = getattr(scene, "compositing_node_group", None)
    if _nt is None:
        _nt = bpy.data.node_groups.new("CompositorNodeTree", "CompositorNodeTree")
        scene.compositing_node_group = _nt
    for _n in list(_nt.nodes):
        _nt.nodes.remove(_n)
    _rl = _nt.nodes.new("CompositorNodeRLayers")
    _comp = _nt.nodes.new("CompositorNodeComposite")
    _g = _nt.nodes.new("CompositorNodeGlare")  # soft bloom so the grid reads glowy
    for _attr, _val in (("glare_type", "BLOOM"), ("threshold", 1.0), ("size", 7)):
        try:
            setattr(_g, _attr, _val)
        except Exception:
            pass
    _nt.links.new(_rl.outputs["Image"], _g.inputs["Image"])
    _nt.links.new(_g.outputs["Image"], _comp.inputs["Image"])
except Exception as _e:
    print(f"[scene_v2] WARN compositor disabled: {_e}", flush=True)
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
    for i in range(0, len(buf) - 3, step):
        l = 0.2126 * buf[i] + 0.7152 * buf[i + 1] + 0.0722 * buf[i + 2]
        tot += l
        cnt += 1
        if l > mx:
            mx = l
    bpy.data.images.remove(img)
    if cnt == 0:
        return 0.0, 0.0
    return tot / cnt * 255.0, mx * 255.0


def counts():
    return len(bpy.data.objects), len([o for o in bpy.data.objects if o.type == "LIGHT"]), len(bpy.data.materials)


# --------------------------------------------------------------------- render
if MODE == "anim":
    N = max(2, NFRAMES)
    press = max(2, int(round(N * 0.35)))
    hold = max(press + 1, int(round(N * 0.70)))
    lift_off = axis * 0.045
    finger.location = lift_off
    finger.keyframe_insert("location", frame=1)
    finger.location = (0.0, 0.0, 0.0)
    finger.keyframe_insert("location", frame=press)
    finger.keyframe_insert("location", frame=hold)
    finger.location = lift_off * 0.8
    finger.keyframe_insert("location", frame=N)
    scene.frame_start, scene.frame_end = 1, N
    prefix = OUT
    if prefix.lower().endswith(".png"):
        prefix = prefix[:-4]
    if not prefix.endswith(("_", "-")):
        prefix += "_"
    _d = os.path.dirname(prefix)
    if _d:
        os.makedirs(_d, exist_ok=True)
    scene.render.filepath = prefix
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    cands = sorted(glob.glob(prefix + "*.png"))
    last = cands[-1] if cands else prefix + f"{N:04d}.png"
    ml, mx = mean_luma_of(last)
    n_o, n_l, n_m = counts()
    print(f"[scene_v2] STATS frames={N} mean_luma={ml:.1f} max_luma={mx:.1f}", flush=True)
    print(f"DONE {last} seconds={time.time() - t0:.1f} objects={n_o} lights={n_l} mats={n_m} mean_luma={ml:.1f}", flush=True)
else:
    scene.frame_set(1)
    _d = os.path.dirname(OUT)
    if _d:
        os.makedirs(_d, exist_ok=True)
    scene.render.filepath = OUT
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    ml, mx = mean_luma_of(OUT)
    n_o, n_l, n_m = counts()
    print(f"[scene_v2] STATS samples={SAMPLES} scale={SCALE} mean_luma={ml:.1f} max_luma={mx:.1f}", flush=True)
    print(f"DONE {OUT} seconds={time.time() - t0:.1f} objects={n_o} lights={n_l} mats={n_m} mean_luma={ml:.1f}", flush=True)