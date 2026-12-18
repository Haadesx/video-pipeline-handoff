// Stage: the world behind and around the subject — background plane with a
// blurred far grid (depth-of-field), ambient glow that breathes with the shot's
// energy, animated film grain and a vignette. Screen-fixed finish layers.
//
// Rules implemented (docs/ANIMATION-STANDARDS.md):
//  §7 [project]: 3 parallax layers + one blurred; single light direction;
//    grain 3–5%; vignette.
//  §3 (Apple HIG): motion purposeful and brief; the ambient glow pulse sits at
//    0.5–1.5 Hz — above visionOS's ~0.2 Hz sensitivity zone (§3).
//  §4 (C §4.1-7): holds keep living — the background grid keeps drifting under
//    the caption hold, so no frame is ever frozen.
import type { CSSProperties } from "react";
import { Parallax, type CameraState } from "./Camera";
import { BG_BLUR, DEPTH, FRAME, PALETTE } from "./theme";

const { width: W, height: H } = FRAME;

export const StageBackground: React.FC<{
  cam: CameraState;
  frame: number;
  originX: number;
  originY: number;
  energy: number; // 0..1 wave energy — brightens the ambient glow
}> = ({ cam, frame, originX, originY, energy }) => {
  // Two counter-moving grid layers = the far plane never reads as one sheet.
  const bgDX = 26 * Math.sin(frame * 0.012) + frame * 0.1;
  const bgDY = frame * 0.16;
  const vLines: React.ReactNode[] = [];
  for (let x = -135; x <= W + 135; x += 135) {
    vLines.push(
      <line key={`v${x}`} x1={x} y1={-200} x2={x} y2={H + 200} stroke={PALETTE.cyan} strokeOpacity={0.05} strokeWidth={1.5} />,
    );
  }
  const hLines: React.ReactNode[] = [];
  for (let y = -135; y <= H + 135; y += 135) {
    hLines.push(
      <line key={`h${y}`} x1={-200} y1={y} x2={W + 200} y2={y} stroke={PALETTE.cyan} strokeOpacity={0.05} strokeWidth={1.5} />,
    );
  }
  const style: CSSProperties = {
    position: "absolute",
    inset: 0,
    background: `linear-gradient(180deg, ${PALETTE.bgTop} 0%, ${PALETTE.ink} 46%, ${PALETTE.bgBottom} 100%)`,
  };
  return (
    <div style={style}>
      <Parallax depth={DEPTH.bg} originX={originX} originY={originY} cam={cam} blurPx={BG_BLUR}>
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
          <g transform={`translate(${bgDX % 135} ${bgDY % 135})`}>{vLines}</g>
          <g transform={`translate(${bgDX % 135} ${bgDY % 135})`}>{hLines}</g>
          <g transform={`translate(${(-bgDX * 0.5) % 45} ${(-bgDY * 0.6) % 45})`} opacity={0.5}>
            {Array.from({ length: Math.ceil((W + 90) / 45) + 1 }, (_, i) => (
              <line key={`fv${i}`} x1={-90 + i * 45} y1={-200} x2={-90 + i * 45} y2={H + 200} stroke={PALETTE.cyan} strokeOpacity={0.022} strokeWidth={1} />
            ))}
          </g>
          <circle cx={originX} cy={originY} r={560} fill="url(#stageAmbientGlow)" opacity={0.07 + 0.1 * energy} />
          <defs>
            <radialGradient id="stageAmbientGlow">
              <stop offset="0" stopColor={PALETTE.cyan} stopOpacity="0.5" />
              <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
            </radialGradient>
          </defs>
        </svg>
      </Parallax>
    </div>
  );
};

// Screen-fixed finish: animated grain (seed steps every 2 frames — grain that
// re-randomizes per frame shimmers; every 2 frames reads as film) + vignette.
// §7 [project]: grain 3–5% (here 4.5%).
export const StageFinish: React.FC<{ frame: number }> = ({ frame }) => (
  <>
    <div
      style={{
        position: "absolute",
        inset: 0,
        background:
          "radial-gradient(ellipse at 50% 46%, transparent 52%, rgba(3,6,16,0.5) 86%, rgba(2,4,12,0.78) 100%)",
        pointerEvents: "none",
      }}
    />
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
      <filter id="stageGrain">
        <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={1} seed={Math.floor(frame / 2)} />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width={W} height={H} filter="url(#stageGrain)" opacity={0.045} />
    </svg>
  </>
);