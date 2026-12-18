// Grid — the 13×13 sense-electrode lattice under the glass. Nodes light as
// ONE wave radiating from the contact: ring k fires at waveStart + k·0.52f
// (≈17 ms/ring, inside the 10–25 ms stagger band §4). Each node ignition is a
// spring (overshoot pop, §3 — springs carry weight), near nodes flare and
// decay, lit nodes breathe at 1 Hz (0.5–1.5 Hz emissive band, §3 Apple HIG;
// above visionOS's ~0.2 Hz sensitivity zone). Bus lines are clipped to the
// slab so the lattice reads as embedded in the glass.
import React from "react";
import { spring } from "remotion";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { RING_FRAMES, clamp01, rnd } from "./motion";

const { width: W, height: H } = FRAME;

export const ElectrodeGrid: React.FC<{
  cam: CameraState;
  frame: number;
  fps: number;
  n: number;
  cell: number;
  cx: number;
  cy: number;
  waveStart: number;
  energy: number; // 0..1 — brightens the bus lines
}> = ({ cam, frame, fps, n, cell, cx, cy, waveStart, energy }) => {
  const half = ((n - 1) / 2) * cell;
  const nodes: React.ReactNode[] = [];
  const bus: React.ReactNode[] = [];
  for (let i = 0; i < n; i++) {
    const y = cy - half + i * cell;
    bus.push(
      <line key={`bh${i}`} x1={cx - half} y1={y} x2={cx + half} y2={y} stroke={PALETTE.cyan} strokeOpacity={0.06 + 0.05 * energy} strokeWidth={1.2} />,
      <line key={`bv${i}`} x1={cx - half + i * cell} y1={cy - half} x2={cx - half + i * cell} y2={cy + half} stroke={PALETTE.cyan} strokeOpacity={0.06 + 0.05 * energy} strokeWidth={1.2} />,
    );
    for (let j = 0; j < n; j++) {
      const x = cx - half + j * cell;
      const ring = Math.round(Math.hypot(x - cx, y - cy) / cell);
      const jitter = (rnd(i * 31 + j * 7 + 3) - 0.5) * 0.3;
      const lightFrame = waveStart + ring * RING_FRAMES + jitter;
      const lit =
        frame < lightFrame
          ? 0
          : Math.min(1.25, spring({ frame: frame - lightFrame, fps, config: { damping: 9, stiffness: 190, mass: 0.8 } }));
      const flareAge = frame - lightFrame;
      const flare = ring <= 1 && flareAge >= 0 && flareAge < 18 ? 1 - flareAge / 18 : 0;
      const breathe = lit > 0.9 ? 0.86 + 0.14 * Math.sin(frame * 0.21 + (i + j) * 0.7) : 1;
      if (lit > 0.01 || flare > 0.01) {
        nodes.push(
          <g key={`n${i}-${j}`}>
            {flare > 0.01 && (
              <circle cx={x} cy={y} r={11 + 27 * flare} fill="none" stroke={PALETTE.cyan} strokeOpacity={0.5 * flare} strokeWidth={2} filter="url(#kitRippleBlur)" />
            )}
            <circle cx={x} cy={y} r={5 + 4 * Math.min(1, lit)} fill="url(#kitNode)" opacity={clamp01(lit) * breathe} />
            <circle cx={x} cy={y} r={2.6} fill={PALETTE.white} opacity={clamp01(lit) * 0.9 * breathe} />
          </g>,
        );
      } else {
        nodes.push(
          <circle key={`n${i}-${j}`} cx={x} cy={y} r={4.4} fill={PALETTE.cyanDim} stroke={PALETTE.cyan} strokeOpacity={0.2} strokeWidth={1} />,
        );
      }
    }
  }
  return (
    <Parallax depth={DEPTH.grid} originX={cx} originY={cy} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        <g clipPath="url(#kitGlassClip)">{bus}</g>
        {nodes}
      </svg>
    </Parallax>
  );
};