// Shared SVG gradients/filters/clips for every kit layer. Rendered once at the
// shot root inside a zero-size svg; all layers reference the ids document-wide
// (the v1 pilot proved cross-svg id references work in Remotion renders).
import React from "react";
import { PALETTE } from "./theme";

export type Slab = { x: number; y: number; w: number; h: number; r: number };

export const KitDefs: React.FC<{ slab: Slab }> = ({ slab }) => (
  <defs>
    {/* Skin: lit from below by the glowing lattice — darker at the top, warm
        light at the tip. Single light direction (§7 [project]). Palette from
        library/fingertip.json (owner-approved asset style, score 9). */}
    <linearGradient id="kitSkin" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor="#9c5a28" />
      <stop offset="0.45" stopColor="#e0955c" />
      <stop offset="0.8" stopColor="#f3b985" />
      <stop offset="1" stopColor={PALETTE.skinLight} />
    </linearGradient>
    <linearGradient id="kitNail" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor="#eec4a8" />
      <stop offset="1" stopColor={PALETTE.nail} />
    </linearGradient>
    {/* Three-layer glow (§7 [project]): wide halo, charged middle, white core. */}
    <radialGradient id="kitChargeHalo">
      <stop offset="0" stopColor={PALETTE.cyan} stopOpacity="0.2" />
      <stop offset="0.6" stopColor={PALETTE.cyan} stopOpacity="0.08" />
      <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
    </radialGradient>
    <radialGradient id="kitChargeMid">
      <stop offset="0" stopColor={PALETTE.cyan} stopOpacity="0.55" />
      <stop offset="0.55" stopColor={PALETTE.cyan} stopOpacity="0.22" />
      <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
    </radialGradient>
    <radialGradient id="kitChargeCore">
      <stop offset="0" stopColor="#ffffff" stopOpacity="0.95" />
      <stop offset="0.4" stopColor={PALETTE.cyan} stopOpacity="0.6" />
      <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
    </radialGradient>
    <radialGradient id="kitNode">
      <stop offset="0" stopColor={PALETTE.cyan} stopOpacity="0.9" />
      <stop offset="0.5" stopColor={PALETTE.cyan} stopOpacity="0.35" />
      <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
    </radialGradient>
    <radialGradient id="kitPressSpill">
      <stop offset="0" stopColor={PALETTE.cyan} stopOpacity="0.5" />
      <stop offset="1" stopColor={PALETTE.cyan} stopOpacity="0" />
    </radialGradient>
    <linearGradient id="kitGlass" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor="#182747" stopOpacity="0.92" />
      <stop offset="0.5" stopColor="#0e1830" stopOpacity="0.94" />
      <stop offset="1" stopColor="#0a1226" stopOpacity="0.96" />
    </linearGradient>
    <linearGradient id="kitSpec" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stopColor="#ffffff" stopOpacity="0" />
      <stop offset="0.5" stopColor="#ffffff" stopOpacity="0.5" />
      <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
    </linearGradient>
    <filter id="kitGlowSoft" x="-80%" y="-80%" width="260%" height="260%">
      <feGaussianBlur stdDeviation="9" />
    </filter>
    <filter id="kitRimBlur" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="3.5" />
    </filter>
    <filter id="kitRippleBlur" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.5" />
    </filter>
    <filter id="kitNailBlur" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2" />
    </filter>
    <clipPath id="kitGlassClip">
      <rect x={slab.x} y={slab.y} width={slab.w} height={slab.h} rx={slab.r} />
    </clipPath>
  </defs>
);