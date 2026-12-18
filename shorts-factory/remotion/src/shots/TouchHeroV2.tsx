// TouchHeroV2 — the hero touch shot, 5.000 s @ 30 fps, 1080×1920.
//
// Beat sheet (frames @30 fps; every number cites docs/ANIMATION-STANDARDS.md):
//  f0        hook: fingertip already on screen and moving (§4, C §4.1-1)
//  f0–2      entry drift (moving by 0.1 s ✓)
//  f2–8      ANTICIPATION: micro lift before the commit (ASK pp.274-275; A §2.8)
//  f8–38     descent — decelerates and lands soft (entrance rule, B C3 §3);
//            motion ghosts while fast (§1 arcs/overlap)
//  f38       CONTACT: tip reaches the glass surface
//  f40       flash   (+67 ms after contact — 0.1 s causality band, §4)
//  f41       electrode wave leaves the contact (+100 ms; ring stagger 0.52 f)
//  f42       press spring starts — contact BEFORE squash (Preston Blair
//            correction, A §2.6); pad compresses 4–8% anchored at contact
//            [project D §6], shaft squash lands LATE (A §2.9-2.10 overlap)
//  f43       charge bloom spring (overshooting, §3)
//  f46       late shaft spring begins — parts finish at different times
//  f52/62/72 surface ripple rings ×3 (ease-out-cubic, fade, thin)
//  f58       caption words rise (stagger 53 ms, §4 band; decelerate landings,
//            NO overshoot on text §3); 4 words land ~f76 → 2.47 s hold
//            (≥ 1 s + 0.25 s/word reading hold, C §4.1-4)
//  f68       charge shifts to an adjacent electrode node (comet ghosts)
//  f80       caption underline sweep (ease-out)
//  f84       secondary reaction spring (bouncier, decaying envelope)
//  f86–130   specular sweep across the glass (in-out, §3 sustained motion)
//  ambient   camera drift, bg grid, motes, grain, 1 Hz node breathing —
//            no layer is ever static (§4, C §4.1-7 holds keep living)
//
// Beats: 12 distinct events in 5 s (≥8 required, §7 [project]). No gap ≥0.6 s
// without motion (ambient layers run every frame). First big change at f38 =
// 1.27 s (< 2.0 s rule, §4).
import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { cameraAt } from "../kit/Camera";
import { StageBackground, StageFinish } from "../kit/Stage";
import { KitDefs } from "../kit/KitDefs";
import { ElectrodeGrid } from "../kit/Grid";
import { GlassSlab } from "../kit/Glass";
import { ChargeGlow } from "../kit/Glow";
import { SurfaceRipples } from "../kit/Ripple";
import { Finger } from "../kit/Finger";
import { Particles } from "../kit/Particles";
import { Caption, type CaptionWord } from "../kit/Caption";
import { FRAME, PALETTE } from "../kit/theme";
import { EASE, SPRING, clamp, clamp01 } from "../kit/motion";

const CX = 540;
const CY = 900;
const SLAB = { x: 160, y: 520, w: 760, h: 760, r: 56 };
const GRID_N = 13;
const CELL = 56;
// Finger: L ≈ 5 × middle-segment width — widthAt(0.45)·W0 ≈ 0.625·190 ≈ 119,
// so L = 590 gives lengthOverMiddleWidth ≈ 4.97 (the 5:1 rule [S1][S39]).
const FINGER_W = 190;
const FINGER_L = 590;

export const TIMELINE = {
  enterDrift: [0, 2],
  antiEnd: 8,
  descEnd: 38,
  contact: 38,
  flash: 40,
  wave: 41,
  press: 42,
  bloom: 43,
  shaftLate: 46,
  ripples: [52, 62, 72],
  rippleLife: 26,
  caption: 58,
  shift: 68,
  underline: 80,
  react: 84,
  specStart: 86,
  specEnd: 130,
} as const;

const CAPTION: CaptionWord[] = [
  { text: "Press" },
  { text: "there." },
  { text: "charge", accent: true },
  { text: "shifts." },
]; // "Press there." / "charge shifts." — 12 + 14 chars, ≤18/line (§7 preset)

const tipBaseAt = (f: number): number => {
  if (f <= TIMELINE.enterDrift[1])
    return interpolate(f, TIMELINE.enterDrift, [20, 52], {
      easing: Easing.out(Easing.quad),
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  if (f <= TIMELINE.antiEnd)
    return interpolate(f, [TIMELINE.enterDrift[1], TIMELINE.antiEnd], [52, 14], {
      easing: Easing.inOut(Easing.quad),
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  if (f <= TIMELINE.descEnd)
    return interpolate(f, [TIMELINE.antiEnd, TIMELINE.descEnd], [14, CY], {
      easing: Easing.out(Easing.quad), // decelerate into contact — land soft (B C3)
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
  return CY;
};

const pressAt = (f: number, fps: number): number =>
  f < TIMELINE.press ? 0 : spring({ frame: f - TIMELINE.press, fps, config: SPRING.press }) * 28;

const tipYAt = (f: number, fps: number): number => tipBaseAt(f) + pressAt(f, fps);

// Pure motion model — exportable for the R3 QC tool (remotion/qc.py measures
// squash-at-contact, tip deceleration and beat positions from these frames).
export const motionAt = (frame: number, fps: number) => {
  const tipY = tipYAt(frame, fps);
  const tipVel = tipY - tipYAt(Math.max(0, frame - 2), fps); // px per 2 frames
  const press = pressAt(frame, fps);
  const pressNorm = clamp(press / 28, 0, 1.15);
  const waveEnergy = clamp01((frame - TIMELINE.wave) / 36) * (0.75 + 0.25 * Math.sin(frame * 0.21));
  const prox = clamp01((tipY + 300) / 1230);
  const rimEnergy = clamp01((0.2 + 0.5 * clamp01(pressNorm) + 0.12 * waveEnergy) * prox);
  const specT = interpolate(frame, [TIMELINE.specStart, TIMELINE.specEnd], [0, 1], {
    easing: EASE.sweep,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const specOpacity = interpolate(
    frame,
    [TIMELINE.specStart, TIMELINE.specStart + 6, TIMELINE.specEnd - 6, TIMELINE.specEnd],
    [0, 0.5, 0.5, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const late = frame < TIMELINE.shaftLate ? 0 : spring({ frame: frame - TIMELINE.shaftLate, fps, config: SPRING.late });
  return {
    tipY,
    tipVel,
    pressNorm,
    waveEnergy,
    prox,
    rimEnergy,
    specT,
    specOpacity,
    shaftSquash: 1 - 0.022 * late, // ≤2.2% shaft compression, lands after the pad
    bow: 10 + 7 * pressNorm, // axis bows under load — joints ride curves
  };
};

export const TouchHeroV2: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cam = cameraAt(frame, FRAME.duration);
  const m = motionAt(frame, fps);
  const contact = { x: CX, y: CY };
  return (
    <AbsoluteFill
      style={{ background: `linear-gradient(180deg, ${PALETTE.bgTop} 0%, ${PALETTE.ink} 46%, ${PALETTE.bgBottom} 100%)` }}
    >
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <KitDefs slab={SLAB} />
      </svg>
      <StageBackground cam={cam} frame={frame} originX={CX} originY={CY} energy={m.waveEnergy} />
      <ElectrodeGrid
        cam={cam}
        frame={frame}
        fps={fps}
        n={GRID_N}
        cell={CELL}
        cx={CX}
        cy={CY}
        waveStart={TIMELINE.wave}
        energy={m.waveEnergy}
      />
      <GlassSlab
        cam={cam}
        slab={SLAB}
        contact={contact}
        pressNorm={m.pressNorm}
        prox={m.prox}
        waveEnergy={m.waveEnergy}
        specT={m.specT}
        specOpacity={m.specOpacity}
      />
      <ChargeGlow
        cam={cam}
        frame={frame}
        fps={fps}
        contact={contact}
        bloomStart={TIMELINE.bloom}
        shiftStart={TIMELINE.shift}
        reactStart={TIMELINE.react}
        flashStart={TIMELINE.flash}
        shiftDX={118}
        shiftDY={-52}
      />
      <SurfaceRipples
        cam={cam}
        frame={frame}
        contact={contact}
        starts={[...TIMELINE.ripples]}
        life={TIMELINE.rippleLife}
        waveStart={TIMELINE.wave}
        cell={CELL}
        maxRings={9}
      />
      <Finger
        cam={cam}
        tipX={CX}
        tipY={m.tipY}
        width={FINGER_W}
        length={FINGER_L}
        press={m.pressNorm}
        shaftSquash={m.shaftSquash}
        rimEnergy={m.rimEnergy}
        ghostVel={m.tipVel}
        bow={m.bow}
        originX={CX}
        originY={CY}
      />
      <Particles cam={cam} frame={frame} contact={contact} sparkStart={TIMELINE.wave} />
      <Caption
        cam={cam}
        frame={frame}
        words={CAPTION}
        startFrame={TIMELINE.caption}
        lineBreakAfter={2}
        bottom={128}
        fontSize={76}
        sweepStart={TIMELINE.underline}
      />
      <StageFinish frame={frame} />
    </AbsoluteFill>
  );
};