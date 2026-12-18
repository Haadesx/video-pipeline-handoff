// Caption — word-by-word caption. Staggered rise at 1.6 f ≈ 53 ms (inside the
// 30–60 ms word band, §4) with emphasized-decelerate LANDINGS — no overshoot
// on text (§3, B §7.3: springs/overshoot stay on playful registers, text
// decelerates). ≥72 px, ≤2 lines, ≤18 chars/line, lands ≥1 s before the end
// (§7 [project] portrait preset). Accent word gets a glow pulse after landing;
// an underline sweep (ease-out) follows once all words are down.
import React from "react";
import { interpolate } from "remotion";
import { type CameraState } from "./Camera";
import { DEPTH, PALETTE } from "./theme";
import { EASE, WORD_STAGGER, clamp01 } from "./motion";

export type CaptionWord = { text: string; accent?: boolean };

export const Caption: React.FC<{
  cam: CameraState;
  frame: number;
  words: CaptionWord[];
  startFrame: number;
  lineBreakAfter: number; // word index after which the line breaks (≤2 lines)
  bottom?: number; // default 128 px from the bottom
  fontSize?: number; // default 76 px (≥72 px rule)
  sweepStart: number; // underline sweep frame (after the words land)
}> = ({ cam, frame, words, startFrame, lineBreakAfter, bottom = 128, fontSize = 76, sweepStart }) => {
  const rise = (i: number): number => {
    const st = startFrame + i * WORD_STAGGER;
    return interpolate(frame, [st, st + 13], [0, 1], {
      easing: EASE.landSoft, // decelerate landing, never overshoots (text rule)
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  };
  const renderWord = (w: CaptionWord, i: number) => {
    const p = rise(i);
    const landedAt = startFrame + i * WORD_STAGGER + 13;
    const accentPulse = w.accent
      ? interpolate(frame, [landedAt, landedAt + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
      : 0;
    return (
      <span
        key={i}
        style={{
          display: "inline-block",
          marginRight: 18,
          transform: `translateY(${(1 - p) * 56}px)`,
          opacity: clamp01(p * 1.3),
          color: w.accent ? PALETTE.yellow : PALETTE.white,
          textShadow: w.accent
            ? `0 2px 18px rgba(3,6,16,0.9), 0 0 ${22 + 22 * accentPulse}px rgba(255,216,77,${0.4 + 0.35 * accentPulse})`
            : "0 2px 18px rgba(3,6,16,0.9), 0 0 34px rgba(3,6,16,0.7)",
          willChange: undefined, // no per-span promotion — see layer comment above
        }}
      >
        {w.text}
      </span>
    );
  };
  const line1 = words.slice(0, lineBreakAfter);
  const line2 = words.slice(lineBreakAfter);
  const sweepW = interpolate(frame, [sweepStart, sweepStart + 16], [0, 430], {
    easing: EASE.outCubic,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  // The caption layer is deliberately NOT promoted (no willChange/Parallax):
  // a composited DOM-text layer caches glyph tiles that get re-rasterized on
  // async raster workers whenever the transform changes, and headless capture
  // races that re-rasterization — the words flicker in/out between frames
  // (measured 2026-12-17: state A/B/C alternation per frame). Every other
  // layer here is SVG, which re-renders synchronously in the paint pass and
  // is stable. A plain translate-only div paints with the root rasterization.
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        transform: `translate(${cam.x * DEPTH.caption}px, ${cam.y * DEPTH.caption}px)`,
      }}
    >
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 4,
          fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
          fontWeight: 800,
          fontSize,
          lineHeight: 1.15,
          letterSpacing: "-0.5px",
          pointerEvents: "none",
        }}
      >
        <div style={{ textAlign: "center" }}>{line1.map((w, i) => renderWord(w, i))}</div>
        <div style={{ textAlign: "center" }}>{line2.map((w, i) => renderWord(w, i + lineBreakAfter))}</div>
        <div
          style={{
            width: sweepW,
            height: 8,
            borderRadius: 4,
            marginTop: 18,
            background: `linear-gradient(90deg, ${PALETTE.cyan}, ${PALETTE.yellow})`,
            boxShadow: "0 0 18px rgba(125,254,252,0.5)",
          }}
        />
      </div>
    </div>
  );
};