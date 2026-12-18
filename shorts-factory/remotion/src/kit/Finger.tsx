// Finger — anatomy-correct pressing fingertip. The owner rejected the v1
// pilot's "sausage": a uniform rounded rectangle has no taper, no segments,
// no nail, no pad deformation. This component renders buildFingerGeometry()
// (src/kit/fingerGeometry.ts, every ratio cited to research file D) with the
// library/fingertip.json palette:
//  - tapered three-segment silhouette with direction changes at DIP/PIP [S1][S9]
//  - convex palmar pad vs straighter dorsal side [S4]
//  - curved nail inset on the BACK of the last segment [S1][S13][S15]
//  - creases at both joints, fingerprint arcs on the pad [S1][S7][S11]
//  - press deformation localized to the pad: it compresses, widens (volume
//    preservation [S21][S24]) and its cap flattens, anchored at the contact
//  - shaft squash lands LATE (caller passes shaftSquash from a late spring):
//    nothing stops all at once (A §2.9-2.10, overlap action §1)
import React, { useMemo } from "react";
import { buildFingerGeometry } from "./fingerGeometry";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { clamp01 } from "./motion";

const { width: W, height: H } = FRAME;

export const Finger: React.FC<{
  cam: CameraState;
  tipX: number;
  tipY: number;
  width: number; // W0 — full width at the knuckle reference
  length: number; // L — tip→knuckle ≈ 5× middle-segment width [S1][S39]
  press: number; // 0..1.15 — pad compression parameter (spring value)
  shaftSquash: number; // 1 = none; <1 compresses the shaft (late-settle overlap)
  rimEnergy: number; // 0..1 — cyan rim light on the pad from the glow below
  ghostVel: number; // px per 2 frames; |v|>18 draws motion ghosts (arcs §1)
  bow?: number; // axis-bow amplitude — joints sit on curves, not ruler lines
  reach?: number; // silhouette extension past the knuckle (hand stub). 1.6 keeps
  // the stub just off-frame in shots; QC sheets raise it so the top never
  // shows a flat cut.
  originX?: number;
  originY?: number;
  idSuffix?: string; // unique clip id when several fingers render at once
}> = ({
  cam,
  tipX,
  tipY,
  width,
  length,
  press,
  shaftSquash,
  rimEnergy,
  ghostVel,
  bow = 10,
  reach = 1.6,
  originX = 540,
  originY = 900,
  idSuffix = "",
}) => {
  const geom = useMemo(
    () => buildFingerGeometry({ width, length, press, bow, reach }),
    [width, length, press, bow, reach],
  );
  const p = clamp01(press);
  const wrinkleOp = 0.38 + 0.26 * p; // skin bunches at the joint on press [S4]
  const printOp = 0.3 + 0.34 * p; // fingerprint arcs deepen where the pad presses
  const rim = clamp01(rimEnergy);
  const ghosts = Math.abs(ghostVel) > 18 ? [-ghostVel * 0.55, -ghostVel * 1.1] : [];
  const clipId = `fgClip${idSuffix}`;
  return (
    <Parallax depth={DEPTH.finger} originX={originX} originY={originY} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        <g transform={`translate(${tipX} ${tipY}) scale(1 ${shaftSquash})`}>
          <defs>
            <clipPath id={clipId}>
              <path d={geom.outline} />
            </clipPath>
          </defs>
          {/* Motion ghosts behind fast movement — speed reads in stills. */}
          {ghosts.map((gy, i) => (
            <path key={i} d={geom.outline} transform={`translate(0 ${gy})`} fill={PALETTE.skin} opacity={i === 0 ? 0.15 : 0.08} />
          ))}
          <path d={geom.outline} fill="url(#kitSkin)" />
          <g clipPath={`url(#${clipId})`}>
            <path d={geom.dorsalShade} fill="#8f4a1c" opacity={0.42} filter="url(#kitGlowSoft)" />
            <path d={geom.palmarSheen} fill={PALETTE.skinLight} opacity={0.5} filter="url(#kitGlowSoft)" />
            {geom.dipCreases.map((d, i) => (
              <path
                key={`d${i}`}
                d={d}
                fill="none"
                stroke={PALETTE.skinShadow}
                strokeWidth={i === 2 ? 4 : 5}
                strokeLinecap="round"
                opacity={i === 2 ? wrinkleOp * 0.6 : wrinkleOp}
              />
            ))}
            <path d={geom.pipCrease} fill="none" stroke={PALETTE.skinShadow} strokeWidth={4.5} opacity={wrinkleOp * 0.85} />
            <path d={geom.pipCrease2} fill="none" stroke={PALETTE.skinShadow} strokeWidth={4} strokeLinecap="round" opacity={wrinkleOp * 0.7} />
            {geom.padPrints.map((d, i) => (
              <path key={`p${i}`} d={d} fill="none" stroke={PALETTE.skinShadow} strokeWidth={5} strokeLinecap="round" opacity={printOp * (1 - i * 0.22)} />
            ))}
            {/* Light spill from the glowing lattice onto the compressed pad. */}
            <ellipse cx={0} cy={0.02 * length} rx={width * 0.3} ry={length * 0.05} fill="url(#kitPressSpill)" opacity={0.55 * p * rim} filter="url(#kitGlowSoft)" />
          </g>
          {/* Nail: inset plate on the back of the last segment with a
              cylindrical highlight, cuticle fold and free-edge shadow — reads
              embedded, not pasted on [S13][S15]. */}
          <path d={geom.nailPlate} fill="url(#kitNail)" stroke="#d9a184" strokeWidth={1.5} opacity={0.85} />
          <path d={geom.lunula} fill="none" stroke="#f2f7ff" strokeWidth={7} strokeLinecap="round" opacity={0.55} filter="url(#kitNailBlur)" />
          <path d={geom.nailRidge} fill="none" stroke="#ffffff" strokeWidth={5} strokeLinecap="round" opacity={0.45} filter="url(#kitNailBlur)" />
          <path d={geom.cuticle} fill="none" stroke={PALETTE.skinShadow} strokeWidth={4} strokeLinecap="round" opacity={0.5} />
          <path d={geom.freeEdge} fill="none" stroke="#c98f6e" strokeWidth={3} strokeLinecap="round" opacity={0.38} />
          {/* Rim light: cyan core + white inner; intensity from shot energy. */}
          <path d={geom.rimPath} fill="none" stroke={PALETTE.cyan} strokeWidth={9} strokeLinecap="round" opacity={0.5 * rim} filter="url(#kitRimBlur)" />
          <path d={geom.rimPath} fill="none" stroke="#ffffff" strokeWidth={3} strokeLinecap="round" opacity={0.65 * rim} />
        </g>
      </svg>
    </Parallax>
  );
};