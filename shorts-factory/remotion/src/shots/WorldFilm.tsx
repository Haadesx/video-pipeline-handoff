// WorldFilm — the 2.5D cutaway world renderer (pilot: touchscreen cutaway).
//
// Unlike IllustratedFilm (one Krea2 still per shot, flat push), this reads a
// world JSON: ONE illustrated set split into N depth-band layers by a depth map
// (experiments/world-pilot-touch/build_layers.py, Depth Anything V2 Small), then:
//   - a 3-shot camera path (cx, cy, z look-at + pan) over the SAME world,
//   - depth-parallax: each layer scales/translates by its own depth factor k,
//   - callout tags with leader lines that ride the layer they name,
//   - keyword-emphasis captions,
//   - an FX pulse at the contact point,
//   - StageFinish grain + vignette.
//
// Reference look: NoMargin chimney short (experiments/ref-reel-T05yxD8eE3M).
// Camera ease/motion tokens: kit/motion.ts (docs/ANIMATION-STANDARDS.md §3/§4).
import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import worldJson from "../data/world-touch.json";
import { Callout } from "../kit/Callout";
import { EASE } from "../kit/motion";
import { StageFinish } from "../kit/Stage";

type Cam = { cx: number; cy: number; z: number; px: number; py: number };
type CalloutSpec = { label: string; anchor: [number, number]; k: number; at: number; lx: number; ly: number };
type CaptionSpec = { from: number; to: number; text: string; em: string };
type ShotSpec = {
  n: number;
  from: number;
  to: number;
  cam: { from: Cam; to: Cam };
  callouts: CalloutSpec[];
  captions: CaptionSpec[];
};
type PulseSpec = { type: string; anchor: [number, number]; k: number; from: number; to: number; period: number };
type World = {
  fps: number;
  durationFrames: number;
  stage: [number, number];
  baseScale: number;
  layers: { file: string; center: number }[];
  shots: ShotSpec[];
  fx: PulseSpec[];
};

const WORLD = worldJson as unknown as World;
const { width: W, height: H } = { width: WORLD.stage[0], height: WORLD.stage[1] };
const OVERS = 1.03; // base overscan so pan/zoom never shows a layer edge

const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;
const lerpCam = (a: Cam, b: Cam, t: number): Cam => ({
  cx: lerp(a.cx, b.cx, t),
  cy: lerp(a.cy, b.cy, t),
  z: lerp(a.z, b.z, t),
  px: lerp(a.px, b.px, t),
  py: lerp(a.py, b.py, t),
});
// Depth factor from a layer's mean normalized depth (0 far .. 1 near).
const kOf = (center: number): number => 0.45 + 0.85 * center;
// Zoom is shared, with only a light depth differential (0.10 exponent keeps the
// near layer a few % larger at z=1.45 without the double-edge ghosting of the
// earlier 0.5+0.5k curve); the bigger parallax cue is the depth-scaled pan.
const layerScale = (k: number, z: number): number => OVERS * z * Math.pow(z, 0.1 * (k - 0.8));

const Caption: React.FC<{ c: CaptionSpec; frame: number }> = ({ c, frame }) => {
  if (frame < c.from || frame > c.to) return null;
  const inP = interpolate(frame, [c.from, c.from + 8], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const outP = interpolate(frame, [c.to - 6, c.to], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const opacity = inP * outP;
  const parts = c.text.split(c.em);
  const body =
    parts.length === 2 ? (
      <>
        {parts[0]}
        <span style={{ color: "#ffd84d" }}>{c.em}</span>
        {parts[1]}
      </>
    ) : (
      c.text
    );
  return (
    <div
      style={{
        position: "absolute",
        left: 56,
        right: 56,
        bottom: 232,
        textAlign: "center",
        opacity,
        transform: `translateY(${(1 - inP) * 18}px)`,
      }}
    >
      <span
        style={{
          fontSize: 58,
          fontWeight: 800,
          fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
          lineHeight: 1.14,
          letterSpacing: -0.5,
          color: "#ffffff",
          textShadow: "0 3px 0 #000, 3px 0 0 #000, -3px 0 0 #000, 0 -3px 0 #000, 0 8px 22px rgba(0,0,0,0.7)",
        }}
      >
        {body}
      </span>
    </div>
  );
};

export const WorldFilm: React.FC = () => {
  const frame = useCurrentFrame();
  const shot = WORLD.shots.find((s) => frame >= s.from && frame < s.to) ?? WORLD.shots[WORLD.shots.length - 1];
  const t = Math.max(0, Math.min(1, (frame - shot.from) / Math.max(1, shot.to - shot.from - 1)));
  const cam = lerpCam(shot.cam.from, shot.cam.to, EASE.sweep(t));

  const project = (anchor: [number, number], k: number): { x: number; y: number } => {
    const s = layerScale(k, cam.z);
    return {
      x: W / 2 + (anchor[0] * WORLD.baseScale - cam.cx) * s + cam.px * k,
      y: H / 2 + (anchor[1] * WORLD.baseScale - cam.cy) * s + cam.py * k,
    };
  };

  return (
    <AbsoluteFill style={{ backgroundColor: "#04060e", overflow: "hidden" }}>
      {WORLD.layers.map((L, i) => {
        const k = kOf(L.center);
        const s = layerScale(k, cam.z);
        const tx = W / 2 - cam.cx * s + cam.px * k;
        const ty = H / 2 - cam.cy * s + cam.py * k;
        return (
          <Img
            key={`layer-${i}`}
            src={staticFile(L.file)}
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              width: W,
              height: H,
              transformOrigin: "0 0",
              transform: `translate(${tx}px, ${ty}px) scale(${s})`,
            }}
          />
        );
      })}

      {/* FX: contact pulse — a soft light bloom at the touch point, twice */}
      {WORLD.fx
        .filter((f) => frame >= f.from && frame <= f.to)
        .map((f, i) => {
          const ph = (((frame - f.from) % f.period) + f.period) % f.period / f.period;
          const p = project(f.anchor, f.k);
          return (
            <div
              key={`pulse-${i}`}
              style={{
                position: "absolute",
                left: p.x - 230,
                top: p.y - 230,
                width: 460,
                height: 460,
                borderRadius: "50%",
                mixBlendMode: "screen",
                background:
                  "radial-gradient(circle, rgba(255,240,205,0.92) 0%, rgba(255,214,140,0.45) 28%, rgba(255,196,110,0.12) 52%, rgba(0,0,0,0) 70%)",
                transform: `scale(${0.55 + 0.95 * ph})`,
                opacity: Math.sin(Math.PI * ph) * 0.85,
              }}
            />
          );
        })}


      {/* FX: cyan scan ring at the contact (the grid reacting) */}
      {WORLD.fx
        .filter((f) => frame >= f.from && frame <= f.to)
        .map((f, i) => {
          const ph = (((frame - f.from) % f.period) + f.period) % f.period / f.period;
          const p = project(f.anchor, f.k);
          const d = 90 + 300 * ph;
          return (
            <div
              key={`ring-${i}`}
              style={{
                position: "absolute",
                left: p.x - d / 2,
                top: p.y - d / 2,
                width: d,
                height: d,
                borderRadius: "50%",
                border: "5px solid rgba(126,254,252,0.9)",
                boxShadow: "0 0 24px rgba(126,254,252,0.55)",
                opacity: Math.sin(Math.PI * ph) * 0.75,
              }}
            />
          );
        })}

      {/* Callout tags (leader line + dot ride the named layer) */}
      {shot.callouts.map((c, i) => {
        const p = project(c.anchor, c.k);
        return (
          <Callout
            key={`co-${shot.n}-${i}`}
            label={c.label}
            ax={p.x}
            ay={p.y}
            lx={c.lx}
            ly={c.ly}
            frame={frame - (shot.from + c.at)}
            end={shot.to - (shot.from + c.at)}
          />
        );
      })}

      {shot.captions.map((c, i) => (
        <Caption key={`cap-${shot.n}-${i}`} c={c} frame={frame - shot.from} />
      ))}

      <StageFinish frame={frame} />
    </AbsoluteFill>
  );
};
