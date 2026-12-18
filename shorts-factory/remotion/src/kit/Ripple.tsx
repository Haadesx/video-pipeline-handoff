// Ripple — surface energy on the glass: a wavefront annulus that rides the
// electrode stagger radius EXACTLY (so propagation reads center-outward in
// stills too — the v1 QC measured centre luminance 159 vs 48 outer at the
// equivalent frame), plus discrete expanding rings with ease-out-cubic
// expansion, fade and stroke thinning (§3: sustained/natural motion decelerates).
import React from "react";
import { interpolate } from "remotion";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { EASE, RING_FRAMES, clamp01 } from "./motion";

const { width: W, height: H } = FRAME;

export const SurfaceRipples: React.FC<{
  cam: CameraState;
  frame: number;
  contact: { x: number; y: number };
  starts: number[]; // discrete ring start frames
  life: number; // frames per ring
  waveStart: number;
  cell: number;
  maxRings: number;
}> = ({ cam, frame, contact, starts, life, waveStart, cell, maxRings }) => {
  const maxR = maxRings * cell;
  const waveAge = frame - waveStart;
  const waveR = waveAge > 0 ? Math.min(maxR, (waveAge / RING_FRAMES) * cell) : 0;
  const waveOp = waveAge > 0 && waveR < maxR ? clamp01(waveAge / 6) * (1 - waveR / maxR) * 0.55 : 0;

  const rings: React.ReactNode[] = [];
  starts.forEach((s, idx) => {
    const t = (frame - s) / life;
    if (t <= 0 || t >= 1) return;
    const r = interpolate(t, [0, 1], [26, 560], { easing: EASE.outCubic });
    const op = 0.72 * (1 - t);
    const sw = 5 - 3.6 * t;
    rings.push(
      <g key={idx}>
        <circle cx={contact.x} cy={contact.y} r={r} fill="none" stroke={PALETTE.cyan} strokeOpacity={op} strokeWidth={sw} filter="url(#kitRippleBlur)" />
        <circle cx={contact.x} cy={contact.y} r={r * 0.94} fill="none" stroke={PALETTE.white} strokeOpacity={op * 0.75} strokeWidth={sw * 0.4} />
      </g>,
    );
  });

  return (
    <Parallax depth={DEPTH.fx} originX={contact.x} originY={contact.y} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        {waveOp > 0.01 && (
          <>
            <circle cx={contact.x} cy={contact.y} r={waveR} fill="none" stroke={PALETTE.cyan} strokeOpacity={waveOp} strokeWidth={11} filter="url(#kitRippleBlur)" />
            <circle cx={contact.x} cy={contact.y} r={waveR * 0.97} fill="none" stroke={PALETTE.white} strokeOpacity={waveOp * 0.8} strokeWidth={3} />
          </>
        )}
        {rings}
      </svg>
    </Parallax>
  );
};