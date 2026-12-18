import React from "react";
import { Composition } from "remotion";
import { TouchHeroV2 } from "./shots/TouchHeroV2";
import { AnatomySheet } from "./shots/AnatomySheet";
import { Film, TOTAL_FRAMES } from "./shots/Film";
import { IllustratedFilm } from "./shots/IllustratedFilm";
import { AnimatedFilm } from "./shots/AnimatedFilm";
import { WorldFilm } from "./shots/WorldFilm";
import { InkFilm, INK_TOTAL_FRAMES } from "./shots/InkFilm";
import { InkLongFilm, INK_LONG_FRAMES, INK_LONG_FPS } from "./shots/InkLongFilm";
import { FRAME } from "./kit/theme";

export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="TouchHeroV2"
      component={TouchHeroV2}
      durationInFrames={FRAME.duration}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    <Composition
      id="AnatomySheet"
      component={AnatomySheet}
      durationInFrames={1}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    {/* R4: the 9-shot touch-display episode — 1565 f @ 30 fps = 52.17 s,
        cut to clock.json; narration.wav rides the same timeline. */}
    <Composition
      id="IllustratedFilm"
      component={IllustratedFilm}
      durationInFrames={TOTAL_FRAMES}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    {/* AnimatedFilm: the same episode cut from Wan 2.2 I2V clips (one per shot,
        49 f @ 16 fps native, RIFE 32 fps 1080x1920), slowed to fill each slot. */}
    <Composition
      id="AnimatedFilm"
      component={AnimatedFilm}
      durationInFrames={TOTAL_FRAMES}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    <Composition
      id="Film"
      component={Film}
      durationInFrames={TOTAL_FRAMES}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    {/* WorldFilm: the 2.5D cutaway world pilot (touchscreen) — depth-band layers
        from data/world-touch.json, 3 camera moves, callouts, pulse, captions.
        300 f @ 30 fps = 10.0 s. */}
    <Composition
      id="WorldFilm"
      component={WorldFilm}
      durationInFrames={300}
      fps={FRAME.fps}
      width={FRAME.width}
      height={FRAME.height}
    />
    {/* InkFilm: the ink-silhouette style pilot — hard cuts over Krea2 stills from
        data/world-ink.json (style_plan.py -> ink_episode.py). 199 f @ 24 fps. */}
    <Composition
      id="InkFilm"
      component={InkFilm}
      durationInFrames={INK_TOTAL_FRAMES}
      fps={24}
      width={FRAME.width}
      height={FRAME.height}
    />
    {/* InkLongFilm: long-cut variant — whole Wan clips on the RIFE 32 fps tier,
        8-frame cross-dissolves (data/world-ink-long.json from tools/ink_long.py). */}
    <Composition
      id="InkLongFilm"
      component={InkLongFilm}
      durationInFrames={INK_LONG_FRAMES}
      fps={INK_LONG_FPS}
      width={FRAME.width}
      height={FRAME.height}
    />
  </>
);