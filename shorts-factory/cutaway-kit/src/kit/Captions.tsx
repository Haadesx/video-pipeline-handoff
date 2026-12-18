import React from 'react';
import {interpolate} from 'remotion';
import {EASE} from '../world/camera';
import type {CaptionChunk, CaptionStyle, Word} from '../world/types';

// Burned-in captions chunked from word timings (whisper output on the Mac).
// Sources (research/RETENTION-TARGETS.md): Netflix timed-text guide — one line
// preferred, <= 42 chars/line, <= 20 chars/s; BBC — >= ~0.3 s per word.
// Chunks here are <= maxWords words and <= maxChars characters. The word being
// spoken is drawn in the accent colour (a convention, not a cited rule).

export type Chunk = {words: Word[]; start: number; end: number};

export const chunkWords = (words: Word[], maxWords = 3, maxChars = 18): Chunk[] => {
  const out: Chunk[] = [];
  let cur: Word[] = [];
  const len = (ws: Word[]) => ws.map((w) => w.text).join(' ').length;
  for (const w of words) {
    const next = [...cur, w];
    const gap = cur.length ? w.start - cur[cur.length - 1].end : 0;
    const breakBefore = cur.length > 0 && (next.length > maxWords || len(next) > maxChars || gap > 0.3);
    if (breakBefore) {
      out.push({words: cur, start: cur[0].start, end: cur[cur.length - 1].end});
      cur = [w];
    } else cur = next;
    if (/[.!?,;:]$/.test(w.text) && cur.length) {
      out.push({words: cur, start: cur[0].start, end: cur[cur.length - 1].end});
      cur = [];
    }
  }
  if (cur.length) out.push({words: cur, start: cur[0].start, end: cur[cur.length - 1].end});
  // hold each chunk until the next one starts (no blank gaps under 0.5 s)
  out.forEach((c, i) => {
    const n = out[i + 1];
    c.end = n && n.start - c.end < 0.5 ? n.start : c.end + 0.25;
  });
  return out;
};

// ---- chunk mode (Battle Physics / NoMargin look): 2-4 words at a time, one keyword per sentence in the accent
// colour, bold white with a dark outline, about 70 % down the frame. tools/episode_to_world.py writes the chunks
// (caption_chunks / pick_keywords); this fallback follows the same rules when a world has only words.
const STOP = new Set(
  ('a an the and or but so if as at by for from in into of off on onto out over to up with without is are was were be been being am do does did ' +
    "has have had can can't could will would should may might must i you he she it we they me him her us them my your his its our their this that " +
    "these those there here then than what which who when where why how not no too very just only also even still yet ever again it's that's " +
    "there's here's you're they're we're i'm don't doesn't didn't won't isn't some any all each every both one more most much many such").split(' '),
);
const WEAK = new Set("a an the of to in on at for with from by into onto and or but so as that your my his her its our their this these is are was were be can will it's".split(' '));

// groups of 2-4 words, never ending on "a", "the", "of"...; the same costs as split_clause in episode_to_world.py
const splitClause = (texts: string[], maxWords: number): number[] => {
  const n = texts.length;
  if (n <= maxWords) return [n];
  const sizeCost: Record<number, number> = {1: 10, 2: 1, 3: 0, 4: 0.6};
  const best = [0, ...Array(n).fill(Infinity)];
  const back = Array(n + 1).fill(0);
  for (let j = 1; j <= n; j++) {
    for (let k = 1; k <= maxWords && j - k >= 0; k++) {
      const i = j - k;
      const g = texts.slice(i, j);
      const cost = best[i] + sizeCost[k] + (j < n && WEAK.has(bare(g[g.length - 1])) ? 3 : 0) + (g.join(' ').length > 22 ? 2 : 0);
      if (cost < best[j]) [best[j], back[j]] = [cost, i];
    }
  }
  const sizes: number[] = [];
  for (let j = n; j > 0; j = back[j]) sizes.push(j - back[j]);
  return sizes.reverse();
};

const bare = (s: string) => s.toLowerCase().replace(/[^\w'-]/g, '').replace(/^['-]+|['-]+$/g, '');

export const chunkCaptions = (words: Word[], keywords: string[] = [], minS = 0.35, maxWords = 4): CaptionChunk[] => {
  const prefer = new Set(keywords.map(bare));
  const keyIdx = new Set<number>();
  let sentence: number[] = [];
  words.forEach((w, i) => {
    sentence.push(i);
    if (/[.!?]['")]*$/.test(w.text) || i === words.length - 1) {
      let best = -1;
      let score = -1e9;
      for (const j of sentence) {
        const b = bare(words[j].text);
        if (!b || STOP.has(b) || b.length < 3) continue;
        const sc = b.length - (b.endsWith('ly') ? 3 : 0) + (prefer.has(b) ? 100 : 0);
        if (sc > score) [best, score] = [j, sc];
      }
      if (best >= 0) keyIdx.add(best);
      sentence = [];
    }
  });
  const clauses: number[][] = [];
  let part: number[] = [];
  words.forEach((w, i) => {
    part.push(i);
    const n = words[i + 1];
    if (/[.,!?;:\u2014\u2026]['")]*$/.test(w.text) || (n && n.start - w.end > 0.45)) {
      clauses.push(part);
      part = [];
    }
  });
  if (part.length) clauses.push(part);
  type C = {idx: number[]; start: number; end: number};
  const cs: C[] = [];
  for (const c of clauses) {
    let at = 0;
    for (const size of splitClause(c.map((j) => words[j].text), maxWords)) {
      const g = c.slice(at, at + size);
      at += size;
      cs.push({idx: g, start: words[g[0]].start, end: words[g[g.length - 1]].end});
    }
  }
  cs.forEach((c, i) => {
    const n = cs[i + 1];
    c.end = n ? (n.start - c.end < 0.5 ? n.start : c.end + 0.25) : c.end + 0.25;
  });
  for (let i = 0; cs.length > 1 && i < cs.length; ) {
    const c = cs[i];
    if (c.end - c.start >= minS) {
      i++;
      continue;
    }
    const l = i > 0 ? cs[i - 1] : undefined;
    const r = i + 1 < cs.length ? cs[i + 1] : undefined;
    if (l && (!r || l.idx.length <= r.idx.length)) {
      l.idx.push(...c.idx);
      l.end = c.end;
    } else if (r) {
      r.idx = [...c.idx, ...r.idx];
      r.start = c.start;
    }
    cs.splice(i, 1);
    i = Math.max(0, i - 1);
  }
  return cs.map((c) => ({start: c.start, end: c.end, words: c.idx.map((j) => words[j].text), key: c.idx.findIndex((j) => keyIdx.has(j))}));
};

const ChunkCaption: React.FC<{chunks: CaptionChunk[]; t: number; style?: CaptionStyle; accent: string; font: string}> = ({chunks, t, style, accent, font}) => {
  const c = chunks.find((k) => t >= k.start && t < k.end);
  if (!c) return null;
  const pop = interpolate(t - c.start, [0, 0.1], [0.86, 1], {extrapolateRight: 'clamp', easing: EASE.decel});
  const lift = interpolate(t - c.start, [0, 0.1], [14, 0], {extrapolateRight: 'clamp', easing: EASE.decel});
  const size = style?.size ?? 96;
  return (
    <div style={{position: 'absolute', left: 70, right: 70, top: (style?.y ?? 1344) - size / 2, display: 'flex', justifyContent: 'center'}}>
      <div
        style={{
          fontFamily: style?.font ?? font,
          fontWeight: 900,
          fontSize: size,
          lineHeight: 1.02,
          letterSpacing: '-0.01em',
          textTransform: 'uppercase',
          textAlign: 'center',
          color: '#fff',
          transform: `translateY(${lift}px) scale(${pop}) scaleX(0.88)`,
          WebkitTextStroke: '14px #0B0B0B',
          paintOrder: 'stroke fill',
          textShadow: '0 7px 0 rgba(0,0,0,0.55), 0 0 24px rgba(0,0,0,0.35)',
        }}
      >
        {c.words.map((w, i) => (
          <span key={i} style={{color: i === c.key ? style?.accent ?? accent : '#fff'}}>
            {w}
            {i < c.words.length - 1 ? ' ' : ''}
          </span>
        ))}
      </div>
    </div>
  );
};

// `mode` prop (MachineFilm) and `style.mode` (WorldFilm, from episode_to_world.py) select the same chunk
// renderer; in chunk mode `style.emphasis` doubles as the keyword list when no keywords are given.
export const Captions: React.FC<{words: Word[]; t: number; style?: CaptionStyle; accent: string; font: string; mode?: 'karaoke' | 'line' | 'chunk'}> = ({words, t, style, accent, font, mode}) => {
  const chunkMode = (mode ?? style?.mode) === 'chunk';
  const kw = style?.keywords ?? style?.emphasis ?? [];
  const made = React.useMemo(
    () => (chunkMode ? style?.chunks ?? chunkCaptions(words, kw, 0.35, style?.maxWords ?? 4) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [chunkMode, style?.chunks, kw.join('|'), style?.maxWords, words],
  );
  const chunks = React.useMemo(() => chunkWords(words, style?.maxWords ?? 3, style?.maxChars ?? 18), [words, style?.maxWords, style?.maxChars]);
  if (chunkMode) return <ChunkCaption chunks={made} t={t} style={style} accent={accent} font={font} />;
  const c = chunks.find((k) => t >= k.start && t < k.end);
  if (!c) return null;
  const pop = interpolate(t - c.start, [0, 0.12], [0.82, 1], {extrapolateRight: 'clamp', easing: EASE.decel});
  const emph = new Set((style?.emphasis ?? []).map((s) => s.toUpperCase()));
  const size = style?.size ?? 92;
  return (
    <div style={{position: 'absolute', left: 60, right: 60, top: (style?.y ?? 1330) - size / 2, display: 'flex', justifyContent: 'center'}}>
      <div
        style={{
          fontFamily: style?.font ?? font,
          fontWeight: 900,
          fontSize: size,
          lineHeight: 1.05,
          textTransform: 'uppercase',
          textAlign: 'center',
          color: '#fff',
          transform: `scale(${pop}) scaleX(0.9)`,
          WebkitTextStroke: '12px #0B0B0B',
          paintOrder: 'stroke fill',
          textShadow: '0 6px 0 rgba(0,0,0,0.45)',
        }}
      >
        {c.words.map((w, i) => {
          const clean = w.text.replace(/[^\w']/g, '').toUpperCase();
          const on = t >= w.start && t < w.end + 0.05;
          const col = emph.has(clean) || on ? style?.accent ?? accent : '#fff';
          return (
            <span key={i} style={{color: col}}>
              {w.text}
              {i < c.words.length - 1 ? ' ' : ''}
            </span>
          );
        })}
      </div>
    </div>
  );
};
