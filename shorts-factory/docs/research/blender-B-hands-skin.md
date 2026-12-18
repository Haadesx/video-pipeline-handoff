# Research B — hands/fingers in Blender: modeling + skin shading (evidence file)

Date: 2026-12-17. Lane: organic modeling of hands/fingers and skin shading for the local-LLM
Blender rule book. Builds on `docs/BLENDER-LLM-GUIDELINES.md` v1 §3 (Skin-modifier finger, basic
proportions, basic SSS) and on `docs/research/animation-D-anatomy-appeal.md` (2D anatomy numbers —
do not re-derive them here; file D owns length/taper/nail/creases/pad-squash evidence). This file
adds what v1 lacks: **why the v1 finger graded as a "silicone probe / detached club"**, the
Skin-modifier mechanics needed to write it in `bpy`, the nail-as-geometry rule, joint creasing,
the waxy/plastic failure modes with numbers, and a production asset route with licences.

Every rule carries a source URL loaded on 2026-12-17 (Blender manual pages were read in full; a few
community pages were read via search-result content and are marked *[via search]*). My own
combination of sources is marked **SYNTHESIS**.

---

## A. Anatomy the bpy skeleton must encode

**A1. Plan the skeleton on the halving method, then encode bone lengths — not skin creases.**
Proko: "Take the distance from the wrist to the end of the middle finger and divide it in half.
This marks the end of the metacarpus, at the knuckles. To find the three finger joints, divide in
half again, and again. You can divide that last unit in half again to find the fingernail… The
halving method is based on the length of the bone, not the skin." Also: "The webbing of the palm
extends beyond the knuckle, about halfway to the first joint. So, fingers appear longer when
looking at the back of the hand."
[src: https://www.proko.com/course-lesson/how-to-draw-hand-bones-anatomy-for-artists]
→ In bpy: place MCP (knuckle) vertices at half the wrist→middle-fingertip distance, PIP/DIP at the
following halvings; the nail plate belongs in the middle of the last unit.

**A2. Finger ≈ 5 of its own widths long; taper is per-finger, not uniform.**
File D §1 (measured reference + taalamana iconometry): finger ≈ 5 widths tip→knuckle; at the nail
the middle finger is ~1/5 narrower than at the knuckle, ring ~1/3, index/little ~2/5.
[src: docs/research/animation-D-anatomy-appeal.md §1, citing
https://archiveoffinearts.com/journal/j-1Fingers-how-to-draw-fingers and
http://ijcaonline.org/volume15/number1/pxc3872544.pdf — both recorded in file D; file D loaded 2026-12-17]
→ Per-joint `skin_vertices[i].radius` must decrease toward the tip by ~20–40 % depending on the
finger; a constant radius is the "probe" failure.

**A3. Segments: proximal longest; three unequal shapes.**
File D §2: drawn reference splits tip→knuckle ~3:3:4 (base longest); radiographic studies give
D:M:P ≈ 1:1.3:2.3; Proko's halving yields ~2:1:1. "All agree the proximal segment is longest."
Each segment has a *different* shape (proximal roundest, middle flattest, fingertip an upswept
wedge); repeating one shape "looks artificial and fake" [S4 in file D].
[src: docs/research/animation-D-anatomy-appeal.md §2; Proko lesson above]
→ Radii: knuckle joint ≥ PIP > DIP > tip; do not make all three phalanx segments equal.

**A4. Knuckles sit on an arc; fingers converge toward the middle finger; the palm is hollow.**
Proko: "The fingers do not extend from the palm in straight, parallel lines, but actually curve
toward the middle finger… the palm is hollow, and the highest point of the 'tunnel' is at the
middle finger. The middle finger knuckle sticks out the most length-wise." File D §1: knuckle arcs
peak at the middle finger; "drawing these as straight parallel lines is the main reason drawn
hands look stiff."
[src: https://www.proko.com/course-lesson/how-to-draw-hand-bones-anatomy-for-artists;
docs/research/animation-D-anatomy-appeal.md §1]
→ In the skeleton, offset MCP vertices along a curve (middle highest), and angle each finger
slightly toward the middle-finger axis.

**A5. Fingertip = flat terminal plane over a soft pad; the thumb is rotated, not a mini-finger.**
Proko: "The fingertips taper off ending with a flat plane." Clip Studio TIPS (zuzuame): the four
fingers' nails face up while "the thumbnail points outward" — the thumb has a different rotation;
"proximal phalanx length = middle phalanx + distal phalanx", middle slightly longer than distal;
the palm-side finger start is set back by protruding grip skin ("when drawing the palm side, make
the palm area larger and shorten the first phalanx").
[src: https://www.proko.com/course-lesson/how-to-draw-hand-bones-anatomy-for-artists;
https://tips.clip-studio.com/en-us/articles/11101]
→ Tip vertex radius tapers to a small flat-ended pad (see snippet: non-uniform radius + pad
squash), and the thumb skeleton branch gets its own rotation (nail facing out), 2 phalanges.

**A6. A hand in frame is cropped mid-forearm, entering from a frame edge/corner.**
Pikes in-hand shot library: "The arm enters from the right side at a steep diagonal, cropped
mid-forearm, creating a long compressed shape"; "fingertips and knuckles are closest to camera,
while the wrist and arm recede sharply backward toward the edge of frame"; "Keep skin
photorealistic, with real texture and soft creases, not an illustration"; negatives include
"over-glossy skin".
[src: https://pikes.ai/resources/prompts/in-hand-product-photography]
→ The v1 "detached club" grade is a framing failure: the finger object must start **outside the
frame edge** as wrist/forearm mass, not float as a lone digit — the failed render "reads as a
smooth probe (no hand/wrist continuation…)" and the recorded fix list is "hand mass from the frame
edge + joints + pad flatten". Build 2–3 extra skeleton vertices past the wrist so the limb
continues off-frame. **SYNTHESIS** of the pikes framing rules with the v1 pilot verdict
(BLENDER-LLM-GUIDELINES.md §3/qwen4 first-run notes, project file).

---

## B. Modeling: Skin modifier mechanics (and when not to use it)

**B1. The Skin modifier is a skeleton-to-base-mesh generator: one vertex per joint, per-vertex
radii, faces ignored. Skin → Subsurf + smooth shading is the documented organic combo.**
Blender manual: "The Skin modifier uses vertices and edges to create a skinned surface, using a
per-vertex radius to better define the shape. The output is mostly quads… It is a quick way to
generate base meshes for sculpting and/or smooth organic shapes… Faces in the original geometry
are ignored." The manual's own example: "Simple creature, made with only the Skin and
Subdivision Surface modifiers."
The modifier also has "Smooth Shading — output faces with smooth shading rather than flat
shading", and v1 §2 already prescribes Subsurf levels 2–3, so Skin → Subsurf(2) with smooth
shading needs no extra step.
[src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/skin.html;
https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/transform/skin_resize.html]

**B2. Mark one root per connected set; mark branch vertices loose where you want stretch; expect
branch smoothing to shrink.**
Manual: "Marking a vertex as root causes that vertex to be used for calculating rotations for
connected limbs… Each set of connected vertices should have one root node." "By default, a branch
vertex (vertex with three or more connected edges) will generate extra edge loops along adjacent
edges… Branches can be made loose by clicking Mark Loose, which will allow the output to stretch
between all adjacent vertices." "Branch Smoothing… relaxes the surface around these points, with
the side effect of shrinking it."
[src: same skin manual page]
→ bpy: `skin_vertices[0].data[i].use_root = True` on the wrist vertex; `use_loose = True` on the
palm-center branch vertex (the blenderartists hand technique does exactly this: "select the
vertice that is at the end of the forearm… Mark Loose… extrude the fingers out from there"
[src: https://blenderartists.org/t/is-there-an-easy-way-to-create-fingers-with-the-skin-modifier/600138
*[via search]*]). Compensate for branch-smoothing shrink by raising the palm radius.

**B3. Radii are per-vertex 2-tuples set through the mesh data layer, and they die with the
modifier.**
API: `MeshSkinVertex.radius` is "Radius of the skin (array of 2 items, in [0, inf], default
(0.0, 0.0))", plus `use_loose` / `use_root`
[src: https://docs.blender.org/api/current/bpy.types.MeshSkinVertex.html]; read/write happens in
Object mode via `obj.data.skin_vertices[0].data[i].radius = (rx, ry)`
[src: https://blender.stackexchange.com/questions/1592/blender-python-to-access-skin-modifier-radius-data
*[via search]*]. Skin Resize (Ctrl+A) "changes the X and Y skinning radii… If the modifier is
deleted, the skinning radii will be lost."
[src: https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/transform/skin_resize.html]
`SkinModifier` exposes `branch_smoothing`, `use_smooth_shade`, `use_x/y/z_symmetry`
[src: https://docs.blender.org/api/current/bpy.types.SkinModifier.html].

**B4. Joint definition: creases make hard edges; support loops make believable ones — for skin,
prefer radius pinching + a little crease, never crease-only joints.**
Subsurf manual: "Weighted edge creases… allows you to change the way the Subdivision Surface
modifier subdivides the geometry to give the edges a smooth or sharp appearance… A higher value
makes the edge 'stronger' and more resistant to the smoothing effect of subdivision surfaces."
[src: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html]
Community trade-off: "Creases tend to produce a sharp, hard edge which tends to look less
realistic (and also tends to require an Edge Split modifier if used with smooth shading), while
supporting geometry tends to give a subtly rounded edge which looks more realistic."
[src: https://blender.stackexchange.com/questions/40773/subdivision-surface-sharp-edges-problem-edge-loops-and-creases-dont-work
*[via search]*]
→ **SYNTHESIS:** on a Skin-modifier hand the skeleton itself has no edges to crease meaningfully;
get joint reads by (a) slightly *larger* radius at the knuckle joint and smaller at the PIP/DIP
(the bone "ball at the joint", Proko), and (b) after applying, adding loop support / small
creases at the palm-side fold lines only. Do not chase cartoon joint creases on skin.

**B5. Metaballs: merging clay-like blobs — right for organic *mass*, wrong for a finger.**
Manual: metas are "fluid *mercurial*, or *clay-like* forms that have a 'rounded' shape… when two
meta objects get close to one another… they 'blend' or 'merge', as water droplets do… Typically
Meta objects are used for special effects or as a basis for modeling… convert it to a mesh for
further modeling or sculpting."
[src: https://docs.blender.org/manual/en/latest/modeling/metas/introduction.html]
This is the mechanism behind v1's MEASURED "chain of pinched blobs — like beads" (10 metaballs,
vision 2/10): merged spheres cannot produce taper steps, nail plates, pads or creases. Keep the
v1 rule; now it has a cited mechanism.

**B6. The nail is modelled geometry — an inset/rotated plate on the dorsum — never paint.**
PM-ratings "Quick Fingernails": select the faces where the nail goes, "extrude into the finger,
size down, then extrude back out of the finger, size up and… rotate it slightly so that the
bottom of the nail goes into the bed of the finger and the top sort of sticks up a little bit";
add a crease on the top edge "which will just make it a bit neater".
"54 models fixed" method: edge loop near the tip, "these four faces will become the fingernail…
press I to inset the faces and create the nail itself. From here, I'll rotate each of the nails
slightly to create the shape of the nail bed"; mark edges sharp if shading goes ugly.
[src: https://youtube.com/watch?v=cKXalWeO8lQ; https://youtube.com/watch?v=3dt0QN53mKs — transcripts
read *[via search]*]
Nail anatomy numbers (file D §4): nail width = 3/5–3/4 of the finger width at that height;
W/L ≈ 0.91–1.04 (near-square, "never as long ovals"); curved in both axes, transverse radius of
curvature 5.2–11.4 mm; sits on the dorsum of the terminal 25–50 % of the distal phalanx.
[src: docs/research/animation-D-anatomy-appeal.md §4, citing Kim KS et al. Arch Plast Surg 2015
https://ncbi.nlm.nih.gov/pmc/articles/PMC4659990 and surgical nail literature]
→ bpy route without edit-mode ops: build the nail as its own tiny curved-plate mesh (a 4-vert
patch lifted off the finger surface, solidify + subsurf) parented to the tip vertex, with a
separate nail material (lower roughness, pinker, no SSS or weak SSS). **SYNTHESIS** of the inset
technique + file-D numbers + the lab's no-add-on constraint.

**B7. Box-modeling alternative (production route): cylinder fingers on a 12–16-face wrist,
linked-duplicated, nail beds inset-then-separated.**
CORE-LOOP hand tutorial: "I create a cylinder… with 16 faces; the wrist… is currently eight faces
but with the subdivision modifier applied it will be doubled to 16… The fingers are also cylinders
but are 12 faces"; nails via "inserting Faces by hitting the I key… I need to construct the nail
bed as well… separating the nail… so that I can create the nail bed".
[src: https://youtube.com/watch?v=5OviLpyET4M — transcript read *[via search]*]
Higher effort than the Skin route; only worth it if the Skin route's palm branch deforms badly.

---

## C. Skin shading: killing the plastic/wax look

**C1. Blender 5.3 has a skin-specific SSS method — use it.**
Principled manual, Subsurface: methods are Christensen-Burley ("less accurate… resolve noise
faster"), Random Walk ("accurate results for thin and curved objects… works best for closed
meshes"), and **Random Walk (Skin)**: "Random walk method optimized for skin rendering. The
radius is automatically adjusted based on the color texture… This tends to retain greater surface
detail and color and matches measured skin more closely."
[src: https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html]
The lab runs Blender 5.3.1, so this method exists there. Set it explicitly in the material
(snippet below); verify the enum identifier at runtime (`input.enum_items`) rather than trusting
a guessed string.

**C2. Subsurface Weight is a blend, typically 0 or 1 — control depth with Radius × Scale; keep the
radius smaller than the finger or the hand turns to glass.**
Manual: "Weight — Blend between diffuse surface and subsurface scattering. Typically should be
zero or one (either fully diffuse or subsurface)." "Radius — Average distance that light scatters
below the surface… specified separately for the RGB channels, to render materials such as skin
where red light scatters deeper." "Scale — Scale applied to the radius." IOR "may be set to a
different value than the global IOR to simulate different layers of skin"; skin anisotropy
"has been measured to have an anisotropy of 0.8".
[src: same Principled manual page]
Nabesaka working values: weight 1; radius = per-channel scatter distance in metres (real human
skin 0.1–0.5 mm; his 8/1.4/0.64 mm "quite high" but good-looking); IOR default 1.4; anisotropy
0.4–0.8.
[src: https://nabesaka.com/blog/skin-shading-in-blender/]
Stackexchange: "Human skin is red when you shine a light through it, so… you will want the red
value to be higher… The radius is essentially the 'depth' of the scattering effect for each light
color (RGB)… You don't want the radius to be larger than the width of your model, as that will
make the entire hand translucent, and look fake."
[src: https://blender.stackexchange.com/questions/99686/is-there-a-way-to-place-a-material-over-other-materials-subdermal-base
*[via search]*]
→ **SYNTHESIS:** for a real-scale finger (width ≈ 0.016 m, v1 §2.5) target effective scatter
radius ≈ 1–4 mm red-dominant, e.g. Radius (1.0, 0.3, 0.15) × Scale 0.002–0.004. Note v1 §3's
"(0.08, 0.03, 0.015)" reads as 8/3/1.5 cm effective — larger than the finger itself; per the SE
rule above that makes the whole digit translucent.

**C3. Roughness must vary; a single value reads plastic; oily zones shinier, dry zones matte.**
Crafts & Kitchen: "Roughness Variation: Skin is not uniformly smooth. Oily areas (forehead,
nose) are shinier, while dry areas (cheeks) are more matte"; "Ignoring Roughness: A single
roughness value for the whole face results in a plastic look"; "Overdoing Subsurface Scattering:
Too much SSS makes skin look waxy or like a glowing jelly. Start with low values and increase
gradually"; waxy fix = "Lower the Subsurface value and adjust the Radius to be more red-dominant…
a lack of shininess variation leads to a uniform, waxy appearance."
[src: https://thecraftsandkitchen.com/how-to-make-realistic-skin-in-blender-pore-detail-skin-shader/]
TechETips starting table *[via search]*: Subsurface Weight 0.2–0.5 (baseline ~0.3–0.4), Radius
1.0/0.2/0.2, Scale 0.1–0.3 human-scale, base roughness 0.45–0.6, pore noise scale 300–800, bump
strength 0.05–0.15, second noise at scale 5–15 modulating roughness.
[src: https://techetips.com/how-to-add-skin-texture-in-blender — page CAPTCHA-gated; numbers read
from search-result content]
→ For the shorts-factory look keep v1's warm base colour and roughness 0.5–0.6 (v1 §4) but add
the noise-driven ±0.05–0.1 roughness variation (v1 §4 already prescribes this for glass/metal —
it applies to skin too).

**C4. Pores and creases are bump/normal detail at two scales, kept low; non-uniform tone breaks
"perfect = artificial".**
Nabesaka: "Bump is usually used for high frequency details such as pores… It's very important not
to overdo the bump… the values for the bump node will generally be quite low"; normal maps carry
"medium sized details like creases and pits, bumps, tendons"; displacement needs a dense mesh.
Adding SSS "softened the bump making it look a lot less harsh. Due to this you may want to
increase the strength".
[src: https://nabesaka.com/blog/skin-shading-in-blender/]
Crafts & Kitchen: "vary the pore size. Pores are larger around the nose and forehead and almost
invisible on the eyelids. Sculpt wrinkles along lines of tension… but keep them subtle." Also:
"Add subtle veins in the SSS or Base Color map, especially on temples, wrists, and chest. Include
temporary blemishes, freckles, or sunspots to break up perfection. Perfect skin often looks
artificial." Procedural-skin-shader tutorial: veins via a distorted (Musgrave → wave/bar) pattern
mixed blue under the skin tone, kept in the subdermal layer.
[src: https://thecraftsandkitchen.com/how-to-make-realistic-skin-in-blender-pore-detail-skin-shader/;
https://youtube.com/watch?v=VTQvg8dqkto — transcript read *[via search]*]
→ bpy: one high-scale (300–800) Noise/Voronoi → Bump (strength 0.05–0.15) for pores; a second
low-scale (5–15) noise → ColorRamp → Roughness for large-scale variation. Two bump layers, both
subtle. For a 20–60 px hand on a 9:16 frame, skip veins; keep one low-contrast noise tint on the
base colour so the skin is not a flat fill. **SYNTHESIS** (scale-dependent judgement).

**C5. Dual-lobe specularity is the cheap "alive" upgrade.**
Nabesaka: duplicate the Principled setup, mix two shaders with a Fresnel (IOR 1.4) + ColorRamp
(stops 0.2→0.9) so both lobes always contribute; lobe roughnesses 0.2 (oily sharp highlight) and
0.5 (soft); "adding clearcoat to the second lobe can give a very convincing sweaty or oily skin
effect."
[src: https://nabesaka.com/blog/skin-shading-in-blender/]
Optional for hero close-ups; at Shorts resolution the single-BSDF + roughness variation (C3) is
enough. **SYNTHESIS** on the resolution call.

**C6. Light the skin to show SSS: rim/back light + big soft sources + AgX.**
Crafts & Kitchen: "A strong rim light behind the subject will make the ears and nose glow,
showcasing the SSS effect. Use large, soft light sources (like area lights with high size
values)… ensure you are using a color-managed workflow with Filmic or AgX view transform."
[src: https://thecraftsandkitchen.com/how-to-make-realistic-skin-in-blender-pore-detail-skin-shader/]
Matches v1 §5 (area lights sized like real sources; AgX already set in v1 §7).

**C7. Nails get their own material, and nails are not skin.**
docs/research/animation-D-anatomy-appeal.md §4 curvature numbers (5–11 mm transverse radius) imply a glossy curved plate; PM-ratings
and the 54-fixes tutorials treat the nail as separate geometry with a crisp edge (crease/sharp
mark). No source gives nail-shader numbers; v1's palette has none either.
→ **SYNTHESIS:** nail material = same Principled BSDF, base colour slightly pinker/lighter than
skin, roughness 0.15–0.3, Subsurface Weight 0 (or ≤0.05), no pore bump. Flag: unverified numbers,
A/B against the skin material in the preview loop.

---

## What makes a CG finger look fake — checklist

Grader vocabulary from the v1 attempt ("silicone probe / detached club — no hand, wrist, nail,
knuckle crease, joint, pore") mapped to causes and fixes:

| # | Fake tell | Cause | Fix (rule) |
|---|---|---|---|
| 1 | Lone digit floating in frame ("detached club") | no wrist/forearm mass crossing the frame edge | A6: extend skeleton 2–3 verts past the wrist off-frame |
| 2 | Uniform-diameter sausage/probe | constant skin radius | A2/A3: taper 20–40 % to tip; knuckle radius > PIP/DIP |
| 3 | Bead/vertebra chain | metaballs | B5: Skin modifier skeleton instead |
| 4 | Sphere ball on the end | no flat terminal plane / pad | A5: small flat-ended pad radius; pad squash on contact |
| 5 | No nail, or nail = paint | nail never modelled | B6: inset/extruded curved plate + own material (C7) |
| 6 | Nail as wide as the finger / long oval | wrong proportions | B6 numbers: 3/5–3/4 finger width, W/L ≈ 0.91–1.04, dorsum of terminal 25–50 % of distal phalanx |
| 7 | Fingers in straight parallel rows | no knuckle arc | A4: arc peaking at middle finger; converge toward middle |
| 8 | Rubberless smooth joint zones | no radius step at joints | B4: knuckle ball radius + palm-side fold support; not crease-only |
| 9 | Waxy / glowing-jelly skin | SSS too strong or radius > finger width | C2: effective radius 1–4 mm, red-dominant; weight 0→1 blend |
| 10 | Plastic skin | single roughness value, no pores | C3/C4: roughness 0.45–0.6 + noise variation; pore bump 0.05–0.15 at scale 300–800 |
| 11 | Flat single-tone fill | no tone variation | C4: low-contrast noise tint; (veins only at close range) |
| 12 | Over-glossy highlight everywhere | roughness too low / no dual lobe | C3/C5: roughness ≥0.45 on skin; oily lobe 0.2 only as a highlight |
| 13 | No contact read on press | pad never deforms | A5 + file D §6: 4–8 % pad flatten anchored at contact (project constant), contact shadow |
| 14 | Wrong scale overall | finger not ≈0.016 m diameter | v1 §2.5 real-world metres; C2 radius tied to that width |

---

## bpy snippets

### S1. Skin-modifier finger anatomy (skeleton, radii, root/loose, pad squash, subsurf)

Real-world scale: finger diameter ≈ 0.016 m (v1 §2.5). Radii below are half-widths in metres;
the taper numbers implement A2/A3. Run headless; data-API only (v1 §2.1).

```python
import bpy, bmesh
from mathutils import Vector

# --- skeleton: wrist -> palm centre -> 4 fingers (MCP/PIP/DIP/tip) + thumb (2 phalanges)
# Coordinates: hand pointing +Y, palm down (-Z is the palm side), metres.
# Halving-method landmarks (A1): knuckles at half wrist->middle-tip; joints at successive halvings.
WRIST   = Vector((0.000, -0.045, 0.000))   # off-frame continuation mass (A6)
FORE    = Vector((0.000, -0.090, 0.000))   # second off-frame vertex
PALM_C  = Vector((0.000, -0.010, 0.000))   # branch vertex -> mark loose (B2)

def finger(mcp, direction, length, r_knuckle, taper_tip=0.62):
    """MCP/PIP/DIP/tip positions along `direction`; radii taper per A2/A3."""
    d = Vector(direction).normalized()
    p1 = mcp + d * (length * 0.42)   # PIP  (proximal longest, A3)
    p2 = mcp + d * (length * 0.72)   # DIP
    p3 = mcp + d * length            # tip
    return [mcp, p1, p2, p3], [r_knuckle, r_knuckle * 0.92, r_knuckle * 0.78,
                              r_knuckle * taper_tip]

R0 = 0.008  # half-width of a ~16 mm finger at the knuckle
fingers = {}
fingers['middle'] = finger(Vector(( 0.000, 0.010, 0.002)), (0, 1, 0), 0.075, R0, 0.60)   # ~20% taper
fingers['index']  = finger(Vector((-0.019, 0.006, 0.002)), (-0.12, 1, 0), 0.068, R0*0.97, 0.60)  # ~40%
fingers['ring']   = finger(Vector(( 0.019, 0.006, 0.001)), ( 0.10, 1, 0), 0.070, R0*0.98, 0.62)
fingers['pinky']  = finger(Vector(( 0.036, 0.000,-0.001)), ( 0.22, 1,-0.05), 0.055, R0*0.88, 0.60)
# thumb: rotated branch, 2 phalanges, nail faces outward (A5)
thumb = [Vector((-0.030,-0.020,0.004)), Vector((-0.048, 0.004,0.006)), Vector((-0.058, 0.024,0.008))]
thumb_r = [R0*1.15, R0*0.95, R0*0.75]

mesh = bpy.data.meshes.new("hand_skeleton")
obj  = bpy.data.objects.new("hand", mesh)
bpy.context.collection.objects.link(obj)

bm = bmesh.new()
V = {}
V['fore']   = bm.verts.new(FORE)
V['wrist']  = bm.verts.new(WRIST)
V['palm']   = bm.verts.new(PALM_C)
bm.edges.new((V['fore'], V['wrist']))
bm.edges.new((V['wrist'], V['palm']))
for name, (pts, radii) in fingers.items():
    prev = V['palm']
    for i, p in enumerate(pts):
        v = bm.verts.new(p)
        bm.edges.new((prev, v))
        prev = v
prev = V['palm']
for i, p in enumerate(thumb):
    v = bm.verts.new(p)
    bm.edges.new((prev, v))
    prev = v
bm.to_mesh(mesh); bm.free()

# --- skin data (B2/B3): Object mode, data layer
skin = obj.modifiers.new(name="Skin", type='SKIN')
skin.use_smooth_shade = True          # B1
sv = mesh.skin_vertices[0].data       # index == vertex index
# vertex order: fore, wrist, palm, then per-finger chains, then thumb chain
sv[0].radius = (0.026, 0.026)         # forearm
sv[1].radius = (0.024, 0.022); sv[1].use_root = True   # one root per set (B2)
sv[2].radius = (0.030, 0.018); sv[2].use_loose = True  # palm branch -> loose stretch (B2)
idx = 3
for name, (pts, radii) in fingers.items():
    for j, r in enumerate(radii):
        sv[idx].radius = (r, r)
        # pad flatten on the palm side at the tip (A5): non-uniform radius,
        # and squash ~6% (file D §6 band 4-8%) when the tip presses a surface:
        if j == 3:
            sv[idx].radius = (r * 1.06, r * 0.90)   # wider + flatter = pressed pad
        idx += 1
for j, r in enumerate(thumb_r):
    sv[idx].radius = (r, r); idx += 1

subsurf = obj.modifiers.new(name="Subsurf", type='SUBSURF')
subsurf.levels = 2; subsurf.render_levels = 2        # B1
```

Notes: (1) `skin_vertices` indices follow vertex creation order — assert `len(sv) == len(mesh.vertices)`.
(2) The nail is **not** part of this skeleton: build it as a separate small curved-plate mesh
(B6/C7) positioned on the dorsum of the tip vertex, or apply Skin+Subsurf and inset the 4 tip
faces. (3) Joint creases/support loops (B4) only make sense after applying the modifiers; on the
live skeleton the radius steps above are the joint read. (4) Deterministic — no random (v1 §2.8).

### S2. Skin material node setup (C1–C4)

```python
def skin_material(name="skin_real"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out  = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (200, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    ins = bsdf.inputs
    ins["Base Color"].default_value = (0.62, 0.38, 0.28, 1.0)   # warm, v1 §4 palette family
    ins["Roughness"].default_value = 0.55                        # C3 band 0.45-0.6

    # --- subsurface (C1/C2): skin-optimised method if present, else Random Walk
    try:
        m = ins["Subsurface Method"]
        ids = [e.identifier for e in m.enum_items]
        for cand in ("RANDOM_WALK_SKIN", "RANDOM_WALK"):        # verify, don't trust the guess
            if cand in ids:
                m.default_value = cand
                break
    except KeyError:
        pass
    ins["Subsurface Weight"].default_value = 0.35               # C3 baseline band 0.2-0.5
    ins["Subsurface Radius"].default_value = (1.0, 0.3, 0.15)   # red-dominant (C2)
    ins["Subsurface Scale"].default_value = 0.003               # effective ~3/0.9/0.45 mm << finger width (C2)

    # --- roughness variation (C3): low-scale noise -> ramp -> +/-0.07 around 0.55
    texco = nt.nodes.new("ShaderNodeTexCoord"); texco.location = (-800, -200)
    n_big = nt.nodes.new("ShaderNodeTexNoise"); n_big.location = (-600, -200)
    n_big.inputs["Scale"].default_value = 9.0                   # techetips band 5-15
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.location = (-400, -200)
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[1].position = 0.65
    mixr = nt.nodes.new("ShaderNodeMix"); mixr.location = (-150, -200)
    mixr.data_type = 'FLOAT'; mixr.inputs["Factor"].default_value = 0.0
    # simpler deterministic route: Map Range from the noise into 0.48..0.62
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-150, -350)
    mr.inputs["To Min"].default_value = 0.48
    mr.inputs["To Max"].default_value = 0.62
    nt.links.new(texco.outputs["Object"], n_big.inputs["Vector"])
    nt.links.new(n_big.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ins["Roughness"])

    # --- pore bump (C4): high-scale noise -> bump, strength kept low
    n_pore = nt.nodes.new("ShaderNodeTexNoise"); n_pore.location = (-600, -600)
    n_pore.inputs["Scale"].default_value = 450.0                # band 300-800
    n_pore.inputs["Detail"].default_value = 6.0
    bump = nt.nodes.new("ShaderNodeBump"); bump.location = (-300, -600)
    bump.inputs["Strength"].default_value = 0.10                # band 0.05-0.15
    bump.inputs["Distance"].default_value = 0.0004
    nt.links.new(texco.outputs["Object"], n_pore.inputs["Vector"])
    nt.links.new(n_pore.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], ins["Normal"])

    # --- tone variation so the fill is not flat (C4)
    n_tint = nt.nodes.new("ShaderNodeTexNoise"); n_tint.location = (-600, 200)
    n_tint.inputs["Scale"].default_value = 14.0
    mixc = nt.nodes.new("ShaderNodeMix"); mixc.location = (-300, 200)
    mixc.data_type = 'RGBA'; mixc.blend_type = 'MULTIPLY'
    mixc.inputs["Factor"].default_value = 0.06
    mixc.inputs[7].default_value = (0.62, 0.38, 0.28, 1.0)      # A: base colour
    # B input gets the noise-through-ramp; keep it subtle
    nt.links.new(texco.outputs["Object"], n_tint.inputs["Vector"])
    nt.links.new(n_tint.outputs["Fac"], mixc.inputs[9])
    nt.links.new(mixc.outputs[2], ins["Base Color"])
    return mat
```

Notes: socket names/indices above follow the Blender 4.x/5.x Principled BSDF; the Mix node's
data-dependent socket indices (`inputs[7]`, `inputs[9]`, `outputs[2]`) are the fragile part —
resolve them by name/identifier in the script or drop the tint layer (C4 says it is optional at
Shorts resolution). Set `Subsurface Method` **before** Weight; with Random Walk (Skin) the radius
is auto-adjusted from the colour texture (C1), so re-check Scale after switching methods.

---

## Ready-made hand assets (licence + URL)

| Asset | Licence | Format | URL | Note |
|---|---|---|---|---|
| Blender Studio **Human Base Meshes** v1.4.1 | **CC0** (49 MB zip; "commercial OK, credit not required") | .blend asset bundle | https://www.blender.org/download/demo-files/ (direct zip: https://www.blender.org/download/demo/asset-bundles/human-base-meshes/human-base-meshes-bundle-v1.4.1.zip) | 17 meshes incl. **individual hands**, "closed volumes with clean quad topology", UV maps + UDIM, multires detail [src: https://www.cgchannel.com/2023/06/download-blender-studios-free-human-base-meshes/; licence card verified https://tmhsdigital.github.io/Free-Game-Dev-Assets/entry/blender-human-base-meshes] |
| Innerscene **posable anatomical right hand** (from MakeHuman/MPFB CC0 base) | **CC0** | GLB (+ importable) | https://www.innerscene.com/tools/library/3d-parts/posable-anatomical-right-hand-f6098b4f | 16 named bones, skin weights preserved, real-world scale in metres [src: page loaded 2026-12-17] |
| BlendSwap **"Accurate Hand Rigg"** | **CC0** | .blend (Blender 3.0+) | https://blendswap.com/blend/31577 | "helper bones that fill in for muscle and tendons so everything bends sharp or squishes where it needs to" [src: page loaded 2026-12-17] |
| BlendSwap **"Low Poly Hand (Rigged)"** | **CC0** | .blend | https://blendswap.com/blend/2429 | low-poly FPS-style hand *[via search]* |
| Grab3D **hand skeleton** | **CC0** | GLB/FBX/BLEND/USDZ/OBJ | https://grab3d.com/models/anatomy/hand-skeleton | anatomy reference, 421k tris high-detail *[via search]* |
| MakeHuman (software) | assets CC0 via MakeHuman/MPFB (per Innerscene above); software GPL | — | https://www.makehumancommunity.org/ | source of the Innerscene hand base |

**Lab constraint:** the containment contract (v1 §0 / skill "Blender lab") allows no file/network
access outside the lab dir and the pilot verdict already flagged "a real hand mesh asset (a
download → needs the owner's yes)". So: the CC0 Human Base Meshes hand is the recommended
production route **once the owner approves one download**; until then the S1 skeleton is the
in-lab route.

---

## Source list (all loaded 2026-12-17)

- Blender manual — Skin Modifier: https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/skin.html
- Blender manual — Skin Resize: https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/transform/skin_resize.html
- Blender manual — Subdivision Surface (creases/edge loops): https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html
- Blender manual — Metaball introduction: https://docs.blender.org/manual/en/latest/modeling/metas/introduction.html
- Blender manual — Principled BSDF (Subsurface): https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html
- Blender API — MeshSkinVertex: https://docs.blender.org/api/current/bpy.types.MeshSkinVertex.html
- Blender API — SkinModifier: https://docs.blender.org/api/current/bpy.types.SkinModifier.html
- Proko — How to Draw Hand Bones: https://www.proko.com/course-lesson/how-to-draw-hand-bones-anatomy-for-artists
- How-to-Art — How to Draw Hands: https://www.how-to-art.com/en/draw-people/how-to-draw-hands
- Clip Studio TIPS #11101 (zuzuame) — hand structure/rotation/spread: https://tips.clip-studio.com/en-us/articles/11101
- Pikes — in-hand product photography prompt library (framing/crops): https://pikes.ai/resources/prompts/in-hand-product-photography
- Nabesaka — Skin Shading in Blender: https://nabesaka.com/blog/skin-shading-in-blender/
- The Crafts and Kitchen — realistic skin / pore detail shader: https://thecraftsandkitchen.com/how-to-make-realistic-skin-in-blender-pore-detail-skin-shader
- CGChannel — Blender Studio Human Base Meshes (CC0): https://www.cgchannel.com/2023/06/download-blender-studios-free-human-base-meshes/
- TMHS digital asset card — Human Base Meshes licence verification: https://tmhsdigital.github.io/Free-Game-Dev-Assets/entry/blender-human-base-meshes
- Innerscene — posable anatomical right hand (CC0): https://www.innerscene.com/tools/library/3d-parts/posable-anatomical-right-hand-f6098b4f
- BlendSwap — Accurate Hand Rigg (CC0): https://blendswap.com/blend/31577
- Project files read: docs/BLENDER-LLM-GUIDELINES.md (v1), docs/research/animation-D-anatomy-appeal.md
- *[via search]* (content returned by web_search, pages not fully extracted): blenderartists.org/t/600138 (Mark Loose hand technique), stackexchange 1592 / 169721 / 40773 / 99686 / 260727, youtube transcripts cKXalWeO8lQ / 3dt0QN53mKs / 5OviLpyET4M / VTQvg8dqkto / XywV6TjTpXE, techetips.com (CAPTCHA-gated), grab3d.com, blendswap.com/blend/2429
