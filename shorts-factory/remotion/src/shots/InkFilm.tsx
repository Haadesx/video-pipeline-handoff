// InkFilm — the ink-silhouette style renderer (@codex_401 "Kaali ma" look).
//
// Reads src/data/world-ink.json (tools/style_plan.py → tools/ink_episode.py →
// tools/ink_animate.py): stills cut HARD, no in-frame type (the style's type system
// is "none"). Shots carrying a Wan 2.2 i2v clip (`clip`) play that clip — real
// motion inside the cut. Stills without a clip get a barely-there 2.5 % push so a
// hold never freezes.
//
// Optional `crossfade` (frames) in the data: every shot after the first starts
// `crossfade` frames before the previous ends and fades in over that overlap.
// InkLongFilm (data/world-ink-long.json) uses this for the long-cut 32 fps variant.
import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";
import world from "../data/world-ink.json";

export type InkShot = { n: number; file: string; frames: number; kind: string; beat: string; clip?: string; clipStart?: number };
export type InkWorld = { style: string; title: string; fps: number; shots: InkShot[]; crossfade?: number };

const W = 1080;
const H = 1920;
const INK = world as unknown as InkWorld;
const FADE = INK.crossfade ?? 0;

export const inkTotal = (shots: InkShot[], fade: number): number =>
  shots.reduce((a, s) => a + s.frames, 0) - fade * Math.max(0, shots.length - 1);

export const INK_TOTAL_FRAMES: number = inkTotal(INK.shots, FADE);

export const Grain: React.FC<{ frame: number }> = ({ frame }) => (
  <svg
    width={W}
    height={H}
    viewBox={`0 0 ${W} ${H}`}
    style={{ position: "absolute", inset: 0, pointerEvents: "none", mixBlendMode: "multiply", opacity: 0.12 }}
  >
    <filter id="inkGrain">
      <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves={2} seed={Math.floor(frame / 2)} />
      <feColorMatrix type="saturate" values="0" />
    </filter>
    <rect width={W} height={H} filter="url(#inkGrain)" />
  </svg>
);

export const InkShotView: React.FC<{ s: InkShot; fadeIn?: number }> = ({ s, fadeIn = 0 }) => {
  // Inside a <Sequence> the frame is shot-relative: an OffthreadVideo starts at 0
  // with the shot (rendered inline it used the global frame and clamped at the end).
  const frame = useCurrentFrame();
  const t = frame / Math.max(1, s.frames - 1);
  const opacity = fadeIn > 0 ? Math.min(1, (frame + 1) / fadeIn) : 1;
  return (
    <AbsoluteFill style={{ backgroundColor: "#0E0C0B", overflow: "hidden", opacity }}>
      {s.clip ? (
        <OffthreadVideo src={staticFile(s.clip)} muted style={{ width: W, height: H, objectFit: "cover" }} />
      ) : (
        <Img
          src={staticFile(s.file)}
          style={{ width: W, height: H, objectFit: "cover", transform: `scale(${1.0 + 0.025 * t})` }}
        />
      )}
      <Grain frame={frame} />
    </AbsoluteFill>
  );
};

export const inkSequences = (shots: InkShot[], fade: number) => {
  let acc = 0;
  return shots.map((s, i) => {
    const from = i === 0 ? 0 : acc - fade;
    acc = from + s.frames;
    return (
      <Sequence key={s.n} from={from} durationInFrames={s.frames}>
        <InkShotView s={s} fadeIn={i === 0 ? 0 : fade} />
      </Sequence>
    );
  });
};

export const InkFilm: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: "#0E0C0B" }}>{inkSequences(INK.shots, FADE)}</AbsoluteFill>
);
