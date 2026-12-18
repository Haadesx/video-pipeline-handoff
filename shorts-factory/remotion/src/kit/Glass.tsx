// Glass — the touch slab: body, edge light, contact shadow + press dimple
// scaled by finger proximity/press, and a skewed specular sweep clipped to the
// slab. Single light direction: the sweep travels left→right and the top edge
// catches the same light (§7 [project] lighting; contact shadow under the pad).
import React from "react";
import { interpolate } from "remotion";
import { Parallax, type CameraState } from "./Camera";
import { DEPTH, FRAME, PALETTE } from "./theme";
import { clamp01 } from "./motion";
import type { Slab } from "./KitDefs";

const { width: W, height: H } = FRAME;

export const GlassSlab: React.FC<{
  cam: CameraState;
  slab: Slab;
  contact: { x: number; y: number };
  pressNorm: number; // 0..1.15 — pad press; drives the dimple
  prox: number; // 0..1 — finger proximity; drives the contact shadow
  waveEnergy: number; // 0..1 — brightens the edge light
  specT: number; // 0..1 sweep position (shot eases it in-out, §3)
  specOpacity: number; // 0..0.5 ramp in/out
  clear?: boolean; // R4 shot 3: the sheet reads CLEAR — bright body, faint edges,
  // so the picture below shines through (script: "The top sheet's clear").
}> = ({ cam, slab, contact, pressNorm, prox, waveEnergy, specT, specOpacity, clear = false }) => {
  const pn = clamp01(pressNorm);
  const dimpleR = 88 + 46 * pn;
  const specX = interpolate(specT, [0, 1], [slab.x - 300, slab.x + slab.w + 120], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <Parallax depth={DEPTH.glass} originX={slab.x + slab.w / 2} originY={contact.y} cam={cam}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", inset: 0 }}>
        <rect
          x={slab.x}
          y={slab.y}
          width={slab.w}
          height={slab.h}
          rx={slab.r}
          fill={clear ? "#dfe9ff" : "url(#kitGlass)"}
          fillOpacity={clear ? 0.16 : 1}
          stroke={PALETTE.cyan}
          strokeOpacity={clear ? 0.4 : 0.28 + 0.3 * waveEnergy}
          strokeWidth={2.5}
        />
        {/* Top-edge highlight from the same upper-left light as the sweep. */}
        <path
          d={`M ${slab.x + slab.r} ${slab.y + 2} H ${slab.x + slab.w - slab.r}`}
          stroke="#ffffff"
          strokeOpacity={0.14}
          strokeWidth={2}
          fill="none"
        />
        {/* Contact shadow: broad and faint at distance, tight and dark under
            the pad (single light from above, §7). */}
        <ellipse
          cx={contact.x}
          cy={contact.y + 36}
          rx={150 - 58 * prox}
          ry={26 - 9 * prox}
          fill="#03060f"
          opacity={0.18 + 0.42 * prox}
          filter="url(#kitGlowSoft)"
        />
        {pn > 0.02 && (
          <>
            {/* Press dimple: the glass reads as yielding under the pad. */}
            <ellipse cx={contact.x} cy={contact.y + 16} rx={dimpleR} ry={dimpleR * 0.2} fill="#050a18" opacity={0.2 + 0.3 * pn} filter="url(#kitGlowSoft)" />
            <ellipse
              cx={contact.x}
              cy={contact.y + 16}
              rx={dimpleR}
              ry={dimpleR * 0.2}
              fill="none"
              stroke={PALETTE.cyan}
              strokeOpacity={0.25 + 0.35 * pn}
              strokeWidth={2}
              filter="url(#kitRimBlur)"
            />
          </>
        )}
        {specOpacity > 0.01 && (
          <g clipPath="url(#kitGlassClip)">
            <g transform={`translate(${specX} 0) skewX(-14)`}>
              <rect x={0} y={slab.y - 220} width={190} height={slab.h + 440} fill="url(#kitSpec)" opacity={specOpacity} />
            </g>
          </g>
        )}
      </svg>
    </Parallax>
  );
};