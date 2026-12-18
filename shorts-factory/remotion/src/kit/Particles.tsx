// Particles — ambient motes (the world keeps living: §4, C §4.1-7 holds keep
// living) plus sparks launched from the contact when the wave fires. Sparks
// fly on ballistic arcs — launch up, gravity bends them back down (§1 arcs,
// not straight lines). Seeded noise only: no Math.random at render time.
import React from "react";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { rnd } from "./motion";

const { width: W, height: H } = FRAME;
const MOTES = 30;
const SPARKS = 14;

export const Particles: React.FC<{
  cam: CameraState;
  frame: number;
  contact: { x: number; y: number };
  sparkStart: number;
}> = ({ cam, frame, contact, sparkStart }) => {
  const motes: React.ReactNode[] = [];
  for (let k = 0; k < MOTES; k++) {
    const speed = 0.5 + rnd(k + 5) * 0.9;
    const y = H + 60 - ((frame * speed + rnd(k + 7) * (H + 120)) % (H + 120));
    const x = rnd(k) * W + 26 * Math.sin(frame * 0.02 + rnd(k + 3) * 6.28);
    const tw = 0.5 + 0.5 * Math.sin(frame * 0.05 + rnd(k + 3) * 6.28);
    motes.push(
      <circle key={k} cx={x} cy={y} r={1.6 + rnd(k + 11) * 2.4} fill={k % 7 === 0 ? PALETTE.yellow : PALETTE.cyan} opacity={0.08 + 0.16 * tw} />,
    );
  }
  const sparks: React.ReactNode[] = [];
  for (let k = 0; k < SPARKS; k++) {
    const launch = sparkStart + rnd(k) * 22;
    const age = frame - launch;
    if (age <= 0 || age >= 34) continue;
    const ang = -Math.PI / 2 + (rnd(k + 13) - 0.5) * 1.9;
    const dist = 90 + rnd(k + 17) * 230;
    const tt = age / 34;
    const x = contact.x + Math.cos(ang) * dist * tt;
    const y = contact.y + Math.sin(ang) * dist * tt + 0.014 * age * age; // gravity arc
    sparks.push(
      <circle key={k} cx={x} cy={y} r={2.4} fill={k % 3 === 0 ? PALETTE.white : PALETTE.yellow} opacity={0.85 * (1 - tt)} />,
    );
  }
  return (
    <Parallax depth={DEPTH.particles} originX={contact.x} originY={contact.y} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        {motes}
        {sparks}
      </svg>
    </Parallax>
  );
};