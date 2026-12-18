import React from 'react';
import {AbsoluteFill, Audio, Img, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {World} from '../world/types';
import {buildTimeline, cameraAt, layerXform, project, shotIndexAt} from '../world/camera';
import {PROC} from '../sets/registry';
import {FxLayer} from './fx/Fx';
import {Callout, autoOffset} from './Callout';
import {Captions} from './Captions';
import {SfxTrack, collectCues} from './Sfx';

// One persistent set, many camera views. Layers are full-set planes placed by
// the camera rig each frame (WorldFilm parallax rule); FX are drawn inside the
// layer of the part they belong to; callout dots are projected through the
// same layer transform; tags, captions and finish are screen-fixed.

export type WorldSceneProps = {world: World; debug?: boolean};

export const WorldScene: React.FC<WorldSceneProps> = ({world, debug}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const tl = React.useMemo(() => buildTimeline(world), [world]);
  const cues = React.useMemo(() => collectCues(world, tl), [world, tl]);
  const cam = cameraAt(world, tl, t);
  const si = shotIndexAt(tl, t);
  const shot = world.shots[si];
  const lt = t - tl.starts[si];
  const {width: SW, height: SH, layers} = world.set;
  const accent = world.style?.accent ?? '#FFD21F';
  const font = world.style?.font ?? '"Inter Display", "Inter", "Helvetica Neue", Arial, sans-serif';
  const depthOf = Object.fromEntries(layers.map((l) => [l.id, l.depth]));
  const xf = (layerId: string) => layerXform(cam.pose, depthOf[layerId] ?? 1, SW, SH, world.set.parallax ?? 'depth');

  // speed blur: only while the camera is really travelling (whips mostly)
  const blur = cam.whip ? Math.min(14, cam.speed / 6) : cam.speed > 45 ? Math.min(6, (cam.speed - 45) / 10) : 0;
  const rot = (cam.pose.rot ?? 0) + cam.shakePx.dr;

  const fxFor = (layerId: string) =>
    (shot.fx ?? []).filter((f) => ('layer' in f ? f.layer : world.anchors[(f as {anchor: string}).anchor]?.layer) === layerId);

  return (
    <AbsoluteFill style={{background: world.set.background ?? '#04060e', overflow: 'hidden'}}>
      <AbsoluteFill
        style={{
          transform: `translate(${cam.shakePx.dx}px, ${cam.shakePx.dy}px) rotate(${rot}deg) scale(${1 + Math.abs(rot) * 0.012})`,
          filter: blur > 0.3 ? `blur(${blur.toFixed(2)}px)` : undefined,
        }}
      >
        {layers.map((L) => {
          const x = xf(L.id);
          const Proc = L.proc ? PROC[L.proc] : null;
          if (L.proc && !Proc) throw new Error(`unknown procedural layer ${L.proc}`);
          return (
            <div
              key={L.id}
              style={{
                position: 'absolute',
                left: 0,
                top: 0,
                width: SW,
                height: SH,
                transformOrigin: '0 0',
                transform: `matrix(${x.s}, 0, 0, ${x.s}, ${x.tx}, ${x.ty})`,
                opacity: L.opacity ?? 1,
                filter: L.blur ? `blur(${L.blur / x.s}px)` : undefined,
              }}
            >
              {Proc ? <Proc /> : L.src ? <Img src={staticFile(L.src)} style={{width: SW, height: SH}} /> : null}
              <FxLayer fx={fxFor(L.id)} anchors={world.anchors} t={lt} end={shot.duration} accent={accent} />
            </div>
          );
        })}
      </AbsoluteFill>

      {(shot.callouts ?? []).map((c, i) => {
        const a = world.anchors[c.anchor];
        if (!a) throw new Error(`callout anchor "${c.anchor}" missing`);
        const p = project(a, xf(a.layer));
        const off = c.tag ? {dx: c.tag[0] - p.x, dy: c.tag[1] - p.y} : c.dx != null || c.dy != null ? {dx: c.dx ?? 0, dy: c.dy ?? 0} : autoOffset(p.x, p.y, c.side, i);
        const outT = c.out ?? shot.duration;
        return (
          <Callout
            key={`${shot.id}-${i}`}
            text={c.text}
            x={p.x + cam.shakePx.dx}
            y={p.y + cam.shakePx.dy}
            dx={off.dx}
            dy={off.dy}
            f={Math.round((lt - c.at) * fps)}
            fOut={Math.round((outT - c.at) * fps)}
            kind={c.kind}
            accent={accent}
            font={font}
            fps={fps}
          />
        );
      })}

      {world.words?.length ? <Captions words={world.words} t={t} style={world.captions} accent={accent} font={font} /> : null}

      {/* finish: soft vignette only (no animated grain, so motion QC measures real motion) */}
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.32) 100%)'}} />

      {debug ? (
        <AbsoluteFill>
          {Object.entries(world.anchors).map(([id, a]) => {
            const p = project(a, xf(a.layer));
            return (
              <div key={id} style={{position: 'absolute', left: p.x - 6, top: p.y - 6, width: 12, height: 12, background: '#f0f', borderRadius: 6}}>
                <span style={{position: 'absolute', left: 14, top: -8, color: '#f0f', font: '700 22px sans-serif', whiteSpace: 'nowrap'}}>{id}</span>
              </div>
            );
          })}
          <div style={{position: 'absolute', left: 20, top: 20, color: '#f0f', font: '700 26px monospace'}}>
            {shot.id} t={t.toFixed(2)} z={cam.pose.z.toFixed(2)} v={cam.speed.toFixed(1)}
          </div>
        </AbsoluteFill>
      ) : null}

      {world.audio?.narration ? <Audio src={staticFile(world.audio.narration)} /> : null}
      {world.audio?.music ? <Audio src={staticFile(world.audio.music)} volume={Math.pow(10, (world.audio.musicGainDb ?? -22) / 20)} /> : null}
      <SfxTrack cues={cues} fps={fps} gainDb={world.audio?.sfxGainDb ?? -8} />
    </AbsoluteFill>
  );
};

export const worldFrames = (w: World) => Math.round(w.shots.reduce((s, x) => s + x.duration, 0) * (w.fps ?? 30));
