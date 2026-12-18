// Environment presets: sky + haze outdoors, warm workshop, clean studio, kitchen.
// Each builds its set dressing, one shadow-casting key light, fills, fog and
// background. Everything procedural.
import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import type {EnvPreset, MachineScene} from './types';
import {cloudTex, fieldsTex, planksTex, tilesTex, windowTex} from './textures';
import {makeMaterial} from './materials';
import {seeded} from './eval';

export type EnvBuilt = {group: THREE.Group; key: THREE.DirectionalLight; fog: THREE.FogExp2; background: THREE.Color | THREE.Texture | null; envIntensity: number; exposure: number};

const m = (g: THREE.BufferGeometry, mat: THREE.Material, pos: [number, number, number], rot?: [number, number, number], cast = true) => {
  const o = new THREE.Mesh(g, mat);
  o.position.set(...pos);
  if (rot) o.rotation.set(...rot);
  o.receiveShadow = true;
  o.castShadow = cast;
  return o;
};

// set surfaces (walls, floors, props) use Lambert: they fill most pixels and SwiftShader is fragment-bound
const std = (color: string, _rough = 0.8, extra: Partial<THREE.MeshLambertMaterialParameters> = {}) => new THREE.MeshLambertMaterial({color, ...extra});
const lam = (p: THREE.MeshLambertMaterialParameters) => new THREE.MeshLambertMaterial(p);

const skyDome = (top: string, horizon: string, below: string) => {
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {top: {value: new THREE.Color(top)}, hor: {value: new THREE.Color(horizon)}, bot: {value: new THREE.Color(below)}},
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader:
      'uniform vec3 top; uniform vec3 hor; uniform vec3 bot; varying vec3 vP; void main(){ float h = vP.y; vec3 c = h > 0.0 ? mix(hor, top, pow(clamp(h,0.0,1.0), 0.55)) : mix(hor, bot, clamp(-h*4.0,0.0,1.0)); gl_FragColor = vec4(c,1.0); #include <tonemapping_fragment>\n #include <colorspace_fragment>\n }',
  });
  const s = new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), mat);
  s.renderOrder = -10;
  return s;
};

const keyLight = (color: string, intensity: number, dir: [number, number, number], focus: THREE.Vector3, mapSize: number, span = 3.2) => {
  const L = new THREE.DirectionalLight(color, intensity);
  L.position.copy(focus).add(new THREE.Vector3(...dir).normalize().multiplyScalar(8));
  L.target.position.copy(focus);
  L.castShadow = true;
  L.shadow.mapSize.set(mapSize, mapSize);
  const c = L.shadow.camera as THREE.OrthographicCamera;
  c.left = c.bottom = -span;
  c.right = c.top = span;
  c.near = 0.5;
  c.far = 20;
  L.shadow.bias = -0.0004;
  L.shadow.normalBias = 0.015;
  L.shadow.radius = 3;
  return L;
};

const room = (g: THREE.Group, w: number, h: number, d: number, floor: THREE.Material, wall: THREE.Material, ceil: THREE.Material, zBack: number) => {
  const zc = zBack + d / 2;
  g.add(m(new THREE.PlaneGeometry(w, d), floor, [0, 0, zc], [-Math.PI / 2, 0, 0], false));
  g.add(m(new THREE.PlaneGeometry(w, h), wall, [0, h / 2, zBack], undefined, false));
  g.add(m(new THREE.PlaneGeometry(d, h), wall, [-w / 2, h / 2, zc], [0, Math.PI / 2, 0], false));
  g.add(m(new THREE.PlaneGeometry(d, h), wall, [w / 2, h / 2, zc], [0, -Math.PI / 2, 0], false));
  g.add(m(new THREE.PlaneGeometry(w, d), ceil, [0, h, zc], [Math.PI / 2, 0, 0], false));
  // front wall (behind the camera for most shots)
  g.add(m(new THREE.PlaneGeometry(w, h), wall, [0, h / 2, zBack + d], [0, Math.PI, 0], false));
};

const windowPane = (w: number, h: number) => {
  const mat = new THREE.MeshBasicMaterial({map: windowTex(), toneMapped: true, fog: false});
  mat.color.setScalar(1.6);
  return new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
};

export const buildEnv = (scene: MachineScene): EnvBuilt => {
  const preset: EnvPreset = scene.env.preset;
  const f = scene.env.focus ?? [0, 1, 0];
  const focus = new THREE.Vector3(...f);
  const fogK = scene.env.fog ?? 1;
  const props = scene.env.props !== false;
  const smap = scene.render?.shadowMap ?? 1024;
  const g = new THREE.Group();
  const rnd = seeded(7);

  if (preset === 'sky') {
    g.add(skyDome('#3f84d6', '#dbe7f1', '#9fb08a'));
    const gm = lam({map: fieldsTex()});
    gm.map!.repeat.set(30, 30);
    g.add(m(new THREE.PlaneGeometry(800, 800), gm, [0, 0, 0], [-Math.PI / 2, 0, 0], false));
    // clouds: soft billboards, hand-placed by a seeded RNG
    for (let i = 0; i < 26; i++) {
      const a = rnd() * Math.PI * 2;
      const r = 50 + rnd() * 140;
      const sm = new THREE.SpriteMaterial({map: cloudTex(i % 3), transparent: true, depthWrite: false, fog: true, opacity: 0.95});
      const s = new THREE.Sprite(sm);
      const sc = 25 + rnd() * 40;
      s.scale.set(sc, sc * 0.62, 1);
      s.position.set(focus.x + Math.cos(a) * r, 18 + rnd() * 35, focus.z + Math.sin(a) * r);
      g.add(s);
    }
    const key = keyLight('#fff1dc', 3.2, [4, 7, 3], focus, smap, 4);
    g.add(key, key.target, new THREE.HemisphereLight('#bcd8ff', '#6f7d4e', 1.0));
    return {group: g, key, fog: new THREE.FogExp2('#d3e2ee', 0.012 * fogK), background: new THREE.Color('#dbe7f1'), envIntensity: 0.55, exposure: scene.env.exposure ?? 1.0};
  }

  if (preset === 'workshop') {
    const floor = lam({map: planksTex('light').clone()});
    floor.map!.repeat.set(5, 5);
    floor.map!.needsUpdate = true;
    const wall = lam({map: planksTex('dark').clone()});
    wall.map!.repeat.set(4, 2);
    wall.map!.needsUpdate = true;
    room(g, 10, 4.2, 10, floor, wall, std('#3b2a1e', 0.9), -4);
    // a bright window on the left wall (the "exterior" in the frame)
    const win = windowPane(2.4, 1.6);
    win.position.set(-4.98, 1.9, focus.z - 0.5);
    win.rotation.y = Math.PI / 2;
    g.add(win);
    if (props) {
      const bench = std('#6b4a30', 0.7);
      const steel = makeMaterial('painted_metal', '#3d4249');
      g.add(m(new RoundedBoxGeometry(2.4, 0.08, 0.8, 2, 0.02), bench, [2.6, 0.9, -3.3]));
      for (const x of [1.5, 3.7]) for (const z of [-3.6, -3.0]) g.add(m(new RoundedBoxGeometry(0.07, 0.9, 0.07, 2, 0.01), steel, [x, 0.45, z]));
      for (let i = 0; i < 4; i++) g.add(m(new RoundedBoxGeometry(0.3 + rnd() * 0.3, 0.2 + rnd() * 0.2, 0.3, 2, 0.02), std(['#7d5a3a', '#4f5964', '#8c3b2e', '#a68b4f'][i], 0.7), [-3 + i * 0.8, 2.5, -3.8]));
      g.add(m(new RoundedBoxGeometry(3.6, 0.05, 0.4, 2, 0.01), bench, [-1.8, 2.37, -3.8]));
    }
    const key = keyLight('#ffd7a3', 2.6, [-3, 6, 2.5], focus, smap, 3.2);
    const bulb = new THREE.PointLight('#ffb870', 6, 9, 1.6);
    bulb.position.set(focus.x + 0.8, 3.4, focus.z + 1.2);
    g.add(key, key.target, bulb, new THREE.HemisphereLight('#ffe2c0', '#3a2a1c', 0.45));
    return {group: g, key, fog: new THREE.FogExp2('#4a3a2c', 0.045 * fogK), background: new THREE.Color('#2a2018'), envIntensity: 0.35, exposure: scene.env.exposure ?? 1.05};
  }

  if (preset === 'studio') {
    // seamless cyclorama: floor sweeping up into the back wall
    const shape = new THREE.Shape();
    const R = 2.2;
    shape.moveTo(-14, 0);
    shape.lineTo(-R, 0);
    shape.absarc(-R, R, R, -Math.PI / 2, 0, false);
    shape.lineTo(0, 10);
    shape.lineTo(-14, 10);
    const pts = shape.getPoints(24).map((p) => new THREE.Vector2(p.x, p.y));
    const prof = new THREE.BufferGeometry();
    const W = 30;
    const verts: number[] = [];
    const idx: number[] = [];
    const sweep = pts.slice(0, pts.length - 1);
    sweep.forEach((p, i) => {
      verts.push(-W / 2, p.y, p.x + 6, W / 2, p.y, p.x + 6);
      if (i > 0) idx.push(2 * i - 2, 2 * i - 1, 2 * i, 2 * i - 1, 2 * i + 1, 2 * i);
    });
    prof.setAttribute('position', new THREE.Float32BufferAttribute(verts, 3));
    prof.setIndex(idx);
    prof.computeVertexNormals();
    const cyc = new THREE.Mesh(prof, lam({color: '#b9c3cf', side: THREE.DoubleSide}));
    cyc.receiveShadow = true;
    cyc.position.z = focus.z - 9;
    g.add(cyc);
    const key = keyLight('#ffffff', 2.8, [3, 6, 4], focus, smap, 3);
    const fill = new THREE.DirectionalLight('#dbe8ff', 0.9);
    fill.position.set(-5, 3, 3);
    const rim = new THREE.DirectionalLight('#ffffff', 1.6);
    rim.position.set(-2, 4, -6);
    g.add(key, key.target, fill, rim, new THREE.HemisphereLight('#ffffff', '#8a96a6', 0.5));
    return {group: g, key, fog: new THREE.FogExp2('#c4ccd6', 0.03 * fogK), background: new THREE.Color('#c4ccd6'), envIntensity: 0.8, exposure: scene.env.exposure ?? 1.0};
  }

  if (preset === 'night') return nightKitchen(scene, focus, fogK, props, smap);

  // kitchen
  const floorM = new THREE.MeshStandardMaterial({map: tilesTex('floor').clone(), roughness: 0.32});
  floorM.map!.repeat.set(7, 7);
  floorM.map!.needsUpdate = true;
  const wallM = std('#dfae88', 0.92);
  const zBack = -2.6;
  room(g, 9, 3, 9, floorM, wallM, std('#f4efe6', 0.95), zBack);
  const win = windowPane(1.4, 1.2);
  win.position.set(focus.x + 1.6, 1.65, zBack + 0.01);
  g.add(win);
  const frame = makeMaterial('white_plastic', '#f6f6f3');
  g.add(m(new RoundedBoxGeometry(1.52, 0.06, 0.08, 2, 0.02), frame, [focus.x + 1.6, 2.28, zBack + 0.04]));
  g.add(m(new RoundedBoxGeometry(1.52, 0.06, 0.14, 2, 0.02), frame, [focus.x + 1.6, 1.02, zBack + 0.06]));
  g.add(m(new RoundedBoxGeometry(0.05, 1.2, 0.08, 2, 0.02), frame, [focus.x + 1.6, 1.65, zBack + 0.04]));
  if (props) {
    // counter run along the left wall + backsplash
    const cab = makeMaterial('enamel', '#7f9a86');
    const top = new THREE.MeshStandardMaterial({color: '#d9d4cb', roughness: 0.25});
    const x0 = -4.5 + 0.32;
    for (let i = 0; i < 6; i++) {
      const z = zBack + 0.35 + i * 0.62;
      g.add(m(new RoundedBoxGeometry(0.6, 0.86, 0.6, 2, 0.015), cab, [x0, 0.45, z]));
      g.add(m(new RoundedBoxGeometry(0.02, 0.06, 0.2, 2, 0.008), makeMaterial('chrome'), [x0 + 0.31, 0.78, z]));
      g.add(m(new RoundedBoxGeometry(0.36, 0.7, 0.6, 2, 0.015), cab, [-4.5 + 0.18, 2.1, z]));
    }
    g.add(m(new RoundedBoxGeometry(0.66, 0.05, 3.8, 2, 0.015), top, [x0, 0.9, zBack + 0.35 + 1.55]));
    const spl = lam({map: tilesTex('wall').clone()});
    spl.map!.repeat.set(4, 1);
    spl.map!.needsUpdate = true;
    g.add(m(new THREE.PlaneGeometry(3.8, 0.85), spl, [-4.49, 1.35, zBack + 0.35 + 1.55], [0, Math.PI / 2, 0], false));
    // a plant pot + kettle on the counter
    g.add(m(new THREE.CylinderGeometry(0.1, 0.08, 0.18, 20), std('#c26a45', 0.7), [x0, 1.02, zBack + 0.6]));
    g.add(m(new THREE.SphereGeometry(0.17, 16, 12), std('#4f8a4a', 0.8), [x0, 1.2, zBack + 0.6]));
    g.add(m(new THREE.CylinderGeometry(0.09, 0.11, 0.2, 24), makeMaterial('chrome'), [x0, 1.03, zBack + 2.4]));
  }
  const key = keyLight('#fff4e2', 2.6, [2.2, 4, 3.2], focus, smap, 3);
  g.add(key, key.target, new THREE.HemisphereLight('#fffaf0', '#8c7b66', 0.75));
  return {group: g, key, fog: new THREE.FogExp2('#e8d3bd', 0.03 * fogK), background: new THREE.Color('#e8d3bd'), envIntensity: 0.6, exposure: scene.env.exposure ?? 1.0};
};

// A kitchen at night: dark navy walls and floor, warm under-cabinet strips, a cool moonlit
// window, a cool key from the front and two coloured rims from behind (warm right, cold left),
// so silhouettes read against the dark and the fridge's back glows warm.
const nightKitchen = (scene: MachineScene, focus: THREE.Vector3, fogK: number, props: boolean, smap: number): EnvBuilt => {
  const g = new THREE.Group();
  const rim = scene.env.rim ?? 1;
  const floorM = new THREE.MeshStandardMaterial({map: tilesTex('floor').clone(), roughness: 0.22, color: '#4a5468'});
  floorM.map!.repeat.set(7, 7);
  floorM.map!.needsUpdate = true;
  const wallM = lam({color: '#22324a'});
  const zBack = -2.6;
  room(g, 9, 3, 9, floorM, wallM, lam({color: '#121a26'}), zBack);
  // moonlit window
  const win = windowPane(1.4, 1.2);
  (win.material as THREE.MeshBasicMaterial).color.set('#4f74b8');
  win.position.set(focus.x + 1.6, 1.65, zBack + 0.01);
  g.add(win);
  const frame = lam({color: '#2c3a50'});
  g.add(m(new RoundedBoxGeometry(1.52, 0.06, 0.08, 2, 0.02), frame, [focus.x + 1.6, 2.28, zBack + 0.04]));
  g.add(m(new RoundedBoxGeometry(1.52, 0.06, 0.14, 2, 0.02), frame, [focus.x + 1.6, 1.02, zBack + 0.06]));
  g.add(m(new RoundedBoxGeometry(0.05, 1.2, 0.08, 2, 0.02), frame, [focus.x + 1.6, 1.65, zBack + 0.04]));
  if (props) {
    const cab = lam({color: '#2e4a52'});
    const top = new THREE.MeshStandardMaterial({color: '#3a3f47', roughness: 0.3});
    const strip = new THREE.MeshBasicMaterial({color: '#ffc27a', toneMapped: false});
    const x0 = -4.5 + 0.32;
    for (let i = 0; i < 6; i++) {
      const z = zBack + 0.35 + i * 0.62;
      g.add(m(new RoundedBoxGeometry(0.6, 0.86, 0.6, 2, 0.015), cab, [x0, 0.45, z]));
      g.add(m(new RoundedBoxGeometry(0.02, 0.06, 0.2, 2, 0.008), makeMaterial('chrome'), [x0 + 0.31, 0.78, z]));
      g.add(m(new RoundedBoxGeometry(0.36, 0.7, 0.6, 2, 0.015), cab, [-4.5 + 0.18, 2.1, z]));
    }
    g.add(m(new RoundedBoxGeometry(0.66, 0.05, 3.8, 2, 0.015), top, [x0, 0.9, zBack + 0.35 + 1.55]));
    g.add(m(new THREE.BoxGeometry(0.03, 0.015, 3.7), strip, [-4.5 + 0.34, 1.74, zBack + 0.35 + 1.55], undefined, false));
    const under = new THREE.PointLight('#ffb066', 3.5, 4, 1.6);
    under.position.set(-3.9, 1.5, zBack + 1.9);
    g.add(under);
    g.add(m(new THREE.CylinderGeometry(0.1, 0.08, 0.18, 20), lam({color: '#c26a45'}), [x0, 1.02, zBack + 0.6]));
    g.add(m(new THREE.SphereGeometry(0.17, 16, 12), lam({color: '#3f7a44'}), [x0, 1.2, zBack + 0.6]));
    g.add(m(new THREE.CylinderGeometry(0.09, 0.11, 0.2, 24), makeMaterial('chrome'), [x0, 1.03, zBack + 2.4]));
    // a pendant lamp glow far behind (bokeh-ish accent in wide shots)
    const pend = new THREE.Mesh(new THREE.SphereGeometry(0.09, 16, 12), new THREE.MeshBasicMaterial({color: '#ffcf8a', toneMapped: false}));
    pend.position.set(focus.x - 1.4, 2.35, focus.z - 1.6);
    g.add(pend);
  }
  const key = keyLight('#d6e4ff', 1.7, [1.6, 4, 3.6], focus, smap, 3);
  const warmRim = new THREE.DirectionalLight('#ff8a3a', 2.6 * rim);
  warmRim.position.copy(focus).add(new THREE.Vector3(3.2, 2.2, -4));
  warmRim.target.position.copy(focus);
  const coldRim = new THREE.DirectionalLight('#4fb8ff', 2.0 * rim);
  coldRim.position.copy(focus).add(new THREE.Vector3(-3.6, 2.6, -3));
  coldRim.target.position.copy(focus);
  const backGlow = new THREE.PointLight('#ff7a2a', 2.2 * rim, 2.6, 1.6); // warm light pooling behind the fridge
  backGlow.position.set(focus.x, 0.9, focus.z - 1.1);
  g.add(key, key.target, warmRim, warmRim.target, coldRim, coldRim.target, backGlow, new THREE.HemisphereLight('#3e5679', '#1a130e', 0.55));
  return {group: g, key, fog: new THREE.FogExp2('#0d1520', 0.05 * fogK), background: new THREE.Color('#0b111b'), envIntensity: 0.32, exposure: scene.env.exposure ?? 1.1};
};
