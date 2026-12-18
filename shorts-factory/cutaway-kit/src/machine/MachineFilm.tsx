import React from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useThree} from '@react-three/fiber';
import * as THREE from 'three';
import {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
import type {MachineScene, Word} from './types';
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
const Stage: React.FC<{scene: MachineScene; t: number; pose: CamPose}> = ({scene, t, pose}) => {
  const {gl, scene: three, camera} = useThree();
  const env = React.useMemo(() => buildEnv(scene), [scene]);
  const world = React.useMemo(() => buildWorld(scene), [scene]);
  const envMap = React.useMemo(() => {
    const pm = new THREE.PMREMGenerator(gl);
    const rt = pm.fromScene(new RoomEnvironment(), 0.04);
    pm.dispose();
    return rt;
  }, [gl]);
  React.useEffect(() => () => {
    world.dispose();
    envMap.dispose();
  }, [world, envMap]);

  // everything below is a pure function of t, applied before R3F renders the frame
  gl.localClippingEnabled = true;
  gl.toneMapping = THREE.ACESFilmicToneMapping;
  gl.toneMappingExposure = env.exposure;
  gl.shadowMap.enabled = scene.render?.shadows !== false;
  gl.shadowMap.type = THREE.PCFSoftShadowMap;
  three.environment = envMap.texture;
  three.environmentIntensity = env.envIntensity;
  three.background = env.background;
  three.fog = env.fog;
  world.update(t);
  applyPose(camera as THREE.PerspectiveCamera, pose);

  return (
    <>
      <primitive object={env.group} />
      <primitive object={world.root} />
    </>
  );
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
  const raw: Cue[] = (s.sfx ?? []).map((c) => ({t: c.at, kind: c.kind, gain: c.gain ?? 1, why: 'explicit'}));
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

  return (
    <AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
      <ThreeCanvas width={width} height={height} dpr={r.pixelRatio ?? 1} gl={{antialias: r.antialias ?? true, powerPreference: 'high-performance'}} shadows={r.shadows === false ? false : "soft"} camera={{fov: 38, near: 0.02, far: 400, position: [0, 1.5, 4]}}>
        <Stage scene={scene} t={t} pose={pose} />
      </ThreeCanvas>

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
