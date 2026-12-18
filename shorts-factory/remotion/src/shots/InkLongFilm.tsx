// InkLongFilm — the long-cut variant of the ink film: the same shots, each playing
// its WHOLE Wan clip (3.06 s) on the RIFE-interpolated 32 fps 1080x1920 tier,
// joined with 8-frame cross-dissolves (0.25 s) instead of hard cuts.
// Data: src/data/world-ink-long.json (built by tools/ink_long.py).
import React from "react";
import { AbsoluteFill } from "remotion";
import { inkSequences, inkTotal } from "./InkFilm";
import type { InkWorld } from "./InkFilm";
import world from "../data/world-ink-long.json";

const LONG = world as unknown as InkWorld;

export const INK_LONG_FPS: number = LONG.fps;
export const INK_LONG_FRAMES: number = inkTotal(LONG.shots, LONG.crossfade ?? 0);

export const InkLongFilm: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: "#0E0C0B" }}>{inkSequences(LONG.shots, LONG.crossfade ?? 0)}</AbsoluteFill>
);
