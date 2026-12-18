import React from 'react';
import {Audio, Sequence, staticFile} from 'remotion';
import type {SfxKind, World} from '../world/types';
import type {Timeline} from '../world/camera';

// Sound effects tied to on-screen events (Moreno & Mayer 2000: extra sound
// helps only when it belongs to what is shown; see research notes). The
// event-to-sound mapping and the 0.25 s minimum gap are OUR defaults, not a
// published rule — tune by ear. Files come from tools/synth_sfx.py (generated,
// no downloads, no licence questions).

export type Cue = {t: number; kind: SfxKind; gain: number; why: string};

const PRIORITY: Record<SfxKind, number> = {whip: 5, whoosh: 4, zap: 3, pop: 2, thud: 2, riser: 1, tick: 1, hum: 0};

export const collectCues = (w: World, tl: Timeline): Cue[] => {
  const auto = w.audio?.autoSfx !== false;
  const raw: Cue[] = [];
  w.shots.forEach((s, i) => {
    const t0 = tl.starts[i];
    for (const c of s.sfx ?? []) raw.push({t: t0 + c.at, kind: c.kind, gain: c.gain ?? 1, why: 'explicit'});
    if (!auto) return;
    const tr = s.transition?.type ?? (i === 0 ? 'cut' : 'move');
    if (i > 0 && tr === 'move') raw.push({t: t0, kind: 'whoosh', gain: 0.8, why: `${s.id} camera move`});
    if (tr === 'whip') raw.push({t: t0, kind: 'whip', gain: 1, why: `${s.id} whip`});
    for (const c of s.callouts ?? []) raw.push({t: t0 + c.at, kind: 'pop', gain: 0.7, why: `${s.id} callout ${c.text}`});
    for (const f of s.fx ?? []) {
      if (f.type === 'trace') raw.push({t: t0 + f.at, kind: 'zap', gain: 0.7, why: `${s.id} trace`});
      else if (f.type === 'highlight' || f.type === 'glow') raw.push({t: t0 + f.at, kind: 'tick', gain: 0.8, why: `${s.id} ${f.type}`});
      else if (f.type === 'pulse') raw.push({t: t0 + f.at, kind: 'thud', gain: 0.7, why: `${s.id} pulse`});
    }
  });
  raw.sort((a, b) => a.t - b.t || PRIORITY[b.kind] - PRIORITY[a.kind]);
  const kept: Cue[] = [];
  for (const c of raw) {
    const last = kept[kept.length - 1];
    if (last && c.t - last.t < 0.25) {
      if (c.why === 'explicit' || PRIORITY[c.kind] > PRIORITY[last.kind]) kept[kept.length - 1] = c;
      continue;
    }
    kept.push(c);
  }
  return kept;
};

const dbToGain = (db: number) => Math.pow(10, db / 20);

export const SfxTrack: React.FC<{cues: Cue[]; fps: number; gainDb: number}> = ({cues, fps, gainDb}) => (
  <>
    {cues.map((c, i) => (
      <Sequence key={i} from={Math.max(0, Math.round(c.t * fps))} layout="none">
        <Audio src={staticFile(`sfx/${c.kind}.wav`)} volume={Math.min(1, c.gain * dbToGain(gainDb))} />
      </Sequence>
    ))}
  </>
);
