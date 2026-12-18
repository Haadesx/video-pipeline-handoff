"""Blender-lab pilot: a real 3D touch-display hero shot (Cycles, 5090 OptiX).

Contained: run as `HOME=/srv/ai/blender-lab-20261217/home blender -b -P pilot_shot.py`
so Blender writes nothing outside the lab dir.

  blender -b --factory-startup -P pilot_shot.py -- --frames 1        (still + timing)
  blender -b --factory-startup -P pilot_shot.py -- --frames 60       (animation frames)
"""
import math
import sys
import time

import bpy
from mathutils import Vector

OUT = "/srv/ai/blender-lab-20261217/out/"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


MODE = arg("--mode", "still")           # still | anim
NFRAMES = int(arg("--frames", "1"))
SAMPLES = int(arg("--samples", "96"))

# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
scene.render.resolution_percentage = 100
scene.render.fps = 30
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"

# ---------------------------------------------------------------------- world
w = bpy.data.worlds.new("W")
scene.world = w
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.006, 0.010, 0.030, 1.0)
bg.inputs[1].default_value = 1.0

# ------------------------------------------------------------------ materials
def principled(name, color, metallic=0.0, roughness=0.5, emission=None, estrength=0.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if emission is not None:
        b.inputs["Emission Color"].default_value = (*emission, 1.0)
        b.inputs["Emission Strength"].default_value = estrength
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (0.08, 0.03, 0.015)
    return m


mat_body = principled("phone_body", (0.010, 0.012, 0.022), metallic=0.85, roughness=0.22)
mat_glass = principled("glass", (0.02, 0.03, 0.05), metallic=0.0, roughness=0.04)
mat_grid = principled("grid", (0.0, 0.55, 0.9), roughness=0.4, emission=(0.0, 0.8, 1.0), estrength=14.0)
mat_skin = principled("skin", (0.72, 0.36, 0.26), roughness=0.55, sss=0.25)

# ------------------------------------------------------------------ phone slab
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
slab = bpy.context.object
slab.name = "phone_slab"
slab.scale = (0.72, 1.34, 0.055)
slab.data.materials.append(mat_body)
mod = slab.modifiers.new("bevel", "BEVEL")
mod.width = 0.045
mod.segments = 4

# glass top sheet (slightly inset)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.032))
glass = bpy.context.object
glass.name = "glass_sheet"
glass.scale = (0.62, 1.22, 0.006)
glass.data.materials.append(mat_glass)

# electrode grid: thin emissive wires just under the glass
def bar(name, loc, scale, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(mat)
    return o

for i in range(9):
    x = -0.36 + i * 0.09
    bar(f"vx_{i}", (x, 0, 0.03), (0.0045, 1.14, 0.004), mat_grid)
for j in range(14):
    y = -0.585 + j * 0.09
    bar(f"hy_{j}", (0, y, 0.0302), (0.68, 0.0045, 0.004), mat_grid)

# ----------------------------------------------------------------------- finger
mb = bpy.data.metaballs.new("finger_mb")
mb.resolution = 0.04
mb.render_resolution = 0.04
mbobj = bpy.data.objects.new("finger", mb)
bpy.context.collection.objects.link(mbobj)
# a gentle arc from the fingertip (near the glass) up and to the right
tip = Vector((0.02, 0.10, 0.105))
pts = []
for k in range(10):
    t = k / 9.0
    p = tip + Vector((t * 0.55, t * 0.30, t * 0.95)) + Vector((0, 0, 0.05 * math.sin(t * math.pi)))
    pts.append(p)
for i, p in enumerate(pts):
    e = mb.elements.new()
    e.co = p
    e.radius = 0.105 - 0.012 * (i / 9.0)
bpy.context.view_layer.objects.active = mbobj
mbobj.select_set(True)
bpy.ops.object.convert(target="MESH")
finger = bpy.context.object
finger.data.materials.append(mat_skin)
bpy.ops.object.shade_smooth()

# ----------------------------------------------------------------------- lights
def area(name, loc, rot, energy, size, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, "AREA")
    l.energy = energy
    l.size = size
    l.color = color
    o = bpy.data.objects.new(name, l)
    o.location = loc
    o.rotation_euler = rot
    bpy.context.collection.objects.link(o)
    return o

area("key", (-0.9, -1.0, 1.6), (math.radians(35), math.radians(-25), math.radians(-20)), 140, 1.6, (1.0, 0.95, 0.9))
area("rim", (1.1, 0.9, 0.75), (math.radians(-55), math.radians(50), 0), 90, 0.9, (0.15, 0.75, 1.0))
area("fill", (0.3, -1.2, 0.6), (math.radians(70), 0, 0), 25, 1.2, (0.5, 0.7, 1.0))

# ----------------------------------------------------------------------- camera
cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 50
cam = bpy.data.objects.new("cam", cam_data)
bpy.context.collection.objects.link(cam)
scene.camera = cam
cam.location = Vector((0.02, -1.85, 1.45))
target = Vector((0.02, 0.0, 0.10))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

# -------------------------------------------------------------------- animation
if MODE == "anim":
    # finger presses: hover -> touch (frames 1..22) -> hold (22..44) -> lift (44..60)
    z0 = finger.location.z
    for f, dz, yy in ((1, 0.42, -0.02), (22, 0.0, 0.0), (44, 0.0, 0.0), (60, 0.38, -0.02)):
        finger.location.z = z0 + dz
        finger.location.y = yy
        finger.keyframe_insert("location", frame=f)
    scene.frame_start, scene.frame_end = 1, NFRAMES
    scene.render.filepath = OUT + "pilot_anim_"
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    print(f"PILOT_ANIM_DONE frames={NFRAMES} seconds={time.time() - t0:.1f} s_per_frame={(time.time() - t0) / NFRAMES:.2f}")
else:
    scene.frame_set(30)
    scene.render.filepath = OUT + "pilot_still.png"
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"PILOT_STILL_DONE seconds={time.time() - t0:.1f}")
