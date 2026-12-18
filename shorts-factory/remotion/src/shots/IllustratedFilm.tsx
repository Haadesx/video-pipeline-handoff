// IllustratedFilm — the same 9-shot touch-display episode, but each shot is a
// full-frame Krea2 illustration (1080x1920, generated on ai-rig) with Remotion
// motion on top: slow push (1.05 -> 1.16), lateral drift, a beat punch at 42%
// of the shot, the word-synced captions from the R4 data, the title card and
// the stage finish (grain / vignette). Narration is the same narration.wav.
//
// The illustrated hero over the vector kit (R2/R4): the kit could not draw a
// believable hand; image generation can. This is route 1 of the overnight plan.
import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { SyncCaptionLayer } from "../kit/SyncCaption";
import { StageFinish } from "../kit/Stage";
import { CAPTION_CHUNKS, SHOTS, TITLE_FRAMES, TITLE_TEXT, TOTAL_FRAMES } from "./filmData";

const EASE_OUT_CUBIC = (t: number): number => 1 - Math.pow(1 - t, 3);

const ShotImage: React.FC<{ i: number; dur: number }> = ({ i, dur }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = Math.min(1, Math.max(0, f / Math.max(1, dur - 1)));
  const dir = i % 2 === 0 ? 1 : -1;
  const scale = interpolate(EASE_OUT_CUBIC(p), [0, 1], [1.05, 1.16]);
  const x = interpolate(p, [0, 1], [18 * dir, -18 * dir]);
  const y = interpolate(p, [0, 1], [14, -14]);
  // beat punch at 42% of the shot, settling with a spring (no linear ramp)
  const beat = Math.round(dur * 0.42);
  const bump =
    f >= beat ? Math.min(1, spring({ frame: f - beat, fps, config: { damping: 14, stiffness: 180, mass: 0.7 } })) : 0;
  const punch = 1 + 0.045 * bump;
  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "#04060e" }}>
      <Img
        src={staticFile(`illustrations/s${i + 1}.png`)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `translate(${x}px, ${y}px) scale(${scale * punch})`,
        }}
      />
    </AbsoluteFill>
  );
};

const Title: React.FC<{ frame: number }> = ({ frame }) => {
  const { in: iF, land, hold, out } = TITLE_FRAMES;
  const opacity = interpolate(frame, [iF, land, hold, out], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  if (opacity <= 0) return null;
  const words = TITLE_TEXT.split(" ");
  const line1 = words.slice(0, Math.max(1, words.length - 1)).join(" ");
  const line2 = words.slice(Math.max(1, words.length - 1)).join(" ");
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          top: 120,
          left: 72,
          right: 72,
          fontFamily: "Inter, system-ui, sans-serif",
          fontWeight: 800,
          fontSize: 84,
          lineHeight: 1.12,
          letterSpacing: "-1px",
          opacity,
        }}
      >
        <div style={{ color: "#ffffff", textShadow: "0 3px 22px rgba(3,6,16,0.95)" }}>{line1}</div>
        <div style={{ color: "#FFD84D", textShadow: "0 3px 22px rgba(3,6,16,0.95)" }}>{line2}</div>
      </div>
    </AbsoluteFill>
  );
};

export const IllustratedFilm: React.FC = () => {
  const frame = useCurrentFrame();
  let idx = SHOTS.findIndex((s) => frame >= s.start && frame < s.end);
  if (idx === -1) idx = SHOTS.length - 1;
  const shot = SHOTS[idx];
  return (
    <AbsoluteFill style={{ background: "#04060e" }}>
      <Audio src={staticFile("narration.wav")} />
      <ShotImage i={idx} dur={shot.dur} />
      <SyncCaptionLayer chunks={CAPTION_CHUNKS} frame={frame} />
      <Title frame={frame} />
      <StageFinish frame={frame} />
    </AbsoluteFill>
  );
};

export { TOTAL_FRAMES };
