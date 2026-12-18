import {Easing} from 'remotion';
import type {CamKey, CamPose, EaseName, Shot, World} from './types';

// Easing curves. Sources are the owner's ANIMATION-STANDARDS memo:
// Material 3 standard cubic-bezier(0.2,0,0,1); IBM Carbon productive (0.2,0,0.38,0.9).
export const EASE: Record<EaseName, (t: number) => number> = {
  standard: Easing.bezier(0.2, 0, 0, 1),
  emphasized: Easing.bezier(0.3, 0, 0, 1),
  decel: Easing.bezier(0, 0, 0, 1),
  accel: Easing.bezier(0.3, 0, 1, 1),
  productive: Easing.bezier(0.2, 0, 0.38, 0.9),
  sine: (t) => 0.5 - 0.5 * Math.cos(Math.PI * t),
  linear: (t) => t,
  sweep: Easing.inOut(Easing.quad), // WorldFilm's EASE.sweep
};

export const FRAME_W = 1080;
export const FRAME_H = 1920;

/** Per-layer parallax factor, WorldFilm rule: k = 0.45 + 0.85 * depth. */
export const layerK = (depth: number) => 0.45 + 0.85 * depth;

/** Shared zoom with a gentle depth term, WorldFilm rule: s = 1.03 z z^(0.10 (k - 0.8)). */
export const layerScale = (z: number, k: number, setH: number) => {
  const base = FRAME_H / setH; // z = 1 shows the whole set height
  return base * 1.03 * z * Math.pow(z, 0.1 * (k - 0.8));
};

export type LayerXform = {s: number; tx: number; ty: number};

/** Screen transform for a layer: screen = set * s + (tx, ty). */
export const layerXform = (pose: CamPose, depth: number, setW: number, setH: number, mode: 'depth' | 'worldfilm' = 'depth'): LayerXform => {
  const k = layerK(depth);
  const s = layerScale(pose.z, k, setH);
  if (mode === 'worldfilm') {
    // exactly WorldFilm.tsx: shared look-at, depth only in the screen-space pan
    return {s, tx: FRAME_W / 2 - pose.cx * s + (pose.px ?? 0) * k, ty: FRAME_H / 2 - pose.cy * s + (pose.py ?? 0) * k};
  }
  // Far layers follow the camera less: their effective centre moves k times as far
  // from the set centre as the camera does. At k = 1 the layer centre is the camera.
  const lcx = setW / 2 + (pose.cx - setW / 2) * k + (pose.px ?? 0) * k;
  const lcy = setH / 2 + (pose.cy - setH / 2) * k + (pose.py ?? 0) * k;
  return {s, tx: FRAME_W / 2 - lcx * s, ty: FRAME_H / 2 - lcy * s};
};

export const project = (p: {x: number; y: number}, x: LayerXform) => ({x: p.x * x.s + x.tx, y: p.y * x.s + x.ty});

/** Keep the k = 1 view inside the set (WorldFilm bound: 960/z <= cy, 540/z <= cx, scaled to set). */
export const clampPose = (p: CamPose, setW: number, setH: number): CamPose => {
  const s = layerScale(p.z, 1, setH);
  const hw = FRAME_W / 2 / s;
  const hh = FRAME_H / 2 / s;
  const cx = hw * 2 >= setW ? setW / 2 : Math.min(Math.max(p.cx, hw), setW - hw);
  const cy = hh * 2 >= setH ? setH / 2 : Math.min(Math.max(p.cy, hh), setH - hh);
  return {...p, cx, cy};
};

export type Timeline = {
  fps: number;
  starts: number[]; // shot start, seconds
  total: number; // seconds
  keys: {t: number; pose: CamPose; ease: EaseName}[]; // absolute, sorted
  whips: [number, number][]; // absolute time windows of whip transitions
};

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const lerpPose = (a: CamPose, b: CamPose, t: number): CamPose => ({
  cx: lerp(a.cx, b.cx, t),
  cy: lerp(a.cy, b.cy, t),
  z: Math.exp(lerp(Math.log(a.z), Math.log(b.z), t)), // zoom feels linear in log space
  px: lerp(a.px ?? 0, b.px ?? 0, t),
  py: lerp(a.py ?? 0, b.py ?? 0, t),
  rot: lerp(a.rot ?? 0, b.rot ?? 0, t),
});

/** Normalise one shot's camera into shot-local keys (accepts WorldFilm from/to). */
export const shotKeys = (shot: Shot): CamKey[] => {
  const c = shot.camera;
  if (c.keys && c.keys.length) return [...c.keys].sort((a, b) => a.t - b.t);
  const from = c.from ?? c.to;
  const to = c.to ?? c.from;
  if (!from || !to) throw new Error(`shot ${shot.id}: camera needs keys or from/to`);
  return [
    {...from, t: 0},
    {...to, t: shot.duration, ease: 'sine'},
  ];
};

export const buildTimeline = (w: World): Timeline => {
  const fps = w.fps ?? 30;
  const starts: number[] = [];
  let acc = 0;
  for (const s of w.shots) {
    starts.push(acc);
    acc += s.duration;
  }
  const keys: Timeline['keys'] = [];
  const whips: [number, number][] = [];
  w.shots.forEach((shot, i) => {
    const t0 = starts[i];
    const tr = shot.transition ?? {type: i === 0 ? 'cut' : 'move'};
    const local = shotKeys(shot);
    const dur = tr.type === 'cut' ? 0 : tr.dur ?? (tr.type === 'whip' ? 0.35 : 0.6);
    local.forEach((k, j) => {
      let t = t0 + k.t;
      let ease: EaseName = k.ease ?? 'sine';
      if (j === 0) {
        if (tr.type === 'cut') {
          if (i > 0) {
            const prev = keys[keys.length - 1];
            keys.push({t: Math.max(prev.t, t0 - 1 / fps / 2), pose: holdPose(keys, t0 - 1 / fps / 2), ease: 'linear'});
          }
        } else {
          // the camera travels from wherever it is at t0 and arrives after `dur`
          keys.push({t: t0, pose: holdPose(keys, t0), ease: 'linear'});
          t = Math.max(t, t0 + dur);
          ease = tr.type === 'whip' ? 'emphasized' : 'standard';
          if (tr.type === 'whip') whips.push([t0, t0 + dur]);
        }
      }
      keys.push({t, pose: clampPose(k, w.set.width, w.set.height), ease});
    });
  });
  keys.sort((a, b) => a.t - b.t);
  return {fps, starts, total: acc, keys, whips};
};

const holdPose = (keys: Timeline['keys'], t: number): CamPose => {
  if (!keys.length) throw new Error('first shot must start with a cut');
  return poseFromKeys(keys, t);
};

const poseFromKeys = (keys: Timeline['keys'], t: number): CamPose => {
  if (t <= keys[0].t) return keys[0].pose;
  for (let i = 1; i < keys.length; i++) {
    const b = keys[i];
    if (t <= b.t) {
      const a = keys[i - 1];
      const span = b.t - a.t;
      const u = span <= 1e-6 ? 1 : (t - a.t) / span;
      return lerpPose(a.pose, b.pose, EASE[b.ease](u));
    }
  }
  return keys[keys.length - 1].pose;
};

/** Deterministic hand-held drift (screen px / degrees), amplitude 0..1. */
const shake = (t: number, amp: number) => ({
  dx: amp * (2.2 * Math.sin(t * 1.7) + 1.1 * Math.sin(t * 3.1 + 1.3)),
  dy: amp * (1.8 * Math.sin(t * 1.3 + 0.7) + 0.9 * Math.sin(t * 2.7 + 2.1)),
  dr: amp * 0.12 * Math.sin(t * 0.9 + 0.4),
});

export type CamState = {pose: CamPose; shakePx: {dx: number; dy: number; dr: number}; speed: number; whip: boolean};

export const cameraAt = (w: World, tl: Timeline, t: number): CamState => {
  const pose = poseFromKeys(tl.keys, t);
  const prev = poseFromKeys(tl.keys, t - 1 / tl.fps);
  const s = layerScale(pose.z, 1, w.set.height);
  // screen-space speed of the k = 1 plane, px per frame, incl. zoom change
  const speed = Math.hypot((pose.cx - prev.cx) * s, (pose.cy - prev.cy) * s) + Math.abs(Math.log(pose.z / prev.z)) * 900;
  const i = shotIndexAt(tl, t);
  const amp = w.shots[i].camera.shake ?? 0.6;
  const whip = tl.whips.some(([a, b]) => t >= a && t <= b);
  return {pose, shakePx: shake(t, amp), speed, whip};
};

export const shotIndexAt = (tl: Timeline, t: number) => {
  let i = 0;
  while (i + 1 < tl.starts.length && t >= tl.starts[i + 1]) i++;
  return i;
};
