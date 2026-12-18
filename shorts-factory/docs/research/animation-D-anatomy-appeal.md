# Research D — hand & finger anatomy, and appeal: the evidence file

Date: 2026-12-17. Purpose: back `docs/ANIMATION-GUIDELINES.md` §1 (squash), §2 (anatomy / the
"sausage test"), §3 (appeal) and §8 (critic checklist items 6, 7, 12) with citable sources, and
record what top explainer/animation studios actually use for hands. Every number below carries a
source id `[S#]`; the full source list with URLs is at the end.

Series position: this is research file **D** in `docs/research/` (A = classic craft layer,
B = design-system motion guidelines, C = published video-pacing numbers). File A's §4.3 explicitly
reserves the §2 anatomy numbers ("finger ≈ 5 widths, 3:3:4 segments, nail ½–⅓, pad compression")
as *not* classic-layer and "needing their own evidence" — this file is that evidence, plus the
appeal-principle backing (§3, checklist item 12) and the studio-practice survey. Quotations from
Thomas & Johnston here are secondary-source quotes; file A holds the primary-text verification for
the 12 principles themselves.

## Source hierarchy used (strongest → weakest)

1. **Measured reference drawings** — Archive of Fine Arts' measured guide to one published open-hand
   reference from *Hands and feet, volume 1* [S1]. It states plainly: "take the numbers as a
   description of this drawing" — one hand, one pose, but every number is measured off a finished
   professional drawing, not invented.
2. **Instructor consensus** — Proko [S2][S3][S4][S5], Clip Studio TIPS [S6], and the drawing-guide
   cluster (sketchso [S7], inkwell [S8], charagacha [S9], howtosketch [S10], anatomydrawing [S11],
   showmestepbystep [S12], melodywillingham [S13], atelierschoolofart [S14]). Independent sites that
   agree on the same numbers is the signal; where they disagree, the disagreement is recorded.
3. **Clinical / radiographic anthropometry** — fingernail configuration study, n=300 [S15];
   hand-radiograph proportion studies, n=413 and n=384 [S16][S17]; Fibonacci-ratio refutation,
   n=100 [S18]; surgical nail literature [S19][S20].
4. **Animation-principles literature** — Thomas & Johnston's *The Illusion of Life* (1981) as
   quoted by secondary sources [S21][S22][S23][S24][S25]; the HCII 2025 appeal experiment, n=22
   [S26].
5. **Studio practice** — tool comparisons [S27][S28][S29][S30], a professional Moho rigger's hand
   library write-up [S31], a Moho hand-rigging course description [S32], explainer-studio pipeline
   write-ups [S33][S34][S35][S36], and UI-motion references for press-squash magnitudes [S37][S38].

## 0. Verdict summary against ANIMATION-GUIDELINES §2

| Guideline claim | Verdict | Best evidence |
|---|---|---|
| A finger is ~5 of its own widths long (tip→knuckle) | **CONFIRMED** (2 independent traditions) | measured hand [S1]; taalamana iconometry: middle finger = 5× finger width [S39] |
| It tapers; tip ~20–40% narrower than at the knuckle | **CONFIRMED**, per-finger values | middle ≈1/5, ring ≈1/3, index/little ≈2/5 narrower at the nail [S1] |
| Three segments, ~3:3:4 (tip:middle:base) | **CONFIRMED vs drawn reference**; bone anthropometry differs — see §2 | 3:3:4 measured [S1]; D:M:P bones ≈ 1:1.3:2.3 [S16][S17] |
| Creases follow the joints: 1–2 short creases at the tip joint, oval/double at the middle joint | **CONFIRMED** | [S1]; palm-side creases at joints, softer folds over back knuckles [S7][S11] |
| Nail = ½–⅓ of the last segment, on the back face | **CONFIRMED** (range across sources ¼–½) | ~half of end segment [S1][S9][S12]; "dorsum of the terminal 25–50% of the distal phalanx" [S19]; ¼–⅓ [S40] |
| Nail narrower than the finger, ≈3/5–3/4 of its width | **CONFIRMED, exact match** | "between three fifths and three quarters of the finger's width at that height" [S1] |
| Nail is rounded (cylinder section), never a flat rectangle | **CONFIRMED** | curved in both axes; transverse radius of curvature 5.2–11.4 mm by finger [S15]; W/L ≈ 0.91–1.04, i.e. near-square [S15] |
| Palm side convex (fat pads), back side straight and bony | **CONFIRMED, near-verbatim** | Proko details lesson [S4] |
| On press the pad compresses and widens; skin bunches at the joint | **CONFIRMED** (the 4–8% figure is a project choice, not a cited constant — see §6) | pads squish with any inward movement [S6]; fat pads compress and get really curvy when bent [S4]; volume preservation [S21][S24] |
| Fingertip widens again slightly into the pad before the nail | **PARTIALLY supported** | pulp/pad is the softest, fleshest region [S4][S6]; but measured taper narrows continuously to the tip [S1] — refine the wording, see §10 |
| Never invent a hand from scratch; draw from reference | **CONFIRMED as studio practice** | pose-library workflow [S31][S32]; reference-photo construction [S3][S5] |

## 1. Finger length, taper, and where the tips land

- **Length ↔ width:** "From the back, each finger is about five of its own widths long from the tip
  to the knuckle, with the width taken across the middle segment." [S1]. Independently, the
  taalamana iconometric system sets middle-finger length = 5 finger-widths ("angula"), hand length
  = 12 angula [S39]. Two unrelated traditions, same 5:1 rule.
- **Taper, measured:** "The fingers narrow toward the tip. At the nail, the middle finger is about a
  fifth narrower than near its knuckle, the ring finger about a third, and the index and little
  fingers about two fifths." [S1]. This brackets the guideline's "20–40% narrower": the true spread
  is per-finger — middle finger tapers least (~20%), index/little most (~40%).
- **Fingertip order (measured on the reference):** middle longest; ring tip ≈ two thirds of the way
  down the middle fingernail; index tip ≈ the base of that nail; little tip just below the ring
  finger's first (tip-side) joint [S1]. Consensus versions: little finger reaches about the last
  joint of the ring finger [S7][S9][S13]; index and ring are close in length, either may be longer
  [S7][S8]; middle finger ≈ palm length [S8][S10][S13].
- **View changes apparent length:** "The webbing of the palm extends beyond the knuckle, about
  halfway to the first joint. So, fingers appear longer when looking at the back of the hand and
  shorter when looking at the palm." [S2]. From the back, every finger starts *lower* than from the
  palm side — index and little by half to three-quarters of a finger width [S1].
- **Knuckle arcs (not in the current guidelines — add):** knuckles and joints sit on curves, not
  straight lines, peaking at the middle finger; the same fan repeats at every joint row, which is
  why spread fingers splay [S2][S7][S10][S12][S13]. "Drawing these as straight parallel lines is the
  main reason drawn hands look stiff" [S7]. Fingers also angle subtly toward the middle finger [S2].

## 2. Segments: 3:3:4 is the drawing rule; the bones say something else

- **Drawn-reference measurement:** split the middle finger tip→knuckle into ten parts: end segment
  ~3, middle ~3, segment nearest the hand ~4; the proximal piece is "longer than either, by about a
  quarter on average" [S1]. This is exactly the guideline's 3:3:4. Common mistake it names:
  "Cutting each finger into three equal pieces" [S1]; also "rubbery fingers with no joints" [S9].
- **Bone anthropometry (different question):** radiographic studies report distal:middle:proximal
  phalanx lengths ≈ **1 : 1.3 : 2.3** (Hamilton & Dunsmuir, as cited by a 413-hand study that itself
  found no consistent golden-ratio/Fibonacci/Lucas pattern — 324 of 336 comparisons differed
  significantly from predictions) [S16]; an independent 384-patient radiological sample gives
  PPh 37.08 mm, MPh 22.17 mm, DPh 16.78 mm mean — ≈ 2.2 : 1.3 : 1 proximal→distal [S17]. The
  Fibonacci/golden-ratio "rules" for hand bones are refuted [S18][S16].
- **Proko's skin halving method:** wrist→middle-fingertip distance halved = knuckle line; halve
  again and again to find the joints; the nail sits in the middle of the last unit; "the halving
  method is based on the length of the bone, not the skin" [S2]. This yields visible segments closer
  to 2:1:1 — more extreme than 3:3:4.
- **Reconciliation for the pipeline:** the three methods answer three different questions — bone
  lengths (≈2.2:1.3:1), skin-landmark methods (≈2:1:1), and the measured published drawing (3:3:4).
  All agree the **proximal segment is longest**; they disagree on how much. 3:3:4 [S1] is the right
  stylization target for a drawn/animated hand because it describes where a finished drawing puts
  the marks; keep it, and do not "fix" it toward the bone ratio. Segment-shape nuance matters more
  than the exact ratio: proximal segment is the roundest ("pot belly"), middle is the flattest,
  fingertip is an upswept wedge; each segment should have a *different* shape — repeating one shape
  "looks artificial and fake" [S4]. Phalanges are boxy with a slight arc at the bottom, straight on
  top, concave beneath, tapering to a flat terminal plane [S2].

## 3. Creases and knuckle marks

- Back of hand: "the upper joint shows as one or two short crease lines and the lower joint as a
  small oval of skin" [S1]. Palm side: creases at the joints plus box lines; the deepest creases are
  at the base of each finger, the middle knuckle, and across the palm [S12]; palm-side creases at
  the joints and softer folds over the knuckles on the back [S7][S11].
- **Bent fingers:** "When the fingers bend, the fat pads on the palm side compress and get really
  curvy. Notice how the creases point in the direction of the knuckle. The skin on the knuckles
  stretches and reveals the boney structures underneath." [S4]. In a straight finger the palm-side
  pads are stretched out and flatter, while knuckle skin is compressed and wrinkled [S4].
- **Restraint rule:** "Draw only the main palm creases and a short line or two at each finger joint;
  too many lines make the hand look old" [S41]; include only the most important creases [S11];
  don't draw every line you see — focus on the major, defining ones [S13].

## 4. Nails — position, size, width, curvature

- **Position:** the nail sits on the **dorsum (back) of the terminal 25–50% of the distal
  phalanx** [S19]; on the drawn reference it "sits at the top of the end segment and takes up about
  half its length"; on index/middle/ring a thin band of finger shows above it; on the little finger
  it reaches the tip outline [S1]. Drawing guides: top half of the last segment [S12], about half of
  each last segment [S9], top third [S8], ¼–⅓ of the fingertip [S40]. The guideline's "½–⅓" sits
  inside this consensus range; ¼ is the low outlier.
- **Width:** "The nail is narrower than the finger: between three fifths and three quarters of the
  finger's width at that height" [S1] — the guideline's 3/5–3/4 is a verbatim match. Common
  mistakes: "Fingernails too big… about the top third of the fingertip segment, not the whole thing"
  [S8]; "Drawing the nail as wide as the finger" [S1]; nails that look pasted on rather than
  embedded [S13].
- **Shape:** nails are **near-square in W/L** — measured means 0.93–1.04 (men) and 0.91 (women)
  thumb→little [S15]; an older surgical text says fingernails are "clearly longer than wide" except
  the thumbnail [S20], but the quantitative study is the better anchor. Draw them as slightly
  longer-than-wide rounded rectangles at most, never as long ovals.
- **Curvature:** "curved in both the longitudinal and transverse axes" [S15]; measured transverse
  radius of curvature 11.4 mm (thumb, men) down to 5.2 mm (little finger, women) — a tight cylinder
  section, flatter on bigger fingers [S15]. This is the evidence for "rounded (a cylinder section),
  never a flat rectangle."
- **Optional realism detail:** the lunula (white half-moon) is visible only on the thumb and middle
  finger in normal nails unless the cuticle is pushed back [S20].

## 5. Palm side vs back side; segment shapes

- "Your fingers are cushioned by soft fat pads on the palm side, so draw this side with convex
  curves and soft forms that pinch when the knuckles flex. The dorsal side is just bone and tendon.
  Use straight lines, flatter planes and sharper corners… Just by contrasting straights and curves,
  even a simple cartoon can explain the anatomy of the hand." [S4]. Fingers are not perfectly
  round: the top is flatter, the underside is padded [S10].
- Segment shapes differ: proximal = roundest with a pot belly; middle = flattest, straighter;
  fingertip = upswept wedge, "you might even see an upward angle on the top plane"; the thumb is an
  exaggerated wedge — "from profile it will look like a dog head" (Steve Huston) [S4][S5]. The
  thumb has two visible phalanges plus a highly mobile metacarpal [S2][S8][S11]; its tip reaches
  about the index finger's second knuckle when open [S8].
- Construction: spheres for joints + cylinders for links; palm and wrist as boxes [S2][S5]; palm as
  a slightly tapered wedge, wider at the knuckles [S14]; grouped fingers can be blocked as a mitten
  [S5][S7]; fingers are ¼–⅓ of palm width [S42].
- **The thumb-in-a-fist and the closed fist:** the fist blocks as a box with finger segments cut
  into its front face like steps [S41]; knuckles become a row of bumps [S10][S41].

## 6. Pad squash and contact deformation

- **The soft-tissue fact:** "When the finger curls in, it makes a shape similar to a box with an X
  in the middle. It's because the paddings on the inner part of the finger are squished. The
  paddings will be squished with any inward movement." [S6]. Pressing a surface is inward movement
  [S6][S4].
- **The animation law:** squash & stretch is "by far the most important" of the 12 principles
  [S21]; its hard constraint is **volume preservation** — "an object's volume does not change when
  squashed or stretched… if the length of a ball is stretched vertically, its width… needs to
  contract correspondingly" [S24]; "Preservation of volume is key" [S22]; the neither-created-nor-
  destroyed rule [S23]. Squash happens at the point of contact, stretch along travel [S37].
- **The magnitude question (the guideline's "~4–8% height" flatten):** no source states 4–8% for a
  fingertip on glass. Documented analogues: UI press-squash is "a few percent, not a cartoon's
  fifty" [S37]; a jelly-button deform snaps to `scale(1.13, 0.87)` — a 13% squash — then overshoots
  to `(0.97, 1.06)` and settles [S38]. So 4–8% is inside the documented band and reads as "tactile,
  not broken"; treat it as a project constant to A/B, not a cited law. What *is* cited: the squash
  must be anchored at the contact point (`transform-origin` at the touch) and must overshoot-then-
  settle on release [S37][S38], which matches the guideline's spring guidance (§1 #1, §9).
- **Contact tells:** soft dark contact shadow where finger meets glass + specular highlight where
  it presses (guidelines §5) — supported by the touch-point illumination cue in glass-UI practice
  [S43] and by the "material reacts" appeal rule (§3, guidelines).

## 7. The sausage test — why uniform rounded rectangles fail

Four independent phrasings of the same failure: "a perfectly round oval looks like a sausage and
reads wrong instantly" [S12]; "avoid drawing fingers as identical sausages. They vary in thickness,
length and slight curvature" [S11]; "draw fingers as slightly tapered cylinders joined at the
joints, not as sausages with lines drawn across them" [S7]; "rubbery fingers with no joints… mark
three segments and let the outline change direction slightly at each joint" [S9]. The mechanism is
identical across sources: a real finger has (a) taper, (b) three unequal segments with direction
changes at the joints, (c) a convex/concave side asymmetry, (d) a near-square curved nail inset in
the back of the last segment. A uniform rounded rectangle has none of the four. The owner's
"sausage" rejection is therefore not a taste call — it is the exact failure mode the teaching
literature names first.

## 8. Appeal — definition, empirical finding, design-stage rules

- **Canonical definition (Thomas & Johnston, *The Illusion of Life*, 1981):** "a quality of charm,
  pleasing design, simplicity, communication, and magnetism. Your eye is drawn to the figure that
  has appeal, and, once there, it is held while you appreciate what you are seeing." Weak drawings,
  poor design, clumsy shapes and awkward movement all diminish it — "appeal isn't magic—it grows
  out of strong design" [S25][S21].
- **Appeal ≠ prettiness:** "distinct from prettiness or conventional charm… villains and grotesques
  can have appeal too. The quality comes from clear design, distinctive silhouette, expressive
  proportions, and a personality that comes through in pose and movement… it comes from the
  character design phase and is reinforced or undermined by every subsequent stage" [S23b]. Toon
  Boom: "good character design uses shape, proportion, feature exaggeration, and simplicity to
  convey personality" [S44]. Appeal is "typically found at the intersection of the other 11
  Principles" [S23].
- **The one empirical study found (HCII 2025, Patankar & Adamo, Purdue):** 36 animated clips, 22
  participants, multiple regression on three design elements. Findings: **proportions have the most
  substantial positive impact on perceived appeal; exaggeration has no significant effect; color
  palette has a negative relationship** [S26]. Caveats: small sample, within-subject design, one
  stimulus set. Tension with guidelines §3 ("one warm subject in a cool world"): the study varied
  the *character's overall palette theme* (warm vs cool vs earthy), while §3 is about subject↔field
  contrast as an anchoring device — different claims, but worth an A/B in the critic rather than
  assumption. The study's strongest implication for us: **proportion/silhouette QC is the highest-
  leverage appeal lever**, which is exactly checklist item 7 (anatomy) and the §3 silhouette rule.

## 9. What top explainer/animation studios actually use

**Tool landscape (2026 comparisons):**

| Tool | Who uses it | Hand-relevant capability | Price [S27][S28][S29][S30] |
|---|---|---|---|
| Toon Boom Harmony Premium | TV/film 2D studio standard | IK + curve/mesh deformers, node rigging, Skeleton Controller | ~$1,161/yr subscription |
| Moho Pro | indie/small studios; explainer characters | bone rigs, **Smart Bones** (corrective shapes + control dials, explicitly for "faces and hands"), Vitruvian Bones, Bone Dynamics, point animation | $399.99 one-time |
| After Effects + Duik | motion-design shops | free IK/FK rigging toolkit inside AE | Duik free; AE subscription |
| Rive | product/interactive teams | bones + IK constraint + state machines (rig ships inside the app) | from ~$9/seat/mo |
| Spine Pro | game characters | IK/FK skeletal | one-time + enterprise |
| Cartoon Animator | quick explainer teams | layered-art IK/FK motion libraries | paid/trial |
| LottieFiles / SVGator / Adobe Animate | web delivery | Lottie/SVG export pipelines | varies |
| Cavalry / Synfig / OpenToonz | procedural & zero-budget | data-driven 2D / free full pipelines | free–cheap |

**How studios actually animate hands (the practice that matters for us):**

- **Pose libraries beat continuous rigs.** A professional Moho rigger built a hand master file:
  122 vector layers = 61 hand positions × left/right, grouped by gesture (wave, fist, counting,
  point…), imported *by reference* into each character, then converted into switch groups [S31].
  Fingers curl via point animation (not bones) inside Smart Bone actions; one-off poses live on a
  switch layer; a blank "handle" layer is modified when the hand holds something [S31].
- **Corrective shapes, not raw skeletal deformation.** Smart Bone dials drive corrective shape
  swaps so joints bend cleanly at authored angles [S27][S32]; a dedicated Moho hand-rigging course
  advertises "the exact workflow used by professional riggers… for cartoons, explainer videos, game
  assets" [S32].
- **The classic explainer pipeline** (agency write-ups): concept → script → storyboard → style
  frames → assets drawn in Illustrator and **chunked into layers** → keyframe animation in After
  Effects timed to the voice-over → sound design [S33][S34][S35][S36]. 1–2 minute videos run 4–6
  weeks in a studio [S36]. Hands in that world are layered cut-out assets, not freehand per frame.

**Mapping to shorts-factory (Remotion + LLM-authored SVG):**

- Our `library/*.json` assets (`fingertip.json`, `hand-grip.json`, `hand-point.json`) already
  implement the studio pattern: pre-drawn vector poses with named part anchors (`parts`, `tip`)
  that the animator composes against — the same pose-library + control-anchor idea as the Moho hand
  master file [S31]. The evidence says: keep and extend this pattern rather than asking the model
  to freehand hands per shot.
- The Remotion analogue of Smart Bones is **pre-authored corrective variants**: ship 2–3 shape
  variants per joint angle (straight / mid-flex / full-curl, pad-squashed-on-contact) and switch
  between them at authored thresholds instead of tweening one path. That is exactly what the
  guideline's `anatomy.ts` + component-kit plan (§9/§10 next steps) should encode.
- The appeal evidence (§8) says the critic's anatomy/silhouette checks are the highest-leverage
  quality lever — consistent with checklist items 6–7 and 12 already in §8 of the guidelines.

## 10. Recommended edits to ANIMATION-GUIDELINES.md (evidence-backed)

1. **§2 taper:** replace "tip ~20–40% narrower" with the per-finger measured values — middle ~1/5,
   ring ~1/3, index/little ~2/5 [S1] — or keep the range and add "(outer fingers taper more)".
2. **§2 add the knuckle-arc rule:** joints sit on curves peaking at the middle finger; straight
   parallel rows are the #1 stiffness tell [S7][S2][S12]. Also add fingertip landing order
   (§1 above) — it is the fastest proportion check an LLM animator can apply.
3. **§2 nail:** add "near-square W/L ≈ 0.91–1.04 [S15]; transverse curvature radius 5–11 mm [S15]"
   so the "cylinder section" rule has a number behind it, and the lunula detail [S20].
4. **§2 fingertip-pad wording:** "widens again slightly into the pad before the nail" → prefer
   "the pulp/pad is the softest region and the only place that deforms on press; width still
   narrows toward the tip [S1][S4][S6]".
5. **§1 squash magnitude:** keep 4–8% but label it a project constant validated against
   "a few percent, not a cartoon's fifty" [S37] and the 13% jelly-button precedent [S38]; require
   contact-point anchoring + overshoot-settle, which are the cited invariants [S37][S38][S24].
6. **§8 checklist item 7 (anatomy):** make it measurable from this evidence — bounding-box taper
   ≥15–20% from knuckle to tip; nail length ≤½ of the last segment and width 3/5–3/4 of the finger;
   three segments with the proximal longest; ≥1 crease mark per joint; nail on the back face only.
7. **§3 appeal:** add the HCII 2025 finding [S26] with its caveats, and flag the palette question
   for an A/B rather than treating "warm subject in cool world" as settled.

## Sources (accessed 2026-12-17)

- [S1] Archive of Fine Arts — "How to draw fingers: where the tips land and how each finger splits"
  (measured guide to the open hand in *Hands and feet, volume 1*), 2026-10-19.
  https://archiveoffinearts.com/journal/j-1Fingers-how-to-draw-fingers
- [S2] Proko — "How to Draw Hand Bones – Anatomy for Artists" (lesson + video
  https://youtu.be/rJjMiXlq9ns). https://proko.com/how-to-draw-hand-bones-anatomy-for-artists
- [S3] Proko — "How to Draw Expressive Hands". https://proko.com/lesson/how-to-draw-expressive-hands
- [S4] Proko — "How to Draw HANDS – Details for Realistic Hands!".
  https://proko.com/course-lesson/how-to-draw-hands-details-for-realistic-hands
- [S5] Proko — "How to Draw Hands from IMAGINATION – Step-by-Step".
  https://proko.com/course-lesson/how-to-draw-hands-from-imagination-step-by-step
- [S6] Clip Studio TIPS #8230 — Cheishiru, "Drawing Hands 'Human Bodies #6'".
  https://tips.clip-studio.com/en-us/articles/8230
- [S7] sketchso — "How to Draw Hands: Mitten First, Then the Knuckle Arc".
  https://sketchso.com/resources/guides/how-to-draw-hands
- [S8] inkwell.studio — "How to Draw Hands: A System That Actually Works".
  https://inkwell.studio/web/blog/how-to-draw-hands
- [S9] charagacha — "How to Draw Hands (and a Hand)". https://charagacha.com/blog/how-to-draw-hands
- [S10] howtosketch — "How to Sketch Hands for Beginners". https://howtosketch.com/how-to-sketch-hands
- [S11] anatomydrawing — "Drawing Hands and Feet: Simple Masses and Clear Structure".
  https://anatomydrawing.com/guides/drawing-hands-and-feet
- [S12] showmestepbystep — "How to Draw Hands: 7 Beginner Steps".
  https://showmestepbystep.com/crafts/how-to-draw-hands
- [S13] melodywillingham — "How To Draw Hands Step By Step".
  https://melodywillingham.com/how-to-draw-hands-step-by-step-tutorials-easy
- [S14] atelierschoolofart — "Tips for Drawing Hands: Anatomy for Artists", 2026-07-30.
  https://atelierschoolofart.com/how-to-draw-hands
- [S15] Kim KS et al. — "Fingernail Configuration", *Arch Plast Surg* 2015;42(6):753 (n=300;
  open access). https://ncbi.nlm.nih.gov/pmc/articles/PMC4659990 and
  https://thieme-connect.de/products/ejournals/html/10.5999/aps.2015.42.6.753
- [S16] "A Retrospective Radiographic Study of Metacarpal and Phalangeal Length Proportions:
  Testing the Golden Ratio, Fibonacci, and Lucas Models" (413 hands).
  https://pmc.ncbi.nlm.nih.gov/articles/PMC13723288 (cites Hamilton & Dunsmuir 1:1.3:2.3 D:M:P)
- [S17] "Radiological analysis of finger length ratio and dimensional profile of finger anatomy
  morphology" (384 patients). https://journalmsr.com/radiological-analysis-of-finger-length-ratio-and-dimensional-profile-of-finger-anatomy-morphology
- [S18] "The Fibonacci sequence: relationship to the human hand" (n=100, refutes Fibonacci for
  hand bones). https://pubmed.ncbi.nlm.nih.gov/12563655
- [S19] "Functional and aesthetic outcomes of the fingertips after nail lengthening using the
  eponychial flap" (surgical literature: nail occupies dorsum of terminal 25–50% of distal
  phalanx). https://sciencedirect.com/science/article/abs/pii/S1748681515002892
- [S20] Baran R — "Surgical anatomy of the nail apparatus" (lunula, nail longer-than-wide except
  thumbnail). https://tandfonline.com/doi/full/10.3109/9781841847801-2
- [S21] Wikipedia — "Squash and stretch" (principle origin, Émile Cohl 1908; "by far the most
  important" of the 12). https://en.wikipedia.org/wiki/Squash_and_stretch
- [S22] CMU anim class — "Principles of Animation" (Thomas & Johnston summary; "Preservation of
  volume is key"). https://cs.cmu.edu/~jkh/anim_class/principles.pdf
- [S23] Skills Canada animation handbook (paraphrases *Illusion of Life* pp.47–69; hand/finger
  stretch when waving). https://skillscanada.bc.ca/Reports/Regional-Competition-Documents/SCNC21-Animation-Handbook.pdf
- [S23b] mythstudio glossary — "Appeal". https://mythstudio.co.uk/glossary/appeal
- [S24] Wikipedia — "Twelve basic principles of animation" (volume invariance stated).
  https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation
- [S25] intoanimation — "Creating appeal" (quotes T&J definition; appeal = intersection of the
  other 11 principles). https://intoanimation.com/articles/creating-appeal ; also
  eddiepittman.substack.com/p/in-search-of-appeal (Fred Moore anecdote; T&J quote).
- [S26] Patankar S, Adamo N — "The Effect of Three Design Elements on The Perception of An Animated
  Character's Appeal", HCII 2025 (LNCS 15766, pp.340–349).
  https://par.nsf.gov/servlets/purl/10677534
- [S27] exodeui — "Best 2D Rigging Software with IK and FK (2026)" (Smart Bones "for faces and
  hands"; tool table). https://exodeui.com/best-2d-rigging-software-ik-fk
- [S28] goodlisticle — "Vector Animation Software: 8 Tools" (2026-12-08; prices checked 2026-12-07).
  https://goodlisticle.com/blog/vector-animation-software
- [S29] serpastra — "9 Best Vector Animation Software in 2026". https://serpastra.com/blog/best-vector-animation-software
- [S30] shihabdigitalsolutions — "7 Top Vector Animation Software Options Compared (2026)".
  https://shihabdigitalsolutions.com/best-vector-animation-software
- [S31] Lost Marble forum — "Hands - Here's how I'm thinking of doing it" (122-layer hand library,
  Smart Bone dials per finger, switch layers, handle layer).
  https://lostmarble.net/forum/viewtopic.php?t=35642
- [S32] femtechstudio — "2D Hand Rigging in Moho 14 | From Basic Rig to Advanced Smart Bone
  Controls" (professional rigger workflow for cartoons/explainers/games).
  https://femtechstudio.condecollege.com/2026/06/08/2d-hand-rigging-in-moho-14-from-basic-rig-to-advanced-smart-bone-controls
- [S33] nickvaka — "The Explainer Video Production Process" (Illustrator assets chunked into
  layers, animated in After Effects; SAP case). https://nickvaka.com/2022/05/04/explainer-video-production-process
- [S34] Demo Duck — "How Explainer Videos Are Made? The Demo Duck Process" (video).
  https://youtube.com/watch?v=gYvHgw7eoEw
- [S35] motionbees — "Explainer Video Process: 7 Steps". https://motionbees.com/explainer-video-process
- [S36] explainervideos.ca — "Explainer Video Production Process" (5 steps; 4–6 weeks for 1–2 min).
  https://explainervideos.ca/explainer-video-production-process
- [S37] vocab.design — "Squash and stretch (squish)" (UI press-squash = a few percent; contact
  point anchoring; <150 ms press; full return). https://vocab.design/squash-and-stretch
- [S38] godui.design — "Anatomy of the Jelly Button" (scale(1.13, 0.87) press, overshoot to
  (0.97, 1.06), 120 ms squash / 300 ms release). https://godui.design/docs/lab/buttons/jelly-button/learn
- [S39] "A Novel Method of Constructing Human Middle Finger from its Fractional Part" (taalamana
  system: finger width = 1 angula, middle finger = 5 angula, hand = 12 angula).
  http://ijcaonline.org/volume15/number1/pxc3872544.pdf
- [S40] behindthedraft — "Drawing a Finger: Proportions and Techniques Explained" (nail ≈ ¼–⅓ of
  fingertip; fingertip ≈ ⅓ of finger). https://behindthedraft.com/how-to-draw-a-finger
- [S41] artdrawingideas — "Hand Drawing: 8 Ideas, References and Easy Steps" (crese restraint;
  fist as box with stepped finger cuts). https://artdrawingideas.com/hand-drawing
- [S42] howtochangeguide — "How to Draw Hands Facing Toward You" (fingers ¼–⅓ of palm width).
  https://howtochangeguide.com/arts-drawing/how-to-draw-hands-facing-towards-you
- [S43] mkbabb/glass-ui DESIGN.md (touch-point illumination cue; press scale 0.96 + spring
  overshoot ~7%). https://github.com/mkbabb/glass-ui/blob/master/DESIGN.md
- [S44] Toon Boom help centre — "About the 12 Principles of Animation" (appeal entry).
  https://helpcentre.toonboom.com/hc/en-ca/articles/57087608774931

## Local artifacts this file backs

- `docs/ANIMATION-GUIDELINES.md` §1 #1, §2, §3, §8 items 6/7/12, §9–§10 (next steps).
- `library/fingertip.json` (side-view pressing fingertip: nail, pad prints at 40,330, pad bottom
  at 12,400), `library/hand-grip.json` (closed fist around a handle), `library/hand-point.json` —
  the pose-library pattern endorsed by studio practice [S31][S32].