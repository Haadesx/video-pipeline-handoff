// Geometry helpers for the parts library: bevelled cylinders and shells from
// lathe profiles, pipes along rounded polylines, axis re-orientation.
import * as THREE from 'three';
import type {V3} from '../types';

export const v3 = (p: V3) => new THREE.Vector3(p[0], p[1], p[2]);

/** Geometry built along +Y, turned to lie along X or Z. */
export const orient = <G extends THREE.BufferGeometry>(g: G, axis: 'x' | 'y' | 'z' = 'y'): G => {
  if (axis === 'x') g.rotateZ(-Math.PI / 2);
  if (axis === 'z') g.rotateX(Math.PI / 2);
  return g;
};

const arc = (cx: number, cy: number, r: number, a0: number, a1: number, n = 5) => {
  const out: THREE.Vector2[] = [];
  for (let i = 0; i <= n; i++) {
    const a = a0 + ((a1 - a0) * i) / n;
    out.push(new THREE.Vector2(cx + r * Math.cos(a), cy + r * Math.sin(a)));
  }
  return out;
};

/** solid cylinder with rounded (bevelled) top and bottom edges, along Y */
export const roundedCylinder = (r: number, h: number, bevel = Math.min(r, h) * 0.12, segs = 40) => {
  const b = Math.max(1e-4, Math.min(bevel, r * 0.5, h * 0.5));
  const pts = [new THREE.Vector2(0, -h / 2), ...arc(r - b, -h / 2 + b, b, -Math.PI / 2, 0), ...arc(r - b, h / 2 - b, b, 0, Math.PI / 2), new THREE.Vector2(0, h / 2)];
  return new THREE.LatheGeometry(pts, segs);
};

/** closed lathe profile -> solid of revolution (a shell when the profile has an inner wall) */
export const lathe = (pts: [number, number][], segs = 40) => new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(Math.max(0, x), y)), segs);

/** hollow sleeve (thick-walled tube) along Y, open at both ends */
export const sleeve = (rIn: number, rOut: number, h: number, segs = 40) =>
  lathe(
    [
      [rIn, h / 2],
      [rIn, -h / 2],
      [rOut, -h / 2],
      [rOut, h / 2],
      [rIn, h / 2],
    ],
    segs,
  );

/** polyline with rounded corners (bend radius r): straight runs + quadratic bends */
export const roundedPath = (points: V3[], r = 0.04, closed = false): THREE.CurvePath<THREE.Vector3> => {
  const P = points.map(v3);
  if (closed) P.push(P[0].clone());
  const path = new THREE.CurvePath<THREE.Vector3>();
  if (P.length < 2) {
    path.add(new THREE.LineCurve3(P[0] ?? new THREE.Vector3(), (P[0] ?? new THREE.Vector3()).clone().add(new THREE.Vector3(0.001, 0, 0))));
    return path;
  }
  let cur = P[0].clone();
  for (let i = 1; i < P.length - 1; i++) {
    const a = P[i - 1],
      b = P[i],
      c = P[i + 1];
    const la = b.distanceTo(a),
      lc = b.distanceTo(c);
    const rr = Math.min(r, la / 2, lc / 2);
    const p1 = b.clone().add(a.clone().sub(b).normalize().multiplyScalar(rr));
    const p2 = b.clone().add(c.clone().sub(b).normalize().multiplyScalar(rr));
    if (cur.distanceTo(p1) > 1e-5) path.add(new THREE.LineCurve3(cur, p1));
    path.add(new THREE.QuadraticBezierCurve3(p1, b.clone(), p2));
    cur = p2;
  }
  path.add(new THREE.LineCurve3(cur, P[P.length - 1].clone()));
  return path;
};

/** helix along Y, centred */
export class Helix extends THREE.Curve<THREE.Vector3> {
  constructor(
    public r: number,
    public len: number,
    public turns: number,
  ) {
    super();
  }
  getPoint(u: number, target = new THREE.Vector3()) {
    const a = u * this.turns * Math.PI * 2;
    return target.set(this.r * Math.cos(a), -this.len / 2 + this.len * u, this.r * Math.sin(a));
  }
}

/** a curve transformed by a matrix (used to orient helices) */
export class XfCurve extends THREE.Curve<THREE.Vector3> {
  constructor(
    public base: THREE.Curve<THREE.Vector3>,
    public m: THREE.Matrix4,
  ) {
    super();
  }
  getPoint(u: number, target = new THREE.Vector3()) {
    return this.base.getPoint(u, target).applyMatrix4(this.m);
  }
}

export const axisMatrix = (axis: 'x' | 'y' | 'z' = 'y') =>
  axis === 'x' ? new THREE.Matrix4().makeRotationZ(-Math.PI / 2) : axis === 'z' ? new THREE.Matrix4().makeRotationX(Math.PI / 2) : new THREE.Matrix4();

export const tubeAlong = (curve: THREE.Curve<THREE.Vector3>, radius: number, segPerM = 70, radial = 14) => {
  const len = curve.getLength();
  return new THREE.TubeGeometry(curve, Math.max(8, Math.round(len * segPerM)), radius, radial, false);
};
