"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const fingerGeometry_1 = require("../kit/fingerGeometry");
const results = [];
const add = (rule, cite, pass, measured) => {
    results.push({ rule, cite, pass, measured });
};
// Shot dimensions: L ≈ 5 × middle-segment width (5:1 rule).
const W0 = 190;
const L = 590;
const rest = (0, fingerGeometry_1.buildFingerGeometry)({ width: W0, length: L, press: 0, bow: 10 });
const full = (0, fingerGeometry_1.buildFingerGeometry)({ width: W0, length: L, press: 1.15, bow: 17 });
const m = rest.measurements;
// 1. Taper knuckle→tip ≥ 15–20% (checklist D §10-6).
add("taper tip→knuckle ≥15%", "D §10-6; [S1]", m.taperTipPct >= 15, `${m.taperTipPct.toFixed(1)}%`);
// 2. Nail-zone taper ≈ 2/5 for index/little (measured anchor).
add("nail-zone taper 30–45%", "[S1] measured", m.taperNailPct >= 30 && m.taperNailPct <= 45, `${m.taperNailPct.toFixed(1)}%`);
// 3. Nail length ≤ ½ of the distal segment.
add("nail length ≤½ distal segment", "[S1][S9][S12][S19][S40]", m.nailLengthFracOfDistal <= 0.5, `${(m.nailLengthFracOfDistal * 100).toFixed(1)}%`);
// 4. Nail width 3/5–3/4 of finger width.
add("nail width 0.60–0.75 × finger", "[S1 verbatim]", fingerGeometry_1.NAIL_WIDTH_FRAC >= 0.6 && fingerGeometry_1.NAIL_WIDTH_FRAC <= 0.75, `${fingerGeometry_1.NAIL_WIDTH_FRAC}`);
// 5. Nail on the dorsal side only.
add("nail dorsal only", "[S1][S13]", m.nailDorsalOnly, m.nailDorsalOnly ? "plate inside dorsal half" : "WRAPS PALMAR EDGE");
// 6. Segments 3:3:4, proximal longest.
const seg = m.segmentRatios;
const segOk = Math.abs(seg[0] - 0.3) < 1e-9 && Math.abs(seg[1] - 0.3) < 1e-9 && Math.abs(seg[2] - 0.4) < 1e-9;
add("segments 3:3:4, proximal longest", "[S1 drawing rule]", segOk, seg.join(":"));
// 7. Length ≈ 5 × middle-segment width.
add("L ÷ middle width ≈ 5 (4.5–5.5)", "[S1][S39]", m.lengthOverMiddleWidth >= 4.5 && m.lengthOverMiddleWidth <= 5.5, m.lengthOverMiddleWidth.toFixed(2));
// 8. ≥1 crease mark per joint.
add("creases: ≥1 at DIP, ≥1 at PIP", "[S1][S7][S11]", m.wrinkleCounts.dip >= 1 && m.wrinkleCounts.pip >= 1, `DIP×${m.wrinkleCounts.dip} PIP×${m.wrinkleCounts.pip}`);
// 9. Pad compression at full press inside the 4–8% band.
add("pad squash 4–8% at full press", "[project D §6; S37/S38 bracket]", m.padCompressionPct >= 4 && m.padCompressionPct <= 8, `${m.padCompressionPct.toFixed(1)}%`);
// 10. Independent verification of the GENERATED outline path (not just the
// measurements object): parse the path coordinates, measure the horizontal
// extent in the tip band vs the knuckle band, and confirm the press state
// widens the pad band (volume preservation) while the tip band sinks.
const parsePts = (d) => {
    const pts = [];
    const re = /([ML])\s*(-?[\d.]+)\s+(-?[\d.]+)/g;
    let match;
    while ((match = re.exec(d)) !== null)
        pts.push([parseFloat(match[2]), parseFloat(match[3])]);
    return pts;
};
const extent = (pts, yLo, yHi) => {
    let min = Infinity;
    let max = -Infinity;
    for (const [x, y] of pts) {
        if (y >= yLo && y <= yHi) {
            min = Math.min(min, x);
            max = Math.max(max, x);
        }
    }
    return max - min;
};
const restPts = parsePts(rest.outline);
const fullPts = parsePts(full.outline);
const tipBand = [-0.04 * L, 0.02 * L];
const knuckBand = [-1.01 * L, -0.97 * L];
const padBand = [-0.2 * L, 0.02 * L];
const tipRest = extent(restPts, tipBand[0], tipBand[1]);
const tipFull = extent(fullPts, tipBand[0], tipBand[1]);
const knuckRest = extent(restPts, knuckBand[0], knuckBand[1]);
const padRest = extent(restPts, padBand[0], padBand[1]);
const padFull = extent(fullPts, padBand[0], padBand[1]);
const pathTaperPct = (1 - tipRest / knuckRest) * 100;
add("outline path taper ≥15% (parsed)", "D §10-6", pathTaperPct >= 15, `${pathTaperPct.toFixed(1)}% (tip ${tipRest.toFixed(0)}px vs knuckle ${knuckRest.toFixed(0)}px)`);
add("press widens pad band (volume)", "[S21][S24]", padFull > padRest, `rest ${padRest.toFixed(1)}px → press ${padFull.toFixed(1)}px`);
// Press SINKS the tip cap into the glass (the compression half of the squash,
// anchored at the contact): the lowest tip-zone points must move DOWN (y grows
// with press). Flattening itself (capH shrink) is verified via
// padCompressionPct, measured from the same deformation constants.
const tipZoneMax = (pts) => {
    let max = -Infinity;
    for (const [, y] of pts)
        if (y > -0.15 * L && y < 0.15 * L)
            max = Math.max(max, y);
    return max;
};
const sinkRest = tipZoneMax(restPts);
const sinkFull = tipZoneMax(fullPts);
add("press sinks tip cap (≥5px)", "[project D §6]", sinkFull >= sinkRest + 5, `rest ${sinkRest.toFixed(1)}px → press ${sinkFull.toFixed(1)}px`);
// 11. Nail plate stays inside the outline's dorsal region: every nail point's
// x must be left of the palmar edge at the same height (sampled).
const nailPts = parsePts(rest.nailPlate);
const palmarEdgeAt = (y) => {
    let best = -Infinity;
    for (const [, py] of restPts)
        if (Math.abs(py - y) < 6)
            best = Math.max(best, 0);
    // fallback: use the palmar extent near that y
    let max = -Infinity;
    for (const [x, py] of restPts)
        if (Math.abs(py - y) < 8)
            max = Math.max(max, x);
    return max;
};
let nailInside = true;
for (const [x, y] of nailPts) {
    const pe = palmarEdgeAt(y);
    if (pe > -Infinity && x > pe - 2)
        nailInside = false;
}
add("nail plate inside outline", "[S13 embedded]", nailInside, nailInside ? "all plate pts < palmar edge" : "PLATE CROSSES PALMAR EDGE");
// ---- report ----
let fails = 0;
for (const r of results) {
    if (!r.pass)
        fails++;
    console.log(`${r.pass ? "PASS" : "FAIL"}  ${r.rule}  [${r.cite}]  measured: ${r.measured}`);
}
console.log(JSON.stringify({
    verdict: fails === 0 ? "PASS" : "FAIL",
    checks: results.length,
    fails,
    measurements: m,
    pathMeasured: {
        outlineTaperPct: Number(pathTaperPct.toFixed(1)),
        tipBandPx: { rest: Number(tipRest.toFixed(1)), press: Number(tipFull.toFixed(1)) },
        padBandPx: { rest: Number(padRest.toFixed(1)), press: Number(padFull.toFixed(1)) },
    },
    dimensions: { W0, L },
    joints: { DIP_F: fingerGeometry_1.DIP_F, PIP_F: fingerGeometry_1.PIP_F, KNUCKLE_F: fingerGeometry_1.KNUCKLE_F },
}, null, 2));
process.exit(fails === 0 ? 0 : 1);
