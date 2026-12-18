# Blender hard-surface / product modeling — sourced rules for an LLM writing `bpy` (Lane A)

Researched 2026-12-17 (access date for every source below). Companion to
`docs/BLENDER-LLM-GUIDELINES.md` (v1). This file **adds to** v1, it does not repeat it:
v1 already covers "bevel every hard edge", "modifiers not loops", "real-world metres",
"bevel width 1–4 % of object size". Lane A deepens the hard-surface/product lane with
sourced detail on bevels, topology, normals, subsurf, booleans and the product cues that
stop a slab reading as a "generic chunky tablet" (v1 pilot verdict, MEASURED).

**⚠ v1 rule 7 is stale for our build (Blender 5.3.1).** v1 says
"`shade_smooth` + `use_auto_smooth`/weighted normals". `use_auto_smooth` and
`auto_smooth_angle` were **removed in Blender 4.1**
[4.1 Python API release notes](https://developer.blender.org/docs/release_notes/4.1/python_api):
"`use_auto_smooth` is removed. Face corner normals are now used automatically if there
are mixed smooth vs. not smooth tags." On 5.x use the Smooth-by-Angle modifier/operator
or the `sharp_edge` attribute (rule 9, snippets below).

Every rule carries a source URL actually loaded on 2026-12-17 plus a short quote or
paraphrase. My own synthesis is tagged **SYNTHESIS**.

---

## 1. Numbered actionable rules

**1. Bevel every visible hard edge; the radius comes from the manufacturing process, not taste.**
"No manufactured edge is perfectly sharp. Molding, machining and finishing all leave a
small radius, and that radius catches a thin line of light that tells the eye where one
surface ends. Without it, edges read as CG immediately." —
https://3dmodelingservice.com/product-rendering-tips-for-photorealism (tip 2).
Match the process: "Molded plastic usually has soft, generous radii; machined aluminum
has small, crisp chamfers" (same source). Numbers: "think around 0.25–0.5 mm on moulded
plastic and about 0.1 mm on crisp metal edges. Treat these as starting points, not
specifications." — https://lemanoosh.com/why-product-renders-look-fake. A practitioner
goes further: "Even if the edge should be sharp, I add a tiny fillet (0.1mm or less) to
make sure the light catches it" — https://reddit.com/r/IndustrialDesign/comments/1csm24m/
(accessed via search-result snippet; direct fetch 403). Blender's own docs agree:
"Slight rounding on edges helps to capture specular highlights that you would also see
in the real world." — https://docs.blender.org/manual/en/latest/render/shader_nodes/input/bevel.html

**2. Set the Bevel modifier's `limit_method='ANGLE'` — never leave products beveled wholesale.**
API: `limit_method` defaults to `'ANGLE'`; enum `NONE` / `ANGLE` / `WEIGHT` —
https://docs.blender.org/api/current/bpy.types.BevelModifier.html. Manual definition:
"None: No limit, all edges will be beveled. Angle: Only bevels edges whose angle of
adjacent face normals plus the defined _Angle_ is less than 180 degrees. Intended to
allow you to bevel only the sharp edges of an object without affecting its smooth
surfaces." — https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html.
Default `angle_limit` is 0.523599 rad = 30° (API page). Practitioner rule for cuts:
"Set its limit method to **Angle** so it only bevels sharp edges." —
https://topologytips.blog/blender/how-to-use-booleans-in-blender-without-wrecking

**3. Size bevel width as a fraction of the object; keep `use_clamp_overlap=True`.**
API default `width` is **0.1 Blender units** — enormous for a 0.15 m phone
(https://docs.blender.org/api/current/bpy.types.BevelModifier.html). Manual: "Clamp
Overlap limits the width of each beveled edge so that edges cannot cause overlapping
intersections with other geometry." (bevel manual URL as in rule 2). Practitioner
heuristic: "The automatic width is about 1% of the largest dimension and can be
excessive for thin parts." and the failure signature "Bevel vanishes near a notch →
locate the shortest neighboring edge and the clamp-overlap limit." —
https://raw.githubusercontent.com/EL4CTEO/blender-skills/main/skills/blender-hardsurface-modeling/SKILL.md
(v1 rule 3 already says 1–4 % of object size; consistent).

**4. Choose `segments` (and `profile`) deliberately; 1 segment looks faceted.**
API: "segments … Number of segments for round edges/verts (in [1, 1000], default 1)";
"profile … The profile shape (0.5 = round)" (BevelModifier API URL). Manual: "Segments —
the number of edge loops added along the bevel's face"; superellipse shape "has no
effect if _Segments_ is less than 2" (bevel manual URL). For close-ups, pick segments
from projected size, not vibes: "For a projected radius `r` pixels, radial error is
`r × (1 − cos(π/n))` for an inscribed n-gon. Use that error at delivery size to choose
the segment count." — EL4CTEO skill (URL in rule 3).

**5. Use `harden_normals=True` on bevels over smooth-shaded meshes.**
Manual: "Harden Normals — when enabled, the per-vertex face normals of the bevel faces
are adjusted to match the surrounding faces … This will keep the surrounding faces flat
(if they were before), with the bevel faces shading smoothly into them. For this effect
to work, a mesh must have a custom split normals attribute. As a convenience, a
`custom_normal` attribute will be created if one does not already exist." (bevel manual
URL). It also "heads off the black-patch shading artifacts that bevelled subsurf edges
can otherwise show" — https://blendertutoring.com/blog/blender-subdivision-support-loops.
API: `harden_normals` defaults to False (BevelModifier API URL).

**6. Control corner miters and seam/sharp propagation on box-like products.**
API: `miter_outer` "Pattern to use for outside of miters (default `'MITER_SHARP'`)" with
`MITER_SHARP` / `MITER_PATCH` ("squared-off patch") / `MITER_ARC` options (BevelModifier
API URL). Manual: "Loop Slide — if there are unbeveled edges along with beveled edges
into a vertex, the bevel tries to slide along those edges when possible. Turning the
option off can lead to more even bevel widths." Also `mark_seam` (default False) and
`mark_sharp` — "Sharp — similar to Mark Seams, but for sharp edges" (bevel manual URL;
`mark_sharp` default False per API). For a phone-slab corner stack, default miters are
usually right; only change them when corners pinch (**SYNTHESIS** from these definitions).

**7. Stack order for product cuts: Boolean → Bevel (angle-limited) → Subsurf → Weighted
Normal (bottom) → Smooth by Angle.**
"Put the Bevel modifier **below** the Boolean in the stack, so it bevels the edges the
boolean creates." and "Add the Weighted Normal modifier **below** the Boolean (and any
Bevel). It biases shading toward large faces, which often cleans up hard-surface boolean
shading dramatically. Combine it with smooth shading." and "Use Shade Auto Smooth /
Smooth by Angle so sharp edges stay sharp while curved areas are smooth." —
https://topologytips.blog/blender/how-to-use-booleans-in-blender-without-wrecking
("below" = later in evaluation order). Order trap: "Shade Smooth … will also remove any
Smooth By Angle Modifiers" —
https://docs.blender.org/manual/en/latest/scene_layout/object/editing/shading.html — so
tag smooth first, apply smooth-by-angle last (**SYNTHESIS** of these two quotes).

**8. Weighted Normal: `mode='FACE_AREA'`, `keep_sharp=True`, `weight=50` (neutral).**
API defaults: `mode` default `'FACE_AREA'`; `keep_sharp` default False (set it True to
protect marked edges); `weight` "50 is neutral … (in [1, 100], default 50)";
`use_face_influence` default False —
https://docs.blender.org/api/current/bpy.types.WeightedNormalModifier.html. Manual:
"Face Area — weight according to the area of the face that the normal originates. A
larger area means that the normal from that face will get a higher weight in final
result." and "Keep Sharp — preserve Sharp edges, though smoothing will still happen if
there are multiple faces between any two Sharp edges." and "Face Influence — use face
weights … as assigned by the Set Strength tool or by the _Set Strength_ mode of a Bevel
modifier" (pairs with Bevel `face_strength_mode`, default `'FSTR_NONE'`) —
https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/weighted_normal.html
and BevelModifier API URL.

**9. On Blender 4.1+/5.x, smooth-by-angle replaced `use_auto_smooth`.**
Release notes: "`use_auto_smooth` is removed … `auto_smooth_angle` is removed. Replaced
by a modifier (or operator) controlling the `\"sharp_edge\"` attribute." and
"`create_normals_split`, `calc_normals_split`, and `free_normals_split` are removed, and
are replaced by the simpler `Mesh.corner_normals` collection property." —
https://developer.blender.org/docs/release_notes/4.1/python_api. Community hit the same
wall: "AttributeError: 'Mesh' object has no attribute 'use_auto_smooth'" —
https://blender.stackexchange.com/questions/316696/attributeerror-mesh-object-has-no-attribute-use-auto-smooth/319224
(accepted answer adds a 'Smooth by Angle' node-group modifier via
`bpy.ops.object.modifier_add_node_group(asset_library_type='ESSENTIALS', …)`).
Verified-on-5.2.1 reference: "Auto Smooth is gone (4.1): use `object.shade_auto_smooth`
(Smooth by Angle modifier) or `shade_smooth_by_angle`; normals from `mesh.corner_normals`"
and "custom normals are always used when present (so Weighted Normal/Normal Edit no
longer need Auto Smooth)" —
https://github.com/NeroJ7/Scenario-Agent-Skills/blob/main/skills/dcc/blender/scenario-blender-expert/references/blender-5.2-deltas.md.
Smooth-by-Angle options: "Angle — maximum angle between face normals that will be
considered as smooth. Ignore Sharpness — smooth all edges, even if they have been marked
as Sharp." —
https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/smooth_by_angle.html.

**10. Creases and bevel weights are generic attributes since 4.0 — `MeshEdge.crease` is gone.**
Release notes: "Vertex and edge crease have been moved to generic attributes as well,
with the names `crease_vert` and `crease_edge`. The `MeshEdge.crease` property has been
removed. … New functions `{vertex/edge}_creases_ensure` and `{vertex/edge}_creases_remove`
create and remove the attributes with the proper domain and type." —
https://developer.blender.org/docs/release_notes/4.0/python_api. Verified-absent list on
5.2.1: "`bevel_weight_edge`, `bevel_weight_vert`, `crease_edge`, `crease_vert`;
`MeshEdge.bevel_weight`/`crease` removed; `mesh.edge_creases_ensure()`" (5.2-deltas URL
in rule 9). Subsurf honours them by default: `use_creases` "default True" —
https://docs.blender.org/api/current/bpy.types.SubsurfModifier.html. Selective bevel
pattern (`limit_method='WEIGHT'` + `bevel_weight_edge` attribute) — EL4CTEO skill URL
in rule 3.

**11. Support loops decide edge sharpness under SubD: proximity is the whole craft.**
"The rule is simple and worth memorising: **the closer the loop sits to an edge, the
sharper that edge stays.** Far loop, soft edge. Tight loop, crisp edge." and "A bevel
_is_ a pair of support loops" (blendertutoring URL in rule 5). Spacing effects: "Loop
far from the edge: soft, rounded corner … Loop very close: almost sharp. Placing it too
close can cause shading pinches, especially at low subdivision levels." and "Loops added
to the top rim of a cylinder keep the rim flat while the sides stay round. Without them,
the whole cylinder balloons into a pill shape." —
https://topologytips.blog/blender/the-subdivision-surface-modifier-in-blender-support-loops/.
Manual: without additional loops "the shape is almost unrecognizable as a cube. A mesh
with deliberate topology has good placement of edge loops, which allow the placement of
more loops (or their removal) to control the sharpness/smoothness of the resultant
mesh." —
https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html.
Practitioner: "I add supporting edge loops near all sharp corners to maintain their
definition when subdivided." — https://tripo3d.ai/blog/explore/how-to-make-a-smartphone-3d-model

**12. Under SubD, keep visible surfaces quad-dominant; n-gons only flat and looped.**
Accepted answer: "NGons should never be present in a final model … **When NGons are
okay:** on completely flat surfaces … **When NGons are not okay:** … on a model with
SubD (unless that area is completely flat, and surrounded by a quad-loop)." —
https://blender.stackexchange.com/questions/175657/what-are-good-practices-for-meshes.
Comment on a subdivided-extrude thread: "The short answer is subdivision surface doesn't
like N Gons. Try to work only with quads, and try to preserve mesh density along the
mesh." —
https://blender.stackexchange.com/questions/210990/are-there-good-techniques-for-creating-high-poly-regions-within-lower-poly-meshe.
Smartphone guide: "I clean up all geometry to ensure it consists primarily of quads … I
eliminate triangles and n-gons from visible surfaces, as they cause shading artifacts
and complicate subdivision." (tripo3d URL in rule 11). Why: "Quads subdivide best. Every
quad becomes four quads with predictable smoothing. Triangles become three quads with a
pole in the middle." (topologytips support-loops URL in rule 11).

**13. Boolean hygiene: EXACT by default, MANIFOLD for clean closed operands, then bevel
the cut and clean shading.**
Manual: "Float: uses a simple solver which offers good performance but lacks support for
overlapping geometry. Exact: uses a complex solver which offers the best results and has
full support for overlapping geometry, but is much slower. Manifold: uses a solver that
is usually fastest but only works on Manifold meshes." —
https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/booleans.html.
Enum on 5.x: "'FLOAT' (old 'FAST', renamed 5.0), 'EXACT', 'MANIFOLD' (4.5, fast and
robust but needs manifold input)" [verified in 5.2.1] (5.2-deltas URL in rule 9). API:
`solver` default `'EXACT'`; `use_hole_tolerant` "better results when there are holes
(slower)"; `use_self` "allow self-intersection in operands (default False)" —
https://docs.blender.org/api/current/bpy.types.BooleanModifier.html. Failure table:
"Cut disappears or leaves slivers → intersect the surface decisively, avoid tangent
faces and verify winding. Try `EXACT`. Use `MANIFOLD` on closed manifold operands.
`FLOAT` is sensitive to coplanar faces." (EL4CTEO skill URL in rule 3). After the cut:
"Add a small Bevel after the Boolean. A bevel on the cut edge, usually limited by angle,
catches light and helps shading transition." and "Add supporting geometry around the cut
so the new faces aren't stretched across the whole surface." (topologytips boolean URL
in rule 7).

**14. Model at true scale in metres and verify against a spec.**
"Renderers simulate light physically, so size changes the result. Light falloff, shadow
softness, depth of field and texture scale all depend on the model being the size of the
real object. A 30 cm bottle modeled at 30 m will blur, shade and texture wrongly even
when every setting looks right." and "set the scene units before importing, then measure
three overall dimensions against the spec sheet or the CAD file." — 3dmodelingservice
URL in rule 1 (tip 1). Also lemanoosh cause 3: "wrong real-world scale, which throws off
light, depth of field and textures" (lemanoosh URL in rule 1). References: blueprints
"are invaluable for nailing exact proportions" (tripo3d URL in rule 11). **SYNTHESIS:**
v1's phone slab is 0.72 × 1.34 × 0.055 m — 10× a real phone (≈ 0.078 × 0.163 × 0.008 m,
iPhone-17-class). That is fine **only if the whole scene is consistently 10×**: light
sizes, DoF, texture scale and bevel widths must scale with it, or the shot reads as a
miniature/toy (lemanoosh diagnostic table: "Product looks like a toy or a miniature |
scene scale / DoF / texture scale").

**15. Give products their "real phone" cues: recessed screen, real gaps, camera bump.**
Smartphone guide: "Screen Bezel: I inset the screen face and extrude it inward slightly
to create the recess for the glass. I model these as separate, connected elements rather
than floating geometry." and "Buttons & Ports: I use boolean operations for clean
cutouts (e.g., for the charging port, speakers), followed by manual cleanup of the
resulting topology." (tripo3d URL in rule 11). Photorealism guide: "realism comes from
small, expected details: parting lines on plastic, a slight gap between a lid and a
body … Keep panel gaps and button gaps as real gaps, not painted lines, so they cast
tiny shadows." (3dmodelingservice URL in rule 1, tip 3). Hard-surface skill: "Seat each
control on a collar with a visible gap, give openings a rim and a recessed interior, and
let a real edge catch the light at material transitions." (EL4CTEO URL in rule 3). The
camera module is the hard part: "the camera bump … is probably the most complicated part
of modeling the iPhone since it does have a lot of intricate details" —
https://skillshare.com/en/classes/blender-hard-surface-modeling-build-and-render-the-iphone-17/1323380564
(transcript). Even corner radius is a contested spec value (iPhone X display: "40 pt"
vs "44 pt" claims — https://kylebashour.com/posts/finding-the-real-iphone-x-corner-radius.html):
measure from references, don't guess (**SYNTHESIS**).

**16. Shading discipline: smooth faces + angle-controlled sharp edges; flat shading only
for boxy machined parts whose edges are bevelled.**
Manual: "Shade Smooth … sets an entire object as smooth or faceted … this operator will
also remove any Smooth By Angle Modifiers." (shading manual URL in rule 7). Practitioner:
"use Shade Auto Smooth / Smooth by Angle so sharp edges stay sharp while curved areas are
smooth" (topologytips boolean URL in rule 7). Verified 5.x operator set:
`bpy.ops.object.shade_auto_smooth(angle=…)` adds the 'Smooth by Angle' NODES modifier
(pinned last); `bpy.ops.object.shade_smooth_by_angle(angle=…, keep_sharp_edges=True)`
writes the `sharp_edge` attribute; `bpy.ops.mesh.set_sharpness_by_angle()` is the
edit-mode version (5.2-deltas URL in rule 9). v1 rule 7's "flat shading for boxy machined
parts" stays valid; only its `use_auto_smooth` mechanism is stale (header note).

**17. Bevel shader node ≠ bevel geometry: node costs ~20 % and breaks at silhouettes.**
Manual: "Note that this is a very expensive shader, and may slow down renders by 20 %
even if there is a lot of other complexity in the scene. For that reason, we suggest to
mainly use this for baking or still frame renders where render time is not as much of an
issue. The Bevel Modifier is a faster option when it works, but sometimes fails on
complex or messy geometry." (bevel-node manual URL in rule 1). Photorealism guide: "For
distant shots a renderer's bevel or round-corner shader is enough. For hero close-ups,
model real fillets in the geometry, because shader bevels can break down at the
silhouette." (3dmodelingservice URL in rule 1, tip 2). Our lab renders stills at 64
samples on a 5090 (v1 §7), so the node is affordable — but for the product hero shots
the geometry bevel is the right tool (**SYNTHESIS**).

**18. Run the symptom→cause QC table before calling a render done.**
Diagnostic table: "Edges look like paper or razor blades | no bevels, so edges catch no
highlight"; "Product seems to hover above the floor | missing contact shadow or a small
gap under the model"; "Surfaces look like new toys | perfectly uniform roughness, no
micro detail"; "Product looks huge or tiny | model not in real units, extreme lens or
depth of field at the wrong scale" (3dmodelingservice URL in rule 1). Lemanoosh's eight
causes of fake product renders: edges with no fillet; studio-less lighting; wrong scale;
uniformly clean materials; wrong texture scale/direction; "a camera no photographer
would use"; staging that breaks physics; tone mapping (lemanoosh URL in rule 1). Reddit
on sterile product shots: "try adding a HDRI (to make the lighting look less bland) …
and you should also bevel the corners of the object to make it look more like the actual
lancet" — https://reddit.com/r/blender/comments/1c5ot9f/ (accessed via search-result
snippet; direct fetch 403). Pair with v1 §8's loop: render a cheap preview, inspect, fix.

---

## 2. Top 8 mistakes LLM-written `bpy` scripts make (hard-surface lane)

1. **Calling removed API.** `mesh.use_auto_smooth`, `mesh.auto_smooth_angle`,
   `MeshEdge.crease`, `MeshEdge.bevel_weight` all raise `AttributeError` on 4.1+/5.x.
   Fix: `sharp_edge` / `crease_edge` / `bevel_weight_edge` attributes and the
   `shade_auto_smooth` / `shade_smooth_by_angle` operators
   [4.1 + 4.0 release notes; SE 316696; 5.2-deltas — URLs in rules 9, 10].
2. **Leaving the Bevel modifier at defaults.** Default `width=0.1` BU melts a 0.15 m
   phone; default `segments=1` is faceted; `limit_method='NONE'` bevels smooth surfaces
   too; clamp overlap off → self-intersecting spikes
   [BevelModifier API + bevel manual — rules 2, 3, 4].
3. **Subsurf without support topology.** A bare cube under SubD becomes a ball — "the
   shape is almost unrecognizable as a cube"; raising levels does not sharpen edges, only
   loop proximity does [subsurf manual; topologytips; blendertutoring — rules 11, 12].
4. **N-gons under SubD** (from `from_pydata` faces > 4, uncapped boolean cuts): fan
   artifacts, shading pinches, "smudged or dented" surfaces [SE 175657; SE 210990;
   trip3d — rule 12].
5. **Shade-smooth everything with no angle control — or shade-flat a curved product.**
   Smooth-without-sharp-edges bleeds bevels into flat faces; and remember `shade_smooth`
   *removes* Smooth-by-Angle modifiers, so re-apply after [shading manual; topologytips —
   rules 7, 16].
6. **Wrong modifier-stack order.** Weighted Normal above the Bevel/Boolean does not see
   their edges; Smooth-by-Angle applied before a Boolean leaves the new cut edges
   unmarked; applying modifiers too early destroys the live stack
   [topologytips boolean; shading manual — rule 7].
7. **Boolean hygiene skipped.** FLOAT solver on overlapping/coplanar geometry,
   non-manifold operands, no bevel after the cut, no supporting geometry around it →
   slivers, vanishing cuts, "paper" cut edges
   [boolean manual; BooleanModifier API; topologytips; EL4CTEO — rule 13].
8. **Scale/proportion and missing product cues.** Arbitrary scale breaks light falloff,
   DoF and texture scale; bevel width not tied to object size; a slab with no recessed
   screen, no real button/port gaps, no camera bump, no parting lines reads as a "generic
   chunky tablet" — exactly the v1 pilot verdict (MEASURED)
   [3dmodelingservice tips 1–3; lemanoosh; trip3d; v1 §9 — rules 14, 15, 18].

---

## 3. Copy-paste `bpy` snippets — valid for Blender 5.x

Written against the documented 5.x API (`docs.blender.org/api/current`, i.e. 5.x) and the
5.2.1-verified operator reference (5.2-deltas URL in rule 9). The rig runs 5.3.1; smoke
test each helper once on the lab box before trusting it in a batch
(**SYNTHESIS** caveat — no Blender binary on this Mac to execute against).

```python
# Blender 5.x hard-surface helpers. Headless-safe: -b --factory-startup.
import bpy, bmesh, math

def _activate(obj):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

# --- BEVEL ----------------------------------------------------------------
# Sources: BevelModifier API + bevel manual (rules 2-6); clamp/width heuristics
# (rule 3); harden_normals (rule 5).
def add_bevel(obj, width=0.002, segments=3, angle_deg=30.0,
              clamp_overlap=True, harden_normals=True):
    m = obj.modifiers.new(name="Bevel", type='BEVEL')
    m.width = width                        # BU == metres in our scenes; keep ~1-4% of object size
    m.segments = segments                  # default 1 = faceted; 2-4 for product shots
    m.limit_method = 'ANGLE'               # bevel only sharp edges (default is already 'ANGLE')
    m.angle_limit = math.radians(angle_deg)
    m.use_clamp_overlap = clamp_overlap    # stop width before self-intersection
    m.harden_normals = harden_normals      # bevel shades smoothly into flat faces
    m.profile = 0.5                        # 0.5 = round profile
    return m

# --- SUBSURF + CREASES ------------------------------------------------------
# Sources: SubsurfModifier API (rules 10, 11); 4.0 release notes (attributes).
def add_subsurf(obj, viewport_levels=2, render_levels=2):
    m = obj.modifiers.new(name="Subdivision", type='SUBSURF')
    m.levels = viewport_levels             # default 1
    m.render_levels = render_levels        # default 2; keep >= viewport
    m.subdivision_type = 'CATMULL_CLARK'   # default
    m.use_creases = True                   # default True; honours crease_edge attribute
    m.use_limit_surface = True             # default True; smoothest limit surface
    return m

def set_edge_attr(obj, attr_name, domain_type, predicate, value):
    """Write a generic mesh attribute (4.0+) for edges matching predicate(e).
    attr_name e.g. 'crease_edge' (FLOAT 0..1) or 'bevel_weight_edge' (FLOAT)."""
    me = obj.data
    attr = me.attributes.get(attr_name) or me.attributes.new(attr_name, domain_type, 'EDGE')
    for i in range(len(me.edges)):
        if predicate(me.edges[i]):
            attr.data[i].value = value

# Usage: hold edges sharp under SubD without extra geometry (rule 10, 11).
# set_edge_attr(obj, "crease_edge", 'FLOAT',
#               lambda e: abs(e.verts[0].co.z) > 0.003, 1.0)
# Or selective bevel: bevel modifier limit_method='WEIGHT' + 'bevel_weight_edge' (EL4CTEO).

# --- WEIGHTED NORMAL ---------------------------------------------------------
# Sources: WeightedNormalModifier API + weighted-normal manual (rule 8);
# stack position (rule 7).
def add_weighted_normals(obj, mode='FACE_AREA', keep_sharp=True, weight=50.0):
    m = obj.modifiers.new(name="WeightedNormal", type='WEIGHTED_NORMAL')
    m.mode = mode              # 'FACE_AREA' (default) biases shading toward big faces
    m.keep_sharp = keep_sharp  # default False -> set True to protect sharp edges
    m.weight = weight          # 50 = neutral
    return m

# --- SMOOTH BY ANGLE (replaces use_auto_smooth, removed in 4.1) --------------
# Sources: 4.1 release notes (rule 9); 5.2-deltas verified operators;
# smooth-by-angle manual; shading manual (rule 16).
def shade_smooth_by_angle(obj, angle_deg=30.0):
    _activate(obj)
    bpy.ops.object.shade_smooth()   # tags faces smooth; REMOVES Smooth-by-Angle modifiers
    bpy.ops.object.shade_auto_smooth(angle=math.radians(angle_deg))
    # -> adds 'Smooth by Angle' NODES modifier, pinned last (5.2.1-verified behaviour)

# Pure data-API alternative (no operators), for scripts that avoid bpy.ops:
def mark_sharp_by_angle_data(obj, angle_deg=30.0):
    me = obj.data
    me.shade_smooth()                       # data-API equivalent of the operator
    bm = bmesh.new(); bm.from_mesh(me)
    thr = math.radians(angle_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            # SYNTHESIS: verify the angle convention on your build; ops path above is
            # the 5.2.1-verified one. smooth=False => 'sharp_edge' attribute True.
            e.smooth = e.calc_face_angle() < thr
        else:
            e.smooth = False
    bm.to_mesh(me); bm.free(); me.update()

# --- BOOLEAN (cut hygiene) ---------------------------------------------------
# Sources: boolean manual + BooleanModifier API + 5.2-deltas (rule 13).
def add_boolean_difference(target, cutter, solver='EXACT'):
    m = target.modifiers.new(name="BoolCut", type='BOOLEAN')
    m.operation = 'DIFFERENCE'
    m.object = cutter
    m.solver = solver            # 'FLOAT' | 'EXACT' (default) | 'MANIFOLD' (4.5+, needs manifold input)
    m.use_hole_tolerant = False  # True only for meshes with holes (slower)
    m.use_self = False           # True only if operands self-intersect
    return m
# After the cut: Bevel (limit ANGLE) BELOW it in the stack, then Weighted Normal
# at the bottom, then Smooth by Angle (rule 7).

# --- ASSEMBLY: phone-class slab (rules 1-5, 7, 14, 15) -----------------------
def build_phone_slab(w=0.0715, h=0.1467, t=0.0079):
    """iPhone-17-class proportions in metres (v1's slab is a consistent 10x of these;
    see rule 14 SYNTHESIS note). Widths below are ~2% of the long side = v1's 1-4% band."""
    me = bpy.data.meshes.new("phone_slab")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w; v.co.y *= h; v.co.z *= t
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new("phone_slab", me)
    bpy.context.collection.objects.link(obj)
    # screen recess BEFORE modifiers: inset the top face and sink it (trip3d cue, rule 15)
    bm = bmesh.new(); bm.from_mesh(me)
    top = [f for f in bm.faces if f.normal.z > 0.99]
    res = bmesh.ops.inset_individual(bm, faces=top, thickness=0.004, depth=0.0)
    bmesh.ops.translate(bm, verts=list({v for f in res["faces"] for v in f.verts}),
                        vec=(0.0, 0.0, -0.0004))
    bm.to_mesh(me); bm.free()
    add_bevel(obj, width=0.0016, segments=4, angle_deg=30.0, harden_normals=True)
    add_weighted_normals(obj)            # stack AFTER the bevel
    shade_smooth_by_angle(obj, 30.0)     # last: smooth faces, bevelled edges stay crisp
    return obj
```

---

## 4. Sources (title — URL — accessed 2026-12-17)

Official Blender (loaded in full):
- Bevel Modifier — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/bevel.html
- Subdivision Surface Modifier — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html
- Weighted Normal Modifier — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/weighted_normal.html
- Smooth By Angle Modifier — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/modeling/modifiers/normals/smooth_by_angle.html
- Boolean Modifier — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/booleans.html
- Shading (Shade Smooth / Shade Auto Smooth) — Blender 5.3 manual — https://docs.blender.org/manual/en/latest/scene_layout/object/editing/shading.html
- Bevel shader node — Blender manual — https://docs.blender.org/manual/en/latest/render/shader_nodes/input/bevel.html
- bpy.types.BevelModifier — Blender Python API — https://docs.blender.org/api/current/bpy.types.BevelModifier.html
- bpy.types.SubsurfModifier — Blender Python API — https://docs.blender.org/api/current/bpy.types.SubsurfModifier.html
- bpy.types.WeightedNormalModifier — Blender Python API — https://docs.blender.org/api/current/bpy.types.WeightedNormalModifier.html
- bpy.types.BooleanModifier — Blender Python API — https://docs.blender.org/api/current/bpy.types.BooleanModifier.html
- bpy.types.MeshEdge — Blender Python API — https://docs.blender.org/api/current/bpy.types.MeshEdge.html
- Blender 4.1 Python API release notes — https://developer.blender.org/docs/release_notes/4.1/python_api
- Blender 4.0 Python API release notes — https://developer.blender.org/docs/release_notes/4.0/python_api

Practitioners / community (loaded in full unless noted):
- Topology Tips — "How to use Booleans in Blender without wrecking" — https://topologytips.blog/blender/how-to-use-booleans-in-blender-without-wrecking
- Topology Tips — "The Subdivision Surface Modifier in Blender: Support Loops and Smooth Models" — https://topologytips.blog/blender/the-subdivision-surface-modifier-in-blender-support-loops/
- Blender Tutoring — "Blender Subdivision Support Loops" — https://blendertutoring.com/blog/blender-subdivision-support-loops
- Le Man Oosh — "Why product renders look fake" — https://lemanoosh.com/why-product-renders-look-fake
- 3D Modeling Service — "Product rendering tips for photorealism" — https://3dmodelingservice.com/product-rendering-tips-for-photorealism
- Tripo3D blog — "How to make a smartphone 3D model" — https://tripo3d.ai/blog/explore/how-to-make-a-smartphone-3d-model
- EL4CTEO/blender-skills — blender-hardsurface-modeling SKILL.md (v2.1.1, MIT) — https://raw.githubusercontent.com/EL4CTEO/blender-skills/main/skills/blender-hardsurface-modeling/SKILL.md
- NeroJ7/Scenario-Agent-Skills — blender-5.2-deltas.md (operator/API facts verified on 5.2.1) — https://github.com/NeroJ7/Scenario-Agent-Skills/blob/main/skills/dcc/blender/scenario-blender-expert/references/blender-5.2-deltas.md
- Blender StackExchange — "AttributeError: 'Mesh' object has no attribute 'use_auto_smooth'" — https://blender.stackexchange.com/questions/316696/attributeerror-mesh-object-has-no-attribute-use-auto-smooth/319224
- Blender StackExchange — "When should N-Gons be used, and when shouldn't they?" — https://blender.stackexchange.com/questions/175657/what-are-good-practices-for-meshes
- Blender StackExchange — "Are there good techniques for creating high poly regions within lower poly meshes when using subdivision modifier?" — https://blender.stackexchange.com/questions/210990/are-there-good-techniques-for-creating-high-poly-regions-within-lower-poly-meshe
- Skillshare — "Blender Hard Surface Modeling: Build & Render the iPhone 17" (Yassine Larayedh; transcript) — https://skillshare.com/en/classes/blender-hard-surface-modeling-build-and-render-the-iphone-17/1323380564
- Kyle Bashour — "Finding the Real iPhone X Corner Radius" — https://kylebashour.com/posts/finding-the-real-iphone-x-corner-radius.html
- Reddit r/blender — "Trying to create clean/sterile product pictures but they look fake / like cake" — https://reddit.com/r/blender/comments/1c5ot9f/ (search-result snippet; direct fetch 403)
- Reddit r/IndustrialDesign — "Beginner looking into tips on achieving more realistic product renders" — https://reddit.com/r/IndustrialDesign/comments/1csm24m/ (search-result snippet; direct fetch 403)

Internal cross-references: `docs/BLENDER-LLM-GUIDELINES.md` (v1, rules 3/5/7/9 referenced
above); v1 pilot verdicts (MEASURED) for the "chunky tablet" / "cutting mat" failures.
