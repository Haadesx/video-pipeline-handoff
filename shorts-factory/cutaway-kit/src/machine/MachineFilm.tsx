import React from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useFrame, useThree} from '@react-three/fiber';
import {EffectComposer} from 'three/examples/jsm/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/examples/jsm/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/examples/jsm/postprocessing/OutputPass.js';
import * as THREE from 'three';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import type {Grade, MachineScene, Word} from './types';
import {buildFg, type FgFrame} from './fg';
import {applyPose, buildTimeline, cameraAt, partById, projectToScreen, sceneFrames, shotAt, worldPoint, type CamPose} from './eval';
import {buildEnv} from './env';
import {buildWorld} from './world';
import {Callout, autoOffset} from '../kit/Callout';
import {Captions} from '../kit/Captions';
import {SfxTrack, type Cue} from '../kit/Sfx';
import {Pill} from './Pill';

// MachineFilm: a machine.json scene rendered with three.js (code-built parts,
// procedural environment, deterministic animation), plus the kit's overlays:
// 3D-anchored callouts, a top pill label, chunked captions and SFX.

// times: optional list of film times (s); frame i then shows times[i] (quick stills / contact sheets)
export type MachineFilmProps = {scene: MachineScene; debug?: boolean; times?: number[]};

const ACCENT = '#ffd84d';
const FONT = '"Inter Display", "Inter", "Helvetica Neue", Arial, sans-serif';

// ---------------------------------------------------------------- 3D stage
const Stage: React.FC<{scene: MachineScene; t: number; pose: CamPose; fg: FgFrame}> = ({scene, t, pose, fg}) => {
  const {gl, scene: three, camera, size} = useThree();
  const env = React.useMemo(() => buildEnv(scene), [scene]);
  const world = React.useMemo(() => buildWorld(scene), [scene]);
  const fgl = React.useMemo(() => buildFg(scene.render?.pixelRatio ?? 1), [scene]);
  const envMap = React.useMemo(() => {
    const pm = new THREE.PMREMGenerator(gl);
    const rt = pm.fromScene(new RoomEnvironment(), 0.04);
    pm.dispose();
    return rt;
  }, [gl]);
  const bloom = scene.render?.bloom;
  const composer = React.useMemo(() => {
    if (!bloom) return null;
    const pr = gl.getPixelRatio();
    const rt = new THREE.WebGLRenderTarget(size.width * pr, size.height * pr, {type: THREE.HalfFloatType, samples: scene.render?.antialias === false ? 0 : 4});
    const c = new EffectComposer(gl, rt);
    c.setPixelRatio(pr);
    c.setSize(size.width, size.height);
    c.addPass(new RenderPass(three, camera));
    // bloom works on a half-resolution chain internally; strength/radius/threshold from the scene
    c.addPass(new UnrealBloomPass(new THREE.Vector2(size.width * pr * 0.5, size.height * pr * 0.5), bloom.strength ?? 0.6, bloom.radius ?? 0.5, bloom.threshold ?? 0.82));
    c.addPass(new OutputPass());
    return c;
  }, [bloom, gl, three, camera, size.width, size.height, scene.render?.antialias]);
  React.useEffect(() => () => {
    world.dispose();
    envMap.dispose();
    composer?.dispose();
  }, [world, envMap, composer]);
  // with bloom, this (priority 1) replaces R3F's own render
  useFrame(() => {
    if (composer) composer.render();
  }, composer ? 1 : 0);

  // everything below is a pure function of t, applied before R3F renders the frame
  gl.localClippingEnabled = true;
  gl.toneMapping = THREE.ACESFilmicToneMapping;
  gl.toneMappingExposure = env.exposure;
  gl.shadowMap.enabled = scene.render?.shadows !== false;
  gl.shadowMap.type = scene.render?.softShadows === false ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap;
  three.environment = envMap.texture;
  three.environmentIntensity = env.envIntensity;
  three.background = env.background;
  three.fog = env.fog;
  world.update(t);
  fgl.update(scene, fg);
  applyPose(camera as THREE.PerspectiveCamera, pose);
  lensGuard(world.root, camera as THREE.PerspectiveCamera, pose.target, scene.render?.lensGuard);

  return (
    <>
      <primitive object={env.group} />
      <primitive object={world.root} />
      <primitive object={fgl.points} />
    </>
  );
};

// ---------------------------------------------------------------- lens guard
// Measured: ~0.5 s of one-colour frames in the fridge film, where the planned camera path ran through a jar lid
// or behind a cabinet wall. Game-engine camera collision: look along the line of sight (camera -> target).
// A small prop in the way, or one the lens is inside of, is hidden for that frame; a large solid part in the
// way pulls the camera forward to just past it. Cut-open (clipped) and see-through parts are ignored.
// Pure function of the pose and t, so renders stay deterministic.
const _c = new THREE.Vector3();
const _d = new THREE.Vector3();
const _ray = new THREE.Raycaster();
const _inv = new THREE.Matrix4();
type Guard = {margin?: number; maxRadius?: number; thin?: number; push?: boolean} | false | undefined;
const solid = (m: THREE.Mesh) => {
  const mats = Array.isArray(m.material) ? m.material : [m.material];
  return mats.every((x) => x && !x.transparent && !(x.clippingPlanes && x.clippingPlanes.length) && (x.opacity ?? 1) >= 0.99);
};
const lensGuard = (root: THREE.Object3D, cam: THREE.PerspectiveCamera, target: THREE.Vector3, opt: Guard) => {
  if (opt === false) return;
  const margin = opt?.margin ?? 0.05;
  const maxR = opt?.maxRadius ?? 0.35;
  const thin = opt?.thin ?? 0.15;
  root.updateMatrixWorld(true);
  const meshes: THREE.Mesh[] = [];
  root.traverse((o) => {
    const m = o as THREE.Mesh;
    if (!m.isMesh || !m.geometry) return;
    if (m.userData.lensHidden) {
      m.visible = true;
      m.userData.lensHidden = false;
    }
    if (m.visible) meshes.push(m);
  });
  const radius = (m: THREE.Mesh) => {
    if (!m.geometry.boundingSphere) m.geometry.computeBoundingSphere();
    return m.geometry.boundingSphere!.radius * m.matrixWorld.getMaxScaleOnAxis();
  };
  const hide = (m: THREE.Mesh) => {
    m.visible = false;
    m.userData.lensHidden = true;
  };
  // 1. small props touching the lens
  for (const m of meshes) {
    const r = radius(m);
    if (r > maxR) continue;
    _c.copy(m.geometry.boundingSphere!.center).applyMatrix4(m.matrixWorld);
    if (_c.distanceTo(cam.position) < r + cam.near + margin) hide(m);
  }
  // 1b. thin parts (doors, panels, shelves, walls) the lens is inside of: their box, in their own frame
  for (const m of meshes) {
    if (!m.visible) continue;
    if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
    const bb = m.geometry.boundingBox!;
    const sc = new THREE.Vector3().setFromMatrixScale(m.matrixWorld);
    const sz = bb.getSize(new THREE.Vector3()).multiply(sc);
    if (Math.min(sz.x, sz.y, sz.z) > thin) continue;
    _c.copy(cam.position).applyMatrix4(_inv.copy(m.matrixWorld).invert());
    const pad = (cam.near + margin) / Math.max(1e-6, Math.min(sc.x, sc.y, sc.z));
    if (_c.x > bb.min.x - pad && _c.x < bb.max.x + pad && _c.y > bb.min.y - pad && _c.y < bb.max.y + pad && _c.z > bb.min.z - pad && _c.z < bb.max.z + pad) hide(m);
  }
  // 2. anything solid between the lens and the target
  const dist = _d.subVectors(target, cam.position).length();
  if (dist < 1e-4) return;
  _ray.set(cam.position, _d.normalize());
  _ray.near = 0;
  _ray.far = dist * 0.85;
  const hits = _ray.intersectObjects(meshes.filter((m) => m.visible), false);
  let pushTo = 0;
  for (const h of hits) {
    const m = h.object as THREE.Mesh;
    if (!solid(m)) continue;
    if (radius(m) <= maxR) hide(m);
    else if (opt?.push !== false && !pushTo) pushTo = h.distance;
  }
  if (pushTo) {
    cam.position.addScaledVector(_d, Math.min(pushTo + margin, dist * 0.85));
    cam.updateMatrixWorld(true);
  }
};

// ---------------------------------------------------------------- colour grade (CSS on the 3D layer only)
const gradeAt = (scene: MachineScene, si: number, u: number): Required<Omit<Grade, 'tint'>> & {tint: string} => {
  const base = scene.grade ?? {};
  const g = {...base, ...(scene.shots[si].grade ?? {})};
  const to = scene.shots[si].grade?.to;
  const v = (k: 'exposure' | 'saturation' | 'contrast' | 'tintAmount', def: number) => {
    const a = (g[k] as number | undefined) ?? def;
    const b = (to?.[k] as number | undefined) ?? a;
    return a + (b - a) * u;
  };
  let tint = g.tint ?? '#ffffff';
  if (to?.tint) tint = '#' + new THREE.Color(tint).lerp(new THREE.Color(to.tint), u).getHexString();
  return {exposure: v('exposure', 1), saturation: v('saturation', 1), contrast: v('contrast', 1), tintAmount: v('tintAmount', 0), tint};
};

// ---------------------------------------------------------------- captions + sfx helpers
export const linesToWords = (lines: {at: number; text: string; out?: number}[], total: number): Word[] => {
  const out: Word[] = [];
  const sorted = [...lines].sort((a, b) => a.at - b.at);
  sorted.forEach((l, i) => {
    const end = l.out ?? (sorted[i + 1] ? sorted[i + 1].at - 0.12 : total - 0.1);
    const ws = l.text.split(/\s+/).filter(Boolean);
    const weights = ws.map((w) => w.length + 2.5);
    const sum = weights.reduce((a, b) => a + b, 0);
    let c = l.at;
    ws.forEach((w, j) => {
      const d = ((end - l.at) * weights[j]) / sum;
      out.push({text: w, start: +c.toFixed(3), end: +(c + d).toFixed(3)});
      c += d;
    });
  });
  return out;
};

const collectCues = (s: MachineScene, starts: number[]): Cue[] => {
  const KIT = ['whoosh', 'whip', 'pop', 'tick', 'zap', 'hum', 'riser', 'thud'];
  const raw: Cue[] = (s.sfx ?? []).filter((c) => KIT.includes(c.kind)).map((c) => ({t: c.at, kind: c.kind as Cue['kind'], gain: c.gain ?? 1, why: 'explicit'}));
  if (s.audio?.autoSfx !== false) {
    s.shots.forEach((sh, i) => {
      if (i > 0) raw.push({t: starts[i], kind: 'whoosh', gain: 0.5, why: `cut ${sh.id}`});
      for (const c of sh.callouts ?? []) raw.push({t: starts[i] + (c.at ?? 0.3), kind: 'pop', gain: 0.6, why: `callout ${c.text}`});
      if (sh.pill) raw.push({t: starts[i] + (sh.pill.at ?? 0.2), kind: 'tick', gain: 0.8, why: 'pill'});
    });
    for (const a of s.anims ?? []) if (a.type === 'section') raw.push({t: a.at, kind: 'riser', gain: 0.5, why: 'section'});
  }
  raw.sort((a, b) => a.t - b.t);
  const kept: Cue[] = [];
  for (const c of raw) {
    const last = kept[kept.length - 1];
    if (last && c.t - last.t < 0.25) {
      if (c.why === 'explicit') kept[kept.length - 1] = c;
      continue;
    }
    kept.push(c);
  }
  return kept;
};

// ---------------------------------------------------------------- film
export const MachineFilm: React.FC<MachineFilmProps> = ({scene, debug, times}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const t = times ? times[Math.min(frame, times.length - 1)] : frame / fps;
  const tl = React.useMemo(() => buildTimeline(scene), [scene]);
  const byId = React.useMemo(() => partById(scene), [scene]);
  const pose = cameraAt(scene, byId, tl, t);
  const cam = applyPose(new THREE.PerspectiveCamera(), pose);
  const si = shotAt(tl, t);
  const shot = scene.shots[si];
  const lt = t - tl.starts[si];
  const words = React.useMemo(() => scene.captions?.words ?? linesToWords(scene.captions?.lines ?? [], tl.total), [scene, tl.total]);
  const emphasis = React.useMemo(() => [...(scene.captions?.emphasis ?? []), ...(scene.captions?.lines ?? []).map((l) => l.key).filter((k): k is string => !!k)], [scene]);
  const cues = React.useMemo(() => collectCues(scene, tl.starts), [scene, tl.starts]);
  const r = scene.render ?? {};
  // foreground layer frame: a box between the camera and its target, fixed for the shot (taken mid-shot)
  const fg = React.useMemo<FgFrame>(() => {
    const mid = cameraAt(scene, byId, tl, tl.starts[si] + scene.shots[si].duration * 0.5);
    const dist = mid.pos.distanceTo(mid.target);
    return {si, lt: 0, center: mid.pos.clone().lerp(mid.target, 0.42), extent: Math.max(0.12, dist * 0.55), cam: mid.pos.clone()};
  }, [scene, byId, tl, si]);
  const fgNow: FgFrame = {...fg, lt, cam: pose.pos};
  const gr = gradeAt(scene, si, Math.min(1, Math.max(0, lt / shot.duration)));
  const filter = `brightness(${gr.exposure.toFixed(3)}) contrast(${gr.contrast.toFixed(3)}) saturate(${gr.saturation.toFixed(3)})`;

  return (
    <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
      <AbsoluteFill style={{filter}}>
        <ThreeCanvas width={width} height={height} dpr={r.pixelRatio ?? 1} gl={{antialias: r.bloom ? false : r.antialias ?? true, powerPreference: 'high-performance'}} shadows={r.shadows === false ? false : r.softShadows === false ? true : 'soft'} camera={{fov: 38, near: 0.02, far: 400, position: [0, 1.5, 4]}}>
          <Stage scene={scene} t={t} pose={pose} fg={fgNow} />
        </ThreeCanvas>
        {gr.tintAmount > 0.001 ? <AbsoluteFill style={{background: gr.tint, mixBlendMode: 'soft-light', opacity: Math.min(1, gr.tintAmount)}} /> : null}
      </AbsoluteFill>

      {(shot.callouts ?? []).map((c, i) => {
        const p = projectToScreen(cam, worldPoint(scene, byId, c.part, t, c.offset ?? [0, 0, 0]));
        if (!p.visible) return null;
        const off = autoOffset(p.x, p.y, c.side, i);
        // keep tags above the caption band (captions sit around y 1350)
        const capTop = (scene.captions?.y ?? 1350) - 110;
        if (p.y + off.dy > capTop - 40) off.dy = Math.min(off.dy, capTop - 40 - p.y);
        const at = c.at ?? 0.3;
        return (
          <Callout
            key={`${shot.id}-${i}`}
            text={c.text.toUpperCase()}
            x={p.x}
            y={p.y}
            dx={off.dx}
            dy={off.dy}
            f={Math.round((lt - at) * fps)}
            fOut={Math.round(((c.out ?? shot.duration) - at) * fps)}
            accent={ACCENT}
            font={FONT}
            fps={fps}
          />
        );
      })}

      {shot.pill ? <Pill text={shot.pill.text} f={Math.round((lt - (shot.pill.at ?? 0.2)) * fps)} fOut={Math.round(((shot.pill.out ?? shot.duration) - (shot.pill.at ?? 0.2)) * fps)} fps={fps} accent={ACCENT} font={FONT} /> : null}

      {words.length ? <Captions words={words} t={t} mode="chunk" style={{y: scene.captions?.y ?? 1350, emphasis, maxWords: 4, maxChars: 22}} accent={ACCENT} font={FONT} /> : null}

      {/* finish: soft vignette, no grain (motion metrics measure real motion) */}
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 46%, rgba(0,0,0,0) 58%, rgba(0,0,0,0.28) 100%)', pointerEvents: 'none'}} />

      {debug ? (
        <div style={{position: 'absolute', left: 24, top: 24, color: '#f0f', font: '700 28px monospace'}}>
          {shot.id} t={t.toFixed(2)} cam=({pose.pos.x.toFixed(2)},{pose.pos.y.toFixed(2)},{pose.pos.z.toFixed(2)}) fov={pose.fov.toFixed(0)}
        </div>
      ) : null}

      {scene.audio?.narration ? <Audio src={staticFile(scene.audio.narration)} /> : null}
      {scene.audio?.music ? <Audio src={staticFile(scene.audio.music)} volume={Math.pow(10, (scene.audio.musicGainDb ?? -22) / 20)} /> : null}
      {times ? null : <SfxTrack cues={cues} fps={fps} gainDb={scene.audio?.sfxGainDb ?? -10} />}
    </AbsoluteFill>
  );
};

export const machineFrames = sceneFrames;
