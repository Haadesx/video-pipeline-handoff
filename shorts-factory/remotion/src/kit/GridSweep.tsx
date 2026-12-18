// GridSweep — the chip's scan made visible: bright bars sweep the electrode
// lattice (a vertical bar one way, a horizontal bar at an offset period —
// "crossing again and again" / "scans the grid many times a second"), clipped
// to the slab, and nodes near a bar sparkle as it passes. Kit extension for
// the Film composition (R4, shots 2 and 7). Same parallax depth as Grid.tsx so
// bars and nodes stay registered.
import React from "react";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { clamp01 } from "./motion";

const { width: W, height: H } = FRAME;

export const GridSweep: React.FC<{
  cam: CameraState;
  frame: number;
  cx: number;
  cy: number;
  half: number; // lattice half-extent (cells)
  cell: number;
  n: number;
  periodFrames?: number; // frames per vertical-bar sweep
  intensity?: number; // 0..1
}> = ({ cam, frame, cx, cy, half, cell, n, periodFrames = 42, intensity = 1 }) => {
  const t1 = (frame % periodFrames) / periodFrames;
  const p2 = periodFrames * 2;
  const t2 = ((frame + p2 * 0.37) % p2) / p2;
  const bars = [
    { vert: true as const, pos: cx - half + 2 * half * t1, op: 0.8 },
    { vert: false as const, pos: cy - half + 2 * half * t2, op: 0.55 },
  ];
  const near = (x: number, y: number): number => {
    let s = 0;
    for (const b of bars) {
      const d = b.vert ? Math.abs(x - b.pos) : Math.abs(y - b.pos);
      s = Math.max(s, clamp01(1 - d / (cell * 0.8)));
    }
    return s * s * intensity;
  };
  const sparks: React.ReactNode[] = [];
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const x = cx - half + j * cell;
      const y = cy - half + i * cell;
      const s = near(x, y);
      if (s > 0.04) {
        sparks.push(
          <g key={`s${i}-${j}`}>
            <circle cx={x} cy={y} r={6 + 9 * s} fill="url(#kitNode)" opacity={s} />
            <circle cx={x} cy={y} r={2.4} fill={PALETTE.white} opacity={s * 0.9} />
          </g>,
        );
      }
    }
  }
  const barEls = bars.map((b, i) =>
    b.vert ? (
      <g key={i}>
        <line
          x1={b.pos}
          y1={cy - half}
          x2={b.pos}
          y2={cy + half}
          stroke={PALETTE.cyan}
          strokeOpacity={b.op * intensity}
          strokeWidth={5}
          filter="url(#kitRippleBlur)"
        />
        <line
          x1={b.pos}
          y1={cy - half}
          x2={b.pos}
          y2={cy + half}
          stroke={PALETTE.white}
          strokeOpacity={b.op * 0.8 * intensity}
          strokeWidth={2.6}
        />
      </g>
    ) : (
      <g key={i}>
        <line
          x1={cx - half}
          y1={b.pos}
          x2={cx + half}
          y2={b.pos}
          stroke={PALETTE.cyan}
          strokeOpacity={b.op * intensity}
          strokeWidth={5}
          filter="url(#kitRippleBlur)"
        />
        <line
          x1={cx - half}
          y1={b.pos}
          x2={cx + half}
          y2={b.pos}
          stroke={PALETTE.white}
          strokeOpacity={b.op * 0.8 * intensity}
          strokeWidth={2.6}
        />
      </g>
    ),
  );
  return (
    <Parallax depth={DEPTH.grid} originX={cx} originY={cy} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        <g clipPath="url(#kitGlassClip)">{barEls}</g>
        <g clipPath="url(#kitGlassClip)">{sparks}</g>
      </svg>
    </Parallax>
  );
};