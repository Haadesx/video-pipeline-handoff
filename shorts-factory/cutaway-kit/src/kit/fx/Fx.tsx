import React from 'react';
import {random} from 'remotion';
import type {Anchor, Fx} from '../../world/types';

// Mechanism FX, drawn in SET coordinates inside the layer they belong to, so
// they ride the same parallax as the art. `t` is shot-local seconds, `end` the
// shot's duration. Every effect is a pure function of time (deterministic).

const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
const ramp = (t: number, a: number, dur: number) => clamp01((t - a) / dur);
const smooth = (x: number) => x * x * (3 - 2 * x);

/** 0..1 visibility with a 0.25 s fade in and a 0.18 s fade out (exit ~70 % of entry, NN/g). */
export const vis = (t: number, at: number, out: number) => smooth(ramp(t, at, 0.25)) * (1 - smooth(ramp(t, out - 0.18, 0.18)));

type PathPt = [number, number];
const pathLen = (p: PathPt[]) => p.slice(1).reduce((s, q, i) => s + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0);
const pointAt = (p: PathPt[], d: number): PathPt => {
  let acc = 0;
  for (let i = 1; i < p.length; i++) {
    const seg = Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
    if (acc + seg >= d) {
      const u = seg === 0 ? 0 : (d - acc) / seg;
      return [p[i - 1][0] + (p[i][0] - p[i - 1][0]) * u, p[i - 1][1] + (p[i][1] - p[i - 1][1]) * u];
    }
    acc += seg;
  }
  return p[p.length - 1];
};

const Glow: React.FC<{x: number; y: number; r: number; color: string; a: number; pulse: number; t: number}> = ({x, y, r, color, a, pulse, t}) => {
  const k = 1 + 0.12 * Math.sin(t * Math.PI * 2 * pulse);
  const id = `g${Math.round(x)}_${Math.round(y)}`;
  return (
    <g opacity={a}>
      <defs>
        <radialGradient id={id}>
          <stop offset="0" stopColor="#fff" stopOpacity="0.95" />
          <stop offset="0.25" stopColor={color} stopOpacity="0.85" />
          <stop offset="1" stopColor={color} stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx={x} cy={y} r={r * k} fill={`url(#${id})`} style={{mixBlendMode: 'screen'}} />
    </g>
  );
};

export const FxLayer: React.FC<{fx: Fx[]; anchors: Record<string, Anchor>; t: number; end: number; accent: string}> = ({fx, anchors, t, end, accent}) => {
  const A = (id: string): PathPt => {
    const a = anchors[id];
    if (!a) throw new Error(`fx anchor "${id}" missing from world.anchors`);
    return [a.x, a.y];
  };
  return (
    <svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}} width={1} height={1}>
      {fx.map((f, i) => {
        const out = 'out' in f && f.out != null ? f.out : end + 0.2;
        if (t < f.at - 0.01 || t > out + 0.01) return null;
        const a = vis(t, f.at, out);
        const lt = t - f.at;
        switch (f.type) {
          case 'glow': {
            const [x, y] = A(f.anchor);
            return <Glow key={i} x={x} y={y} r={f.radius ?? 110} color={f.color ?? accent} a={a} pulse={f.pulse ?? 1.2} t={lt} />;
          }
          case 'highlight': {
            const col = f.color ?? accent;
            const pts: PathPt[] = f.poly ? f.poly.map(A) : f.rect ? [[f.rect[0], f.rect[1]], [f.rect[0] + f.rect[2], f.rect[1]], [f.rect[0] + f.rect[2], f.rect[1] + f.rect[3]], [f.rect[0], f.rect[1] + f.rect[3]]] : [];
            if (!pts.length) return null;
            const cx = pts.reduce((s, q) => s + q[0], 0) / pts.length;
            const cy = pts.reduce((s, q) => s + q[1], 0) / pts.length;
            const pop = 0.85 + 0.15 * smooth(ramp(t, f.at, 0.2));
            return (
              <g key={i} opacity={a} transform={`translate(${cx} ${cy}) scale(${pop}) translate(${-cx} ${-cy})`}>
                <polygon points={pts.map((q) => q.join(',')).join(' ')} fill={col} fillOpacity={0.3 + 0.15 * Math.sin(lt * 7)} stroke={col} strokeWidth={8} strokeLinejoin="round" />
              </g>
            );
          }
          case 'pulse': {
            const [x, y] = A(f.anchor);
            const rings = f.rings ?? 3;
            return (
              <g key={i}>
                {Array.from({length: rings}, (_, k) => {
                  const u = (lt - k * (f.period ?? 0.22)) / 0.9;
                  if (u < 0 || u > 1) return null;
                  return <ellipse key={k} cx={x} cy={y} rx={30 + 260 * smooth(u)} ry={(30 + 260 * smooth(u)) * 0.58} fill="none" stroke={f.color ?? accent} strokeWidth={10 * (1 - u) + 2} opacity={1 - u} />;
                })}
              </g>
            );
          }
          case 'trace': {
            const p = f.path.map(A);
            const L = pathLen(p);
            const u = smooth(ramp(t, f.at, f.dur ?? 0.8));
            const head = pointAt(p, L * u);
            const col = f.color ?? accent;
            const w = f.width ?? 14;
            const d = `M ${p.map((q) => q.join(' ')).join(' L ')}`;
            return (
              <g key={i} opacity={a}>
                <path d={d} fill="none" stroke={col} strokeOpacity={0.35} strokeWidth={w * 3} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={`${L * u} ${L}`} />
                <path d={d} fill="none" stroke={col} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={`${L * u} ${L}`} />
                {u < 1 && <Glow x={head[0]} y={head[1]} r={w * 5} color={col} a={1} pulse={6} t={lt} />}
              </g>
            );
          }
          case 'flow': {
            const p = f.path.map(A);
            const L = pathLen(p);
            const n = f.count ?? 14;
            const sp = f.speed ?? 520;
            return (
              <g key={i} opacity={a}>
                {Array.from({length: n}, (_, k) => {
                  const d = (((k / n) * L + lt * sp) % L + L) % L;
                  const [x, y] = pointAt(p, d);
                  return <circle key={k} cx={x} cy={y} r={11} fill={f.color ?? '#6FE3FF'} stroke="#fff" strokeWidth={3} />;
                })}
              </g>
            );
          }
          case 'particles': {
            const [ox, oy] = A(f.anchor);
            const rate = f.rate ?? 24;
            const seed = f.seed ?? i + 1;
            const nMax = Math.ceil((Math.min(t, out) - f.at) * rate) + 1;
            const parts: React.ReactNode[] = [];
            for (let k = 0; k < nMax; k++) {
              const born = f.at + k / rate;
              const age = t - born;
              const r1 = random(`${seed}-${k}-a`);
              const r2 = random(`${seed}-${k}-b`);
              const r3 = random(`${seed}-${k}-c`);
              if (f.preset === 'sparks') {
                const life = 0.35 + 0.3 * r3;
                if (age < 0 || age > life) continue;
                const ang = -Math.PI / 2 + (r1 - 0.5) * 2.4;
                const v = 700 + 600 * r2;
                const x = ox + Math.cos(ang) * v * age;
                const y = oy + Math.sin(ang) * v * age + 0.5 * 2600 * age * age;
                const tail = 0.03;
                const x2 = ox + Math.cos(ang) * v * (age - tail);
                const y2 = oy + Math.sin(ang) * v * (age - tail) + 0.5 * 2600 * (age - tail) ** 2;
                parts.push(<line key={k} x1={x2} y1={y2} x2={x} y2={y} stroke="#FFE07A" strokeWidth={7} strokeLinecap="round" opacity={a * (1 - age / life)} />);
              } else if (f.preset === 'smoke') {
                const life = 1.6 + r3;
                if (age < 0 || age > life) continue;
                const u = age / life;
                const x = ox + (r1 - 0.5) * 60 + Math.sin(age * 2 + r2 * 6) * 40 * u;
                const y = oy - 320 * age;
                parts.push(<circle key={k} cx={x} cy={y} r={30 + 120 * u} fill="#8a8178" opacity={a * 0.35 * (1 - u)} />);
              } else if (f.preset === 'charge') {
                // charge drawn inward to the anchor from a ring around it
                const life = 0.8;
                if (age < 0 || age > life) continue;
                const u = smooth(age / life);
                const ang = r1 * Math.PI * 2;
                const R = 260 + 120 * r2;
                const x = ox + Math.cos(ang) * R * (1 - u);
                const y = oy + Math.sin(ang) * R * 0.58 * (1 - u);
                parts.push(<circle key={k} cx={x} cy={y} r={12 - 6 * u} fill="#6FE3FF" stroke="#fff" strokeWidth={3} opacity={a * (u < 0.85 ? 1 : (1 - u) / 0.15)} />);
              } else {
                const life = 3;
                if (age < 0 || age > life) continue;
                const x = ox + (r1 - 0.5) * 600 + age * 30;
                const y = oy + (r2 - 0.5) * 600 - age * 20;
                parts.push(<circle key={k} cx={x} cy={y} r={4 + 6 * r3} fill="#fff" opacity={a * 0.6 * Math.sin((Math.PI * age) / life)} />);
              }
            }
            return <g key={i}>{parts}</g>;
          }
          default:
            return null;
        }
      })}
    </svg>
  );
};
