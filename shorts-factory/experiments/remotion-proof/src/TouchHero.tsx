import type { CSSProperties } from "react";
import {
  AbsoluteFill,
  Easing,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

// ---------------------------------------------------------------- palette
const CYAN = "#7dfefc";
const YELLOW = "#ffd84d";
const INK = "#0a1024";

// ---------------------------------------------------------------- geometry
const W = 1080;
const H = 1920;
const CX = 540; // contact point / grid centre
const CY = 900;
const GLASS = { x: 160, y: 520, w: 760, h: 760, r: 56 };
const GRID_N = 13; // 13 x 13 electrode nodes
const CELL = 56;

// ---------------------------------------------------------------- timeline (frames @ 30 fps)
const T_DESTART = 4; // fingertip enters
const T_DEND = 42; // fingertip reaches the glass surface
const T_PRESS = 42; // press spring starts (overshoots ~frame 54, settles ~frame 66)
const T_FLASH = 46; // contact flash
const T_WAVE = 48; // electrode wave leaves the contact point
const RING_FRAMES = 0.54; // ~18 ms per grid ring (spec: 10-25 ms)
const T_BLOOM = 50; // charge glow blooms at contact
const T_RIPPLES = [52, 64, 76]; // expanding ripple rings
const RIPPLE_LIFE = 26;
const T_SHIFT = 70; // charge glow shifts toward a neighbouring node
const T_REACT = 86; // second, smaller spring: glow reaction pulse
const T_SPEC = 88; // specular sweep across the glass
const T_SPEC_END = 132;
const T_CAPTION = 86; // caption words start rising
const CAP_STAGGER = 3;
const T_SWEEP = 134; // underline accent sweep under the caption

// ---------------------------------------------------------------- helpers
const rnd = (i: number): number => {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

type GNode = {
  x: number;
  y: number;
  idx: number;
  ring: number;
  phase: number;
  jitter: number;
};
const NODES: GNode[] = [];
for (let r = 0; r < GRID_N; r++) {
  for (let c = 0; c < GRID_N; c++) {
    const x = CX + (c - (GRID_N - 1) / 2) * CELL;
    const y = CY + (r - (GRID_N - 1) / 2) * CELL;
    const idx = r * GRID_N + c;
    NODES.push({
      x,
      y,
      idx,
      ring: Math.round(Math.hypot(x - CX, y - CY) / CELL),
      phase: rnd(idx + 3) * Math.PI * 2,
      jitter: rnd(idx + 71) * 0.35,
    });
  }
}

type Particle = {
  x0: number;
  y0: number;
  sp: number;
  r: number;
  ph: number;
  warm: boolean;
};
const PARTICLES: Particle[] = Array.from({ length: 30 }, (_, i) => ({
  x0: rnd(i) * W,
  y0: rnd(i + 99) * H,
  sp: 0.6 + rnd(i + 7) * 1.9,
  r: 1.6 + rnd(i + 31) * 3.4,
  ph: rnd(i + 55) * Math.PI * 2,
  warm: rnd(i + 13) > 0.82,
}));

type Spark = { age0: number; ang: number; sp: number; r: number };
const SPARKS: Spark[] = Array.from({ length: 14 }, (_, i) => ({
  age0: 46 + rnd(i + 5) * 22,
  ang: -Math.PI / 2 + (rnd(i + 21) - 0.5) * 1.7,
  sp: 3.4 + rnd(i + 41) * 3.4,
  r: 2 + rnd(i + 61) * 3,
}));

// ---------------------------------------------------------------- shared motion values
type Motion = {
  frame: number;
  fps: number;
  camScale: number;
  camX: number;
  camY: number;
  tipY: number;
  tipVel: number;
  pressNorm: number;
  waveEnergy: number;
  glowX: number;
  glowY: number;
  glowScale: number;
};

const tipBaseAt = (f: number): number =>
  interpolate(f, [T_DESTART, T_DEND], [-300, CY], {
    easing: Easing.inOut(Easing.quad),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

const pressAt = (f: number, fps: number): number =>
  f < T_PRESS
    ? 0
    : spring({ frame: f - T_PRESS, fps, config: { damping: 10, stiffness: 160, mass: 1 } }) *
      30; // ~26% overshoot -> visible press-in and settle

const tipYAt = (f: number, fps: number): number => tipBaseAt(f) + pressAt(f, fps);

const computeMotion = (frame: number, fps: number): Motion => {
  const dolly = interpolate(frame, [0, 149], [0, 1], {
    easing: Easing.inOut(Easing.quad),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const camScale = 1 + 0.062 * dolly;
  const camX = 7 * Math.sin(frame * 0.045 + 0.8) * (0.35 + 0.65 * dolly);
  const camY = 6 * Math.cos(frame * 0.034) - 30 * dolly;

  const tipY = tipYAt(frame, fps);
  const tipVel = tipY - tipYAt(Math.max(0, frame - 2), fps);
  const press = pressAt(frame, fps);
  const pressNorm = clamp01(press / 34);

  const waveEnergy =
    clamp01((frame - T_WAVE) / 36) * (0.75 + 0.25 * Math.sin(frame * 0.21));

  // charge bloom (spring overshoot) + shift (smooth spring) + reaction pulse
  const bloom =
    frame < T_BLOOM
      ? 0
      : spring({
          frame: frame - T_BLOOM,
          fps,
          config: { damping: 9, stiffness: 130, mass: 1.1 },
        });
  const shift =
    frame < T_SHIFT
      ? 0
      : spring({
          frame: frame - T_SHIFT,
          fps,
          config: { damping: 15, stiffness: 90, mass: 1.3 },
        });
  const react =
    frame < T_REACT
      ? 0
      : spring({
          frame: frame - T_REACT,
          fps,
          config: { damping: 5.5, stiffness: 240, mass: 0.6 },
        });
  const reactEnv = react * Math.max(0, 1 - Math.max(0, frame - T_REACT - 6) / 26);

  const glowX = CX + 118 * shift;
  const glowY = CY - 52 * shift;
  const glowScale =
    Math.min(1.3, Math.max(0, bloom)) *
    (1 + 0.16 * reactEnv) *
    (1 + 0.03 * Math.sin(frame * 0.3));

  return { frame, fps, camScale, camX, camY, tipY, tipVel, pressNorm, waveEnergy, glowX, glowY, glowScale };
};

const layerStyle = (m: Motion, depth: number): CSSProperties => ({
  position: "absolute",
  inset: 0,
  transform: `translate(${m.camX * depth}px, ${m.camY * depth}px) scale(${
    1 + (m.camScale - 1) * depth
  })`,
  transformOrigin: `${CX}px ${CY}px`,
  willChange: "transform",
});

const svgStyle: CSSProperties = {
  position: "absolute",
  inset: 0,
  width: W,
  height: H,
};

// ---------------------------------------------------------------- shared <defs>
const Defs: React.FC = () => (
  <svg width={0} height={0} style={{ position: "absolute" }}>
    <defs>
      <linearGradient id="skinGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#cf7434" />
        <stop offset="0.55" stopColor="#eda05c" />
        <stop offset="1" stopColor="#f7bd82" />
      </linearGradient>
      <linearGradient id="skinShade" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#8f4a1c" stopOpacity="0.55" />
        <stop offset="1" stopColor="#8f4a1c" stopOpacity="0" />
      </linearGradient>
      <radialGradient id="nodeGlow">
        <stop offset="0" stopColor="#eafffe" stopOpacity="0.95" />
        <stop offset="0.35" stopColor={CYAN} stopOpacity="0.5" />
        <stop offset="1" stopColor={CYAN} stopOpacity="0" />
      </radialGradient>
      <radialGradient id="chargeGrad">
        <stop offset="0" stopColor="#ffffff" stopOpacity="0.98" />
        <stop offset="0.25" stopColor="#befffd" stopOpacity="0.8" />
        <stop offset="0.55" stopColor={CYAN} stopOpacity="0.32" />
        <stop offset="1" stopColor={CYAN} stopOpacity="0" />
      </radialGradient>
      <radialGradient id="pressGrad">
        <stop offset="0" stopColor="#040a18" stopOpacity="0.8" />
        <stop offset="1" stopColor="#040a18" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="ambientGlow">
        <stop offset="0" stopColor={CYAN} stopOpacity="0.5" />
        <stop offset="1" stopColor={CYAN} stopOpacity="0" />
      </radialGradient>
      <linearGradient id="glassGrad" x1="0" y1="0" x2="0.6" y2="1">
        <stop offset="0" stopColor="#96c8ff" stopOpacity="0.14" />
        <stop offset="0.5" stopColor="#78aaf0" stopOpacity="0.05" />
        <stop offset="1" stopColor="#96c8ff" stopOpacity="0.11" />
      </linearGradient>
      <linearGradient id="specGrad" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#ffffff" stopOpacity="0" />
        <stop offset="0.5" stopColor="#ffffff" stopOpacity="0.5" />
        <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
      </linearGradient>
      <filter id="glowSoft" x="-100%" y="-100%" width="300%" height="300%">
        <feGaussianBlur stdDeviation="8" result="b" />
        <feMerge>
          <feMergeNode in="b" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>
      <filter id="rimBlur" x="-100%" y="-100%" width="300%" height="300%">
        <feGaussianBlur stdDeviation="3" />
      </filter>
      <filter id="rippleBlur" x="-100%" y="-100%" width="300%" height="300%">
        <feGaussianBlur stdDeviation="2.5" />
      </filter>
      <clipPath id="glassClip">
        <rect x={GLASS.x} y={GLASS.y} width={GLASS.w} height={GLASS.h} rx={GLASS.r} />
      </clipPath>
    </defs>
  </svg>
);

// ---------------------------------------------------------------- background plane (slow parallax)
const BackgroundPlane: React.FC<{ m: Motion }> = ({ m }) => {
  const bgDX = 26 * Math.sin(m.frame * 0.012) + m.frame * 0.1;
  const bgDY = m.frame * 0.16;
  const gridLines: React.ReactNode[] = [];
  for (let x = -135; x <= W + 135; x += 135) {
    gridLines.push(
      <line key={`v${x}`} x1={x} y1={-200} x2={x} y2={H + 200} stroke={CYAN} strokeOpacity={0.05} strokeWidth={1.5} />,
    );
  }
  for (let y = -135; y <= H + 135; y += 135) {
    gridLines.push(
      <line key={`h${y}`} x1={-200} y1={y} x2={W + 200} y2={y} stroke={CYAN} strokeOpacity={0.05} strokeWidth={1.5} />,
    );
  }
  return (
    <div style={layerStyle(m, 0.3)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        <g transform={`translate(${bgDX % 135} ${bgDY % 135})`}>{gridLines}</g>
        <g transform={`translate(${-bgDX * 0.5 % 45} ${-bgDY * 0.6 % 45})`} opacity={0.5}>
          {Array.from({ length: Math.ceil((W + 90) / 45) + 1 }, (_, i) => (
            <line key={`fv${i}`} x1={-90 + i * 45} y1={-200} x2={-90 + i * 45} y2={H + 200} stroke={CYAN} strokeOpacity={0.022} strokeWidth={1} />
          ))}
        </g>
        <circle cx={CX} cy={CY} r={560} fill="url(#ambientGlow)" opacity={0.07 + 0.1 * m.waveEnergy} />
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- electrode grid (mid depth, wave-lit)
const ElectrodeGrid: React.FC<{ m: Motion }> = ({ m }) => {
  const busOpacity = 0.07 + 0.05 * m.waveEnergy;
  return (
    <div style={layerStyle(m, 0.93)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        {/* bus lines: the electrode lattice */}
        <g clipPath="url(#glassClip)" opacity={busOpacity}>
          {NODES.map((n) => (
            <line key={`bx${n.idx}`} x1={GLASS.x} y1={n.y} x2={GLASS.x + GLASS.w} y2={n.y} stroke={CYAN} strokeWidth={1} />
          ))}
          {NODES.map((n, i) =>
            i % GRID_N === 0 ? (
              <line key={`by${i}`} x1={n.x} y1={GLASS.y} x2={n.x} y2={GLASS.y + GLASS.h} stroke={CYAN} strokeWidth={1} />
            ) : null,
          )}
        </g>
        {NODES.map((n) => {
          const lightFrame = T_WAVE + n.ring * RING_FRAMES + n.jitter;
          const raw =
            m.frame < lightFrame
              ? 0
              : spring({
                  frame: m.frame - lightFrame,
                  fps: m.fps,
                  config: { damping: 9, stiffness: 190, mass: 0.8 },
                });
          const lit = Math.max(0, Math.min(1.25, raw));
          if (lit <= 0.01) {
            return (
              <g key={n.idx} transform={`translate(${n.x} ${n.y})`}>
                <circle r={7} fill="#1c3a5c" opacity={0.55} />
                <circle r={7} fill="none" stroke={CYAN} strokeOpacity={0.22} strokeWidth={1.5} />
              </g>
            );
          }
          const flicker =
            lit > 0.9 ? 0.86 + 0.14 * Math.sin(m.frame * 0.45 + n.phase) : 1;
          const flare =
            n.ring <= 1
              ? Math.max(0, 1 - Math.max(0, m.frame - lightFrame) / 18)
              : 0;
          return (
            <g
              key={n.idx}
              opacity={Math.min(1, lit) * flicker}
              transform={`translate(${n.x} ${n.y}) scale(${0.5 + 0.5 * Math.min(1.25, lit)})`}
            >
              <circle r={15} fill="url(#nodeGlow)" opacity={0.9} />
              <circle r={6.5} fill="#eafffe" />
              {flare > 0 && <circle r={11} fill="#ffffff" opacity={flare * 0.9} />}
            </g>
          );
        })}
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- glass slab (mid depth)
const GlassSlab: React.FC<{ m: Motion }> = ({ m }) => {
  const specT = interpolate(m.frame, [T_SPEC, T_SPEC_END], [0, 1], {
    easing: Easing.inOut(Easing.quad),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const specX = interpolate(specT, [0, 1], [GLASS.x - 300, GLASS.x + GLASS.w + 120]);
  const specOpacity = interpolate(
    m.frame,
    [T_SPEC, T_SPEC + 14, T_SPEC_END - 14, T_SPEC_END],
    [0, 0.5, 0.5, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  const prox = clamp01((m.tipY + 300) / 1230);
  const edgeGlow = 0.3 + 0.28 * m.waveEnergy;
  return (
    <div style={layerStyle(m, 0.97)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        <rect
          x={GLASS.x}
          y={GLASS.y}
          width={GLASS.w}
          height={GLASS.h}
          rx={GLASS.r}
          fill="url(#glassGrad)"
          stroke="#9fd8ff"
          strokeOpacity={edgeGlow}
          strokeWidth={2}
        />
        {/* top edge highlight */}
        <path
          d={`M ${GLASS.x + GLASS.r} ${GLASS.y + 3} L ${GLASS.x + GLASS.w - GLASS.r} ${GLASS.y + 3}`}
          stroke="#ffffff"
          strokeOpacity={0.16}
          strokeWidth={3}
          strokeLinecap="round"
        />
        {/* contact shadow + dimple under the fingertip */}
        <ellipse
          cx={CX}
          cy={CY + 34}
          rx={150 - 58 * prox}
          ry={40 - 12 * prox}
          fill="url(#pressGrad)"
          opacity={0.2 + 0.4 * prox}
        />
        {m.pressNorm > 0.02 && (
          <ellipse
            cx={CX}
            cy={CY + 14}
            rx={112}
            ry={30}
            fill="url(#pressGrad)"
            opacity={0.55 * m.pressNorm}
          />
        )}
        {/* specular sweep */}
        {specOpacity > 0.01 && (
          <g clipPath="url(#glassClip)" opacity={specOpacity}>
            <rect
              x={specX}
              y={GLASS.y - 90}
              width={190}
              height={GLASS.h + 180}
              fill="url(#specGrad)"
              transform="skewX(-16)"
            />
          </g>
        )}
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- charge glow + ripples (front of glass)
const ChargeFX: React.FC<{ m: Motion }> = ({ m }) => {
  const flashOpacity = interpolate(
    m.frame,
    [T_FLASH, T_FLASH + 4, T_FLASH + 16],
    [0, 0.5, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  // wavefront annulus: rides outward exactly with the electrode ring stagger,
  // so the centre-to-edge propagation reads even in still frames
  const waveRings = Math.max(0, (m.frame - T_WAVE) / RING_FRAMES);
  const waveR = Math.min(8.6 * CELL, waveRings * CELL);
  const waveOp =
    m.frame >= T_WAVE && m.frame <= T_WAVE + 8 * RING_FRAMES + 12
      ? interpolate(
          m.frame,
          [T_WAVE, T_WAVE + 3, T_WAVE + 8 * RING_FRAMES, T_WAVE + 8 * RING_FRAMES + 12],
          [0, 0.55, 0.32, 0],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
        )
      : 0;
  // charge-shift trail: ghosts along the path while the glow travels
  const shiftLive = m.glowX !== CX || m.glowY !== CY;
  return (
    <div style={layerStyle(m, 1)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        {/* contact flash */}
        {flashOpacity > 0.01 && (
          <circle cx={CX} cy={CY} r={130} fill="url(#chargeGrad)" opacity={flashOpacity} />
        )}
        {/* wavefront: the visible edge of the electrode lighting wave */}
        {waveOp > 0.01 && (
          <circle
            cx={CX}
            cy={CY}
            r={waveR}
            fill="none"
            stroke="#c8feff"
            strokeWidth={9}
            opacity={waveOp}
            filter="url(#rippleBlur)"
          />
        )}
        {/* ripple rings: expand with ease-out, fade, thin out */}
        {T_RIPPLES.map((st, k) => {
          const t = (m.frame - st) / RIPPLE_LIFE;
          if (t < 0 || t > 1) return null;
          const r = interpolate(t, [0, 1], [26, 560], { easing: Easing.out(Easing.cubic) });
          const o = interpolate(t, [0, 1], [0.75, 0], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }) * (k === 0 ? 1 : 0.75);
          const sw = interpolate(t, [0, 1], [5, 1.2], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          return (
            <g key={k} filter="url(#rippleBlur)">
              <circle cx={CX} cy={CY} r={r} fill="none" stroke={CYAN} strokeOpacity={o} strokeWidth={sw} />
              <circle cx={CX} cy={CY} r={r * 0.92} fill="none" stroke="#ffffff" strokeOpacity={o * 0.4} strokeWidth={sw * 0.5} />
            </g>
          );
        })}
        {/* charge-shift trail: comet ghosts along the path while the glow travels */}
        {shiftLive &&
          m.frame >= T_SHIFT &&
          m.frame <= T_SHIFT + 26 &&
          [0.3, 0.55, 0.8].map((f, i) => (
            <circle
              key={`trail${i}`}
              cx={CX + (m.glowX - CX) * f}
              cy={CY + (m.glowY - CY) * f}
              r={24 - i * 5}
              fill="url(#chargeGrad)"
              opacity={0.45 - i * 0.12}
            />
          ))}
        {/* the charge itself: bloom -> shift -> secondary spring reaction */}
        {m.glowScale > 0.02 && (
          <g transform={`translate(${m.glowX} ${m.glowY}) scale(${m.glowScale})`}>
            <circle r={150} fill="url(#chargeGrad)" opacity={0.85} />
            <circle r={34} fill="#f2ffff" filter="url(#glowSoft)" opacity={0.95} />
          </g>
        )}
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- fingertip (front, springy)
const FingerBody: React.FC<{ rimOp: number; opacity?: number; fillOverride?: string }> = ({
  rimOp,
  opacity = 1,
  fillOverride,
}) => (
  <g opacity={opacity}>
    <rect x={-82} y={-720} width={164} height={720} rx={82} fill={fillOverride ?? "url(#skinGrad)"} />
    {!fillOverride && (
      <>
        <rect x={-82} y={-720} width={64} height={700} rx={32} fill="url(#skinShade)" opacity={0.5} />
        <path d="M -52 -235 Q 0 -215 52 -235" stroke="#9c4f1d" strokeOpacity={0.35} strokeWidth={5} fill="none" strokeLinecap="round" />
        <path d="M -48 -320 Q 0 -302 48 -320" stroke="#9c4f1d" strokeOpacity={0.26} strokeWidth={5} fill="none" strokeLinecap="round" />
        <ellipse cx={0} cy={-84} rx={48} ry={62} fill="#f8d3b2" />
        <ellipse cx={-10} cy={-104} rx={22} ry={30} fill="#fdeadd" opacity={0.85} />
      </>
    )}
    <path
      d="M -74 -30 Q 0 34 74 -30"
      stroke={CYAN}
      strokeWidth={7}
      fill="none"
      strokeLinecap="round"
      opacity={rimOp}
      filter="url(#rimBlur)"
    />
    <path
      d="M -58 -14 Q 0 30 58 -14"
      stroke="#ffffff"
      strokeWidth={3}
      fill="none"
      strokeLinecap="round"
      opacity={rimOp * 0.7}
    />
  </g>
);

const Fingertip: React.FC<{ m: Motion }> = ({ m }) => {
  const rot = -5 + m.pressNorm * 1.6;
  const rimOp = 0.35 + 0.5 * m.pressNorm + 0.12 * m.waveEnergy;
  // impact squash: the shaft compresses vertically while the press spring holds
  const squashY = 1 - 0.07 * m.pressNorm;
  const squashX = 1 + 0.045 * m.pressNorm;
  const ghosts: React.ReactNode[] = [];
  if (Math.abs(m.tipVel) > 18) {
    for (const [mult, op] of [
      [0.55, 0.16],
      [1.1, 0.09],
    ] as const) {
      ghosts.push(
        <g key={mult} transform={`translate(${CX} ${m.tipY - m.tipVel * mult}) rotate(${rot})`}>
          <FingerBody rimOp={0} opacity={op} fillOverride="#e0904e" />
        </g>,
      );
    }
  }
  return (
    <div style={layerStyle(m, 1.05)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        {ghosts}
        <g
          transform={`translate(${CX} ${m.tipY}) rotate(${rot}) scale(${squashX} ${squashY})`}
        >
          <FingerBody rimOp={rimOp} />
        </g>
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- particles + charge sparks (front parallax)
const Particles: React.FC<{ m: Motion }> = ({ m }) => {
  const motes = PARTICLES.map((p, i) => {
    const span = H + 160;
    const y = (((p.y0 - m.frame * p.sp) % span) + span) % span - 80;
    const x = p.x0 + 18 * Math.sin(m.frame * 0.02 + p.ph);
    const op = clamp01(0.22 + 0.3 * Math.sin(m.frame * 0.05 + p.ph)) * 0.8;
    return (
      <circle
        key={i}
        cx={x}
        cy={y}
        r={p.r}
        fill={p.warm ? "#f7bd82" : CYAN}
        opacity={op}
      />
    );
  });
  const sparks = SPARKS.map((s, i) => {
    const age = m.frame - s.age0;
    if (age <= 0 || age > 90) return null;
    const dist = age * s.sp * (1 + 0.25 * rnd(i + 3));
    const x = CX + Math.cos(s.ang) * dist;
    const y = CY + Math.sin(s.ang) * dist - age * age * 0.012;
    const op = clamp01(1 - age / 90) * 0.85;
    return <circle key={`s${i}`} cx={x} cy={y} r={s.r} fill="#d8fffe" opacity={op} />;
  });
  return (
    <div style={layerStyle(m, 1.12)}>
      <svg style={svgStyle} viewBox={`0 0 ${W} ${H}`}>
        {motes}
        {sparks}
      </svg>
    </div>
  );
};

// ---------------------------------------------------------------- caption (screen-near, spring words)
const CAPTION_WORDS: { text: string; accent?: boolean }[] = [
  { text: "Press" },
  { text: "there," },
  { text: "and" },
  { text: "the" },
  { text: "stored" },
  { text: "charge", accent: true },
  { text: "shifts." },
];

const Caption: React.FC<{ m: Motion }> = ({ m }) => {
  const sweepW = interpolate(m.frame, [T_SWEEP, T_SWEEP + 16], [0, 430], {
    easing: Easing.out(Easing.cubic),
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <div style={layerStyle(m, 0.92)}>
      <div
        style={{
          position: "absolute",
          left: 60,
          right: 60,
          bottom: 128,
          textAlign: "center",
          fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif',
          fontWeight: 800,
          fontSize: 60,
          lineHeight: 1.3,
          letterSpacing: -0.5,
          color: "#f4f8ff",
          textShadow: "0 2px 20px rgba(4,10,26,0.95)",
        }}
      >
        {CAPTION_WORDS.map((w, i) => {
          const st = T_CAPTION + i * CAP_STAGGER;
          const s =
            m.frame < st
              ? 0
              : spring({
                  frame: m.frame - st,
                  fps: m.fps,
                  config: { damping: 11, stiffness: 130, mass: 1 },
                });
          return (
            <span
              key={i}
              style={{
                display: "inline-block",
                marginRight: 18,
                opacity: clamp01(s * 1.3),
                transform: `translateY(${(1 - s) * 56}px)`,
                color: w.accent ? YELLOW : undefined,
                textShadow: w.accent
                  ? `0 0 28px rgba(255,216,77,0.5), 0 2px 20px rgba(4,10,26,0.95)`
                  : undefined,
                willChange: "transform, opacity",
              }}
            >
              {w.text}
            </span>
          );
        })}
        <div
          style={{
            margin: "20px auto 0",
            height: 5,
            width: sweepW,
            borderRadius: 3,
            background: `linear-gradient(90deg, transparent, ${CYAN} 30%, ${YELLOW} 70%, transparent)`,
            opacity: sweepW > 4 ? 0.9 : 0,
          }}
        />
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- grain + vignette (screen-fixed)
const Finish: React.FC<{ m: Motion }> = ({ m }) => (
  <>
    <div
      style={{
        position: "absolute",
        inset: 0,
        background:
          "radial-gradient(ellipse at 50% 46%, transparent 52%, rgba(3,6,16,0.5) 86%, rgba(2,4,12,0.78) 100%)",
        pointerEvents: "none",
      }}
    />
    <svg style={{ ...svgStyle, pointerEvents: "none" }} viewBox={`0 0 ${W} ${H}`}>
      <filter id="grainF">
        <feTurbulence
          type="fractalNoise"
          baseFrequency="0.9"
          numOctaves={1}
          seed={Math.floor(m.frame / 2)}
        />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width={W} height={H} filter="url(#grainF)" opacity={0.05} />
    </svg>
  </>
);

// ---------------------------------------------------------------- the composition
export const TouchHero: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const m = computeMotion(frame, fps);

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(180deg, #0d1530 0%, ${INK} 46%, #050814 100%)`,
        overflow: "hidden",
      }}
    >
      <Defs />
      <BackgroundPlane m={m} />
      <ElectrodeGrid m={m} />
      <GlassSlab m={m} />
      <ChargeFX m={m} />
      <Fingertip m={m} />
      <Particles m={m} />
      <Caption m={m} />
      <Finish m={m} />
    </AbsoluteFill>
  );
};
