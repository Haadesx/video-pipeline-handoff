// Foreground particle layer: soft motes, falling frost crystals or rising embers drifting
// through the space between the camera and what it looks at. They sit still in the world for
// the length of a shot, so every camera move parallaxes against them, and they drift on their
// own, so even a locked-off frame keeps moving. Pure function of (t, shot).
import * as THREE from 'three';
import type {MachineScene, ShotFg} from './types';
import {clamp01, hash} from './eval';
import {crystalTex, glowTex} from './textures';

const MAX = 160;

export type FgFrame = {si: number; lt: number; center: THREE.Vector3; extent: number; cam: THREE.Vector3};

export const fgFor = (scene: MachineScene, si: number): ShotFg | null => {
  const f = scene.shots[si]?.fg ?? scene.env.fg;
  return f && f.kind !== 'none' ? f : null;
};

const DEF: Record<string, {color: string; count: number; size: number; speed: number; opacity: number}> = {
  motes: {color: '#bfe6ff', count: 70, size: 0.018, speed: 1, opacity: 0.55},
  snow: {color: '#e6f7ff', count: 80, size: 0.03, speed: 1, opacity: 0.85},
  embers: {color: '#ff9a3c', count: 70, size: 0.016, speed: 1, opacity: 0.9},
};

export const buildFg = (pixelRatio: number) => {
  const P = new Float32Array(MAX * 3);
  const A = new Float32Array(MAX);
  const S = new Float32Array(MAX);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(P, 3));
  g.setAttribute('alpha', new THREE.BufferAttribute(A, 1));
  g.setAttribute('sz', new THREE.BufferAttribute(S, 1));
  const mat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {map: {value: glowTex()}, col: {value: new THREE.Color('#ffffff')}, scale: {value: (1920 * pixelRatio) / (2 * Math.tan((19 * Math.PI) / 180))}},
    vertexShader: `attribute float alpha; attribute float sz; uniform float scale; varying float vA;
      void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv; vA = alpha; gl_PointSize = min(220.0, sz * scale / max(0.02, -mv.z)); }`,
    fragmentShader: `uniform sampler2D map; uniform vec3 col; varying float vA;
      void main(){ float a = texture2D(map, gl_PointCoord).a * vA; if (a < 0.01) discard; gl_FragColor = vec4(col * a, a); }`,
  });
  const pts = new THREE.Points(g, mat);
  pts.frustumCulled = false;
  pts.renderOrder = 5;

  const update = (scene: MachineScene, fr: FgFrame) => {
    const f = fgFor(scene, fr.si);
    pts.visible = !!f;
    if (!f) return;
    const d = DEF[f.kind] ?? DEF.motes;
    const n = Math.min(MAX, f.count ?? d.count);
    mat.uniforms.col.value.set(f.color ?? d.color);
    mat.uniforms.map.value = f.kind === 'snow' ? crystalTex() : glowTex();
    const E = fr.extent;
    const sp = (f.speed ?? d.speed) * E;
    const t = fr.lt;
    const seed = fr.si * 101;
    for (let i = 0; i < MAX; i++) {
      if (i >= n) {
        A[i] = 0;
        S[i] = 0;
        continue;
      }
      const h = (k: number) => hash(seed + i * 13.37 + k * 7.91);
      // drift velocity by kind (box units per second); the box is 2E wide
      let vx = (h(1) - 0.5) * 0.12;
      let vy = (h(2) - 0.5) * 0.12;
      let vz = (h(3) - 0.5) * 0.12;
      if (f.kind === 'snow') vy = -0.1 - 0.12 * h(2);
      if (f.kind === 'embers') vy = 0.14 + 0.18 * h(2);
      const wob = 0.03 * Math.sin(t * (0.8 + h(4)) + h(5) * 6.28);
      const u = [h(6) + (vx * sp * t) / (2 * E) + wob, h(7) + (vy * sp * t) / (2 * E), h(8) + (vz * sp * t) / (2 * E) + wob * 0.5];
      const w = u.map((x) => x - Math.floor(x)); // wrap inside the box
      const x = fr.center.x + (w[0] - 0.5) * 2 * E;
      const y = fr.center.y + (w[1] - 0.5) * 2 * E;
      const z = fr.center.z + (w[2] - 0.5) * 2 * E;
      P[i * 3] = x;
      P[i * 3 + 1] = y;
      P[i * 3 + 2] = z;
      const edge = Math.min(...w.map((q) => Math.min(q, 1 - q))) / 0.12; // fade near the box faces: no popping on wrap
      const dc = Math.hypot(x - fr.cam.x, y - fr.cam.y, z - fr.cam.z);
      const near = clamp01((dc - 0.06 * E) / (0.25 * E)); // no huge blobs right on the lens
      const tw = f.kind === 'embers' ? 0.6 + 0.4 * Math.sin(t * 9 + h(9) * 20) : 1;
      A[i] = (f.opacity ?? d.opacity) * clamp01(edge) * near * tw * clamp01(t / 0.25 + 0.6) * (0.4 + 0.6 * h(10));
      S[i] = (f.size ?? d.size) * E * (0.5 + 1.1 * h(11));
    }
    (g.getAttribute('position') as THREE.BufferAttribute).needsUpdate = true;
    (g.getAttribute('alpha') as THREE.BufferAttribute).needsUpdate = true;
    (g.getAttribute('sz') as THREE.BufferAttribute).needsUpdate = true;
  };
  return {points: pts, update};
};
