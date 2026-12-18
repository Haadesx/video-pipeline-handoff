// AnimatedFilm — the touch-display episode built from real Wan 2.2 image-to-video
// clips (one per shot, 49 frames @16 fps native -> RIFE 32 fps 1080x1920), laid on
// the same narration clock as the earlier cuts: word-synced captions, title card,
// stage finish.
//
// Each clip is played at playbackRate = clipDuration / slotDuration so a 3.06 s
// clip fills its narrated slot (0.38x - 0.78x slow motion over the RIFE 32 fps
// tier, so the cadence stays ~15 fps despite the slow-down).
import React from "react";
import {
  AbsoluteFill,
  Audio,
  OffthreadVideo,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { SyncCaptionLayer } from "../kit/SyncCaption";
import { StageFinish } from "../kit/Stage";
import { CAPTION_CHUNKS, SHOTS, TITLE_FRAMES, TITLE_TEXT, TOTAL_FRAMES } from "./filmData";

const CLIP_SECONDS = 49 / 16; // 3.0625 s — every shot clip is 49 frames at 16 fps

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

const ShotClip: React.FC<{ i: number; durSec: number }> = ({ i, durSec }) => {
  const rate = Math.max(0.25, Math.min(1, CLIP_SECONDS / Math.max(0.1, durSec)));
  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: "#04060e" }}>
      <OffthreadVideo
        src={staticFile(`wan/tsf/s${i + 1}-1080.mp4`)}
        muted
        playbackRate={rate}
        style={{ width: "100%", height: "100%", objectFit: "cover" }}
      />
    </AbsoluteFill>
  );
};

export const AnimatedFilm: React.FC = () => {
  const frame = useCurrentFrame();
  let idx = SHOTS.findIndex((s) => frame >= s.start && frame < s.end);
  if (idx === -1) idx = SHOTS.length - 1;
  const shot = SHOTS[idx];
  return (
    <AbsoluteFill style={{ background: "#04060e" }}>
      <Audio src={staticFile("narration.wav")} />
      <ShotClip i={idx} durSec={shot.dur} />
      <SyncCaptionLayer chunks={CAPTION_CHUNKS} frame={frame} />
      <Title frame={frame} />
      <StageFinish frame={frame} />
    </AbsoluteFill>
  );
};

export { TOTAL_FRAMES };
