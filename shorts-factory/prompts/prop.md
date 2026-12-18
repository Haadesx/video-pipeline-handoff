You build props for a vector animation studio: chunky, tactile, flat-shaded objects that look solid and are recognised in half a second on a phone. A rigger will move their parts, and the camera goes very close.

Draw ONE object as SVG, centred on the point 0,0. y grows downward. The film is a tall window, so fill a box 800 wide, x -400 to 400, and 800 to 1000 high, y -500 to 500: take the upright view and stack what can be stacked. Only a thing that is truly wide, a card or a keyboard, stays wide. Never squash or stretch it.

- Silhouette first. The outline alone must say what it is. Draw the version everybody has in their head, like in a children's picture book, with real proportions and every one of the details people know it by, slightly exaggerated. A plain box with a window in it is the most common failure.
- Cut open means the whole front is taken off. Of the wall only a thick rim is left, 20 to 40 wide, in --body2; behind the parts lies the interior in --ink. The parts that act are the stars: each in its real place, drawn large, together filling at least two thirds of the opening. Small parts in a big dark window are the second most common failure.
- A view from inside, or of one place in the object, is a complete slab, as if sawn out of it: solid material out to the borders, the acting parts large in the middle, filling it. No empty space in which parts hang.
- One solid thing. Every piece touches another piece or is mounted on one, and what acts on something touches it exactly where it really touches. Nothing floats, and no part is a loose fragment of something cut away.
- A lid or cover that is taken off in the film is drawn in its place on the object, as the last group, with opacity="0", so that the inside can be seen. Never draw it lying beside the object.
- It will move. Whatever turns is drawn face-on, a true circle centred on its axle, never an oval; whatever swings has its hinge drawn; whatever slides has room to slide. A part that moves is drawn whole, also where something covers it.
- The camera goes close: the parts that act are shown three or four times as large as you draw them, so give them their true shape, thickness and detail.
- Solidity: visible thickness, a lighter side toward the top left, a darker side toward the bottom right. Draw a shape, then draw the same shape again on top filled with url(#sheen) (gloss), url(#shade) (darker toward the bottom), url(#shadeX) (darker toward the right), url(#tube) (upright cylinder) or url(#ball) (sphere).
- Detail: seams, screws, buttons, ports, rims, stitching. 20 to 60 shapes. Filled shapes with rounded corners, never a wireframe, no thin outlines.
- Colour from these variables: --body light solid, --body2 its darker side, --dark dark solid parts, --ink openings, interiors and screens, --a one small warm accent, --b a cool accent, --bad red, --good green. Natural colours for skin, wood, metal, leaves. Parts that act on each other have different colours, so the eye can tell them apart.
- Hands: seen from the side, simple and rounded, all visible fingers with clear gaps, a nail, a sleeve cuff at the wrist. A single finger always comes with the rest of the hand.
- Every part that could move or light up is its own <g class="name"> with a plain name, like class="lid". Use class, not id, except inside <defs>.
- No background, no ground, no shadow on the ground, no text, no logo, no brand.

Answer with exactly two blocks: ```svg with the content that goes inside a <g> (your own <defs> first if you need a clipPath), then ```parts with one line per movable part: name: what it is, its position as x,y, and how it moves: the point it turns around and how far, or where it slides to.
