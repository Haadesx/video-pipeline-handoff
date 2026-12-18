// Callout — the "SMOKE SHELF" tag: a label box in the margin with a leader line
// drawn out to a dot on the thing it names (reference: NoMargin chimney short).
// The anchor position is passed in already projected (screen px) so the tag can
// ride a parallax layer: the caller re-projects it from the camera every frame.
// Timing follows docs/ANIMATION-STANDARDS.md §3/§4: line draws out cubic
// ~10 frames (≈0.33 s), dot pops with a damped spring, box lands with the line.
import React from "react";
import { Easing, interpolate, spring, useVideoConfig } from "remotion";

export type CalloutProps = {
  label: string;
  ax: number; // anchor (dot) screen px
  ay: number;
  lx: number; // label box top-left (screen px, fixed)
  ly: number;
  frame: number; // frames since the callout started (negative = not yet)
  end: number; // frames since the callout started when the shot ends
  accent?: string;
};

const W = 1080;
const H = 1920;

export const Callout: React.FC<CalloutProps> = ({ label, ax, ay, lx, ly, frame, end, accent = "#ffd84d" }) => {
  const { fps } = useVideoConfig();
  if (frame < 0) return null;
  const draw = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const fadeIn = interpolate(frame, [0, 5], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = interpolate(frame, [end - 8, end], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fade = fadeIn * fadeOut;
  if (fade <= 0) return null;
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 200, mass: 0.6 } });
  const w = label.length * 21 + 44;
  const h = 56;
  const cx = lx + w / 2;
  const cy = ly + h / 2;
  const ex = cx + (ax - cx) * draw;
  const ey = cy + (ay - cy) * draw;
  return (
    <div style={{ position: "absolute", inset: 0, pointerEvents: "none", opacity: fade }}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        <line x1={cx} y1={cy} x2={ex} y2={ey} stroke="rgba(255,255,255,0.95)" strokeWidth={3} strokeLinecap="round" />
        <circle cx={ax} cy={ay} r={Math.max(0, 22 * pop)} fill="none" stroke={accent} strokeOpacity={0.55} strokeWidth={3} />
        <circle cx={ax} cy={ay} r={Math.max(0, 9 * pop)} fill={accent} stroke="rgba(8,12,26,0.75)" strokeWidth={2} />
      </svg>
      <div
        style={{
          position: "absolute",
          left: lx,
          top: ly,
          padding: "8px 20px",
          borderRadius: 12,
          background: "rgba(6,10,24,0.9)",
          border: "3px solid rgba(240,244,255,0.92)",
          color: "#ffffff",
          fontSize: 34,
          fontWeight: 800,
          fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
          letterSpacing: 1.2,
          lineHeight: "40px",
          whiteSpace: "nowrap",
          transform: `scale(${0.88 + 0.12 * pop})`,
          transformOrigin: "left top",
        }}
      >
        {label}
      </div>
    </div>
  );
};
