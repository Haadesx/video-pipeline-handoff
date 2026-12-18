import React from 'react';

// Procedural placeholder set: an exploded isometric cutaway of a phone's touch
// display stack. Drawn entirely in code (no downloaded art), so the kit can be
// proven in the cloud. On the Mac, Krea2 cutaway art split into depth-band PNGs
// replaces these layers (Layer.src instead of Layer.proc); nothing else changes.
//
// tools/make_proof_world.py repeats these constants to place anchors.

export const SET_W = 2160;
export const SET_H = 3840;
const CX = 1080;
const A = 880; // long side of the phone plate, set px
const B = 440; // short side
const C30 = 0.8660254;
const S30 = 0.5;

type P = [number, number];
export const SLABS = {
  glass: {cy: 700, thick: 26},
  sensor: {cy: 1250, thick: 14},
  display: {cy: 1800, thick: 34},
  battery: {cy: 2360, thick: 70},
  board: {cy: 2920, thick: 30},
} as const;
export type SlabId = keyof typeof SLABS;

/** corners of a slab's top face: P0 top, P1 right, P2 bottom, P3 left */
export const corners = (cy: number): [P, P, P, P] => {
  const u: P = [A * C30, A * S30];
  const v: P = [-B * C30, B * S30];
  const c: P = [CX, cy];
  const p0: P = [c[0] - u[0] / 2 - v[0] / 2, c[1] - u[1] / 2 - v[1] / 2];
  return [p0, [p0[0] + u[0], p0[1] + u[1]], [p0[0] + u[0] + v[0], p0[1] + u[1] + v[1]], [p0[0] + v[0], p0[1] + v[1]]];
};

/** point on a slab's top face, s along the long side, t along the short side */
export const at = (slab: SlabId, s: number, t: number): P => {
  const [p0, p1, , p3] = corners(SLABS[slab].cy);
  return [p0[0] + (p1[0] - p0[0]) * s + (p3[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * s + (p3[1] - p0[1]) * t];
};

const pts = (ps: P[]) => ps.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');

const Slab: React.FC<{id: SlabId; top: string; side: string; side2: string; opacity?: number; children?: React.ReactNode}> = ({id, top, side, side2, opacity = 1, children}) => {
  const {cy, thick} = SLABS[id];
  const [p0, p1, p2, p3] = corners(cy);
  const d = (p: P): P => [p[0], p[1] + thick];
  return (
    <g opacity={opacity}>
      {/* drop shadow on the next plate down */}
      <polygon points={pts([p0, p1, p2, p3].map((p) => [p[0] + 18, p[1] + 60] as P))} fill="#3b2a12" opacity={0.10} filter="url(#soft)" />
      <polygon points={pts([p3, p2, d(p2), d(p3)])} fill={side} />
      <polygon points={pts([p2, p1, d(p1), d(p2)])} fill={side2} />
      <polygon points={pts([p0, p1, p2, p3])} fill={top} stroke="#1d1a16" strokeWidth={3} strokeLinejoin="round" />
      {children}
      <polyline points={pts([p3, p2, p1])} fill="none" stroke="#1d1a16" strokeWidth={3} strokeLinejoin="round" />
    </g>
  );
};

const Defs = () => (
  <defs>
    <filter id="soft" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="18" />
    </filter>
    <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stopColor="#F4EBD8" />
      <stop offset="1" stopColor="#E0CFAE" />
    </linearGradient>
    <linearGradient id="glassTop" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stopColor="#D8F1F7" stopOpacity="0.92" />
      <stop offset="0.45" stopColor="#B9E2EE" stopOpacity="0.78" />
      <stop offset="1" stopColor="#9ACFE0" stopOpacity="0.85" />
    </linearGradient>
  </defs>
);

export const Background: React.FC = () => (
  <svg width={SET_W} height={SET_H} viewBox={`0 0 ${SET_W} ${SET_H}`}>
    <Defs />
    <rect width={SET_W} height={SET_H} fill="url(#wall)" />
    {Array.from({length: 28}, (_, i) => (
      <line key={`v${i}`} x1={i * 80} y1={0} x2={i * 80} y2={SET_H} stroke="#B9A47C" strokeOpacity={i % 4 === 0 ? 0.35 : 0.14} strokeWidth={i % 4 === 0 ? 3 : 2} />
    ))}
    {Array.from({length: 49}, (_, i) => (
      <line key={`h${i}`} x1={0} y1={i * 80} x2={SET_W} y2={i * 80} stroke="#B9A47C" strokeOpacity={i % 4 === 0 ? 0.35 : 0.14} strokeWidth={i % 4 === 0 ? 3 : 2} />
    ))}
  </svg>
);

export const Rings: React.FC = () => (
  <svg width={SET_W} height={SET_H} viewBox={`0 0 ${SET_W} ${SET_H}`}>
    <g fill="none" stroke="#A88E5E" strokeOpacity={0.35}>
      <circle cx={CX} cy={1250} r={760} strokeWidth={4} strokeDasharray="18 22" />
      <circle cx={CX} cy={2500} r={980} strokeWidth={3} />
      <circle cx={CX} cy={2500} r={1120} strokeWidth={2} strokeDasharray="4 14" />
      {/* dimension lines, blueprint feel */}
      <line x1={260} y1={420} x2={260} y2={3280} strokeWidth={4} />
      {[420, 1250, 1800, 2360, 2920, 3280].map((y) => (
        <line key={y} x1={230} y1={y} x2={290} y2={y} strokeWidth={4} />
      ))}
    </g>
    <ellipse cx={CX} cy={3420} rx={760} ry={150} fill="#7A6234" opacity={0.18} />
  </svg>
);

/** everything below the cover glass, one depth plane */
export const Stack: React.FC = () => {
  const [, br1, br2] = corners(SLABS.board.cy);
  const chip = at('board', 0.62, 0.42);
  const flex: P[] = [at('sensor', 1, 0.78), [br1[0] + 60, SLABS.sensor.cy + 220], [br1[0] + 70, SLABS.board.cy - 120], at('board', 0.86, 0.5), chip];
  return (
    <svg width={SET_W} height={SET_H} viewBox={`0 0 ${SET_W} ${SET_H}`}>
      <Defs />
      {/* flex ribbon behind the plates */}
      <polyline points={pts(flex)} fill="none" stroke="#C7832C" strokeWidth={34} strokeLinejoin="round" strokeLinecap="round" />
      <polyline points={pts(flex)} fill="none" stroke="#E7A84A" strokeWidth={18} strokeLinejoin="round" strokeLinecap="round" />
      <Slab id="board" top="#2F6B4F" side="#1F4A36" side2="#173828">
        {[0.15, 0.3, 0.45, 0.6, 0.75].map((t) => (
          <polyline key={t} points={pts([at('board', 0.08, t), at('board', 0.4, t), at('board', 0.48, t + 0.06), at('board', 0.62, t + 0.06)])} fill="none" stroke="#D8B35A" strokeWidth={5} strokeOpacity={0.8} />
        ))}
        {/* controller chip, raised block */}
        {(() => {
          const q = (s: number, t: number): P => at('board', s, t);
          const top: P[] = [q(0.52, 0.22), q(0.72, 0.22), q(0.72, 0.62), q(0.52, 0.62)].map((p) => [p[0], p[1] - 40] as P);
          const base: P[] = [q(0.52, 0.22), q(0.72, 0.22), q(0.72, 0.62), q(0.52, 0.62)];
          return (
            <g>
              <polygon points={pts([base[3], base[2], top[2], top[3]])} fill="#111" />
              <polygon points={pts([base[2], base[1], top[1], top[2]])} fill="#222" />
              <polygon points={pts(top)} fill="#2A2A2A" stroke="#000" strokeWidth={3} />
              <circle cx={top[0][0] + 30} cy={top[0][1] + 24} r={7} fill="#777" />
            </g>
          );
        })()}
        <polyline points={pts([br1, br2])} stroke="none" />
      </Slab>
      <Slab id="battery" top="#9BA3AB" side="#6E767E" side2="#5A6168">
        <polygon points={pts([at('battery', 0.1, 0.15), at('battery', 0.9, 0.15), at('battery', 0.9, 0.85), at('battery', 0.1, 0.85)])} fill="#B9C0C7" />
        <polygon points={pts([at('battery', 0.4, 0.38), at('battery', 0.6, 0.38), at('battery', 0.6, 0.62), at('battery', 0.4, 0.62)])} fill="#E0B23A" />
      </Slab>
      <Slab id="display" top="#1B1F2A" side="#11141C" side2="#0B0D13">
        {(() => {
          const cells: React.ReactNode[] = [];
          const NS = 26;
          const NT = 13;
          for (let i = 0; i < NS; i++)
            for (let j = 0; j < NT; j++) {
              const s0 = 0.04 + (0.92 * i) / NS;
              const t0 = 0.06 + (0.88 * j) / NT;
              const ds = 0.92 / NS / 3;
              const dt = 0.88 / NT;
              ['#5a1d24', '#1d4a2a', '#1f2c5c'].forEach((c, k) => {
                const a0 = s0 + k * ds;
                cells.push(<polygon key={`${i}-${j}-${k}`} points={pts([at('display', a0, t0), at('display', a0 + ds * 0.8, t0), at('display', a0 + ds * 0.8, t0 + dt * 0.86), at('display', a0, t0 + dt * 0.86)])} fill={c} />);
              });
            }
          return cells;
        })()}
      </Slab>
      <Slab id="sensor" top="#EEF6F2" side="#B9C9C2" side2="#A3B5AD" opacity={0.96}>
        {/* rows (orange) run along the long side, columns (teal) across it */}
        {Array.from({length: 9}, (_, j) => {
          const t = 0.1 + j * 0.1;
          return <polyline key={`r${j}`} points={pts([at('sensor', 0.03, t), at('sensor', 1, t)])} stroke="#E07A2E" strokeWidth={8} strokeLinecap="round" />;
        })}
        {Array.from({length: 13}, (_, i) => {
          const s = 0.06 + i * 0.0733;
          return <polyline key={`c${i}`} points={pts([at('sensor', s, 0.03), at('sensor', s, 1)])} stroke="#2E9C9A" strokeWidth={8} strokeLinecap="round" />;
        })}
      </Slab>
    </svg>
  );
};

export const Glass: React.FC = () => {
  const [p0, p1, p2, p3] = corners(SLABS.glass.cy);
  return (
    <svg width={SET_W} height={SET_H} viewBox={`0 0 ${SET_W} ${SET_H}`}>
      <Defs />
      <Slab id="glass" top="url(#glassTop)" side="#7FB4C6" side2="#6AA2B5">
        <polygon points={pts([at('glass', 0.1, 0), at('glass', 0.22, 0), at('glass', 0.02, 1), at('glass', -0.1, 1)].map((p) => p as P))} fill="#fff" opacity={0.35} />
        <polygon points={pts([at('glass', 0.3, 0), at('glass', 0.34, 0), at('glass', 0.14, 1), at('glass', 0.1, 1)])} fill="#fff" opacity={0.3} />
      </Slab>
      <polyline points={pts([p0, p1, p2, p3, p0])} fill="none" stroke="#1d1a16" strokeWidth={3} strokeOpacity={0.0} />
    </svg>
  );
};

/** near-plane dust: soft circles that slide past the lens for depth */
export const Foreground: React.FC = () => {
  const dots = [
    [180, 520, 46], [1960, 900, 64], [300, 1700, 30], [1900, 2100, 52], [240, 2800, 70], [2000, 3100, 38], [1500, 380, 26], [700, 3500, 44],
  ];
  return (
    <svg width={SET_W} height={SET_H} viewBox={`0 0 ${SET_W} ${SET_H}`}>
      <defs>
        <radialGradient id="bokeh">
          <stop offset="0" stopColor="#fff" stopOpacity="0.55" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
      </defs>
      {dots.map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill="url(#bokeh)" />
      ))}
    </svg>
  );
};
