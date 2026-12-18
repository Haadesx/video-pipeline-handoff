// Pure, deterministic evaluation of a machine scene at time t (seconds).
// Used both by the three.js scene and by the DOM overlay (callout projection),
// so a part's animated pose and the camera are computed in exactly one place.
import * as THREE from 'three';
import {Easing} from 'remotion';
import type {Anim, CamSpec, EaseName, MachineScene, Part, Shot, V3} from './types';

export const W = 1080;
export const H = 1920;
const D2R = Math.PI / 180;

export const EASE: Record<EaseName, (x: number) => number> = {
  standard: Easing.bezier(0.2, 0, 0, 1),
  smooth: Easing.bezier(0.3, 0.12, 0.55, 0.92), // camera default: never fully stops, so cuts land on moving frames
  decel: Easing.bezier(0, 0, 0, 1),
  accel: Easing.bezier(0.3, 0, 1, 1),
  linear: (x) => x,
  sine: (x) => 0.5 - 0.5 * Math.cos(Math.PI * x),
  snap: Easing.bezier(0.5, 0, 0, 1),
  overshoot: Easing.bezier(0.2, 0, 0, 1.35),
};

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const ez = (name: EaseName | undefined, x: number, def: EaseName = 'standard') => EASE[name ?? def](clamp01(x));

// ---------- timeline ----------
export type Timeline = {starts: number[]; total: number};
export const buildTimeline = (s: MachineScene): Timeline => {
  const starts: number[] = [];
  let acc = 0;
  for (const sh of s.shots) {
    starts.push(acc);
    acc += sh.duration;
  }
  return {starts, total: acc};
};
export const shotAt = (tl: Timeline, t: number) => {
  let i = 0;
  while (i + 1 < tl.starts.length && t >= tl.starts[i + 1]) i++;
  return i;
};
export const sceneFrames = (s: MachineScene) => Math.max(1, Math.round(buildTimeline(s).total * (s.fps ?? 30)));

// ---------- deterministic noise ----------
export const hash = (n: number) => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
export const seeded = (seed: number) => {
  let a = (seed * 2654435761) >>> 0 || 1;
  return () => {
    a ^= a << 13;
    a ^= a >>> 17;
    a ^= a << 5;
    return ((a >>> 0) % 1000003) / 1000003;
  };
};
const strSeed = (s: string) => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return (h >>> 0) % 100000;
};

// ---------- parts ----------
export type PartState = {
  offset: V3; // local translation added to pos (parent frame)
  rot: V3; // degrees, applied after the base rotation (local axes)
  scale: V3; // multiplier
  vis: number; // 0 hidden .. 1 shown (appear/disappear)
  phase: number; // radians, pump drive
  open: number; // 0 closed .. 1 open
  glow: number; // emissive level
  glowColor?: string;
  frost: number; // 0..1
};

const axisIndex = (a?: 'x' | 'y' | 'z') => (a === 'x' ? 0 : a === 'z' ? 2 : 1);

/** integral of a trapezoid speed profile (0 -> 1 over ramp, 1 -> 0 over ramp before `out`) */
const rampIntegral = (x: number, L: number, r: number) => {
  if (x <= 0) return 0;
  r = Math.max(1e-3, Math.min(r, L / 2));
  const up = (u: number) => (u < r ? (u * u) / (2 * r) : r / 2 + (u - r));
  let v = up(Math.min(x, L));
  const d0 = L - r;
  if (x > d0) {
    const u = Math.min(x, L) - d0;
    v -= (u * u) / (2 * r);
  }
  return v;
};

const animsFor = (s: MachineScene, id: string) => (s.anims ?? []).filter((a) => ('part' in a ? a.part === id : a.type === 'explode' ? a.parts.includes(id) : false));

export const partById = (s: MachineScene) => Object.fromEntries(s.parts.map((p) => [p.id, p])) as Record<string, Part>;

export const evalPart = (s: MachineScene, part: Part, t: number): PartState => {
  const st: PartState = {offset: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1], vis: part.hidden ? 0 : 1, phase: 0, open: 0, glow: 0, frost: 0};
  const list = animsFor(s, part.id).slice().sort((a, b) => a.at - b.at);
  for (const a of list) {
    const x = t - a.at;
    const out = a.out ?? Infinity;
    switch (a.type) {
      case 'spin': {
        const L = out - a.at;
        const ang = (a.rps ?? 1) * 360 * rampIntegral(x, L, a.ramp ?? 0.6);
        st.rot[axisIndex(a.axis ?? 'z')] += ang;
        break;
      }
      case 'pump': {
        const L = out - a.at;
        st.phase += (a.rate ?? 2) * 2 * Math.PI * rampIntegral(x, L, 0.4);
        break;
      }
      case 'move':
      case 'turn': {
        const k = ez(a.ease, x / (a.dur ?? 1));
        const tgt = a.type === 'move' ? st.offset : st.rot;
        for (let i = 0; i < 3; i++) tgt[i] += a.by[i] * k;
        break;
      }
      case 'oscillate': {
        if (x <= 0 || t > out + 0.4) break;
        const env = clamp01(x / 0.3) * clamp01((out - t + 0.4) / 0.4);
        const w = Math.sin(2 * Math.PI * (a.rate ?? 1.5) * x) * env;
        const i = axisIndex(a.axis ?? 'y');
        if (a.degrees) st.rot[i] += a.degrees * w;
        else st.offset[i] += (a.amount ?? 0.03) * w;
        break;
      }
      case 'press': {
        const d = a.dur ?? 0.6;
        if (x <= 0 || x >= d) break;
        const u = x / d;
        const k = u < 0.35 ? EASE.standard(u / 0.35) : 1 - EASE.sine((u - 0.35) / 0.65);
        st.offset[axisIndex(a.axis ?? 'y')] -= (a.depth ?? 0.03) * k;
        break;
      }
      case 'squash': {
        if (x <= 0 || t > out) break;
        const i = axisIndex(a.axis ?? 'y');
        st.scale[i] *= 1 - (a.amount ?? 0.3) * (0.5 - 0.5 * Math.cos(2 * Math.PI * (a.rate ?? 1.5) * x));
        break;
      }
      case 'open':
      case 'close': {
        const k = ez(a.ease, x / (a.dur ?? 1.2), 'standard');
        const target = a.type === 'open' ? 1 : 0;
        if (x > 0) st.open = st.open + (target - st.open) * k;
        break;
      }
      case 'glow': {
        if (x <= 0 || t > out + 0.4) break;
        const env = clamp01(x / 0.35) * clamp01((out - t + 0.4) / 0.4);
        const p = a.pulse ? 0.65 + 0.35 * Math.sin(2 * Math.PI * a.pulse * x) : 1;
        const lv = (a.level ?? 1.2) * env * p;
        if (lv > st.glow) {
          st.glow = lv;
          st.glowColor = a.color;
        }
        break;
      }
      case 'frost':
        st.frost = Math.max(st.frost, ez(a.ease ?? 'sine', x / (a.dur ?? 4)));
        break;
      case 'explode': {
        const c = a.center ?? [0, 1, 0];
        const p = part.pos ?? [0, 0, 0];
        const v = new THREE.Vector3(p[0] - c[0], p[1] - c[1], p[2] - c[2]);
        if (v.lengthSq() < 1e-6) v.set(0, 1, 0);
        v.normalize().multiplyScalar((a.amount ?? 0.4) * ez(a.ease, x / (a.dur ?? 1.2)));
        st.offset[0] += v.x;
        st.offset[1] += v.y;
        st.offset[2] += v.z;
        break;
      }
      case 'appear':
      case 'disappear': {
        if (x <= 0) break;
        const k = ez(a.ease ?? (a.type === 'appear' ? 'overshoot' : 'accel'), x / (a.dur ?? 0.5));
        st.vis = a.type === 'appear' ? k : 1 - k;
        if (a.style === 'rise' && a.type === 'appear') st.offset[1] -= (1 - clamp01(k)) * 0.25;
        break;
      }
      default:
        break;
    }
  }
  return st;
};

/** Local matrix of a part (relative to its parent) at time t. */
export const localMatrix = (part: Part, st: PartState) => {
  const p = part.pos ?? [0, 0, 0];
  const r = part.rot ?? [0, 0, 0];
  const sc = part.scale ?? 1;
  const vis = Math.max(1e-4, st.vis);
  const T = new THREE.Matrix4().makeTranslation(p[0] + st.offset[0], p[1] + st.offset[1], p[2] + st.offset[2]);
  const Rb = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(r[0] * D2R, r[1] * D2R, r[2] * D2R, 'XYZ'));
  const Ra = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(st.rot[0] * D2R, st.rot[1] * D2R, st.rot[2] * D2R, 'XYZ'));
  const S = new THREE.Matrix4().makeScale(sc * st.scale[0] * vis, sc * st.scale[1] * vis, sc * st.scale[2] * vis);
  return T.multiply(Rb).multiply(Ra).multiply(S);
};

export const worldMatrix = (s: MachineScene, byId: Record<string, Part>, id: string, t: number): THREE.Matrix4 => {
  const part = byId[id];
  if (!part) throw new Error(`unknown part "${id}"`);
  const m = localMatrix(part, evalPart(s, part, t));
  if (part.parent) return worldMatrix(s, byId, part.parent, t).multiply(m);
  return m;
};

export const worldPoint = (s: MachineScene, byId: Record<string, Part>, id: string, t: number, offset: V3 = [0, 0, 0]) =>
  new THREE.Vector3(...offset).applyMatrix4(worldMatrix(s, byId, id, t));

// ---------- section planes ----------
export type SectionPlane = {parts: Set<string>; normal: THREE.Vector3; constant: number; cap: string; active: boolean};

const descendants = (s: MachineScene, ids: string[]) => {
  const set = new Set(ids);
  let grew = true;
  while (grew) {
    grew = false;
    for (const p of s.parts) if (p.parent && set.has(p.parent) && !set.has(p.id)) (set.add(p.id), (grew = true));
  }
  return set;
};

export const sectionPlanes = (s: MachineScene, t: number): SectionPlane[] =>
  (s.anims ?? [])
    .filter((a): a is Extract<Anim, {type: 'section'}> => a.type === 'section')
    .map((a) => {
      const i = axisIndex(a.axis ?? 'z');
      const sign = (a.side ?? '+') === '+' ? 1 : -1;
      const x = t - a.at;
      const from = a.from ?? 1.5 * sign;
      const to = a.to ?? 0;
      let k = ez(a.ease ?? 'standard', x / (a.dur ?? 1.6));
      if (a.out != null && t > a.out) k = 1 - ez('standard', (t - a.out) / (a.dur ?? 1.6));
      const pos = from + (to - from) * k;
      const n = new THREE.Vector3();
      n.setComponent(i, -sign); // keep points with sign*coord < pos; clip the `side` half
      return {parts: descendants(s, a.parts), normal: n, constant: sign * pos, cap: a.cap ?? '#e8603c', active: x > 0 || a.at <= 0};
    });

// ---------- camera ----------
export type CamPose = {pos: THREE.Vector3; target: THREE.Vector3; fov: number; roll: number};

const lookPoint = (s: MachineScene, byId: Record<string, Part>, look: V3 | string, t: number) =>
  typeof look === 'string' ? worldPoint(s, byId, look, t) : new THREE.Vector3(...look);

type Sph = {target: THREE.Vector3; dist: number; yaw: number; pitch: number; fov: number};

const toSph = (s: MachineScene, byId: Record<string, Part>, c: CamSpec, t: number, base?: Sph): Sph => {
  const target = c.look != null ? lookPoint(s, byId, c.look, t) : base!.target.clone();
  if (c.pos) {
    const d = new THREE.Vector3(...c.pos).sub(target);
    const dist = Math.max(0.05, d.length());
    return {target, dist, yaw: Math.atan2(d.x, d.z) / D2R, pitch: Math.asin(THREE.MathUtils.clamp(d.y / dist, -1, 1)) / D2R, fov: c.fov ?? base?.fov ?? 38};
  }
  return {target, dist: c.dist ?? base?.dist ?? 3, yaw: c.yaw ?? base?.yaw ?? 0, pitch: c.pitch ?? base?.pitch ?? 12, fov: c.fov ?? base?.fov ?? 38};
};

const fromSph = (p: Sph) => {
  const cp = Math.cos(p.pitch * D2R);
  return new THREE.Vector3(p.target.x + p.dist * cp * Math.sin(p.yaw * D2R), p.target.y + p.dist * Math.sin(p.pitch * D2R), p.target.z + p.dist * cp * Math.cos(p.yaw * D2R));
};

const shotEnds = (s: MachineScene, byId: Record<string, Part>, shot: Shot, t0: number): [Sph, Sph] => {
  const c = shot.cam;
  const a = toSph(s, byId, c, t0);
  const b: Sph = {...a, target: a.target.clone()};
  const move = c.move ?? 'push';
  const amt = c.amount;
  switch (move) {
    case 'push':
      b.dist = a.dist * (1 - (amt ?? 0.28));
      break;
    case 'pull':
      b.dist = a.dist * (1 + (amt ?? 0.35));
      break;
    case 'orbit':
      b.yaw = a.yaw + (amt ?? 30);
      break;
    case 'crane':
      b.pitch = THREE.MathUtils.clamp(a.pitch + (amt ?? 18), -80, 85);
      break;
    case 'rise': {
      const dy = amt ?? 0.4;
      b.target.y += dy * 0.6;
      const pa = fromSph(a);
      pa.y += dy;
      return [a, toSph(s, byId, {look: [b.target.x, b.target.y, b.target.z], pos: [pa.x, pa.y, pa.z], fov: a.fov}, t0)];
    }
    case 'truck': {
      const right = new THREE.Vector3(Math.cos(a.yaw * D2R), 0, -Math.sin(a.yaw * D2R)).multiplyScalar(amt ?? 0.5);
      b.target.add(right);
      break;
    }
    case 'to':
      return [a, c.to ? toSph(s, byId, c.to, t0, a) : b];
    default:
      break;
  }
  return [a, b];
};

// linear on purpose: an orbit of +200 degrees really travels 200 degrees
const lerpAngle = (a: number, b: number, k: number) => a + (b - a) * k;

export const cameraAt = (s: MachineScene, byId: Record<string, Part>, tl: Timeline, t: number): CamPose => {
  const i = shotAt(tl, t);
  const shot = s.shots[i];
  const t0 = tl.starts[i];
  const u = clamp01((t - t0) / shot.duration);
  const [a, b] = shotEnds(s, byId, shot, t0);
  const k = EASE[shot.cam.ease ?? 'smooth'](u);
  const lt = Math.max(0, t - t0);
  // punch: start further out and snap in fast (decelerating), so a cut lands on strong motion
  const pd = shot.cam.punchDur ?? 0.55;
  const punch = (shot.cam.punch ?? 0) * (1 - EASE.decel(clamp01(lt / pd)));
  const sph: Sph = {
    target: a.target.clone().lerp(b.target, k),
    dist: a.dist * Math.pow(b.dist / a.dist, k) * (1 + punch), // log-space dolly
    yaw: lerpAngle(a.yaw, b.yaw, k) + (shot.cam.spin ?? 0) * lt,
    pitch: a.pitch + (b.pitch - a.pitch) * k,
    fov: a.fov + (b.fov - a.fov) * k,
  };
  const pos = fromSph(sph);
  // seeded hand-held drift: a few incommensurate sines, scaled by distance
  const dr = shot.cam.drift ?? 1;
  const sd = strSeed(shot.id);
  const amp = 0.006 * dr * Math.max(0.4, sph.dist);
  const n = (k2: number, f: number) => Math.sin(t * f + sd * 0.37 + k2) * 0.6 + Math.sin(t * f * 2.31 + sd * 0.11 + k2 * 3.1) * 0.4;
  pos.add(new THREE.Vector3(n(0, 0.9), n(1.7, 0.7), n(3.3, 0.8)).multiplyScalar(amp));
  const target = sph.target.clone().add(new THREE.Vector3(n(5.1, 0.6), n(6.2, 0.75), 0).multiplyScalar(amp * 0.4));
  return {pos, target, fov: sph.fov, roll: 0.35 * dr * n(8.8, 0.5)};
};

/** A three.js camera set to a pose; shared by the renderer and the overlay. */
export const applyPose = (cam: THREE.PerspectiveCamera, p: CamPose) => {
  cam.fov = p.fov;
  cam.aspect = W / H;
  cam.near = 0.02;
  cam.far = 400;
  cam.position.copy(p.pos);
  cam.up.set(0, 1, 0);
  cam.lookAt(p.target);
  cam.rotateZ(p.roll * D2R);
  cam.updateProjectionMatrix();
  cam.updateMatrixWorld(true);
  return cam;
};

export const projectToScreen = (cam: THREE.PerspectiveCamera, v: THREE.Vector3) => {
  const q = v.clone().project(cam);
  const inFront = v.clone().applyMatrix4(cam.matrixWorldInverse).z < 0;
  return {x: (q.x * 0.5 + 0.5) * W, y: (-q.y * 0.5 + 0.5) * H, visible: inFront && Math.abs(q.x) < 1.05 && Math.abs(q.y) < 1.05};
};
