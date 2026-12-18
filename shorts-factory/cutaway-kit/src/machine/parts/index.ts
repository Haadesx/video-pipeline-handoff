// Procedural parts library. Each builder returns a Group centred on the part's
// bounding box (tube/path: in the frame of their points), plus optional
// internal mechanics (update), a curve for flows, and a lamp light.
import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import type {MaterialName, Part, PartType, V3} from '../types';
import type {PartState} from '../eval';
import {makeMaterial} from '../materials';
import {Helix, XfCurve, axisMatrix, lathe, orient, roundedCylinder, roundedPath, sleeve, tubeAlong} from './geometry';

export type Built = {
  root: THREE.Group;
  curve?: THREE.Curve<THREE.Vector3>; // in the part's local frame
  update?: (st: PartState, t: number) => void;
  lamp?: THREE.PointLight;
  solid?: boolean; // camera should not be inside it (validator hint)
};

export const DEFAULT_MATERIAL: Record<PartType, MaterialName> = {
  box: 'painted_metal',
  cabinet: 'enamel',
  cylinder: 'brushed_steel',
  can: 'painted_metal',
  tube: 'copper',
  path: 'glow_cold',
  coil: 'copper',
  condenser: 'painted_metal',
  fan: 'black_plastic',
  propeller: 'wood',
  gear: 'brushed_steel',
  piston: 'brushed_steel',
  compressor: 'painted_metal',
  rod: 'chrome',
  spring: 'chrome',
  glass: 'glass',
  door: 'enamel',
  shelf: 'glass',
  bottle: 'glass',
  carton: 'white_plastic',
  apple: 'food',
  fins: 'brushed_steel',
  valve: 'brass',
  arrow: 'glow_cold',
  lamp: 'glow_white',
  figure: 'white_plastic',
};

const DEFAULT_TINT: Partial<Record<PartType, string>> = {
  condenser: '#2a2c30',
  compressor: '#1e2023',
  bottle: '#7fc79a',
  figure: '#d8d2c8',
};

type Ctx = {part: Part; mat: (name?: MaterialName, color?: string) => THREE.Material};

const mesh = (g: THREE.BufferGeometry, m: THREE.Material, pos?: V3, rot?: V3) => {
  const o = new THREE.Mesh(g, m);
  o.castShadow = true;
  o.receiveShadow = true;
  if (pos) o.position.set(...pos);
  if (rot) o.rotation.set(...rot);
  return o;
};

const rbox = (w: number, h: number, d: number, bevel?: number) => {
  const b = Math.max(0.001, Math.min(bevel ?? 0.02, w * 0.45, h * 0.45, d * 0.45));
  return new RoundedBoxGeometry(w, h, d, 3, b);
};

const size3 = (p: Part, def: V3): V3 => (p.size ? [p.size[0] ?? def[0], p.size[1] ?? def[1], p.size[2] ?? def[2]] : def);

// ---------------------------------------------------------------- builders
type Builder = (c: Ctx) => Built;

const box: Builder = ({part, mat}) => {
  const [w, h, d] = size3(part, [0.4, 0.4, 0.4]);
  const g = new THREE.Group();
  g.add(mesh(rbox(w, h, d, part.bevel), mat()));
  return {root: g, solid: true};
};

const cabinet: Builder = ({part, mat}) => {
  const [w, h, d] = size3(part, [0.8, 1.8, 0.7]);
  const t = part.wall ?? 0.05;
  const m = mat();
  const g = new THREE.Group();
  const b = Math.min(0.025, t * 0.45);
  g.add(mesh(rbox(w, h, t, b), m, [0, 0, -d / 2 + t / 2])); // back
  g.add(mesh(rbox(t, h, d, b), m, [-w / 2 + t / 2, 0, 0]));
  g.add(mesh(rbox(t, h, d, b), m, [w / 2 - t / 2, 0, 0]));
  g.add(mesh(rbox(w, t, d, b), m, [0, h / 2 - t / 2, 0]));
  g.add(mesh(rbox(w, t, d, b), m, [0, -h / 2 + t / 2, 0]));
  // dark rubber feet
  const feet = mat('rubber');
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) g.add(mesh(roundedCylinder(0.025, 0.03, 0.006, 16), feet, [sx * (w / 2 - 0.06), -h / 2 - 0.012, sz * (d / 2 - 0.06)]));
  return {root: g};
};

const cylinder: Builder = ({part, mat}) => {
  const r = part.radius ?? (part.size ? part.size[0] / 2 : 0.1);
  const h = part.height ?? part.length ?? (part.size ? part.size[1] : 0.3);
  const g = new THREE.Group();
  g.add(mesh(orient(roundedCylinder(r, h, part.bevel ?? Math.min(r, h) * 0.12, 48), part.axis), mat()));
  return {root: g, solid: true};
};

const can: Builder = ({part, mat}) => {
  const r = part.radius ?? (part.size ? part.size[0] / 2 : 0.04);
  const h = part.height ?? (part.size ? part.size[1] : 0.12);
  const rim = r * 0.06;
  const pts: [number, number][] = [
    [0, -h / 2],
    [r * 0.88, -h / 2],
    [r * 0.97, -h / 2 + rim * 0.5],
    [r, -h / 2 + rim * 1.6],
    [r, h / 2 - rim * 1.6],
    [r * 0.97, h / 2 - rim * 0.5],
    [r * 0.88, h / 2],
    [0, h / 2],
  ];
  const g = new THREE.Group();
  g.add(mesh(orient(lathe(pts, 44), part.axis), mat()));
  return {root: g, solid: true};
};

const tube: Builder = ({part, mat}) => {
  const pts = part.points ?? [
    [0, 0, 0],
    [0.5, 0, 0],
  ];
  const curve = roundedPath(pts, part.bend ?? 0.05);
  const r = part.radius ?? 0.012;
  const g = new THREE.Group();
  g.add(mesh(tubeAlong(curve, r), mat()));
  // end caps (little flared fittings)
  const fit = mat('brass');
  for (const u of [0, 1]) {
    const p = curve.getPointAt(u);
    const tan = curve.getTangentAt(u);
    const f = mesh(roundedCylinder(r * 1.45, r * 3, r * 0.4, 16), fit);
    f.position.copy(p);
    f.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tan);
    g.add(f);
  }
  return {root: g, curve};
};

const path: Builder = ({part}) => {
  const pts = part.points ?? [
    [0, 0, 0],
    [0.5, 0, 0],
  ];
  return {root: new THREE.Group(), curve: roundedPath(pts, part.bend ?? 0.08)};
};

const coil: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.06;
  const len = part.length ?? part.height ?? 0.25;
  const turns = part.turns ?? 8;
  const curve = new XfCurve(new Helix(r, len, turns), axisMatrix(part.axis));
  const g = new THREE.Group();
  g.add(mesh(new THREE.TubeGeometry(curve, Math.round(turns * 36), part.wire ?? 0.008, 10, false), mat()));
  return {root: g, curve};
};

const condenser: Builder = ({part, mat}) => {
  const [w, h] = size3(part, [0.6, 1.2, 0.05]);
  const rows = Math.max(2, part.rows ?? 12);
  const r = part.radius ?? 0.007;
  const pitch = h / (rows - 1);
  const pts: V3[] = [];
  for (let i = 0; i < rows; i++) {
    const y = -h / 2 + i * pitch;
    const L = i % 2 === 0 ? -w / 2 : w / 2;
    pts.push([L, y, 0], [-L, y, 0]);
  }
  const curve = roundedPath(pts, pitch / 2);
  const g = new THREE.Group();
  g.add(mesh(tubeAlong(curve, r, 60, 10), mat()));
  // vertical wire rods on both faces; wire 0 leaves them off (an evaporator coil)
  if (part.wire === 0) return {root: g, curve};
  const rods: THREE.BufferGeometry[] = [];
  const n = Math.max(4, Math.round(w / 0.035));
  for (let i = 0; i < n; i++) {
    const x = -w / 2 + 0.03 + ((w - 0.06) * i) / (n - 1);
    for (const z of [r * 1.6, -r * 1.6]) {
      const c = new THREE.CylinderGeometry(r * 0.32, r * 0.32, h + pitch * 0.4, 6);
      c.translate(x, 0, z);
      rods.push(c);
    }
  }
  g.add(mesh(mergeGeometries(rods), mat('painted_metal', '#3a3d42')));
  return {root: g, curve};
};

const bladeGeo = (len: number, width: number, thick: number, pitchDeg: number, root: number) => {
  const s = new THREE.Shape();
  s.moveTo(-width * 0.25, root);
  s.quadraticCurveTo(-width * 0.62, root + len * 0.45, -width * 0.35, root + len);
  s.quadraticCurveTo(0, root + len * 1.05, width * 0.45, root + len * 0.9);
  s.quadraticCurveTo(width * 0.55, root + len * 0.4, width * 0.25, root);
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, {depth: thick, bevelEnabled: true, bevelThickness: thick * 0.4, bevelSize: thick * 0.6, bevelSegments: 2, curveSegments: 10});
  g.translate(0, 0, -thick / 2);
  g.rotateY((pitchDeg * Math.PI) / 180); // blade pitch about its own radial axis
  return g;
};

const fan: Builder = ({part, mat}) => {
  const R = part.radius ?? 0.12;
  const n = part.blades ?? 5;
  const g = new THREE.Group();
  const m = mat();
  const hubR = R * 0.22;
  g.add(mesh(orient(roundedCylinder(hubR, R * 0.22, R * 0.06, 32), 'z'), m));
  const bl: THREE.BufferGeometry[] = [];
  for (let i = 0; i < n; i++) {
    const b = bladeGeo(R - hubR * 0.9, R * 0.55, R * 0.025, 28, hubR * 0.8);
    b.rotateZ((i / n) * Math.PI * 2);
    bl.push(b);
  }
  g.add(mesh(mergeGeometries(bl), m));
  return {root: g};
};

const propeller: Builder = ({part, mat}) => {
  const R = part.radius ?? 0.6;
  const g = new THREE.Group();
  const m = mat();
  const bl: THREE.BufferGeometry[] = [];
  for (let i = 0; i < (part.blades ?? 2); i++) {
    const b = bladeGeo(R * 0.92, R * 0.16, R * 0.03, 18, R * 0.06);
    b.rotateZ((i / (part.blades ?? 2)) * Math.PI * 2);
    bl.push(b);
  }
  g.add(mesh(mergeGeometries(bl), m));
  g.add(mesh(orient(roundedCylinder(R * 0.1, R * 0.12, R * 0.03, 24), 'z'), mat('brushed_steel')));
  return {root: g};
};

const gear: Builder = ({part, mat}) => {
  const R = part.radius ?? 0.1;
  const n = part.teeth ?? 18;
  const th = part.thickness ?? R * 0.25;
  const depth = Math.min(R * 0.18, ((2 * Math.PI * R) / n) * 0.55);
  const s = new THREE.Shape();
  for (let i = 0; i < n; i++) {
    const a0 = (i / n) * Math.PI * 2;
    const da = (Math.PI * 2) / n;
    const pts: [number, number][] = [
      [R - depth, a0],
      [R, a0 + da * 0.18],
      [R, a0 + da * 0.45],
      [R - depth, a0 + da * 0.63],
    ];
    pts.forEach(([rr, a], k) => (i === 0 && k === 0 ? s.moveTo(rr * Math.cos(a), rr * Math.sin(a)) : s.lineTo(rr * Math.cos(a), rr * Math.sin(a))));
  }
  s.closePath();
  const hole = new THREE.Path();
  hole.absarc(0, 0, R * 0.18, 0, Math.PI * 2, true);
  s.holes.push(hole);
  const geo = new THREE.ExtrudeGeometry(s, {depth: th, bevelEnabled: true, bevelThickness: th * 0.12, bevelSize: th * 0.12, bevelSegments: 2, curveSegments: 6});
  geo.translate(0, 0, -th / 2);
  const g = new THREE.Group();
  g.add(mesh(geo, mat()));
  return {root: g, solid: true};
};

/** piston + rod + crank, vertical; driven by st.phase */
const crankTrain = (R: number, S: number, mat: Ctx['mat'], bodyMat?: THREE.Material) => {
  const cr = S / 2;
  const Lr = S * 2.1;
  const headH = R * 1.1;
  const g = new THREE.Group();
  const sleeveH = S + headH + R * 0.6;
  // crank centre at y=0; piston crown max height = cr + Lr + headH/2
  const topY = cr + Lr + headH / 2;
  const sl = mesh(sleeve(R * 1.03, R * 1.32, sleeveH, 40), bodyMat ?? mat());
  sl.position.y = topY - sleeveH / 2 + headH * 0.35;
  g.add(sl);
  const head = mesh(roundedCylinder(R, headH, R * 0.12, 40), mat('chrome'));
  // piston rings
  const ringM = mat('black_plastic');
  for (const k of [0.22, 0.36]) {
    const ring = mesh(new THREE.TorusGeometry(R * 0.995, R * 0.03, 6, 40), ringM);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = headH / 2 - headH * k;
    head.add(ring);
  }
  g.add(head);
  const rod = mesh(new RoundedBoxGeometry(R * 0.28, Lr, R * 0.22, 2, R * 0.06), mat('brushed_steel'));
  g.add(rod);
  const crank = new THREE.Group();
  crank.add(mesh(orient(roundedCylinder(cr * 1.55, R * 0.3, R * 0.05, 36), 'z'), mat('painted_metal', '#4a4f57')));
  const pin = mesh(orient(roundedCylinder(R * 0.13, R * 0.5, R * 0.03, 16), 'z'), mat('chrome'));
  pin.position.set(0, cr, R * 0.12);
  crank.add(pin);
  g.add(crank);
  const update = (phase: number) => {
    const px = cr * Math.sin(phase);
    const py = cr * Math.cos(phase);
    const yp = py + Math.sqrt(Lr * Lr - px * px);
    head.position.set(0, yp + headH / 2 - R * 0.2, 0);
    rod.position.set(px / 2, (py + yp) / 2, R * 0.12);
    rod.rotation.z = Math.atan2(px, yp - py); // rod +Y -> from pin to wrist pin
    crank.rotation.z = -phase;
  };
  update(0);
  return {g, update, top: topY + headH * 0.35 + R * 0.3, bottom: -cr * 1.55};
};

const piston: Builder = ({part, mat}) => {
  const R = part.radius ?? 0.05;
  const S = part.stroke ?? R * 1.6;
  const tr = crankTrain(R, S, mat);
  const root = new THREE.Group();
  tr.g.position.y = -(tr.top + tr.bottom) / 2;
  root.add(tr.g);
  return {root, update: (st) => tr.update(st.phase)};
};

const compressor: Builder = ({part, mat}) => {
  const R = part.radius ?? 0.12;
  const h = part.height ?? R * 2.1;
  const t = R * 0.05;
  const half = h / 2;
  // capsule-ish dome profile, thick wall: outer down, inner back up
  const outer: [number, number][] = [];
  const inner: [number, number][] = [];
  const cap = R * 0.55;
  const steps = 10;
  for (let i = 0; i <= steps; i++) {
    const a = (Math.PI / 2) * (i / steps);
    outer.push([R * Math.sin(a), half - cap + cap * Math.cos(a)]);
  }
  for (let i = steps; i >= 0; i--) {
    const a = (Math.PI / 2) * (i / steps);
    outer.push([R * Math.sin(a), -half + cap - cap * Math.cos(a)]);
  }
  for (const [x, y] of outer.slice().reverse()) inner.push([Math.max(0.0005, x - t), y > 0 ? y - t : y + t]);
  // lathe faces point outward when the profile climbs: outer wall bottom->top, inner wall top->bottom
  const prof = ([...outer, ...inner, outer[0]] as [number, number][]).reverse();
  const shell = mesh(lathe(prof, 48), mat());
  const root = new THREE.Group();
  root.add(shell);
  // inside: motor stator + copper windings (lower), crank train (upper)
  const stator = mesh(sleeve(R * 0.42, R * 0.78, h * 0.28, 40), mat('brushed_steel'));
  stator.position.y = -h * 0.2;
  root.add(stator);
  const wind = mat('copper');
  for (const y of [-h * 0.34, -h * 0.06]) {
    const tor = mesh(new THREE.TorusGeometry(R * 0.6, R * 0.13, 12, 40), wind);
    tor.rotation.x = Math.PI / 2;
    tor.position.y = y;
    root.add(tor);
  }
  const rotor = mesh(roundedCylinder(R * 0.38, h * 0.3, R * 0.04, 32), mat('painted_metal', '#5d636c'));
  rotor.position.y = -h * 0.2;
  root.add(rotor);
  const tr = crankTrain(R * 0.28, R * 0.42, mat, mat('brushed_steel'));
  tr.g.position.y = h * 0.02;
  tr.g.scale.setScalar(Math.min(1, (h * 0.42) / (tr.top - tr.bottom)));
  root.add(tr.g);
  // mounting feet
  const foot = mat('rubber');
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * Math.PI * 2 + 0.5;
    root.add(mesh(roundedCylinder(R * 0.16, R * 0.18, R * 0.04, 16), foot, [Math.cos(a) * R * 0.75, -half - R * 0.02, Math.sin(a) * R * 0.75]));
  }
  // service stubs on top
  const stub = mat('copper');
  for (const [x, z] of [
    [R * 0.35, 0],
    [-R * 0.3, R * 0.15],
  ])
    root.add(mesh(roundedCylinder(R * 0.06, R * 0.5, R * 0.01, 12), stub, [x, half - R * 0.05, z]));
  return {
    root,
    update: (st) => {
      tr.update(st.phase);
      rotor.rotation.y = st.phase * 1.0;
    },
  };
};

const rod: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.012;
  const L = part.length ?? 0.4;
  const g = new THREE.Group();
  g.add(mesh(orient(roundedCylinder(r, L, r * 0.4, 24), part.axis ?? 'x'), mat()));
  // eyelets at both ends (linkage look)
  const eye = mat('brushed_steel');
  for (const s of [-1, 1]) {
    const e = mesh(new THREE.TorusGeometry(r * 1.6, r * 0.55, 8, 20), eye);
    const p = new THREE.Vector3(0, (s * L) / 2, 0).applyMatrix4(axisMatrix(part.axis ?? 'x'));
    e.position.copy(p);
    g.add(e);
  }
  return {root: g, solid: true};
};

const spring: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.03;
  const len = part.length ?? 0.15;
  const turns = part.turns ?? 9;
  const curve = new XfCurve(new Helix(r, len, turns), axisMatrix(part.axis));
  const g = new THREE.Group();
  g.add(mesh(new THREE.TubeGeometry(curve, Math.round(turns * 32), part.wire ?? r * 0.13, 8, false), mat()));
  return {root: g, curve};
};

const glass: Builder = ({part, mat}) => {
  const [w, h, t] = size3(part, [0.6, 0.4, 0.008]);
  const g = new THREE.Group();
  const gm = mesh(rbox(w, h, t, t * 0.45), mat());
  gm.castShadow = false;
  g.add(gm);
  return {root: g};
};

const door: Builder = ({part, mat}) => {
  const [w, h, t] = size3(part, [0.8, 1.2, 0.07]);
  const left = (part.hinge ?? 'left') === 'left';
  const swing = ((part.swing ?? 105) * Math.PI) / 180;
  const root = new THREE.Group();
  const pivot = new THREE.Group();
  pivot.position.set(left ? -w / 2 : w / 2, 0, 0);
  root.add(pivot);
  const leaf = new THREE.Group();
  leaf.position.set(left ? w / 2 : -w / 2, 0, 0);
  pivot.add(leaf);
  leaf.add(mesh(rbox(w, h, t, Math.min(0.03, t * 0.4)), mat()));
  // gasket on the inner face
  const gas = mat('rubber', '#d8dbdf');
  const gt = 0.018;
  leaf.add(mesh(rbox(w - 0.02, gt, 0.02, 0.006), gas, [0, h / 2 - 0.02, -t / 2 - 0.008]));
  leaf.add(mesh(rbox(w - 0.02, gt, 0.02, 0.006), gas, [0, -h / 2 + 0.02, -t / 2 - 0.008]));
  leaf.add(mesh(rbox(gt, h - 0.04, 0.02, 0.006), gas, [w / 2 - 0.02, 0, -t / 2 - 0.008]));
  leaf.add(mesh(rbox(gt, h - 0.04, 0.02, 0.006), gas, [-w / 2 + 0.02, 0, -t / 2 - 0.008]));
  if (part.handle !== false) {
    const hx = left ? w / 2 - 0.06 : -w / 2 + 0.06;
    const hm = mat('chrome');
    const hl = Math.min(0.45, h * 0.4);
    leaf.add(mesh(roundedCylinder(0.012, hl, 0.004, 16), hm, [hx, 0, t / 2 + 0.035]));
    for (const s of [-1, 1]) leaf.add(mesh(rbox(0.02, 0.02, 0.04, 0.006), hm, [hx, (s * hl) / 2.4, t / 2 + 0.018]));
  }
  const bins = part.bins ?? 0;
  const binM = mat('white_plastic', '#e9f2f6');
  for (let i = 0; i < bins; i++) {
    const y = -h / 2 + (h * (i + 0.7)) / (bins + 0.4);
    const b = new THREE.Group();
    b.position.set(0, y, -t / 2 - 0.06);
    b.add(mesh(rbox(w * 0.8, 0.012, 0.1, 0.004), binM, [0, -0.04, 0]));
    b.add(mesh(rbox(w * 0.8, 0.08, 0.008, 0.003), binM, [0, 0, -0.05]));
    leaf.add(b);
  }
  return {
    root,
    update: (st) => {
      pivot.rotation.y = (left ? -1 : 1) * swing * st.open;
    },
  };
};

const shelf: Builder = ({part, mat}) => {
  const [w, , d] = size3(part, [0.7, 0.01, 0.55]);
  const t = part.thickness ?? 0.008;
  const g = new THREE.Group();
  const s = mesh(rbox(w, t, d, t * 0.45), mat());
  s.castShadow = false;
  g.add(s);
  g.add(mesh(rbox(w, t * 3, 0.012, 0.004), mat('white_plastic', '#e6e9ec'), [0, 0, d / 2 - 0.006]));
  return {root: g};
};

const bottle: Builder = ({part, mat}) => {
  const r = part.radius ?? (part.size ? part.size[0] / 2 : 0.035);
  const h = part.height ?? (part.size ? part.size[1] : 0.26);
  const neck = r * 0.36;
  const pts: [number, number][] = [
    [0, -h / 2],
    [r * 0.9, -h / 2],
    [r, -h / 2 + r * 0.15],
    [r, h * 0.12],
    [r * 0.92, h * 0.2],
    [neck * 1.1, h * 0.36],
    [neck, h * 0.42],
    [neck, h / 2 - r * 0.25],
    [0, h / 2 - r * 0.25],
  ];
  const g = new THREE.Group();
  const body = mesh(lathe(pts, 36), mat());
  g.add(body);
  g.add(mesh(roundedCylinder(neck * 1.25, r * 0.3, r * 0.05, 20), mat('painted_metal', '#d33a2c'), [0, h / 2 - r * 0.12, 0]));
  // liquid inside
  g.add(mesh(lathe(pts.map(([x, y]) => [x * 0.9, Math.min(y, h * 0.1)] as [number, number]), 28), mat('food', part.color ? '#ffffff' : '#f2b13a')));
  return {root: g};
};

const carton: Builder = ({part, mat}) => {
  const [w, h, d] = size3(part, [0.07, 0.2, 0.07]);
  const g = new THREE.Group();
  const bodyH = h * 0.82;
  g.add(mesh(rbox(w, bodyH, d, 0.004), mat(), [0, -h / 2 + bodyH / 2, 0]));
  const roof = new THREE.Shape();
  roof.moveTo(-w / 2, 0);
  roof.lineTo(0, h - bodyH);
  roof.lineTo(w / 2, 0);
  roof.closePath();
  const rg = new THREE.ExtrudeGeometry(roof, {depth: d * 0.98, bevelEnabled: false});
  rg.translate(0, -h / 2 + bodyH, -d * 0.49);
  g.add(mesh(rg, mat()));
  // coloured label band
  g.add(mesh(rbox(w * 1.01, bodyH * 0.45, d * 1.01, 0.003), mat('white_plastic', '#3f7fd6'), [0, -h / 2 + bodyH * 0.45, 0]));
  return {root: g, solid: true};
};

const apple: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.045;
  const pts: [number, number][] = [];
  for (let i = 0; i <= 24; i++) {
    const a = -Math.PI / 2 + (Math.PI * i) / 24;
    const dip = 1 - 0.18 * Math.pow(Math.max(0, Math.sin(a)), 8) - 0.1 * Math.pow(Math.max(0, -Math.sin(a)), 8);
    pts.push([r * Math.cos(a) * (1 + 0.04 * Math.sin(a)), r * 0.92 * Math.sin(a) * dip]);
  }
  pts[0][0] = 0;
  pts[24][0] = 0;
  const g = new THREE.Group();
  g.add(mesh(lathe(pts, 36), mat()));
  g.add(mesh(new THREE.CylinderGeometry(r * 0.04, r * 0.05, r * 0.4, 6), mat('wood', '#5a3a1e'), [r * 0.03, r * 0.95, 0], [0, 0, -0.25]));
  return {root: g, solid: true};
};

const fins: Builder = ({part, mat}) => {
  const [w, h, d] = size3(part, [0.2, 0.08, 0.15]);
  const n = part.count ?? 12;
  const base = h * 0.18;
  const ft = Math.min(0.004, (w / n) * 0.35);
  const geos: THREE.BufferGeometry[] = [rbox(w, base, d, base * 0.3)];
  geos[0].translate(0, -h / 2 + base / 2, 0);
  for (let i = 0; i < n; i++) {
    const fg = rbox(ft, h - base, d, ft * 0.45);
    fg.translate(-w / 2 + ft / 2 + ((w - ft) * i) / (n - 1), -h / 2 + base + (h - base) / 2, 0);
    geos.push(fg);
  }
  const g = new THREE.Group();
  g.add(mesh(mergeGeometries(geos), mat()));
  return {root: g, solid: true};
};

const valve: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.03;
  const g = new THREE.Group();
  const m = mat();
  g.add(mesh(orient(roundedCylinder(r, r * 3.2, r * 0.15, 24), part.axis ?? 'x'), m));
  const hex = mesh(new THREE.CylinderGeometry(r * 1.3, r * 1.3, r * 0.9, 6), m);
  g.add(hex);
  g.add(mesh(roundedCylinder(r * 0.7, r * 1.4, r * 0.15, 20), m, [0, r * 1.1, 0]));
  g.add(mesh(roundedCylinder(r * 0.85, r * 0.35, r * 0.1, 20), mat('painted_metal', '#2f6fd0'), [0, r * 1.9, 0]));
  return {root: g, solid: true};
};

const arrow: Builder = ({part, mat}) => {
  const L = part.length ?? 0.3;
  const r = part.radius ?? 0.025;
  const head = Math.min(L * 0.4, r * 4);
  const g = new THREE.Group();
  const m = mat();
  const sh = mesh(orient(roundedCylinder(r, L - head, r * 0.3, 16), 'x'), m, [-head / 2, 0, 0]);
  const cone = mesh(new THREE.ConeGeometry(r * 2.3, head, 20), m, [L / 2 - head / 2, 0, 0], [0, 0, -Math.PI / 2]);
  sh.castShadow = cone.castShadow = false;
  g.add(sh, cone);
  return {root: g};
};

const lamp: Builder = ({part, mat}) => {
  const r = part.radius ?? 0.03;
  const g = new THREE.Group();
  const bulb = mesh(new THREE.SphereGeometry(r, 20, 14), mat());
  bulb.castShadow = false;
  g.add(bulb);
  const L = new THREE.PointLight(new THREE.Color(part.light ?? '#fff1d0'), part.intensity ?? 2, 3, 2);
  g.add(L);
  return {root: g, lamp: L};
};

const figure: Builder = ({part, mat}) => {
  const H = part.height ?? 1.75;
  const k = H / 1.75;
  const m = mat();
  const joint = mat('painted_metal', '#8e959e');
  const g = new THREE.Group();
  const cap = (r: number, len: number) => new THREE.CapsuleGeometry(r, len, 6, 14);
  const ball = (r: number) => new THREE.SphereGeometry(r, 12, 10);
  // a two-segment limb hanging down (-Y) from a joint; angles in radians about X (forward swing) and Z (out to the side)
  const limb = (at: V3, r: number, l1: number, l2: number, ax: number, az: number, bend: number, end: 'foot' | 'hand') => {
    const j1 = new THREE.Group();
    j1.position.set(...at);
    j1.rotation.set(ax, 0, az);
    j1.add(mesh(ball(r * 1.15), joint));
    j1.add(mesh(cap(r, l1 - 2 * r), m, [0, -l1 / 2, 0]));
    const j2 = new THREE.Group();
    j2.position.y = -l1;
    j2.rotation.x = bend;
    j2.add(mesh(ball(r * 1.05), joint));
    j2.add(mesh(cap(r * 0.88, l2 - 2 * r), m, [0, -l2 / 2, 0]));
    if (end === 'foot') j2.add(mesh(rbox(r * 2, r * 1.2, r * 4.2, r * 0.4), m, [0, -l2 - r * 0.2, r * 1.2]));
    else j2.add(mesh(ball(r * 1.1), m, [0, -l2 - r * 0.6, 0]));
    j1.add(j2);
    return j1;
  };
  // hips at the origin
  g.add(mesh(cap(0.11, 0.12), m, [0, 0.02, 0], [0, 0, Math.PI / 2]));
  g.add(mesh(cap(0.14, 0.26), m, [0, 0.32, 0]));
  g.add(mesh(ball(0.055), joint, [0, 0.6, 0]));
  g.add(mesh(new THREE.SphereGeometry(0.105, 20, 16), m, [0, 0.74, 0.01]));
  const pose = part.pose ?? 'stand';
  const walk = pose === 'walk' ? 0.35 : 0;
  g.add(limb([-0.1, -0.04, 0], 0.06, 0.43, 0.43, walk, 0.02, walk ? 0.35 : 0.02, 'foot'));
  g.add(limb([0.1, -0.04, 0], 0.06, 0.43, 0.43, -walk, -0.02, 0.05, 'foot'));
  const right: [number, number, number] = pose === 'point' ? [-1.5, 0.12, -0.05] : pose === 'reach' ? [-1.1, 0.1, -0.5] : pose === 'walk' ? [0.35, 0.1, -0.3] : [0.05, 0.12, -0.15];
  const left: [number, number, number] = pose === 'reach' ? [-1.1, -0.1, -0.5] : pose === 'walk' ? [-0.35, -0.1, -0.3] : [0.05, -0.12, -0.15];
  g.add(limb([0.2, 0.5, 0], 0.045, 0.29, 0.27, right[0], right[1], right[2], 'hand'));
  g.add(limb([-0.2, 0.5, 0], 0.045, 0.29, 0.27, left[0], left[1], left[2], 'hand'));
  g.scale.setScalar(k);
  g.position.y = -0.04 * k;
  const root = new THREE.Group();
  root.add(g);
  return {root, solid: true};
};

export const BUILDERS: Record<PartType, Builder> = {
  box,
  cabinet,
  cylinder,
  can,
  tube,
  path,
  coil,
  condenser,
  fan,
  propeller,
  gear,
  piston,
  compressor,
  rod,
  spring,
  glass,
  door,
  shelf,
  bottle,
  carton,
  apple,
  fins,
  valve,
  arrow,
  lamp,
  figure,
};

export const buildPart = (part: Part): Built & {materials: THREE.Material[]} => {
  const b = BUILDERS[part.type];
  if (!b) throw new Error(`unknown part type "${part.type}" (part ${part.id})`);
  const materials: THREE.Material[] = [];
  const mainName = part.material ?? DEFAULT_MATERIAL[part.type];
  const mainColor = part.color ?? (part.material ? undefined : DEFAULT_TINT[part.type]);
  const mat = (name?: MaterialName, color?: string) => {
    const m = makeMaterial(name ?? mainName, name ? color : mainColor);
    m.userData.main = !name;
    materials.push(m);
    return m;
  };
  const built = b({part, mat});
  return {...built, materials};
};
