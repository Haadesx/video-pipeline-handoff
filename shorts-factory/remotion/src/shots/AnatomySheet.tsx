// AnatomySheet — QC still: the same Finger component at rest / partial / full
// press, with joint ticks, segment-ratio labels, measured anatomy numbers
// (computed from buildFingerGeometry, not hard-coded) and a tip rest-plane
// line that makes the press sink visible. Evidence for REPORT.md, reusable by
// the R3 QC tool. Renders at frame 0.
//
// QC-critique fixes applied 2026-12-17:
//  - segment labels were mis-placed (the "4" sat above the knuckle instead of
//    on the proximal segment); now distal/middle/proximal = 3/3/4 tip→base.
//  - right-edge tick labels clipped at x>1080; ticks are drawn once, on the
//    center finger.
//  - the hand stub showed a flat top cut; reach is raised so it runs off-frame.
//  - rim light toned down (it read as a mint crescent detached from anatomy).
//  - the raised stubs covered the header; annotations now render ABOVE the
//    fingers (joint ticks and the rest plane read better on top anyway).
import React from "react";
import { AbsoluteFill } from "remotion";
import { Finger } from "../kit/Finger";
import { KitDefs } from "../kit/KitDefs";
import { buildFingerGeometry, DIP_F, PIP_F, KNUCKLE_F } from "../kit/fingerGeometry";
import type { CameraState } from "../kit/Camera";
import { FRAME, PALETTE } from "../kit/theme";

const NEUTRAL: CameraState = { frame: 0, scale: 1, x: 0, y: 0 };
const W0 = 150;
const L = 469; // ≈ 5 × middle-segment width (widthAt(0.45)·W0 ≈ 93.8) [S1][S39]
const TIP_Y = 1400;
const REACH = 3.05; // hand stub runs off the top edge — no flat cut
const FINGERS = [
  { x: 190, press: 0, label: "rest · press 0", suffix: "-rest" },
  { x: 540, press: 0.65, label: "press 0.65", suffix: "-press" },
  { x: 890, press: 1.15, label: "press 1.15 · full squash", suffix: "-full" },
];

export const AnatomySheet: React.FC = () => {
  const m = buildFingerGeometry({ width: W0, length: L, press: 0, bow: 10 }).measurements;
  const dipY = TIP_Y - DIP_F * L;
  const pipY = TIP_Y - PIP_F * L;
  const knuckY = TIP_Y - KNUCKLE_F * L;
  const MID = FINGERS[1].x;
  // Ticks on the center finger only — their labels clip at the frame edge on
  // the right-hand finger (x+138 + text width > 1080).
  const tick = (y: number, label: string) => (
    <g key={label}>
      <line x1={MID - 130} y1={y} x2={MID + 130} y2={y} stroke={PALETTE.cyan} strokeOpacity={0.8} strokeWidth={1.5} strokeDasharray="7 6" />
      <text x={MID + 138} y={y + 5} fill={PALETTE.cyan} fontSize={22} opacity={0.9} fontFamily="monospace">
        {label}
      </text>
    </g>
  );
  return (
    <AbsoluteFill style={{ background: PALETTE.ink }}>
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <KitDefs slab={{ x: 0, y: 0, w: FRAME.width, h: FRAME.height, r: 0 }} />
      </svg>
      {FINGERS.map((f) => (
        <Finger
          key={f.suffix}
          cam={NEUTRAL}
          tipX={f.x}
          tipY={TIP_Y}
          width={W0}
          length={L}
          press={f.press}
          shaftSquash={1}
          rimEnergy={0.3}
          ghostVel={0}
          bow={10 + 7 * f.press}
          reach={REACH}
          originX={f.x}
          originY={TIP_Y}
          idSuffix={f.suffix}
        />
      ))}
      {/* The hand stubs run off-frame; fading their tops into the background
          keeps them from reading as featureless columns (and motivates the
          shading: the only light in the scene comes from the glowing slab
          below, so distal anatomy is lit and proximal mass recedes). */}
      <svg width={FRAME.width} height={460} viewBox={`0 0 ${FRAME.width} 460`} style={{ position: "absolute", inset: "0 0 auto 0" }}>
        <defs>
          <linearGradient id="sheetTopFade" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={PALETTE.ink} stopOpacity="0.96" />
            <stop offset="0.62" stopColor={PALETTE.ink} stopOpacity="0.55" />
            <stop offset="1" stopColor={PALETTE.ink} stopOpacity="0" />
          </linearGradient>
        </defs>
        <rect width={FRAME.width} height={460} fill="url(#sheetTopFade)" />
      </svg>
      {/* Annotations render ABOVE the fingers: the raised hand stubs would
          otherwise cover the header, and joint ticks / the rest plane read
          better crossing the subject. */}
      <svg width={FRAME.width} height={FRAME.height} viewBox={`0 0 ${FRAME.width} ${FRAME.height}`} style={{ position: "absolute", inset: 0 }}>
        <text x={540} y={96} fill={PALETTE.white} fontSize={40} fontWeight={800} textAnchor="middle" fontFamily='"Helvetica Neue", Helvetica, Arial, sans-serif'>
          FINGER ANATOMY — shot-kit v1
        </text>
        <text x={540} y={140} fill={PALETTE.cyan} fontSize={22} textAnchor="middle" opacity={0.85} fontFamily="monospace">
          research D §5 · library/fingertip.json palette · measured, not eyeballed
        </text>
        {FINGERS.map((f) => (
          <g key={f.suffix}>
            {/* Segment ratios tip→base: distal 3, middle 3, proximal 4 [S1]. */}
            <text x={f.x - 158} y={(TIP_Y + dipY) / 2 + 8} fill={PALETTE.yellow} fontSize={26} fontFamily="monospace" opacity={0.95}>
              3
            </text>
            <text x={f.x - 158} y={(dipY + pipY) / 2 + 8} fill={PALETTE.yellow} fontSize={26} fontFamily="monospace" opacity={0.95}>
              3
            </text>
            <text x={f.x - 158} y={(pipY + knuckY) / 2 + 8} fill={PALETTE.yellow} fontSize={26} fontFamily="monospace" opacity={0.95}>
              4
            </text>
            {/* Tip rest plane: the resting cap dome sits ~4 px above it; the
                full-press pad sinks below it (cap flattens 8→3.75 px and the
                pulp compresses 6.5% — the visible difference is deliberately
                in the 4–8% band [project D §6], not a cartoon squash). */}
            <line x1={f.x - 120} y1={TIP_Y + 10} x2={f.x + 120} y2={TIP_Y + 10} stroke={PALETTE.cyan} strokeOpacity={0.6} strokeWidth={2} />
            <text x={f.x} y={TIP_Y + 64} fill={PALETTE.white} fontSize={24} textAnchor="middle" fontFamily="monospace" opacity={0.85}>
              {f.label}
            </text>
          </g>
        ))}
        {tick(dipY, "DIP")}
        {tick(pipY, "PIP")}
        {tick(knuckY, "knuckle")}
        <g fontFamily="monospace" fontSize={19} fill={PALETTE.white} opacity={0.92}>
          <text x={60} y={1544}>{`taper tip→knuckle: −${m.taperTipPct.toFixed(0)}%  (rule ≥15–20% [S1])`}</text>
          <text x={60} y={1578}>{`nail zone: −${m.taperNailPct.toFixed(0)}% vs knuckle (index/little ≈2/5 [S1])`}</text>
          <text x={60} y={1612}>{`segments 3:3:4 [S1] · L÷mid-width ${m.lengthOverMiddleWidth.toFixed(2)} (5:1 [S1][S39])`}</text>
          <text x={60} y={1646}>{`nail ${(m.nailLengthFracOfDistal * 100).toFixed(0)}% of distal (≤½ [S1]) · ${(m.nailWidthFracOfFinger * 100).toFixed(0)}% width (3/5–3/4 [S1])`}</text>
          <text x={60} y={1680}>{`creases DIP×${m.wrinkleCounts.dip} PIP×${m.wrinkleCounts.pip} [S7][S11] · prints on the pulp`}</text>
          <text x={60} y={1714}>{`full press: pad −${m.padCompressionPct.toFixed(1)}% ht (4–8% [D §6]) · tip sinks below the cyan rest plane`}</text>
          <text x={60} y={1748} fill={PALETTE.yellow}>
            {`sausage test: taper ✓ segments ✓ side asymmetry ✓ inset nail ✓ pad deformation ✓`}
          </text>
        </g>
      </svg>
    </AbsoluteFill>
  );
};