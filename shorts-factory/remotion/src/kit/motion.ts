// Shared motion helpers: seeded noise, clamps, published easing tokens and
// spring presets. Sources: docs/ANIMATION-STANDARDS.md §3 (easing/durations/
// springs, via research file B), §4 (pacing/stagger, via research file C).
import { Easing } from "remotion";

// Deterministic seeded noise — no Math.random at render time, so every render
// is byte-for-byte re-renderable from the frame number alone.
export const rnd = (i: number): number => {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};

export const clamp01 = (v: number): number => Math.max(0, Math.min(1, v));
export const clamp = (v: number, a: number, b: number): number => Math.max(a, Math.min(b, v));

// Published easing tokens (ANIMATION-STANDARDS §3): entrances decelerate and
// land soft; exits accelerate; something that stays on screen and moves uses
// in-out (B C3, §7.2-1). M3's easing tokens are published-but-legacy — the
// official direction is springs — so springs carry all weight below.
export const EASE = {
  // M3 emphasized-decelerate cubic-bezier(0.05, 0.7, 0.1, 1): text/entrance landings.
  landSoft: Easing.bezier(0.05, 0.7, 0.1, 1),
  // M3 emphasized-accelerate cubic-bezier(0.3, 0, 0.8, 0.15): exits.
  exitFast: Easing.bezier(0.3, 0, 0.8, 0.15),
  // In-out for sustained movement (camera drift, sweeps).
  sweep: Easing.inOut(Easing.quad),
  // Ease-out-cubic for ripples/particles (natural deceleration).
  outCubic: Easing.out(Easing.cubic),
};

// Spring presets — springs are the current official direction (B C8); overshoot
// stays on physical/playful registers and never on text (§3, B §7.3).
export const SPRING = {
  press: { damping: 10, stiffness: 160, mass: 1 }, // impact: ~26% overshoot, settles ~28 frames
  bloom: { damping: 9, stiffness: 130, mass: 1.1 }, // charge bloom, overshooting
  shift: { damping: 15, stiffness: 90, mass: 1.3 }, // charge shift, smooth
  react: { damping: 5.5, stiffness: 240, mass: 0.6 }, // secondary reaction: smaller, bouncier
  late: { damping: 12, stiffness: 110, mass: 1 }, // follow-through settle — lands AFTER the primary (A §2.9-2.10: nothing stops all at once)
};

// Word stagger 1.6 frames ≈ 53 ms — inside the published 30–60 ms word band (§4).
export const WORD_STAGGER = 1.6;
// Grid ring stagger 0.52 frames ≈ 17 ms/ring — the 13×13 lattice lights as one
// wave, inside the 10–25 ms item-stagger band scaled to ring propagation (§4).
export const RING_FRAMES = 0.52;