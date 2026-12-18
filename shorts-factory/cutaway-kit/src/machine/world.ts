// Builds the whole three.js world for a machine scene once, and returns an
// update(t) that poses it for any time t. Everything is a pure function of t,
// so Remotion can render frames in any order, in several tabs at once.
import * as THREE from 'three';
import type {Anim, MachineScene} from './types';
import {buildPart, type Built} from './parts';
import {evalPart, localMatrix, partById, sectionPlanes, worldMatrix, clamp01, hash, seeded} from './eval';
import {crystalTex, frostTex, glowTex, shadowTex} from './textures';

type Node = {id: string; node: THREE.Group; built: Built & {materials: THREE.Material[]}; localBox: THREE.Box3; baseEmissive: Map<THREE.Material, [THREE.Color, number]>};

const colorRamp = (colors: string[], stops?: number[]) => {
  const cs = colors.map((c) => new THREE.Color(c));
  const st = stops && stops.length === cs.length ? stops : cs.map((_, i) => (cs.length === 1 ? 0 : i / (cs.length - 1)));
  return (u: number, out: THREE.Color) => {
    if (u <= st[0]) return out.copy(cs[0]);
    for (let i = 1; i < cs.length; i++)
      if (u <= st[i]) {
        const k = (u - st[i - 1]) / Math.max(1e-6, st[i] - st[i - 1]);
        return out.copy(cs[i - 1]).lerp(cs[i], k);
      }
    return out.copy(cs[cs.length - 1]);
  };
};

const shimmerMaterial = (color: string) =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {time: {value: 0}, amp: {value: 0}, col: {value: new THREE.Color(color)}},
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
    fragmentShader: `uniform float time; uniform float amp; uniform vec3 col; varying vec2 vUv;
      void main(){
        float x = vUv.x; float y = vUv.y;
        float w = sin(x*38.0 + sin(y*9.0 - time*4.0)*2.2 + time*0.7) * 0.5 + 0.5;
        float w2 = sin(x*17.0 - sin(y*6.0 - time*3.1)*1.7) * 0.5 + 0.5;
        float band = pow(w*w2, 3.0);
        float edge = smoothstep(0.0, 0.15, x) * smoothstep(1.0, 0.85, x);
        float fade = smoothstep(0.0, 0.12, y) * pow(1.0 - y, 1.4);
        float a = band * edge * fade * amp;
        gl_FragColor = vec4(col * a, a);
      }`,
  });

export type BuiltWorld = {root: THREE.Group; update: (t: number) => void; dispose: () => void};

export const buildWorld = (scene: MachineScene): BuiltWorld => {
  const byId = partById(scene);
  const root = new THREE.Group();
  const nodes: Record<string, Node> = {};
  const anims = scene.anims ?? [];
  const bloomOn = !!scene.render?.bloom;

  // ---- parts
  for (const p of scene.parts) {
    const built = buildPart(p);
    const node = new THREE.Group();
    node.name = p.id;
    node.matrixAutoUpdate = false;
    node.add(built.root);
    const localBox = new THREE.Box3().setFromObject(built.root);
    if (localBox.isEmpty()) localBox.set(new THREE.Vector3(-0.05, -0.05, -0.05), new THREE.Vector3(0.05, 0.05, 0.05));
    // cheap shadows: small parts (and small meshes inside big parts) don't cast; the shadow pass is draw-call bound
    const minCast = scene.render?.shadowMinSize ?? 0;
    if (minCast > 0) {
      const sz = localBox.getSize(new THREE.Vector3()).multiplyScalar(p.scale ?? 1);
      const partSmall = Math.max(sz.x, sz.y, sz.z) < minCast;
      built.root.traverse((o) => {
        const me = o as THREE.Mesh;
        if (!me.isMesh) return;
        if (partSmall) return void (me.castShadow = false);
        me.geometry.computeBoundingBox();
        const b = me.geometry.boundingBox!.getSize(new THREE.Vector3());
        if (Math.max(b.x, b.y, b.z) < minCast * 0.5) me.castShadow = false;
      });
    }
    const baseEmissive = new Map<THREE.Material, [THREE.Color, number]>();
    for (const m of built.materials) {
      const sm = m as THREE.MeshStandardMaterial;
      if (sm.emissive) baseEmissive.set(m, [sm.emissive.clone(), sm.emissiveIntensity]);
    }
    nodes[p.id] = {id: p.id, node, built, localBox, baseEmissive};
  }
  for (const p of scene.parts) {
    const parent = p.parent ? nodes[p.parent] : undefined;
    if (p.parent && !parent) throw new Error(`part ${p.id}: unknown parent "${p.parent}"`);
    (parent ? parent.node : root).add(nodes[p.id].node);
  }

  const meshesOf = (id: string) => {
    const out: THREE.Mesh[] = [];
    nodes[id].built.root.traverse((o) => {
      if ((o as THREE.Mesh).isMesh && !o.userData.overlay) out.push(o as THREE.Mesh);
    });
    return out;
  };

  // ---- frost overlays (before sections, so they get clipped too)
  const frosts: {id: string; mat: THREE.MeshStandardMaterial; meshes: THREE.Mesh[]}[] = [];
  const crystals: {a: Extract<Anim, {type: 'frost'}>; mat: THREE.ShaderMaterial}[] = [];
  for (const a of anims) {
    if (a.type !== 'frost' || !nodes[a.part]) continue;
    const mat = new THREE.MeshStandardMaterial({color: '#e9f6ff', roughness: 0.6, alphaMap: frostTex(), alphaTest: 0.999, emissive: new THREE.Color('#9fd6ff'), emissiveIntensity: 0.12, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2});
    const ms: THREE.Mesh[] = [];
    for (const mesh of meshesOf(a.part)) {
      if ((mesh.material as THREE.Material).transparent) continue;
      const o = new THREE.Mesh(mesh.geometry, mat);
      o.receiveShadow = true;
      o.userData.overlay = true;
      mesh.add(o);
      ms.push(o);
    }
    nodes[a.part].built.materials.push(mat);
    frosts.push({id: a.part, mat, meshes: ms});
    const nC = Math.min(600, a.crystals ?? 0);
    if (nC > 0) {
      const pts = crystalPoints(meshesOf(a.part), nodes[a.part].built.root, nC, a.part.length * 31 + nC);
      const cm = crystalMaterial(a.color ?? '#eaf8ff', scene.render?.pixelRatio ?? 1);
      const cp = new THREE.Points(pts, cm);
      cp.frustumCulled = false;
      cp.userData.overlay = true;
      nodes[a.part].built.root.add(cp);
      nodes[a.part].built.materials.push(cm);
      crystals.push({a, mat: cm});
    }
  }

  // ---- section planes + caps
  const secDefs = sectionPlanes(scene, 0);
  const planes = secDefs.map(() => new THREE.Plane());
  // A mesh can be cut by several sections over the film (e.g. the same cutaway twice).
  // Three.js clips a fragment outside ANY of a material's planes, so the cap (back faces
  // drawn flat in the cap colour) must carry the same full plane list as the mesh,
  // otherwise a later, not-yet-swept plane's cap paints the whole removed half.
  const capFor = new Map<THREE.Mesh, {color: string; planes: THREE.Plane[]}>();
  secDefs.forEach((sd, i) => {
    for (const id of sd.parts) {
      const n = nodes[id];
      if (!n) continue;
      // compound machines: cut only their casing (main material), keep the mechanism inside whole
      const shellOnly = byId[id]?.type === 'compressor' || byId[id]?.type === 'piston';
      for (const m of n.built.materials) {
        if (shellOnly && !m.userData.main) continue;
        if (m.clippingPlanes?.includes(planes[i])) continue;
        m.clippingPlanes = [...(m.clippingPlanes ?? []), planes[i]];
        m.clipShadows = true;
        m.side = m.transparent ? m.side : THREE.FrontSide;
      }
      for (const mesh of meshesOf(id)) {
        const mm = mesh.material as THREE.Material;
        if (mm.transparent || isGlowMat(mm) || (shellOnly && !mm.userData.main)) continue;
        const c = capFor.get(mesh);
        if (c) {
          if (!c.planes.includes(planes[i])) c.planes.push(planes[i]);
        } else capFor.set(mesh, {color: sd.cap, planes: [planes[i]]});
      }
    }
  });
  const capMats = new Map<string, THREE.MeshBasicMaterial>();
  capFor.forEach((c, mesh) => {
    const key = c.color + '|' + c.planes.map((p) => planes.indexOf(p)).join(',');
    let cm = capMats.get(key);
    if (!cm) {
      cm = new THREE.MeshBasicMaterial({color: c.color, side: THREE.BackSide, clippingPlanes: c.planes});
      capMats.set(key, cm);
    }
    const cap = new THREE.Mesh(mesh.geometry, cm);
    cap.castShadow = false;
    cap.userData.overlay = true;
    mesh.add(cap);
  });

  // ---- flows: bright cores (+ fading trail ghosts) and additive halos, coloured by state along the path
  type FlowRt = {
    a: Extract<Anim, {type: 'flow'}>;
    core: THREE.InstancedMesh;
    ghosts: THREE.InstancedMesh | null;
    halo: THREE.Points;
    n: number;
    trail: number;
    ramp: (u: number, c: THREE.Color) => THREE.Color;
    len: number;
    size: number;
    jit: number[];
  };
  const flows: FlowRt[] = [];
  for (const a of anims) {
    if (a.type !== 'flow') continue;
    const n = nodes[a.part];
    if (!n?.built.curve) throw new Error(`flow on "${a.part}": that part has no path (use a tube, path, coil, condenser or spring)`);
    const len = n.built.curve.getLength();
    const tubeR = byId[a.part].radius ?? 0.012;
    const isPath = byId[a.part].type === 'path';
    const size = a.size ?? (isPath ? 0.01 : tubeR * 1.3);
    const count = Math.min(220, a.count ?? Math.max(6, Math.round(len / (size * 8))));
    const trail = Math.max(0, Math.min(6, Math.round(a.trail ?? 0)));
    const shape = a.shape ?? 'dash';
    const geo = shape === 'arrow' ? new THREE.ConeGeometry(size * 1.5, size * 4, 12) : shape === 'dash' ? new THREE.CapsuleGeometry(size, size * 2.4, 4, 10) : new THREE.SphereGeometry(size, 12, 8);
    const core = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({toneMapped: false, transparent: isPath, opacity: 0.85, depthWrite: !isPath}), count);
    core.frustumCulled = false;
    core.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(count * 3), 3);
    let ghosts: THREE.InstancedMesh | null = null;
    if (trail > 0) {
      ghosts = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({toneMapped: false, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false}), count * trail);
      ghosts.frustumCulled = false;
      ghosts.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(count * trail * 3), 3);
      root.add(ghosts);
    }
    const hg = new THREE.BufferGeometry();
    hg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3));
    hg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(count * 3), 3));
    const halo = new THREE.Points(hg, new THREE.PointsMaterial({size: size * 9 * (a.glow ?? 1) ** 0.5, map: glowTex(), vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: Math.min(1, 0.55 * (a.glow ?? 1)), toneMapped: false}));
    halo.frustumCulled = false;
    root.add(core, halo);
    const jv = a.jitter ?? 0.25;
    const jit = Array.from({length: count}, (_, i) => 1 + jv * (hash(i * 7.3 + len * 13) * 2 - 1));
    flows.push({a, core, ghosts, halo, n: count, trail, ramp: colorRamp(a.colors ?? ['#ff7a1a', '#ffd24d', '#3fd0ff']), len, size, jit});
  }

  // ---- shimmer
  const shimmers: {a: Extract<Anim, {type: 'shimmer'}>; mats: THREE.ShaderMaterial[]; g: THREE.Group}[] = [];
  for (const a of anims) {
    if (a.type !== 'shimmer' || !nodes[a.part]) continue;
    const g = new THREE.Group();
    const mats = [shimmerMaterial(a.color ?? '#ff9a3c'), shimmerMaterial(a.color ?? '#ff9a3c')];
    const p1 = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mats[0]);
    const p2 = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mats[1]);
    p2.rotation.y = Math.PI / 2;
    p1.name = 'xy';
    p2.name = 'zy';
    g.add(p1, p2);
    root.add(g);
    shimmers.push({a, mats, g});
  }

  // ---- halos on glowing parts (cheap bloom)
  const halos: {id: string; sprite: THREE.Sprite}[] = [];
  for (const id of new Set(anims.filter((a) => a.type === 'glow').map((a) => (a as {part: string}).part))) {
    if (!nodes[id]) continue;
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: glowTex(), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, toneMapped: false}));
    root.add(sp);
    halos.push({id, sprite: sp});
  }
  // lamps always get a halo
  for (const p of scene.parts) if (p.type === 'lamp') {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: glowTex(), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, toneMapped: false, color: p.light ?? '#fff1d0'}));
    root.add(sp);
    halos.push({id: p.id, sprite: sp});
  }

  // ---- contact shadows under grounded, parentless parts
  const contactMat = new THREE.MeshBasicMaterial({map: shadowTex(), transparent: true, depthWrite: false, opacity: 0.55, toneMapped: false});
  for (const p of scene.parts) {
    if (p.parent || p.type === 'path' || p.type === 'lamp' || p.hidden) continue;
    const box = nodes[p.id].localBox.clone().applyMatrix4(worldMatrix(scene, byId, p.id, 0));
    if (box.min.y > 0.06 || box.min.y < -0.05) continue;
    const sx = box.max.x - box.min.x;
    const sz = box.max.z - box.min.z;
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(sx * 1.45 + 0.08, sz * 1.45 + 0.08), contactMat);
    plane.rotation.x = -Math.PI / 2;
    plane.position.set((box.min.x + box.max.x) / 2, 0.003, (box.min.z + box.max.z) / 2);
    plane.renderOrder = -1;
    root.add(plane);
  }

  const tmpM = new THREE.Matrix4();
  const tmpQ = new THREE.Quaternion();
  const tmpS = new THREE.Vector3();
  const tmpP = new THREE.Vector3();
  const tmpT = new THREE.Vector3();
  const tmpC = new THREE.Color();
  const Y = new THREE.Vector3(0, 1, 0);

  const update = (t: number) => {
    // parts
    for (const p of scene.parts) {
      const n = nodes[p.id];
      const st = evalPart(scene, p, t);
      n.node.matrix.copy(localMatrix(p, st));
      n.node.matrixWorldNeedsUpdate = true;
      n.node.visible = st.vis > 0.003;
      n.built.update?.(st, t);
      // glow
      for (const [m, [c0, i0]] of n.baseEmissive) {
        const sm = m as THREE.MeshStandardMaterial;
        if (isGlowMat(m)) {
          sm.emissiveIntensity = i0 * (anims.some((a) => a.type === 'glow' && a.part === p.id) ? Math.max(0.05, st.glow) : 1);
          continue;
        }
        if (!m.userData.main) continue;
        if (st.glow > 0.001) {
          sm.emissive.set(st.glowColor ?? '#ff8a2a');
          sm.emissiveIntensity = st.glow * 0.9;
        } else {
          sm.emissive.copy(c0);
          sm.emissiveIntensity = i0;
        }
      }
      if (n.built.lamp) {
        const hasGlow = anims.some((a) => a.type === 'glow' && a.part === p.id);
        n.built.lamp.intensity = (p.intensity ?? 2) * (hasGlow ? st.glow : 1) * (n.node.visible ? 1 : 0);
      }
    }
    root.updateMatrixWorld(true);

    // sections
    const secs = sectionPlanes(scene, t);
    secs.forEach((s, i) => planes[i].set(s.normal, s.constant));

    // frost
    for (const f of frosts) {
      const fr = evalPart(scene, byId[f.id], t).frost;
      f.meshes.forEach((m) => (m.visible = fr > 0.015));
      f.mat.alphaTest = 1 - 0.62 * fr;
    }
    for (const c of crystals) {
      const fr = evalPart(scene, byId[c.a.part], t).frost;
      c.mat.uniforms.progress.value = fr;
      c.mat.uniforms.time.value = t;
    }

    // flows
    for (const f of flows) {
      const a = f.a;
      const n = nodes[a.part];
      const wm = n.node.matrixWorld;
      const x = t - a.at;
      const outT = a.out ?? Infinity;
      const env = clamp01(x / 0.5) * clamp01((outT - t) / 0.4) * (n.node.visible ? 1 : 0);
      const curve = n.built.curve!;
      const speed = a.speed ?? 0.35;
      const posAttr = f.halo.geometry.getAttribute('position') as THREE.BufferAttribute;
      const colAttr = f.halo.geometry.getAttribute('color') as THREE.BufferAttribute;
      const du = (f.size * 2.6) / f.len; // ghost spacing along the path
      for (let i = 0; i < f.n; i++) {
        const j = f.jit[i];
        let u0 = (i + 0.4 * (j - 1)) / f.n + (Math.max(0, x) * speed * (0.92 + 0.08 * j)) / f.len;
        u0 = u0 - Math.floor(u0);
        for (let k = 0; k <= f.trail; k++) {
          let u = u0 - k * du;
          u = u - Math.floor(u);
          if (a.reverse) u = 1 - u;
          curve.getPointAt(u, tmpP).applyMatrix4(wm);
          curve.getTangentAt(u, tmpT).transformDirection(wm);
          if (a.reverse) tmpT.negate();
          tmpQ.setFromUnitVectors(Y, tmpT);
          const fade = Math.pow(0.72, k);
          const sc = env * j * (0.8 + 0.2 * Math.sin(i * 2.3 + t * 3)) * (k ? 0.9 * fade : 1);
          tmpS.setScalar(Math.max(1e-4, sc));
          tmpM.compose(tmpP, tmpQ, tmpS);
          f.ramp(u, tmpC);
          if (k === 0) {
            f.core.setMatrixAt(i, tmpM);
            f.core.setColorAt(i, tmpC);
            const b = env * (0.6 + 0.4 * j);
            posAttr.setXYZ(i, tmpP.x, tmpP.y, tmpP.z);
            colAttr.setXYZ(i, tmpC.r * b, tmpC.g * b, tmpC.b * b);
          } else if (f.ghosts) {
            const gi = i * f.trail + k - 1;
            f.ghosts.setMatrixAt(gi, tmpM);
            tmpC.multiplyScalar(0.75 * fade * env);
            f.ghosts.setColorAt(gi, tmpC);
          }
        }
      }
      f.core.instanceMatrix.needsUpdate = true;
      if (f.core.instanceColor) f.core.instanceColor.needsUpdate = true;
      if (f.ghosts) {
        f.ghosts.instanceMatrix.needsUpdate = true;
        if (f.ghosts.instanceColor) f.ghosts.instanceColor.needsUpdate = true;
        f.ghosts.visible = env > 0.002;
      }
      posAttr.needsUpdate = true;
      colAttr.needsUpdate = true;
      f.core.visible = f.halo.visible = env > 0.002;
    }

    // shimmer
    for (const s of shimmers) {
      const n = nodes[s.a.part];
      const box = n.localBox.clone().applyMatrix4(n.node.matrixWorld);
      const x = t - s.a.at;
      const outT = s.a.out ?? Infinity;
      const amp = clamp01(x / 0.8) * clamp01((outT - t) / 0.6);
      const h = s.a.height ?? 0.5;
      const sx = box.max.x - box.min.x;
      const sz = box.max.z - box.min.z;
      const sy = box.max.y - box.min.y + h;
      s.g.position.set((box.min.x + box.max.x) / 2, box.min.y + sy / 2, (box.min.z + box.max.z) / 2);
      (s.g.children[0] as THREE.Mesh).scale.set(sx * 1.15, sy, 1);
      (s.g.children[1] as THREE.Mesh).scale.set(sz * 1.15 + 0.05, sy, 1);
      s.mats.forEach((m) => {
        m.uniforms.time.value = t;
        m.uniforms.amp.value = 0.85 * amp;
      });
      s.g.visible = amp > 0.002;
    }

    // halos
    for (const h of halos) {
      const n = nodes[h.id];
      const p = byId[h.id];
      const st = evalPart(scene, p, t);
      const box = n.localBox.clone().applyMatrix4(n.node.matrixWorld);
      box.getCenter(h.sprite.position);
      const sz = box.getSize(tmpS);
      const isLamp = p.type === 'lamp';
      const level = isLamp ? (anims.some((a) => a.type === 'glow' && a.part === p.id) ? st.glow : 1) : st.glow;
      // with real bloom the sprites only need to suggest a glow, so they are smaller and fainter
      const base = isLamp ? 0.12 + (p.radius ?? 0.03) * 5 : Math.max(sz.x, sz.y, sz.z) * (bloomOn ? 1.1 : 1.6);
      h.sprite.scale.setScalar(base * (bloomOn && isLamp ? 0.6 : 1));
      const mat = h.sprite.material as THREE.SpriteMaterial;
      if (!isLamp) mat.color.set(st.glowColor ?? '#ff8a2a');
      mat.opacity = Math.min(1, (isLamp ? 0.3 : 0.45) * level) * (n.node.visible ? 1 : 0) * (bloomOn ? 0.45 : 1);
      h.sprite.visible = mat.opacity > 0.003;
    }
  };

  const dispose = () => {
    root.traverse((o) => {
      const m = o as THREE.Mesh;
      if (m.geometry) m.geometry.dispose();
    });
  };
  update(0);
  return {root, update, dispose};
};

const isGlowMat = (m: THREE.Material) => !!m.userData.glow;

/** matrix of `o` relative to `stop` (an ancestor), from the objects' own local transforms */
const relMatrix = (o: THREE.Object3D, stop: THREE.Object3D) => {
  const mm = new THREE.Matrix4();
  let cur: THREE.Object3D | null = o;
  while (cur && cur !== stop) {
    cur.updateMatrix();
    mm.premultiply(cur.matrix);
    cur = cur.parent;
  }
  return mm;
};

/** area-weighted random points on the meshes' surfaces, in `frame`'s coordinates, with a birth time and size each */
const crystalPoints = (meshes: THREE.Mesh[], frame: THREE.Object3D, n: number, seed: number) => {
  const rnd = seeded(seed);
  const tris: {a: THREE.Vector3; b: THREE.Vector3; c: THREE.Vector3; nrm: THREE.Vector3; area: number}[] = [];
  for (const me of meshes) {
    if ((me.material as THREE.Material).transparent) continue;
    const g = me.geometry;
    const pos = g.getAttribute('position');
    if (!pos) continue;
    const mm = relMatrix(me, frame);
    const idx = g.index;
    const triCount = idx ? idx.count / 3 : pos.count / 3;
    const step = Math.max(1, Math.floor(triCount / 4000));
    for (let i = 0; i < triCount; i += step) {
      const ia = idx ? idx.getX(3 * i) : 3 * i;
      const ib = idx ? idx.getX(3 * i + 1) : 3 * i + 1;
      const ic = idx ? idx.getX(3 * i + 2) : 3 * i + 2;
      const a = new THREE.Vector3().fromBufferAttribute(pos, ia).applyMatrix4(mm);
      const b = new THREE.Vector3().fromBufferAttribute(pos, ib).applyMatrix4(mm);
      const c = new THREE.Vector3().fromBufferAttribute(pos, ic).applyMatrix4(mm);
      const nrm = new THREE.Vector3().subVectors(b, a).cross(new THREE.Vector3().subVectors(c, a));
      const area = nrm.length() / 2;
      if (area < 1e-9) continue;
      tris.push({a, b, c, nrm: nrm.normalize(), area});
    }
  }
  const total = tris.reduce((s, x) => s + x.area, 0);
  const P = new Float32Array(n * 3);
  const B = new Float32Array(n);
  const S = new Float32Array(n);
  for (let i = 0; i < n && tris.length; i++) {
    let r = rnd() * total;
    let tri = tris[0];
    for (const x of tris) {
      r -= x.area;
      if (r <= 0) {
        tri = x;
        break;
      }
    }
    let u = rnd();
    let v = rnd();
    if (u + v > 1) (u = 1 - u), (v = 1 - v);
    const p = tri.a.clone().addScaledVector(new THREE.Vector3().subVectors(tri.b, tri.a), u).addScaledVector(new THREE.Vector3().subVectors(tri.c, tri.a), v).addScaledVector(tri.nrm, 0.003);
    P.set([p.x, p.y, p.z], i * 3);
    B[i] = rnd() * 0.8;
    S[i] = 0.006 + 0.012 * rnd() * rnd();
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(P, 3));
  g.setAttribute('birth', new THREE.BufferAttribute(B, 1));
  g.setAttribute('sz', new THREE.BufferAttribute(S, 1));
  return g;
};

const crystalMaterial = (color: string, pixelRatio: number) =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    clipping: true,
    uniforms: {map: {value: crystalTex()}, progress: {value: 0}, time: {value: 0}, col: {value: new THREE.Color(color)}, scale: {value: (1920 * pixelRatio) / (2 * Math.tan((19 * Math.PI) / 180))}},
    vertexShader: `attribute float birth; attribute float sz; uniform float progress; uniform float scale; uniform float time; varying float vA; varying float vR;
      #include <clipping_planes_pars_vertex>
      void main(){
        #include <begin_vertex>
        #include <project_vertex>
        #include <clipping_planes_vertex>
        float g = smoothstep(birth, birth + 0.22, progress);
        vA = g * (0.75 + 0.25 * sin(time * 3.0 + birth * 40.0));
        vR = birth * 37.0;
        gl_PointSize = max(0.0, sz * g * scale / -mvPosition.z);
      }`,
    fragmentShader: `uniform sampler2D map; uniform vec3 col; varying float vA; varying float vR;
      #include <clipping_planes_pars_fragment>
      void main(){
        #include <clipping_planes_fragment>
        vec2 p = gl_PointCoord - 0.5; float c = cos(vR), s = sin(vR);
        vec2 q = vec2(c*p.x - s*p.y, s*p.x + c*p.y) + 0.5;
        float a = texture2D(map, q).a * vA;
        if (a < 0.02) discard;
        gl_FragColor = vec4(col * 1.25, a);
      }`,
  });
