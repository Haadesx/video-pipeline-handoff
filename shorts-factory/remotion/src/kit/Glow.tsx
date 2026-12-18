// Glow — the charge at the contact: bloom spring on touch, flash, shift to an
// adjacent electrode node with comet ghosts while in transit, and a bouncy
// secondary reaction pulse. Three-layer glow (halo/mid/core) per §7 [project].
// Emissive breathing at 1 Hz — inside the 0.5–1.5 Hz band (§3, above visionOS
// ~0.2 Hz sensitivity). All motion is a pure function of the frame number.
import React from "react";
import { spring } from "remotion";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME } from "./theme";
import { SPRING } from "./motion";

const { width: W, height: H } = FRAME;

export const ChargeGlow: React.FC<{
  cam: CameraState;
  frame: number;
  fps: number;
  contact: { x: number; y: number };
  bloomStart: number;
  shiftStart: number;
  reactStart: number;
  flashStart: number;
  shiftDX: number; // shift target offset (lands on a lattice node)
  shiftDY: number;
}> = ({ cam, frame, fps, contact, bloomStart, shiftStart, reactStart, flashStart, shiftDX, shiftDY }) => {
  const shiftAt = (f: number): number =>
    f < shiftStart ? 0 : Math.min(1.15, spring({ frame: f - shiftStart, fps, config: SPRING.shift }));
  const bloom = frame < bloomStart ? 0 : Math.min(1.3, spring({ frame: frame - bloomStart, fps, config: SPRING.bloom }));
  const shift = shiftAt(frame);
  const reactRaw = frame < reactStart ? 0 : spring({ frame: frame - reactStart, fps, config: SPRING.react });
  const reactEnv = reactRaw * Math.exp(-Math.max(0, frame - reactStart) / 16); // decaying pulse
  const breathe = 1 + 0.03 * Math.sin(frame * 0.21); // 1 Hz (§3 band)
  const gs = Math.max(0, bloom) * (1 + 0.16 * reactEnv) * breathe;
  const gx = contact.x + shiftDX * shift;
  const gy = contact.y + shiftDY * shift;

  // Contact flash: 4-frame ramp, 16-frame decay.
  const fAge = frame - flashStart;
  const flashOp = fAge < 0 ? 0 : fAge < 4 ? (fAge / 4) * 0.5 : Math.max(0, 0.5 * (1 - (fAge - 4) / 16));

  // Comet ghosts while the charge travels (overlap action §1: parts of the
  // system finish at different times; motion leaves a trail in stills).
  const inTransit = frame >= shiftStart && shift < 0.985;
  const ghosts = inTransit
    ? [6, 12, 18].map((lag) => {
        const s = shiftAt(frame - lag);
        return { x: contact.x + shiftDX * s, y: contact.y + shiftDY * s, o: 0.2 - lag * 0.006, r: 30 - lag * 0.8 };
      })
    : [];

  return (
    <Parallax depth={DEPTH.fx} originX={contact.x} originY={contact.y} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        {flashOp > 0.005 && (
          <circle cx={contact.x} cy={contact.y} r={130} fill="url(#kitChargeCore)" opacity={flashOp} filter="url(#kitRippleBlur)" />
        )}
        {ghosts.map((g, i) => (
          <circle key={i} cx={g.x} cy={g.y} r={g.r} fill="url(#kitChargeMid)" opacity={g.o} />
        ))}
        {gs > 0.01 && (
          <g>
            <circle cx={gx} cy={gy} r={215 * gs} fill="url(#kitChargeHalo)" opacity={0.55 * gs} />
            <circle cx={gx} cy={gy} r={150 * gs} fill="url(#kitChargeMid)" opacity={0.8 * gs} filter="url(#kitGlowSoft)" />
            <circle cx={gx} cy={gy} r={34 * gs} fill="url(#kitChargeCore)" filter="url(#kitRimBlur)" />
          </g>
        )}
      </svg>
    </Parallax>
  );
};