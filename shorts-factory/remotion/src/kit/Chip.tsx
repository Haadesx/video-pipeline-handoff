// Chip — the touch-controller chip: package body, pin stubs, die, and a
// "reads" flash. Kit extension for the Film composition (R4): shots 5 and 7
// need a visible chip that fires when it reads the grid ("A chip reads that
// shift" / "A chip scans the grid"). One read = readStart; repeated scanning
// = scanEvery (frames between read pulses). Flash envelope decays over 30 f;
// ring expands ease-free linear (a scan pulse, not a ripple — Ripple.tsx owns
// the surface-ring grammar).
import React from "react";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";

const { width: W, height: H } = FRAME;

export const Chip: React.FC<{
  cam: CameraState;
  frame: number;
  x: number;
  y: number;
  w?: number;
  h?: number;
  readStart?: number; // frame of a single read — flash + ring
  scanEvery?: number; // frames between repeated read pulses
  depth?: number; // parallax depth (default: grid layer — the chip is under glass)
}> = ({ cam, frame, x, y, w = 160, h = 116, readStart, scanEvery, depth = DEPTH.grid }) => {
  const hw = w / 2;
  const hh = h / 2;
  let flash = 0;
  let ringP = 0;
  if (readStart !== undefined && frame >= readStart) {
    const age = frame - readStart;
    if (age < 30) {
      flash = 1 - age / 30;
      ringP = age / 26;
    }
  }
  if (scanEvery !== undefined) {
    const age = frame % scanEvery;
    if (age < 16) {
      flash = Math.max(flash, 1 - age / 16);
      ringP = Math.max(ringP, age / 14);
    }
  }
  const pins: React.ReactNode[] = [];
  for (let i = 0; i < 5; i++) {
    const py = y - hh + (h / 6) * (i + 1);
    pins.push(
      <rect key={`l${i}`} x={x - hw - 17} y={py - 4} width={17} height={8} rx={2} fill={PALETTE.cyanDim} />,
      <rect key={`r${i}`} x={x + hw} y={py - 4} width={17} height={8} rx={2} fill={PALETTE.cyanDim} />,
    );
  }
  const dieS = w * 0.42;
  return (
    <Parallax depth={depth} originX={x} originY={y} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        {pins}
        <rect
          x={x - hw}
          y={y - hh}
          width={w}
          height={h}
          rx={14}
          fill="#0b1428"
          stroke={PALETTE.cyan}
          strokeOpacity={0.45 + 0.45 * flash}
          strokeWidth={2.5}
        />
        <rect
          x={x - dieS / 2}
          y={y - dieS / 2}
          width={dieS}
          height={dieS}
          rx={6}
          fill="none"
          stroke={PALETTE.cyan}
          strokeOpacity={0.3 + 0.6 * flash}
          strokeWidth={2}
        />
        <circle cx={x} cy={y} r={5} fill={PALETTE.cyan} opacity={0.5 + 0.5 * flash} />
        {flash > 0.01 && (
          <>
            <circle
              cx={x}
              cy={y}
              r={26 + 110 * ringP}
              fill="none"
              stroke={PALETTE.cyan}
              strokeOpacity={0.55 * flash}
              strokeWidth={3}
              filter="url(#kitRippleBlur)"
            />
            <rect
              x={x - dieS / 2}
              y={y - dieS / 2}
              width={dieS}
              height={dieS}
              rx={6}
              fill={PALETTE.cyan}
              opacity={0.45 * flash}
              filter="url(#kitGlowSoft)"
            />
          </>
        )}
      </svg>
    </Parallax>
  );
};