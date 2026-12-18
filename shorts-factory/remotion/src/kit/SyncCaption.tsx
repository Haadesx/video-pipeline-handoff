// SyncCaption — narration-synced karaoke captions for multi-shot films (R4).
// Extension of Caption.tsx: Caption staggers a fixed word group from one
// startFrame; a film's captions must land on the ACTUAL spoken frames, so each
// chunk is scheduled at its first word's clock.json frame and every word rises
// at its own spoken frame (true word-sync). Inherited text rules (Caption.tsx,
// ANIMATION-STANDARDS §3/§4/§7): ≥72 px, ≤2 lines, chunks here are ≤18 chars
// (single line), landSoft decelerate landings with NO overshoot on text, and
// exits use emphasized-accelerate (B C3). DOM-text stability rule from
// REPORT.md finding 2: this layer is unpromoted — no willChange, translate/
// opacity only — so glyph tiles are not re-raced by headless capture.
import React from "react";
import { interpolate } from "remotion";
import { PALETTE } from "./theme";
import { EASE, clamp01 } from "./motion";

export type SyncWord = { text: string; frame: number; accent?: boolean };
export type SyncChunk = { words: SyncWord[]; start: number; end: number };

const RISE = 13; // frames per word rise (matches Caption.tsx)
const EXIT = 7; // frames of accelerated exit before the chunk hands over

export const SyncCaptionLayer: React.FC<{
  chunks: SyncChunk[];
  frame: number;
  bottom?: number;
  fontSize?: number;
}> = ({ chunks, frame, bottom = 128, fontSize = 76 }) => (
  <div style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
    {chunks.map((c, ci) => {
      if (frame < c.start || frame >= c.end) return null;
      const canExit = c.end - c.start > 30;
      const exitP = canExit
        ? interpolate(frame, [c.end - EXIT, c.end], [0, 1], {
            easing: EASE.exitFast,
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          })
        : 0;
      return (
        <div
          key={ci}
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom,
            display: "flex",
            justifyContent: "center",
            fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
            fontWeight: 800,
            fontSize,
            lineHeight: 1.15,
            letterSpacing: "-0.5px",
            opacity: 1 - exitP,
            transform: `translateY(${exitP * 32}px)`,
          }}
        >
          {c.words.map((w, wi) => {
            // Word rises at its own spoken frame — the caption IS the
            // narration, word for word (clock.json timing).
            const p = interpolate(frame, [w.frame, w.frame + RISE], [0, 1], {
              easing: EASE.landSoft,
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const landed = w.frame + RISE;
            const accentPulse = w.accent
              ? interpolate(frame, [landed, landed + 10], [0, 1], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                })
              : 0;
            return (
              <span
                key={wi}
                style={{
                  display: "inline-block",
                  marginRight: 18,
                  transform: `translateY(${(1 - p) * 56}px)`,
                  opacity: clamp01(p * 1.3),
                  color: w.accent ? PALETTE.yellow : PALETTE.white,
                  textShadow: w.accent
                    ? `0 2px 18px rgba(3,6,16,0.9), 0 0 ${22 + 22 * accentPulse}px rgba(255,216,77,${0.4 + 0.35 * accentPulse})`
                    : "0 2px 18px rgba(3,6,16,0.9), 0 0 34px rgba(3,6,16,0.7)",
                }}
              >
                {w.text}
              </span>
            );
          })}
        </div>
      );
    })}
  </div>
);