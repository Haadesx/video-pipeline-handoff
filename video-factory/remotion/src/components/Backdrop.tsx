import type { CSSProperties } from "react";
import { AbsoluteFill } from "remotion";
import { withAlpha, type Theme } from "../theme";

/**
 * Paper backdrop: warm off-white, two soft radial washes, a fine print grain
 * (inline SVG turbulence, no network) and the page furniture rule.
 */
export const Backdrop: React.FC<{ theme: Theme }> = ({ theme }) => {
  const wash: CSSProperties = {
    background: [
      `radial-gradient(1100px 780px at 8% 4%, ${withAlpha(theme.accent, 0.09)}, transparent 62%)`,
      `radial-gradient(900px 900px at 98% 84%, ${withAlpha(theme.ink, 0.07)}, transparent 68%)`,
      `linear-gradient(158deg, ${withAlpha("#FFFFFF", 0.36)} 0%, ${withAlpha("#FFFFFF", 0)} 46%)`,
    ].join(", "),
  };

  return (
    <AbsoluteFill style={{ backgroundColor: theme.paper }}>
      <AbsoluteFill style={wash} />
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 1080 1920"
        preserveAspectRatio="none"
        style={{ position: "absolute", inset: 0, opacity: 0.05, mixBlendMode: "multiply" }}
      >
        <filter id="cf-grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves={2} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="1080" height="1920" filter="url(#cf-grain)" />
      </svg>
      <div
        style={{
          position: "absolute",
          top: 92,
          left: 84,
          right: 84,
          height: 1,
          backgroundColor: theme.hairline,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 84,
          left: 84,
          width: 10,
          height: 10,
          backgroundColor: theme.accent,
        }}
      />
    </AbsoluteFill>
  );
};
