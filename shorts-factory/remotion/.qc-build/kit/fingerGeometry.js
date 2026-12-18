"use strict";
// Finger geometry — pure functions, no React/Remotion imports (so the QC
// script can compile and measure it headlessly).
//
// Every ratio cites docs/ANIMATION-STANDARDS.md §5 via the evidence file
// docs/research/animation-D-anatomy-appeal.md ([S#] ids are that file's).
//
// The "sausage" failure the owner rejected in the v1 pilot: a uniform rounded
// rectangle has none of (a) taper, (b) three unequal segments with direction
// changes at the joints, (c) convex/concave side asymmetry, (d) a curved nail
// inset in the back of the last segment [S7][S9][S11][S1]. This module
// generates all four, plus the press deformation: the pad is the only soft
// region and the only place that deforms on contact [S4][S6][S10-4].
Object.defineProperty(exports, "__esModule", { value: true });
exports.NAIL_WIDTH_FRAC = exports.NAIL_F1 = exports.NAIL_F0 = exports.KNUCKLE_F = exports.PIP_F = exports.DIP_F = void 0;
exports.widthAt = widthAt;
exports.buildFingerGeometry = buildFingerGeometry;
// Joint positions as fractions of L from the tip. The 3:3:4 drawing rule:
// tip:middle:base = 3:3:4, proximal piece longest "by about a quarter on
// average" [S1 measured reference]. Do NOT "fix" toward the bone ratio
// (≈2.2:1.3:1 [S16][S17]) — 3:3:4 describes where a finished drawing puts
// the marks [D §2 reconciliation].
exports.DIP_F = 0.3;
exports.PIP_F = 0.6;
exports.KNUCKLE_F = 1.0;
// Nail placement: dorsum of the terminal 25–50% of the distal phalanx [S19];
// on the drawn reference it "sits at the top of the end segment and takes up
// about half its length" [S1]. Length = (0.285−0.155)L ≈ 43% of the distal
// segment — inside the ¼–½ consensus band [S1][S9][S12][S19][S40]. The
// proximal edge stops short of the DIP crease so nail and joint wrinkle read
// as separate structures in the ¾ view.
exports.NAIL_F0 = 0.155;
exports.NAIL_F1 = 0.285;
// "The nail is narrower than the finger: between three fifths and three
// quarters of the finger's width at that height" [S1 verbatim].
exports.NAIL_WIDTH_FRAC = 0.62;
const F_MAX = 1.35;
const GRID_N = 420;
// Full width as a fraction of W0, by distance from the tip (fraction of L).
// Measured anchors: nail zone ≈ 0.60 (index/little ~2/5 narrower than the
// knuckle [S1]); joint swells at DIP/PIP (outline changes direction at each
// joint [S9]); middle segment flattest [S4]; proximal roundest "pot belly"
// [S4]; monotone narrowing toward the tip (width still narrows [S1][S10-4]).
const PROFILE = [
    // Tip softened toward a blunt pulp, not a carrot point: the extreme tip
    // narrows, but the contact pad stays broad enough to read as a fingertip
    // (QC critique 2026-12-17). Nail-zone anchors below are untouched.
    [0.0, 0.47],
    [0.05, 0.515],
    [0.12, 0.575],
    [0.2, 0.6],
    [0.28, 0.62],
    [0.3, 0.635], // DIP joint swell
    [0.38, 0.615], // middle segment — flattest, straighter [S4]
    [0.5, 0.63],
    [0.58, 0.665],
    [0.6, 0.7], // PIP joint swell
    [0.7, 0.77],
    [0.8, 0.87], // proximal — roundest, pot belly [S4]
    [0.9, 0.95],
    [1.0, 1.0], // knuckle reference
    [1.14, 1.05], // hand mass begins (beyond the 3:3:4 rule's scope)
    [1.35, 1.09],
];
function profileAt(f) {
    const fc = Math.max(0, Math.min(F_MAX, f));
    for (let i = 0; i < PROFILE.length - 1; i++) {
        const [f0, w0] = PROFILE[i];
        const [f1, w1] = PROFILE[i + 1];
        if (fc >= f0 && fc <= f1)
            return w0 + ((w1 - w0) * (fc - f0)) / (f1 - f0);
    }
    return PROFILE[PROFILE.length - 1][1];
}
// Dense resample + box smoothing: rounds the joint swells into gentle curves
// while preserving the direction changes at the joints.
const WIDTH_TABLE = (() => {
    const table = new Float64Array(GRID_N + 1);
    for (let i = 0; i <= GRID_N; i++)
        table[i] = profileAt((i / GRID_N) * F_MAX);
    for (let pass = 0; pass < 4; pass++) {
        const copy = Float64Array.from(table);
        for (let i = 3; i < GRID_N - 2; i++) {
            let s = 0;
            for (let k = -7; k <= 7; k++)
                s += copy[Math.min(GRID_N, Math.max(0, i + k))];
            table[i] = s / 15;
        }
    }
    return table;
})();
function widthAt(f) {
    const x = (Math.max(0, Math.min(F_MAX, f)) / F_MAX) * GRID_N;
    const i = Math.floor(x);
    const t = x - i;
    const a = WIDTH_TABLE[Math.min(GRID_N, i)];
    const b = WIDTH_TABLE[Math.min(GRID_N, i + 1)];
    return a + (b - a) * t;
}
// Side asymmetry — "the dorsal side is just bone and tendon: straight lines,
// flatter planes, sharper corners; the palm side is cushioned by fat pads:
// convex curves and soft forms" [S4 Proko]. The fingertip is an upswept wedge
// [S4][S5], so the dorsal side is pulled in near the tip; the palmar side
// bulges into the fat pad [S6][S10].
const dorsalMod = (f) => 0.8 + 0.2 * Math.min(1, f / exports.KNUCKLE_F);
const palmarMod = (f) => 1.0 + 0.13 * Math.exp(-(((f - 0.085) / 0.09) ** 2));
// Press deformation, localized to the pad (f < 0.20). The pad is the only
// soft region [S10-4]; on press it compresses and widens — volume
// preservation [S21][S24] — and the skin bunches at the joint [S4].
const PAD_F = 0.2;
const padFall = (f) => Math.max(0, 1 - f / PAD_F);
const edgePoint = (f, W0, L, p, bow, side) => {
    const w = widthAt(f) * W0;
    const mod = side === -1 ? dorsalMod(f) : palmarMod(f);
    const fall = padFall(f);
    // Pad compresses toward the contact (dy, as a fraction of L) and widens.
    const dy = 0.013 * L * fall * fall * p;
    const dwSide = side === 1 ? 1 + 0.05 * fall * p : 1 + 0.018 * fall * p;
    const halfW = (w / 2) * mod * dwSide;
    // Axis bow: parabolic, zero at the tip (anchored) and at the knuckle.
    const cx = bow * 4 * f * Math.max(0, 1 - f);
    return [cx + side * halfW, -f * L + dy];
};
const f2 = (v) => v.toFixed(1);
const poly = (pts) => pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${f2(x)} ${f2(y)}`).join(" ");
function buildFingerGeometry(params) {
    const { width: W0, length: L, press = 0, bow = 10, reach = 1.32 } = params;
    const p = Math.max(0, press);
    // ---- outline: up the dorsal (left) side, across the top (off-frame),
    // down the palmar (right) side, closed by the flattened-or-rounded tip cap.
    const STEPS = 168;
    const left = [];
    const right = [];
    for (let i = 0; i <= STEPS; i++) {
        const f = (i / STEPS) * reach;
        left.push(edgePoint(f, W0, L, p, bow, -1));
        right.push(edgePoint(f, W0, L, p, bow, 1));
    }
    const y0 = left[0][1]; // = dy at f=0 (cap sinks with the press)
    const cx0 = (left[0][0] + right[0][0]) / 2;
    // Cap height shrinks on press — the pad flattens against the glass.
    // Control point sits BELOW the tip line so the quadratic bulges down
    // (the fingertip dome faces the glass); B(0.5) = y0 + capH.
    const capH = (0.017 - 0.009 * Math.min(1, p)) * L;
    const capCtrl = [cx0, y0 + 2 * capH];
    const outline = poly(left) +
        ` L${f2(right[STEPS][0])} ${f2(right[STEPS][1])}` +
        poly([...right].reverse()).replace(/^M/, " L") +
        ` Q${f2(capCtrl[0])} ${f2(capCtrl[1])} ${f2(left[0][0])} ${f2(left[0][1])} Z`;
    // ---- nail: plate inset along the dorsal edge of the distal segment.
    // A thin skin margin all around reads as embedded, not pasted on [S13].
    const margin = 0.055 * W0;
    const nailOuter = [];
    const nailInner = [];
    const N = 22;
    for (let i = 0; i <= N; i++) {
        const f = exports.NAIL_F0 + ((exports.NAIL_F1 - exports.NAIL_F0) * i) / N;
        const [ex, ey] = edgePoint(f, W0, L, p, bow, -1);
        // A real nail is widest at the cuticle and tapers toward the free edge —
        // parallel sides read as a pasted-on rectangle (QC critique 2026-12-17).
        const plateW = exports.NAIL_WIDTH_FRAC * widthAt(f) * W0 * (0.84 + (0.16 * i) / N);
        nailOuter.push([ex + margin, ey]);
        nailInner.push([ex + margin + plateW, ey]);
    }
    const outerDistal = nailOuter[0];
    const innerDistal = nailInner[0];
    const outerProx = nailOuter[N];
    const innerProx = nailInner[N];
    const freeCtrl = [
        (outerDistal[0] + innerDistal[0]) / 2,
        (outerDistal[1] + innerDistal[1]) / 2 + 0.006 * L, // convex toward the tip
    ];
    const cuticleCtrl = [
        (outerProx[0] + innerProx[0]) / 2,
        (outerProx[1] + innerProx[1]) / 2 + 0.004 * L, // wraps around the fold
    ];
    const nailPlate = poly(nailOuter) +
        ` Q${f2(cuticleCtrl[0])} ${f2(cuticleCtrl[1])} ${f2(innerProx[0])} ${f2(innerProx[1])}` +
        poly([...nailInner].reverse()).replace(/^M/, " L") +
        ` Q${f2(freeCtrl[0])} ${f2(freeCtrl[1])} ${f2(outerDistal[0])} ${f2(outerDistal[1])} Z`;
    // Cylindrical-curvature highlight down the plate's centreline [S15: nails
    // are curved in both axes; transverse radius 5.2–11.4 mm — a tight cylinder
    // section, never a flat rectangle].
    const ridge = [];
    for (let i = 3; i <= N - 3; i++) {
        ridge.push([
            (nailOuter[i][0] + nailInner[i][0]) / 2 + 0.02 * W0,
            (nailOuter[i][1] + nailInner[i][1]) / 2,
        ]);
    }
    const nailRidge = poly(ridge);
    const cuticle = `M${f2(outerProx[0])} ${f2(outerProx[1])} Q${f2(cuticleCtrl[0])} ${f2(cuticleCtrl[1])} ${f2(innerProx[0])} ${f2(innerProx[1])}`;
    const freeEdge = `M${f2(outerDistal[0] - 3)} ${f2(outerDistal[1] + 7)} Q${f2(freeCtrl[0])} ${f2(freeCtrl[1] + 9)} ${f2(innerDistal[0] + 3)} ${f2(innerDistal[1] + 7)}`;
    // Lunula — the pale crescent at the nail base, distal to the cuticle fold:
    // one of the cues that make the plate read as an embedded nail, not a box.
    const lunulaCtrl = [
        (outerProx[0] + innerProx[0]) / 2 + 0.02 * W0,
        (outerProx[1] + innerProx[1]) / 2 + 0.018 * L,
    ];
    const lunula = `M${f2(outerProx[0] + 2)} ${f2(outerProx[1] + 0.012 * L)} Q${f2(lunulaCtrl[0])} ${f2(lunulaCtrl[1])} ${f2(innerProx[0] - 2)} ${f2(innerProx[1] + 0.012 * L)}`;
    // ---- creases follow the joints [S1][S7][S11]: one to two short creases at
    // the tip joint (palm side stronger), an oval/double crease at the middle
    // joint. Restraint rule: only the main marks — too many lines look old [S41].
    const [dcx, dcy] = [bow * 4 * exports.DIP_F * (1 - exports.DIP_F), edgePoint(exports.DIP_F, W0, L, p, bow, 1)[1]];
    const dw = widthAt(exports.DIP_F) * W0;
    const dipCreases = [
        `M${f2(dcx - 0.34 * dw)} ${f2(dcy + 0.011 * L)} Q${f2(dcx + 0.06 * dw)} ${f2(dcy - 0.006 * L)} ${f2(dcx + 0.3 * dw)} ${f2(dcy + 0.008 * L)}`,
        `M${f2(dcx - 0.24 * dw)} ${f2(dcy + 0.03 * L)} Q${f2(dcx + 0.04 * dw)} ${f2(dcy + 0.02 * L)} ${f2(dcx + 0.22 * dw)} ${f2(dcy + 0.027 * L)}`,
        // softer fold over the back knuckle [S7][S11], kept inside the dorsal edge
        `M${f2(dcx - 0.42 * dw)} ${f2(dcy - 0.004 * L)} Q${f2(dcx - 0.33 * dw)} ${f2(dcy - 0.012 * L)} ${f2(dcx - 0.25 * dw)} ${f2(dcy - 0.006 * L)}`,
    ];
    const [pcx, pcy] = [bow * 4 * exports.PIP_F * (1 - exports.PIP_F), edgePoint(exports.PIP_F, W0, L, p, bow, 1)[1]];
    const pw = widthAt(exports.PIP_F) * W0;
    // Oval crease at the middle joint [S1]: sampled rotated ellipse.
    const pipPts = [];
    for (let i = 0; i < 28; i++) {
        const a = (i / 28) * Math.PI * 2;
        const rx = 0.19 * pw;
        const ry = 0.052 * pw;
        const rot = -0.16;
        pipPts.push([
            pcx + 0.08 * pw + rx * Math.cos(a) * Math.cos(rot) - ry * Math.sin(a) * Math.sin(rot),
            pcy + rx * Math.cos(a) * Math.sin(rot) + ry * Math.sin(a) * Math.cos(rot),
        ]);
    }
    const pipCrease = poly(pipPts) + " Z";
    const pipCrease2 = `M${f2(pcx - 0.16 * pw)} ${f2(pcy + 0.026 * L)} Q${f2(pcx + 0.1 * pw)} ${f2(pcy + 0.018 * L)} ${f2(pcx + 0.3 * pw)} ${f2(pcy + 0.024 * L)}`;
    // ---- fingerprint arcs on the palmar pad (library/fingertip.json "prints"
    // pattern), deepest where the pad presses.
    const padPrints = [];
    for (let k = 0; k < 3; k++) {
        const f = 0.035 + 0.032 * k;
        const [px, py] = edgePoint(f, W0, L, p, bow, 1);
        const inset = 0.05 * W0 + 0.012 * L * k;
        padPrints.push(`M${f2(px - inset - 0.055 * L)} ${f2(py - 0.02 * L - 8 + 10 * k)} Q${f2(px - inset + 0.01 * L)} ${f2(py - 0.005 * L)} ${f2(px - inset + 0.05 * L)} ${f2(py - 0.03 * L - 4 + 8 * k)}`);
    }
    // ---- shading strips: dorsal shade (bone/tendon side, [S4]) and palmar
    // sheen (the convex fat-pad side catches the light).
    const strip = (f0, f1, side, insetFrac) => {
        const M = 34;
        const outerPts = [];
        const innerPts = [];
        for (let i = 0; i <= M; i++) {
            const f = f0 + ((f1 - f0) * i) / M;
            const [ex, ey] = edgePoint(f, W0, L, p, bow, side);
            const w = widthAt(f) * W0;
            outerPts.push([ex, ey]);
            innerPts.push([ex - side * insetFrac * w, ey]);
        }
        return poly(outerPts) + poly([...innerPts].reverse()).replace(/^M/, " L") + " Z";
    };
    const dorsalShade = strip(0.12, 0.99, -1, 0.16);
    const palmarSheen = strip(0.03, 0.62, 1, 0.2);
    // ---- rim-light path along the tip cap (cyan core + white inner in the
    // renderer; intensity scales with the shot's glow energy).
    const [rl, rr] = [edgePoint(0.035, W0, L, p, bow, -1), edgePoint(0.035, W0, L, p, bow, 1)];
    const rimPath = `M${f2(rl[0])} ${f2(rl[1] + 4)} Q${f2((rl[0] + rr[0]) / 2)} ${f2(y0 + 0.012 * L)} ${f2(rr[0])} ${f2(rr[1] + 4)}`;
    // ---- measurements, computed from the same samples that generate the paths.
    const wTip = widthAt(0.02) * W0;
    const wKnuckle = widthAt(exports.KNUCKLE_F) * W0;
    const wNail = widthAt((exports.NAIL_F0 + exports.NAIL_F1) / 2) * W0;
    const nailMidInnerX = nailInner[Math.floor(N / 2)][0];
    const nailMidPalmarX = edgePoint((exports.NAIL_F0 + exports.NAIL_F1) / 2, W0, L, p, bow, 1)[0];
    const padTopShift = 0.013 * L; // max dy at f=0, full press
    const padHeight = PAD_F * L;
    const measurements = {
        tipWidthPx: wTip,
        knuckleWidthPx: wKnuckle,
        nailZoneWidthPx: wNail,
        taperTipPct: (1 - wTip / wKnuckle) * 100,
        taperNailPct: (1 - wNail / wKnuckle) * 100,
        nailLengthFracOfDistal: (exports.NAIL_F1 - exports.NAIL_F0) / exports.DIP_F,
        nailWidthFracOfFinger: exports.NAIL_WIDTH_FRAC,
        nailDorsalOnly: nailMidInnerX < nailMidPalmarX,
        segmentRatios: [exports.DIP_F, exports.PIP_F - exports.DIP_F, exports.KNUCKLE_F - exports.PIP_F],
        lengthOverMiddleWidth: L / (widthAt(0.45) * W0),
        wrinkleCounts: { dip: 3, pip: 2 },
        padCompressionPct: (padTopShift / padHeight) * 100,
    };
    return {
        outline,
        nailPlate,
        nailRidge,
        cuticle,
        freeEdge,
        lunula,
        dipCreases,
        pipCrease,
        pipCrease2,
        padPrints,
        dorsalShade,
        palmarSheen,
        rimPath,
        measurements,
    };
}
