// Film — the 9-shot touch-display episode as one Remotion composition (R4,
// 2026-12-17). 1565 frames @ 30 fps = 52.17 s, cut exactly to clock.json;
// narration.wav rides the same timeline; captions are word-synced karaoke
// chunks built from clock.json word starts (SyncCaption.tsx).
//
// Every shot scene reuses the shot kit (Stage/Camera/Grid/Glass/Glow/Ripple/
// Finger/Particles + the R4 kit extensions Chip/GridSweep/SyncCaption) and
// obeys docs/ANIMATION-STANDARDS.md: per-shot camera dolly 3–8% (§7), holds
// keep living (§4/C 4.1-7), contact-before-squash (A §2.6), nothing stops all
// at once (A §2.9-2.10), entrances decelerate / exits accelerate (B C3),
// no layer static, seeded noise only. All motion is a pure function of the
// frame number — deterministic re-renders.
//
// Shot map (script.json `show` → scene):
//  1 hook      fingertip presses glass; crossing flickers; glow drains into skin
//  2           glass lifts away; wire grid revealed; bars cross again and again
//  3           blank clear sheet over a bright photo; colors shine up through
//  4           camera pushes into ONE crossing; stored charge waits; finger nears
//  5           press; charge shifts; nearby wires stay bright; chip reads it
//  6 reveal    glow crawls from the crossing up into the skin; outline lights up
//  7           chip scans; pulses race; two crossings picked out and HELD bright
//  8           two fingertips land; two points glow; the image splits apart
//  9 reveal    gloved hand presses — nothing; bare finger — the grid notices
import React from "react";
import {
  AbsoluteFill,
  Audio,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { cameraAt } from "../kit/Camera";
import { Parallax } from "../kit/Camera";
import { StageBackground, StageFinish } from "../kit/Stage";
import { KitDefs } from "../kit/KitDefs";
import { ElectrodeGrid } from "../kit/Grid";
import { GlassSlab } from "../kit/Glass";
import { ChargeGlow } from "../kit/Glow";
import { SurfaceRipples } from "../kit/Ripple";
import { Finger } from "../kit/Finger";
import { Particles } from "../kit/Particles";
import { Chip } from "../kit/Chip";
import { GridSweep } from "../kit/GridSweep";
import { SyncCaptionLayer } from "../kit/SyncCaption";
import { DEPTH, PALETTE } from "../kit/theme";
import { EASE, SPRING, clamp01, rnd } from "../kit/motion";
import { CAPTION_CHUNKS, SHOTS, TITLE_FRAMES, TITLE_TEXT, TOTAL_FRAMES } from "./filmData";

const CX = 540;
const CY = 900;
const SLAB = { x: 160, y: 520, w: 760, h: 760, r: 56 };
const GRID_N = 13;
const CELL = 56;
const FINGER_W = 190;
const FINGER_L = 590;
const CHIP_Y = 1420;

// A crossing one cell right + one up of the lattice center (shots 4-5).
const CROSS = { x: CX + CELL, y: CY - CELL };

// The read-out route: crossing → chip (shot 5). ~483px path; the comet dash
// travels it in ~13 frames and parks at the chip end while the chip reads.
const TRACE_D = `M ${CROSS.x} ${CROSS.y + 60} L ${CROSS.x} 1300 Q ${CROSS.x} 1352 ${CX} 1352 L ${CX} ${CHIP_Y - 70}`;

type ShotProps = { local: number; gframe: number; fps: number; dur: number };

// ---- shared motion helpers ------------------------------------------------

const pressSpring = (l: number, at: number, fps: number): number =>
  l < at ? 0 : Math.min(1.15, spring({ frame: l - at, fps, config: SPRING.press }));

const lateShaft = (l: number, at: number, fps: number): number =>
  l < at + 4 ? 0 : Math.min(1, spring({ frame: l - at - 4, fps, config: SPRING.late }));

const descend = (l: number, a: number, b: number, from: number, to: number): number =>
  interpolate(l, [a, b], [from, to], {
    easing: EASE.landSoft, // entrances decelerate and land soft (B C3)
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

const ambientParticles = (cam: ReturnType<typeof cameraAt>, gframe: number) => (
  <Particles cam={cam} frame={gframe} contact={{ x: CX, y: CY }} sparkStart={99999} />
);

// ---- shot 1 — hook: press, flicker, drain into skin (129 f) ----------------

const Shot1: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const contactAt = 24;
  const press = pressSpring(l, contactAt + 6, fps);
  const baseY = l <= contactAt ? descend(l, 0, contactAt, 240, CY) : CY;
  const tipY = baseY + press * 28;
  const tipY2 =
    (l - 2 <= contactAt ? descend(l - 2, 0, contactAt, 240, CY) : CY) +
    pressSpring(l - 2, contactAt + 6, fps) * 28;
  const flicker = l >= 4 && l < 44 ? (rnd(Math.floor(l / 2) + 11) > 0.42 ? 0.95 : 0.18) : 0;
  const rim = interpolate(l, [44, 110], [0.25, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const wave = l >= contactAt + 8 ? 0.55 + 0.45 * Math.sin(l * 0.19) : 0.2;
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={wave} />
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={contactAt + 8} energy={wave}
      />
      <GlassSlab
        cam={cam} slab={SLAB} contact={{ x: CX, y: CY }} pressNorm={press} prox={clamp01((tipY + 300) / 1230)}
        waveEnergy={wave} specT={interpolate(l, [40, 120], [0, 1], { easing: EASE.sweep, extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
        specOpacity={interpolate(l, [40, 48, 112, 124], [0, 0.4, 0.4, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
      />
      {flicker > 0 && (
        <Parallax depth={DEPTH.fx} originX={CX} originY={CY} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            <circle cx={CX} cy={CY} r={15} fill="url(#kitChargeCore)" opacity={flicker} />
          </svg>
        </Parallax>
      )}
      <ChargeGlow
        cam={cam} frame={gframe} fps={fps} contact={{ x: CX, y: CY }}
        bloomStart={contactAt + 10} shiftStart={99999} reactStart={99999} flashStart={contactAt + 8}
        shiftDX={0} shiftDY={0}
      />
      <SurfaceRipples
        cam={cam} frame={gframe} contact={{ x: CX, y: CY }}
        starts={[contactAt + 16, contactAt + 26, contactAt + 36]} life={26}
        waveStart={contactAt + 8} cell={CELL} maxRings={9}
      />
      <Finger
        cam={cam} tipX={CX} tipY={tipY} width={FINGER_W} length={FINGER_L}
        press={press} shaftSquash={1 - 0.022 * lateShaft(l, contactAt + 6, fps)}
        rimEnergy={clamp01(rim)} ghostVel={tipY - tipY2} bow={10 + 7 * press}
        originX={CX} originY={CY} idSuffix="-s1"
      />
      <Particles cam={cam} frame={gframe} contact={{ x: CX, y: CY }} sparkStart={contactAt + 10} />
    </>
  );
};

// ---- shot 2 — glass lifts away; grid revealed; wires cross again (191 f) ---

const Shot2: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const lift = interpolate(l, [14, 72], [0, 1], { easing: EASE.sweep, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const liftY = -620 * lift;
  const liftOp = 1 - 0.88 * lift;
  const wave = l >= 70 ? 0.5 + 0.3 * Math.sin(l * 0.17) : 0.15;
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={wave} />
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={70} energy={wave}
      />
      {l >= 84 && (
        <GridSweep cam={cam} frame={gframe} cx={CX} cy={CY} half={((GRID_N - 1) / 2) * CELL} cell={CELL} n={GRID_N} periodFrames={34} intensity={0.85} />
      )}
      <div style={{ position: "absolute", inset: 0, transform: `translateY(${liftY}px)`, opacity: liftOp }}>
        <GlassSlab
          cam={cam} slab={SLAB} contact={{ x: CX, y: CY }} pressNorm={0} prox={0.1}
          waveEnergy={0.2}
          specT={interpolate(l, [6, 60], [0, 1], { easing: EASE.sweep, extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
          specOpacity={interpolate(l, [6, 16, 52, 66], [0, 0.45, 0.45, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
        />
      </div>
      {ambientParticles(cam, gframe)}
    </>
  );
};

// ---- shot 3 — clear sheet over a bright photo; colors shine up (118 f) -----

const PhotoArt: React.FC<{ x: number; y: number; w: number; h: number; id: string }> = ({ x, y, w, h, id }) => (
  <g>
    <defs>
      <linearGradient id={`filmSky${id}`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#ffb347" />
        <stop offset="0.55" stopColor="#ff6f91" />
        <stop offset="1" stopColor="#7b5cff" />
      </linearGradient>
      <clipPath id={`filmPhotoClip${id}`}>
        <rect x={x} y={y} width={w} height={h} rx={SLAB.r} />
      </clipPath>
    </defs>
    <g clipPath={`url(#filmPhotoClip${id})`}>
      <rect x={x} y={y} width={w} height={h} fill={`url(#filmSky${id})`} />
      <circle cx={x + w * 0.68} cy={y + h * 0.3} r={w * 0.13} fill="#ffe9a8" opacity={0.95} />
      <path
        d={`M ${x} ${y + h * 0.78} L ${x + w * 0.24} ${y + h * 0.52} L ${x + w * 0.44} ${y + h * 0.72} L ${x + w * 0.66} ${y + h * 0.44} L ${x + w} ${y + h * 0.74} L ${x + w} ${y + h} L ${x} ${y + h} Z`}
        fill="#3b2a6e"
        opacity={0.9}
      />
      <path
        d={`M ${x} ${y + h * 0.88} L ${x + w * 0.3} ${y + h * 0.66} L ${x + w * 0.58} ${y + h * 0.86} L ${x + w * 0.82} ${y + h * 0.62} L ${x + w} ${y + h * 0.84} L ${x + w} ${y + h} L ${x} ${y + h} Z`}
        fill="#241a4d"
      />
    </g>
  </g>
);

const Shot3: React.FC<ShotProps> = ({ local: l, gframe, dur }) => {
  const cam = cameraAt(l, dur);
  const wireOp = interpolate(l, [0, 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const beamXs = [CX - 168, CX - 84, CX, CX + 84, CX + 168];
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={0.35} />
      <Parallax depth={DEPTH.grid} originX={CX} originY={CY} cam={cam}>
        <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
          <PhotoArt x={SLAB.x + 10} y={SLAB.y + 10} w={SLAB.w - 20} h={SLAB.h - 20} id="s3" />
          {/* the hairline clear wires crossing ABOVE the photo */}
          <g opacity={wireOp}>
            {Array.from({ length: GRID_N }, (_, i) => (
              <line
                key={`h${i}`}
                x1={CX - 336} y1={CY - 336 + i * CELL} x2={CX + 336} y2={CY - 336 + i * CELL}
                stroke={PALETTE.white} strokeOpacity={0.4} strokeWidth={1.6}
              />
            ))}
            {Array.from({ length: GRID_N }, (_, i) => (
              <line
                key={`v${i}`}
                x1={CX - 336 + i * CELL} y1={CY - 336} x2={CX - 336 + i * CELL} y2={CY + 336}
                stroke={PALETTE.white} strokeOpacity={0.4} strokeWidth={1.6}
              />
            ))}
          </g>
          {/* colors shining straight up through the crossings */}
          {beamXs.map((bx, k) => {
            const ph = k * 1.3;
            const op = 0.22 + 0.22 * Math.sin(l * 0.16 + ph);
            const rise = (l * 2.2 + k * 60) % 300;
            return (
              <g key={k} opacity={op}>
                <rect x={bx - 5} y={CY + 200 - rise} width={10} height={260} fill={`url(#filmBeam${k})`} />
                <defs>
                  <linearGradient id={`filmBeam${k}`} x1="0" y1="1" x2="0" y2="0">
                    <stop offset="0" stopColor="#ffd84d" stopOpacity="0" />
                    <stop offset="0.5" stopColor="#ffe9a8" stopOpacity="0.8" />
                    <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
                  </linearGradient>
                </defs>
              </g>
            );
          })}
        </svg>
      </Parallax>
      <GlassSlab
        cam={cam} slab={SLAB} contact={{ x: CX, y: CY }} pressNorm={0} prox={0}
        waveEnergy={0.3} clear
        specT={interpolate(l, [30, 100], [0, 1], { easing: EASE.sweep, extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
        specOpacity={interpolate(l, [30, 40, 92, 104], [0, 0.5, 0.5, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })}
      />
      {ambientParticles(cam, gframe)}
    </>
  );
};

// ---- shot 4 — push into ONE crossing; charge waits; finger nears (200 f) ---

const Shot4: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const push = 1 + 0.42 * interpolate(l, [8, 72], [0, 1], { easing: EASE.sweep, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const waitHz = l < 150 ? 1 : 2.1; // the charge quickens as the finger nears
  const pulse = 0.5 + 0.5 * Math.sin((l / 30) * Math.PI * 2 * waitHz);
  const chargeOn = clamp01((l - 16) / 14);
  const tipY = l < 60 ? 60 : descend(l, 60, 168, 60, CROSS.y - 150);
  const hover = l >= 168 ? 9 * Math.sin((l - 168) * 0.14) : 0;
  const prox = clamp01((tipY + 300) / 1230);
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CROSS.x} originY={CROSS.y} energy={0.3 + 0.2 * pulse} />
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `scale(${push})`,
          transformOrigin: `${CROSS.x}px ${CROSS.y}px`,
        }}
      >
        <ElectrodeGrid
          cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
          waveStart={99999} energy={0.55}
        />
        <GlassSlab
          cam={cam} slab={SLAB} contact={CROSS} pressNorm={0} prox={prox * 0.5}
          waveEnergy={0.2 + 0.2 * pulse} specT={0.5} specOpacity={0.12}
        />
        {/* hairline wires at the crossing — the push-in must show WIRES crossing;
            the resting lattice alone reads as a blank sheet (QC f560) */}
        <Parallax depth={DEPTH.grid} originX={CROSS.x} originY={CROSS.y} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            {Array.from({ length: GRID_N }, (_, i) => (
              <line
                key={`h${i}`}
                x1={CX - 336} y1={CY - 336 + i * CELL} x2={CX + 336} y2={CY - 336 + i * CELL}
                stroke={PALETTE.white} strokeOpacity={0.42} strokeWidth={1.6}
              />
            ))}
            {Array.from({ length: GRID_N }, (_, i) => (
              <line
                key={`v${i}`}
                x1={CX - 336 + i * CELL} y1={CY - 336} x2={CX - 336 + i * CELL} y2={CY + 336}
                stroke={PALETTE.white} strokeOpacity={0.42} strokeWidth={1.6}
              />
            ))}
            {Array.from({ length: GRID_N * GRID_N }, (_, k) => {
              const i = Math.floor(k / GRID_N);
              const j = k % GRID_N;
              return (
                <circle
                  key={`n${k}`}
                  cx={CX - 336 + j * CELL} cy={CY - 336 + i * CELL} r={2.6}
                  fill={PALETTE.cyan} opacity={0.5}
                />
              );
            })}
          </svg>
        </Parallax>
        {/* the tiny stored charge waiting at the crossing */}
        <Parallax depth={DEPTH.fx} originX={CROSS.x} originY={CROSS.y} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            <circle cx={CROSS.x} cy={CROSS.y} r={30 + 10 * pulse} fill="url(#kitChargeHalo)" opacity={0.5 * chargeOn} />
            <circle cx={CROSS.x} cy={CROSS.y} r={17 + 5 * pulse} fill="url(#kitChargeMid)" opacity={0.85 * chargeOn} />
            <circle cx={CROSS.x} cy={CROSS.y} r={5} fill="url(#kitChargeCore)" opacity={chargeOn} />
          </svg>
        </Parallax>
        <Finger
          cam={cam} tipX={CROSS.x} tipY={tipY + hover} width={FINGER_W} length={FINGER_L}
          press={0} shaftSquash={1} rimEnergy={0.25 + 0.4 * prox} ghostVel={0}
          bow={10} originX={CROSS.x} originY={CROSS.y} idSuffix="-s4"
        />
        {ambientParticles(cam, gframe)}
      </div>
    </>
  );
};

// ---- shot 5 — press; charge shifts; chip reads the shift (198 f) -----------

const Shot5: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const contactAt = 30;
  const press = pressSpring(l, contactAt + 4, fps);
  const baseY = descend(l, 0, contactAt, 120, CROSS.y);
  const tipY = baseY + press * 28;
  const tipY2 = descend(l - 2, 0, contactAt, 120, CROSS.y) + pressSpring(l - 2, contactAt + 4, fps) * 28;
  const wave = l >= contactAt + 8 ? 0.6 + 0.3 * Math.sin(l * 0.18) : 0.2;
  const shiftAt = 74;
  const chipAt = 104;
  const traceOp = interpolate(l, [chipAt - 16, chipAt - 8, chipAt + 26, chipAt + 40], [0, 0.8, 0.8, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  // Comet head walks the ~483px route in ~13 frames, clamped so the 140px
  // comet LANDS on the chip end and stays while the chip reads (QC f760: a
  // lone short dash parked at the corner read as a stray stroke).
  const traceDash = -Math.min(343, Math.max(0, l - (chipAt - 16)) * 26.4);
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CROSS.x} originY={CROSS.y} energy={wave} />
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={contactAt + 8} energy={wave}
      />
      <GlassSlab
        cam={cam} slab={SLAB} contact={CROSS} pressNorm={press} prox={clamp01((tipY + 300) / 1230)}
        waveEnergy={wave} specT={0.5} specOpacity={0.1}
      />
      <SurfaceRipples
        cam={cam} frame={gframe} contact={CROSS}
        starts={[contactAt + 14, contactAt + 24]} life={26}
        waveStart={contactAt + 8} cell={CELL} maxRings={9}
      />
      {/* the read-out route: faint path crossing → chip with a bright comet
          pulse traveling it — "A chip reads that shift" */}
      {traceOp > 0.01 && (
        <Parallax depth={DEPTH.grid} originX={CROSS.x} originY={CROSS.y} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            <path d={TRACE_D} fill="none" stroke={PALETTE.cyan} strokeOpacity={0.18 * traceOp} strokeWidth={2} />
            <path
              d={TRACE_D}
              fill="none" stroke={PALETTE.cyan} strokeOpacity={0.9 * traceOp} strokeWidth={3.5}
              strokeDasharray="140 1200" strokeDashoffset={traceDash}
            />
            <path
              d={TRACE_D}
              fill="none" stroke={PALETTE.white} strokeOpacity={0.7 * traceOp} strokeWidth={1.4}
              strokeDasharray="140 1200" strokeDashoffset={traceDash}
            />
          </svg>
        </Parallax>
      )}
      <Chip cam={cam} frame={gframe} x={CX} y={CHIP_Y} readStart={chipAt} />
      <Finger
        cam={cam} tipX={CROSS.x} tipY={tipY} width={FINGER_W} length={FINGER_L}
        press={press} shaftSquash={1 - 0.022 * lateShaft(l, contactAt + 4, fps)}
        rimEnergy={clamp01(0.3 + 0.6 * clamp01(press))} ghostVel={tipY - tipY2}
        bow={10 + 7 * press} originX={CROSS.x} originY={CROSS.y} idSuffix="-s5"
      />
      {/* glow rides ON TOP of the finger: emissive light in front of the skin,
          and the shifted charge (2 cells right) clears the fingertip silhouette
          so "the charge shifts" reads as a second visible node (QC f760) */}
      <ChargeGlow
        cam={cam} frame={gframe} fps={fps} contact={CROSS}
        bloomStart={contactAt + 8} shiftStart={shiftAt} reactStart={shiftAt + 26} flashStart={contactAt + 6}
        shiftDX={2 * CELL} shiftDY={0}
      />
      <Particles cam={cam} frame={gframe} contact={CROSS} sparkStart={contactAt + 10} />
    </>
  );
}

// ---- shot 6 reveal — glow crawls up into the skin (186 f) -------------------

const Shot6: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const tipY = CY + 120; // extreme close-up: tip low in frame, finger fills it
  const press = 0.55 + 0.1 * Math.sin(l * 0.12);
  const crawl = interpolate(l, [22, 130], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const crawlY = tipY - 60 - crawl * 300;
  // The charge stays bright while it crawls and only fades as it is absorbed
  // into the skin (last 15% of the climb) — QC f950 caught it fully faded.
  const crawlOp = l < 22 ? 0 : crawl < 0.85 ? 0.85 : 0.85 * (1 - (crawl - 0.85) / 0.15);
  const rim = interpolate(l, [30, 130], [0.35, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const wave = 0.4 + 0.25 * Math.sin(l * 0.16);
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={wave} />
      <div style={{ position: "absolute", inset: 0, transform: "scale(1.22)", transformOrigin: `${CX}px ${tipY - 200}px` }}>
        <ElectrodeGrid
          cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
          waveStart={99999} energy={0.35}
        />
        <GlassSlab
          cam={cam} slab={SLAB} contact={{ x: CX, y: tipY }} pressNorm={press} prox={1}
          waveEnergy={wave} specT={0.5} specOpacity={0.1}
        />
        <ChargeGlow
          cam={cam} frame={gframe} fps={fps} contact={{ x: CX, y: tipY }}
          bloomStart={10} shiftStart={99999} reactStart={99999} flashStart={8}
          shiftDX={0} shiftDY={0}
        />
        <Finger
          cam={cam} tipX={CX} tipY={tipY} width={260} length={780}
          press={press} shaftSquash={1 - 0.02 * press} rimEnergy={clamp01(rim)}
          ghostVel={0} bow={12} originX={CX} originY={tipY} idSuffix="-s6" reach={2.2}
        />
        {/* the charge crawling from the crossing up INTO the skin — drawn AFTER
            the finger so the blob rides on the skin instead of hiding under it
            (QC f900) */}
        <Parallax depth={DEPTH.finger} originX={CX} originY={tipY} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            {[0, 1, 2].map((k) => {
              const lag = k * 0.07;
              const cy2 = crawlY + lag * 220;
              const o = crawlOp * (1 - k * 0.32);
              return (
                <g key={k}>
                  <circle cx={CX + 6 * Math.sin(l * 0.1 + k)} cy={cy2} r={46 - k * 9} fill="url(#kitChargeHalo)" opacity={o * 0.7} />
                  <circle cx={CX + 6 * Math.sin(l * 0.1 + k)} cy={cy2} r={24 - k * 5} fill="url(#kitChargeMid)" opacity={o} />
                </g>
              );
            })}
          </svg>
        </Parallax>
        {ambientParticles(cam, gframe)}
      </div>
    </>
  );
};

// ---- shot 7 — chip scans; pulses race; two crossings held bright (148 f) ---

const Shot7: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const held1 = l >= 30 ? Math.min(1.2, spring({ frame: l - 30, fps, config: { damping: 9, stiffness: 190, mass: 0.8 } })) : 0;
  const held2 = l >= 62 ? Math.min(1.2, spring({ frame: l - 62, fps, config: { damping: 9, stiffness: 190, mass: 0.8 } })) : 0;
  const breathe = 0.86 + 0.14 * Math.sin(l * 0.21);
  const n1 = { x: CX - 112, y: CY + 56 };
  const n2 = { x: CX + 112, y: CY - 56 };
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={0.55} />
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={99999} energy={0.8}
      />
      <GlassSlab
        cam={cam} slab={SLAB} contact={{ x: CX, y: CY }} pressNorm={0} prox={0}
        waveEnergy={0.6} specT={0.5} specOpacity={0.1}
      />
      {/* scan bars ride ON the glass surface (drawn after the slab fill, or the
          dark kitGlass fill dims them out of the frame — QC f1100) */}
      <GridSweep cam={cam} frame={gframe} cx={CX} cy={CY} half={((GRID_N - 1) / 2) * CELL} cell={CELL} n={GRID_N} periodFrames={17} intensity={1.3} />
      {/* two dim crossings picked out of the scan and HELD bright */}
      <Parallax depth={DEPTH.fx} originX={CX} originY={CY} cam={cam}>
        <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
          {[
            { p: n1, v: held1 },
            { p: n2, v: held2 },
          ].map(({ p, v }, k) =>
            v > 0.01 ? (
              <g key={k}>
                <circle cx={p.x} cy={p.y} r={44 * v} fill="url(#kitChargeHalo)" opacity={0.55 * v * breathe} />
                <circle cx={p.x} cy={p.y} r={26 * v} fill="url(#kitChargeMid)" opacity={0.85 * v * breathe} />
                <circle cx={p.x} cy={p.y} r={7 * v} fill={PALETTE.white} opacity={0.95 * v * breathe} />
              </g>
            ) : null,
          )}
        </svg>
      </Parallax>
      <Chip cam={cam} frame={gframe} x={CX} y={CHIP_Y} scanEvery={20} />
      {ambientParticles(cam, gframe)}
    </>
  );
};

// ---- shot 8 — two fingertips; two points; the image splits apart (156 f) ---

const Shot8: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const A = { x: CX - 112, y: CY - 56 };
  const B = { x: CX + 112, y: CY + 56 };
  const descA = descend(l, 0, 28, 140, A.y);
  const descB = descend(l, 4, 32, 110, B.y);
  const pressA = pressSpring(l, 30, fps);
  const pressB = pressSpring(l, 34, fps);
  const tipA = descA + pressA * 28;
  const tipB = descB + pressB * 28;
  const tipA2 = descend(l - 2, 0, 28, 140, A.y) + pressSpring(l - 2, 30, fps) * 28;
  const tipB2 = descend(l - 2, 4, 32, 110, B.y) + pressSpring(l - 2, 34, fps) * 28;
  const wave = l >= 32 ? 0.6 + 0.3 * Math.sin(l * 0.19) : 0.25;
  const split = interpolate(l, [64, 126], [0, 1], { easing: EASE.outCubic, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const halfW = (SLAB.w - 20) / 2;
  const dx = 74 * split;
  const s = 1 + 0.2 * split;
  const zoomAbout = (hx: number, hy: number) =>
    `translate(${hx * (1 - s) + (hx < CX ? -dx : dx)} ${hy * (1 - s)}) scale(${s})`;
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={wave} />
      {/* the picture UNDER the grid splits and zooms apart under the touches */}
      <Parallax depth={DEPTH.grid} originX={CX} originY={CY} cam={cam}>
        <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
          <g transform={zoomAbout(SLAB.x + 10 + halfW / 2, SLAB.y + SLAB.h / 2)} opacity={0.95}>
            <PhotoArt x={SLAB.x + 10} y={SLAB.y + 10} w={halfW} h={SLAB.h - 20} id="s8a" />
          </g>
          <g transform={zoomAbout(SLAB.x + 10 + halfW + halfW / 2, SLAB.y + SLAB.h / 2)} opacity={0.95}>
            <PhotoArt x={SLAB.x + 10 + halfW} y={SLAB.y + 10} w={halfW} h={SLAB.h - 20} id="s8b" />
          </g>
        </svg>
      </Parallax>
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={34} energy={wave}
      />
      <GlassSlab
        cam={cam} slab={SLAB} contact={A} pressNorm={pressA} prox={1}
        waveEnergy={wave} specT={0.5} specOpacity={0.1} clear
      />
      <ChargeGlow
        cam={cam} frame={gframe} fps={fps} contact={A}
        bloomStart={34} shiftStart={99999} reactStart={99999} flashStart={30} shiftDX={0} shiftDY={0}
      />
      <ChargeGlow
        cam={cam} frame={gframe} fps={fps} contact={B}
        bloomStart={38} shiftStart={99999} reactStart={99999} flashStart={34} shiftDX={0} shiftDY={0}
      />
      <SurfaceRipples
        cam={cam} frame={gframe} contact={A} starts={[38, 48]} life={26} waveStart={34} cell={CELL} maxRings={7}
      />
      <SurfaceRipples
        cam={cam} frame={gframe} contact={B} starts={[42, 52]} life={26} waveStart={34} cell={CELL} maxRings={7}
      />
      <Finger
        cam={cam} tipX={A.x} tipY={tipA} width={180} length={560}
        press={pressA} shaftSquash={1 - 0.022 * lateShaft(l, 30, fps)}
        rimEnergy={clamp01(0.3 + 0.6 * pressA)} ghostVel={tipA - tipA2}
        bow={10 + 7 * pressA} originX={A.x} originY={A.y} idSuffix="-s8a"
      />
      <Finger
        cam={cam} tipX={B.x} tipY={tipB} width={200} length={620}
        press={pressB} shaftSquash={1 - 0.022 * lateShaft(l, 34, fps)}
        rimEnergy={clamp01(0.3 + 0.6 * pressB)} ghostVel={tipB - tipB2}
        bow={10 + 7 * pressB} originX={B.x} originY={B.y} idSuffix="-s8b"
      />
      <Particles cam={cam} frame={gframe} contact={A} sparkStart={36} />
      {ambientParticles(cam, gframe)}
    </>
  );
};

// ---- shot 9 reveal — glove blocks the charge; bare finger gets noticed (239 f)

const Shot9: React.FC<ShotProps> = ({ local: l, gframe, fps, dur }) => {
  const cam = cameraAt(l, dur);
  const contact = { x: CX, y: CY };
  // Phase A — the glove: presses, the grid does NOT notice.
  const gloveDesc = l < 88 ? descend(l, 10, 50, 120, CY) : descend(l, 88, 116, CY, 60); // lifts away
  const glovePress = l < 88 ? pressSpring(l, 52, fps) : pressSpring(88, 52, fps) * (1 - clamp01((l - 88) / 20));
  const gloveTip = gloveDesc + glovePress * 28;
  const deadPulse = l >= 56 && l < 84 ? 1 - (l - 56) / 28 : 0;
  // Phase B — the bare finger: same spot, and THIS time the grid notices.
  const bareAt = 128;
  const bareDesc = l < bareAt ? 40 : descend(l, bareAt, bareAt + 38, 40, CY);
  const barePress = pressSpring(l, bareAt + 40, fps);
  const bareTip = bareDesc + barePress * 28;
  const bareTip2 = (l - 2 < bareAt ? 40 : descend(l - 2, bareAt, bareAt + 38, 40, CY)) + pressSpring(l - 2, bareAt + 40, fps) * 28;
  const wave = l >= bareAt + 46 ? 0.65 + 0.3 * Math.sin(l * 0.18) : 0.08;
  const shiftAt = bareAt + 72;
  return (
    <>
      <StageBackground cam={cam} frame={gframe} originX={CX} originY={CY} energy={wave} />
      <ElectrodeGrid
        cam={cam} frame={gframe} fps={fps} n={GRID_N} cell={CELL} cx={CX} cy={CY}
        waveStart={bareAt + 46} energy={wave}
      />
      <GlassSlab
        cam={cam} slab={SLAB} contact={contact}
        pressNorm={l < bareAt ? glovePress : barePress}
        prox={l < bareAt ? clamp01((gloveTip + 300) / 1230) : clamp01((bareTip + 300) / 1230)}
        waveEnergy={wave} specT={0.5} specOpacity={0.1}
      />
      {/* the dead press: a grey pulse that goes nowhere — the glove keeps the
          charge off the grid */}
      {deadPulse > 0 && (
        <Parallax depth={DEPTH.fx} originX={CX} originY={CY} cam={cam}>
          <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
            <circle cx={CX} cy={CY} r={40 + 90 * (1 - deadPulse)} fill="none" stroke="#8b93a7" strokeOpacity={0.4 * deadPulse} strokeWidth={4} />
          </svg>
        </Parallax>
      )}
      {l >= bareAt + 50 && (
        <SurfaceRipples
          cam={cam} frame={gframe} contact={contact}
          starts={[bareAt + 54, bareAt + 64]} life={26}
          waveStart={bareAt + 46} cell={CELL} maxRings={9}
        />
      )}
      {/* the gloved hand — desaturated, thick, and ignored by the grid */}
      {l < 122 && (
        <div style={{ position: "absolute", inset: 0, filter: "grayscale(1) brightness(0.78) contrast(0.92)" }}>
          <Finger
            cam={cam} tipX={CX} tipY={gloveTip} width={230} length={640}
            press={clamp01(glovePress)} shaftSquash={1 - 0.022 * lateShaft(l, 52, fps)}
            rimEnergy={0.08} ghostVel={0} bow={12} reach={2.0}
            originX={CX} originY={CY} idSuffix="-s9g"
          />
        </div>
      )}
      {/* the bare finger — same spot, and the crossing shifts */}
      {l >= bareAt - 6 && (
        <Finger
          cam={cam} tipX={CX} tipY={bareTip} width={FINGER_W} length={FINGER_L}
          press={barePress} shaftSquash={1 - 0.022 * lateShaft(l, bareAt + 40, fps)}
          rimEnergy={clamp01(0.25 + 0.7 * barePress + (l >= shiftAt ? 0.15 : 0))}
          ghostVel={bareTip - bareTip2} bow={10 + 7 * barePress}
          originX={CX} originY={CY} idSuffix="-s9b"
        />
      )}
      {/* glow on top of the finger; the shifted charge (2 cells right) clears
          the fingertip so "one crossing shifts" reads as a second node (QC f1545) */}
      {l >= bareAt + 44 && (
        <ChargeGlow
          cam={cam} frame={gframe} fps={fps} contact={contact}
          bloomStart={bareAt + 48} shiftStart={shiftAt} reactStart={shiftAt + 24} flashStart={bareAt + 46}
          shiftDX={2 * CELL} shiftDY={0}
        />
      )}
      <Particles cam={cam} frame={gframe} contact={contact} sparkStart={bareAt + 48} />
    </>
  );
};

const SHOT_COMPONENTS = [Shot1, Shot2, Shot3, Shot4, Shot5, Shot6, Shot7, Shot8, Shot9];

// ---- title card (words.json cover line) -------------------------------------

const TitleCard: React.FC<{ frame: number }> = ({ frame }) => {
  const { in: iF, land, hold, out } = TITLE_FRAMES;
  if (frame < iF || frame > out) return null;
  const p = interpolate(frame, [iF, land], [0, 1], { easing: EASE.landSoft, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const q = interpolate(frame, [hold, out], [0, 1], { easing: EASE.exitFast, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const words = TITLE_TEXT.split(" ");
  const line1 = words.slice(0, 3).join(" "); // "Your Finger Leaks"
  const line2 = words.slice(3).join(" "); // "Electricity" — the payoff word, accented
  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        top: 250,
        textAlign: "center",
        opacity: p * (1 - q),
        transform: `translateY(${(1 - p) * 44 - q * 30}px)`,
        fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
        fontWeight: 800,
        fontSize: 84,
        lineHeight: 1.12,
        letterSpacing: "-1px",
        pointerEvents: "none",
      }}
    >
      <div style={{ color: PALETTE.white, textShadow: "0 3px 22px rgba(3,6,16,0.95), 0 0 64px rgba(3,6,16,0.9)" }}>{line1}</div>
      <div style={{ color: PALETTE.yellow, textShadow: "0 3px 22px rgba(3,6,16,0.95), 0 0 34px rgba(255,216,77,0.45), 0 0 64px rgba(3,6,16,0.9)" }}>{line2}</div>
    </div>
  );
};

// ---- the composition ---------------------------------------------------------

export const Film: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  let idx = SHOTS.findIndex((s) => frame >= s.start && frame < s.end);
  if (idx === -1) idx = SHOTS.length - 1;
  const shot = SHOTS[idx];
  const local = frame - shot.start;
  const Scene = SHOT_COMPONENTS[idx];
  return (
    <AbsoluteFill
      style={{ background: `linear-gradient(180deg, ${PALETTE.bgTop} 0%, ${PALETTE.ink} 46%, ${PALETTE.bgBottom} 100%)` }}
    >
      <svg width={0} height={0} style={{ position: "absolute" }}>
        <KitDefs slab={SLAB} />
      </svg>
      <Audio src={staticFile("narration.wav")} />
      <Scene local={local} gframe={frame} fps={fps} dur={shot.dur} />
      <SyncCaptionLayer chunks={CAPTION_CHUNKS} frame={frame} />
      <TitleCard frame={frame} />
      <StageFinish frame={frame} />
    </AbsoluteFill>
  );
};

export { TOTAL_FRAMES };