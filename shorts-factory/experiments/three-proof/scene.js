// Three.js hero-shot proof: vinyl-groove cross-section cut open, stylus riding the wave.
// Fully self-contained once bundled by shoot.py (three.js inlined). Pure function of time:
// window.seek(t) sets the entire visible state in seconds; no rAF, no clocks, no Math.random.
import * as THREE from '/Volumes/Auxilary/Hermes/worldmonitor_official/node_modules/three/build/three.module.min.js';
import { RoomEnvironment } from '/Volumes/Auxilary/Hermes/worldmonitor_official/node_modules/three/examples/jsm/environments/RoomEnvironment.js';

const W = 1080, H = 1920, TOTAL = 4;
window.total = TOTAL;
window.PROBLEMS = [];
window.SFX = [];

// ---------------------------------------------------------------- renderer
const canvas = document.getElementById('gl');
let renderer;
try {
  renderer = new THREE.WebGLRenderer({
    canvas, antialias: true, alpha: false, preserveDrawingBuffer: true, powerPreference: 'high-performance',
  });
} catch (e) {
  window.PROBLEMS.push('WebGL renderer failed: ' + e.message);
  window.seek = () => window.PROBLEMS.length;
  window.lint = () => window.PROBLEMS.slice();
  window.boxes = () => ({});
  window.parts = () => ({ gl: '', error: String(e.message) });
  throw e;
}
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const gl = renderer.getContext();
window.__gl = gl.constructor.name;
try {
  const dbg = gl.getExtension('WEBGL_debug_renderer_info');
  window.__rendererInfo = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
} catch (e) {
  window.__rendererInfo = 'unknown';
}

// ---------------------------------------------------------------- scene + camera
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x050506);

const camera = new THREE.PerspectiveCamera(38, W / H, 0.08, 60);

// soft studio reflections for the metal + clearcoat (no network)
const pmrem = new THREE.PMREMGenerator(renderer);
const envRT = pmrem.fromScene(new RoomEnvironment(), 0.04);
scene.environment = envRT.texture;
scene.environmentIntensity = 0.16;
pmrem.dispose();

// ---------------------------------------------------------------- deterministic canvas textures
function canvasTexture(w, h, paint) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  paint(ctx, w, h);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// flat vinyl surfaces: fine parallel micro-grooves (stripes vary along v)
const slabTex = canvasTexture(512, 512, (ctx, w, h) => {
  ctx.fillStyle = '#101116';
  ctx.fillRect(0, 0, w, h);
  const periods = 42;
  for (let i = 0; i < periods; i++) {
    const y = (i / periods) * h, ph = h / periods;
    const g = ctx.createLinearGradient(0, y, 0, y + ph);
    g.addColorStop(0.0, 'rgba(255,255,255,0)');
    g.addColorStop(0.28, 'rgba(180,198,222,0.11)');
    g.addColorStop(0.52, 'rgba(0,0,0,0.62)');
    g.addColorStop(0.78, 'rgba(120,132,155,0.05)');
    g.addColorStop(1.0, 'rgba(0,0,0,0.35)');
    ctx.fillStyle = g;
    ctx.fillRect(0, y, w, ph + 1);
  }
});
slabTex.wrapS = slabTex.wrapT = THREE.RepeatWrapping;

// groove wall: dark vinyl with faint lengthwise streaks
const wallTex = canvasTexture(512, 512, (ctx, w, h) => {
  ctx.fillStyle = '#14151a';
  ctx.fillRect(0, 0, w, h);
  for (let i = 0; i < 96; i++) {
    const y = (i * 61) % 512;
    const a = 0.015 + ((i * 29) % 11) / 420;
    ctx.fillStyle = `rgba(${175 + (i * 13) % 45},${188 + (i * 7) % 40},${208 + (i * 11) % 30},${a.toFixed(3)})`;
    ctx.fillRect(0, y, w, 1 + (i % 2));
  }
});
wallTex.wrapS = wallTex.wrapT = THREE.RepeatWrapping;

const backTex = canvasTexture(512, 512, (ctx, w, h) => {
  ctx.fillStyle = '#050506';
  ctx.fillRect(0, 0, w, h);
  let g = ctx.createRadialGradient(w * 0.5, h * 0.46, 8, w * 0.5, h * 0.46, w * 0.58);
  g.addColorStop(0, 'rgba(118,72,34,0.50)');
  g.addColorStop(0.45, 'rgba(56,36,20,0.24)');
  g.addColorStop(1, 'rgba(5,5,6,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
  g = ctx.createRadialGradient(w * 0.72, h * 0.2, 5, w * 0.72, h * 0.2, w * 0.5);
  g.addColorStop(0, 'rgba(40,58,86,0.26)');
  g.addColorStop(1, 'rgba(5,5,6,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
});
backTex.colorSpace = THREE.SRGBColorSpace;

// cut-face texture: matte graphite with fine saw-cut hatching
const faceTex = canvasTexture(512, 512, (ctx, w, h) => {
  ctx.fillStyle = '#4a5162';
  ctx.fillRect(0, 0, w, h);
  for (let i = -h; i < w + h; i += 9) {
    ctx.strokeStyle = i % 18 === 0 ? 'rgba(255,255,255,0.045)' : 'rgba(0,0,0,0.07)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(i, 0);
    ctx.lineTo(i + h * 0.55, h);
    ctx.stroke();
  }
  const g = ctx.createRadialGradient(w * 0.5, h * 0.3, 40, w * 0.5, h * 0.5, w * 0.75);
  g.addColorStop(0, 'rgba(255,255,255,0.06)');
  g.addColorStop(1, 'rgba(0,0,0,0.30)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
});

const shadowTex = canvasTexture(128, 128, (ctx, w, h) => {
  const g = ctx.createRadialGradient(w / 2, h / 2, 2, w / 2, h / 2, w / 2);
  g.addColorStop(0, 'rgba(0,0,0,0.85)');
  g.addColorStop(0.45, 'rgba(0,0,0,0.45)');
  g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
});

const glowTex = canvasTexture(128, 128, (ctx, w, h) => {
  const g = ctx.createRadialGradient(w / 2, h / 2, 2, w / 2, h / 2, w / 2);
  g.addColorStop(0, 'rgba(255,190,110,0.95)');
  g.addColorStop(0.28, 'rgba(255,138,42,0.55)');
  g.addColorStop(0.65, 'rgba(255,120,20,0.14)');
  g.addColorStop(1, 'rgba(255,120,20,0)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
});

// ---------------------------------------------------------------- backdrop
const backdrop = new THREE.Mesh(
  new THREE.PlaneGeometry(40, 40),
  new THREE.MeshBasicMaterial({ map: backTex, fog: false, depthWrite: false }),
);
backdrop.position.set(-8, 1.5, -2);
backdrop.lookAt(4.0, 2.4, 1.7);
scene.add(backdrop);

// ---------------------------------------------------------------- vinyl block with a V-groove cut open
const X_BACK = -6.2, X_FRONT = 0.0, XLEN = X_FRONT - X_BACK;
const RIM_Z = 1.12, RIM_Y = 0.55, APEX_Y = -0.55;
const BLOCK_Z = 3.6, BLOCK_BOTTOM = -1.6;
const NX = 160, NS = 36;

const vinylMat = new THREE.MeshPhysicalMaterial({
  color: 0xffffff, map: wallTex, roughness: 0.52, metalness: 0.0,
  clearcoat: 0.22, clearcoatRoughness: 0.42, reflectivity: 0.32, side: THREE.DoubleSide,
});
vinylMat.envMapIntensity = 0.03;
const slabMat = new THREE.MeshPhysicalMaterial({
  color: 0xffffff, map: slabTex, roughness: 0.48, metalness: 0.0,
  clearcoat: 0.26, clearcoatRoughness: 0.36, reflectivity: 0.32,
});
slabMat.envMapIntensity = 0.04;
const faceMat = new THREE.MeshStandardMaterial({
  color: 0xffffff, map: faceTex, roughness: 0.60, metalness: 0.0,
});
faceMat.envMapIntensity = 0.10;

function wallProfile(s) {
  const z = RIM_Z * Math.pow(s, 0.94);
  const y = APEX_Y + (RIM_Y - APEX_Y) * s;
  const a = RIM_Z * 0.94 * Math.pow(Math.max(s, 0.03), -0.06), b = RIM_Y - APEX_Y;
  const inv = 1 / Math.hypot(a, b);
  return { z, y, nzAbs: b * inv, ny: a * inv };
}

const walls = [];
for (const side of [1, -1]) {
  const cols = NX + 1, rows = NS + 1;
  const pos = new Float32Array(cols * rows * 3);
  const uv = new Float32Array(cols * rows * 2);
  const idx = [];
  for (let i = 0; i < cols; i++) {
    const x = X_BACK + (XLEN * i) / NX;
    for (let j = 0; j < rows; j++) {
      const s = j / NS, k = i * rows + j, pr = wallProfile(s);
      uv[k * 2] = (x - X_BACK) * 0.16;
      uv[k * 2 + 1] = s * 1.6;
      pos[k * 3] = x;
      pos[k * 3 + 1] = pr.y;
      pos[k * 3 + 2] = side * pr.z;
      if (i < NX && j < NS) {
        const a = k, b = k + rows, c = k + 1, d = k + rows + 1;
        idx.push(a, b, d, a, d, c);
      }
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, vinylMat);
  mesh.receiveShadow = true;
  mesh.castShadow = true;
  scene.add(mesh);
  walls.push({ side, geo });
}

// flat vinyl surface either side of the cut groove
const slabW = BLOCK_Z - RIM_Z;
for (const side of [1, -1]) {
  const slab = new THREE.Mesh(new THREE.PlaneGeometry(XLEN, slabW), slabMat);
  slab.rotation.x = -Math.PI / 2;
  slab.position.set((X_FRONT + X_BACK) / 2, RIM_Y, side * (RIM_Z + slabW / 2));
  slab.receiveShadow = true;
  scene.add(slab);
}

// the cut face: block cross-section (z,y) with the V notch removed, facing +x
{
  const shape = new THREE.Shape();
  shape.moveTo(-BLOCK_Z, BLOCK_BOTTOM);
  shape.lineTo(BLOCK_Z, BLOCK_BOTTOM);
  shape.lineTo(BLOCK_Z, RIM_Y);
  shape.lineTo(RIM_Z, RIM_Y);
  shape.lineTo(0, APEX_Y);
  shape.lineTo(-RIM_Z, RIM_Y);
  shape.lineTo(-BLOCK_Z, RIM_Y);
  shape.closePath();
  const geo = new THREE.ShapeGeometry(shape);
  geo.rotateY(Math.PI / 2); // shape plane XY -> ZY, normal +z -> +x
  const fp = geo.attributes.position;
  const fuv = new Float32Array(fp.count * 2);
  for (let i = 0; i < fp.count; i++) {
    fuv[i * 2] = (fp.getZ(i) + BLOCK_Z) / (2 * BLOCK_Z);
    fuv[i * 2 + 1] = (fp.getY(i) - BLOCK_BOTTOM) / (RIM_Y - BLOCK_BOTTOM);
  }
  geo.setAttribute('uv', new THREE.BufferAttribute(fuv, 2));
  const face = new THREE.Mesh(geo, faceMat);
  face.position.set(X_FRONT, 0, 0);
  face.receiveShadow = true;
  scene.add(face);
}

// dark underside so nothing shows through the cut
{
  const under = new THREE.Mesh(new THREE.PlaneGeometry(XLEN, 2 * BLOCK_Z), new THREE.MeshBasicMaterial({ color: 0x020203 }));
  under.rotation.x = Math.PI / 2;
  under.position.set((X_FRONT + X_BACK) / 2, APEX_Y - 0.02, 0);
  scene.add(under);
}

// thin machined highlight lines along the V-notch edges and the block's top shoulders
{
  const edgeMat = new THREE.MeshStandardMaterial({ color: 0x6b7484, roughness: 0.32, metalness: 0.75 });
  const seam = (a, b, r = 0.015) => {
    const len = a.distanceTo(b);
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 8), edgeMat);
    rod.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
    rod.position.copy(a).add(b).multiplyScalar(0.5);
    scene.add(rod);
  };
  for (const side of [1, -1]) {
    seam(new THREE.Vector3(X_FRONT + 0.004, APEX_Y, 0), new THREE.Vector3(X_FRONT + 0.004, RIM_Y, side * RIM_Z));
    seam(new THREE.Vector3(X_FRONT + 0.004, RIM_Y, side * RIM_Z), new THREE.Vector3(X_FRONT + 0.004, RIM_Y, side * BLOCK_Z), 0.012);
  }
}

// soft contact shadow under the needle tip (on the fixed groove floor)
const contactShadow = new THREE.Mesh(
  new THREE.PlaneGeometry(0.55, 0.55),
  new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: 0.55, depthWrite: false }),
);
contactShadow.rotation.x = -Math.PI / 2;
contactShadow.position.set(0, APEX_Y + 0.004, 0);
scene.add(contactShadow);

// ---------------------------------------------------------------- stylus
const stylus = new THREE.Group();
scene.add(stylus);

const metal = new THREE.MeshStandardMaterial({ color: 0xd9e2ee, metalness: 1.0, roughness: 0.12 });
metal.envMapIntensity = 1.05;
const metalDark = new THREE.MeshStandardMaterial({ color: 0x8e99a8, metalness: 1.0, roughness: 0.28 });
metalDark.envMapIntensity = 0.85;
const amberMat = new THREE.MeshStandardMaterial({
  color: 0x2a1404, emissive: 0xff8a2a, emissiveIntensity: 2.2, metalness: 0.25, roughness: 0.35,
});
amberMat.envMapIntensity = 0.6;

const TIP_Y = -0.47;
const NEEDLE_H = 0.70;
const needle = new THREE.Mesh(new THREE.ConeGeometry(0.075, NEEDLE_H, 28), metal);
needle.rotation.z = Math.PI; // tip down
needle.position.set(0, TIP_Y + NEEDLE_H / 2, 0);
needle.castShadow = true;
stylus.add(needle);

const tipBall = new THREE.Mesh(new THREE.SphereGeometry(0.032, 16, 12), metal);
tipBall.position.set(0, TIP_Y + 0.02, 0);
stylus.add(tipBall);

const collar = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.072, 0.22, 22), metalDark);
collar.position.set(0, TIP_Y + NEEDLE_H + 0.05, 0);
collar.castShadow = true;
stylus.add(collar);

// cantilever: rises up and out toward the viewer, upper right
const cantDir = new THREE.Vector3(0.86, 0.44, 0.18).normalize();
const cantBase = new THREE.Vector3(0.01, TIP_Y + NEEDLE_H + 0.16, 0);
const cantLen = 2.6;
const cant = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.042, cantLen, 20), metalDark);
cant.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), cantDir);
cant.position.copy(cantBase).addScaledVector(cantDir, cantLen / 2);
cant.castShadow = true;
stylus.add(cant);

const collar2 = new THREE.Mesh(new THREE.CylinderGeometry(0.042, 0.042, 0.07, 20), metal);
collar2.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), cantDir);
collar2.position.copy(cantBase).addScaledVector(cantDir, 0.10);
stylus.add(collar2);

const band = new THREE.Mesh(new THREE.TorusGeometry(0.058, 0.016, 12, 32), amberMat);
band.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), cantDir);
band.position.copy(cantBase).addScaledVector(cantDir, 0.42);
stylus.add(band);

const glow = new THREE.Sprite(new THREE.SpriteMaterial({
  map: glowTex, color: 0xffa040, transparent: true, opacity: 0.5,
  blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false,
}));
glow.position.set(0, TIP_Y + 0.02, 0);
stylus.add(glow);

// ---------------------------------------------------------------- lights
const key = new THREE.DirectionalLight(0xd6e4ff, 2.7);
key.position.set(4.6, 3.8, 2.2);
key.castShadow = true;
key.shadow.mapSize.set(1024, 1024);
key.shadow.camera.left = -3.6;
key.shadow.camera.right = 3.6;
key.shadow.camera.top = 3.6;
key.shadow.camera.bottom = -3.6;
key.shadow.camera.near = 0.5;
key.shadow.camera.far = 20;
key.shadow.bias = -0.0006;
key.shadow.normalBias = 0.025;
key.shadow.radius = 4;
scene.add(key);
scene.add(key.target);

const rim = new THREE.DirectionalLight(0xff9a3c, 1.05);
rim.position.set(-2.6, 2.0, -3.2);
scene.add(rim);
scene.add(rim.target);

const key2 = new THREE.DirectionalLight(0xcfdcf2, 1.5);
key2.position.set(4.8, 4.0, -2.4);
scene.add(key2);
scene.add(key2.target);

const fill = new THREE.DirectionalLight(0x4a6a9a, 0.75);
fill.position.set(-2.0, 1.5, 4.0);
scene.add(fill);

scene.add(new THREE.HemisphereLight(0x34415c, 0x08080a, 0.4));

const kicker = new THREE.DirectionalLight(0x7fa8ff, 1.1);
kicker.position.set(-3.2, 1.5, -3.6);
scene.add(kicker);
scene.add(kicker.target);

const amber = new THREE.PointLight(0xff8f2e, 1.2, 3.0, 2.0);
amber.position.set(0, TIP_Y + 0.05, 0);
scene.add(amber);

// ---------------------------------------------------------------- animation (pure functions of t)
const beatOf = t => 0.5 + 0.5 * Math.sin(2 * Math.PI * (t / 0.5) - Math.PI / 2); // period 0.5 s (120 BPM)
const smooth = u => u * u * (3 - 2 * u);

const camA = new THREE.Vector3(6.40, 2.30, 1.70);
const camB = new THREE.Vector3(5.00, 1.90, 1.30);
const lookA = new THREE.Vector3(-0.25, -0.08, 0.0);
const lookB = new THREE.Vector3(-0.25, -0.14, 0.0);
const look = new THREE.Vector3();

let stylusX = -1.9;

function updateWalls(t) {
  const A = 0.046 + 0.016 * Math.sin((2 * Math.PI * t) / 2.0); // slow swell over the 4 s
  const beat = beatOf(t);
  for (const w of walls) {
    const p = w.geo.attributes.position.array;
    for (let i = 0; i < NX + 1; i++) {
      const x = X_BACK + (XLEN * i) / NX;
      // pinned at the cut face so the V silhouette stays watertight
      const into = Math.min(1, Math.max(0, -x / 0.6));
      const envX = smooth(into);
      for (let j = 0; j < NS + 1; j++) {
        const s = j / NS, k = (i * (NS + 1) + j) * 3;
        const pr = wallProfile(s);
        const env = Math.sin(Math.PI * Math.min(1, Math.max(0, s))) ** 0.55;
        const kx = (2 * Math.PI) / 1.05;
        const wave = Math.sin(kx * x - 2 * Math.PI * 1.2 * t + w.side * 0.55)
          + 0.28 * Math.sin(2 * kx * x - 2 * Math.PI * 1.85 * t + 1.2);
        const dx = x - stylusX;
        const local = 0.060 * Math.exp(-(dx * dx) / 0.22) * (0.5 + 0.5 * beat);
        const disp = (A * wave + local) * env * envX;
        p[k] = x;
        p[k + 1] = pr.y + disp * pr.ny;
        p[k + 2] = w.side * pr.z - w.side * disp * pr.nzAbs;
      }
    }
    w.geo.attributes.position.needsUpdate = true;
    w.geo.computeVertexNormals();
  }
}

window.seek = t => {
  const tt = Math.min(TOTAL, Math.max(0, Number(t) || 0));
  const u = tt / TOTAL;
  const e = 0.86 * u + 0.14 * smooth(u); // slow push-in + slight orbit

  camera.position.lerpVectors(camA, camB, e);
  camera.position.z += 0.10 * Math.sin(2 * Math.PI * u);
  camera.position.y += 0.05 * Math.sin(Math.PI * u);

  // stylus rides along the groove toward the cut, bobbing with the wall
  stylusX = -2.05 + 1.60 * u; // -2.05 -> -0.45 over 4 s
  const ride = 0.024 * Math.sin(2 * Math.PI * 1.25 * tt) + 0.014 * Math.sin(2 * Math.PI * tt / 0.5);
  stylus.position.set(stylusX, 0.05 + ride, 0);
  stylus.rotation.z = 0.03 * Math.sin((2 * Math.PI * tt) / 1.0) + 0.012 * Math.sin((2 * Math.PI * tt) / 0.5);

  look.lerpVectors(lookA, lookB, e);
  look.x += 0.14 * (stylusX + 1.25);
  look.y += 0.06 * ride;
  camera.lookAt(look);

  updateWalls(tt);

  // travelling highlight: key sweeps, warm rim breathes
  key.position.set(4.6 + 0.4 * u, 3.8 - 0.3 * u, 2.2 + 0.4 * u);
  key.target.position.set(-0.5, -0.1, 0);
  rim.position.set(-2.6 + 0.6 * u, 2.0 + 0.4 * u, -3.2 + 0.4 * u);
  rim.target.position.set(-0.4, 0.0, 0);
  fill.target.position.set(-0.4, -0.2, 0);
  kicker.target.position.set(-0.5, 0.0, 0);
  key2.target.position.set(-0.5, -0.1, 0);

  // warm accent pulses on the beat (0.5 s)
  const beat = beatOf(tt);
  const pulse = 0.35 + 0.65 * beat * beat;
  amber.position.set(stylusX + 0.08, TIP_Y + 0.16, 0.10);
  amber.intensity = 0.14 + 0.34 * pulse;
  amberMat.emissiveIntensity = 0.45 + 1.0 * pulse;
  glow.material.opacity = 0.06 + 0.12 * pulse;
  const gs = 0.12 + 0.12 * pulse;
  glow.scale.set(gs, gs, 1);
  contactShadow.position.x = stylusX;
  contactShadow.material.opacity = 0.38 + 0.22 * pulse;

  renderer.render(scene, camera);
  return window.PROBLEMS.length;
};

window.lint = () => window.PROBLEMS.slice();
window.boxes = () => ({ root: [0, 0, W, H] });
window.parts = () => ({
  gl: window.__gl,
  rendererInfo: window.__rendererInfo,
  three: THREE.REVISION,
  stylusX: +stylusX.toFixed(3),
  cam: camera.position.toArray().map(v => +v.toFixed(3)),
});

// initial paint so the page is never blank even before the first seek
window.seek(0);
