import React from 'react';
import {interpolate} from 'remotion';
import {EASE} from '../world/camera';
import type {CaptionStyle, Word} from '../world/types';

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

/**
 * mode "chunk" (MachineFilm, Battle Physics look): 2-4 words per screen in
 * sentence case, bold white with a dark outline, ONE keyword (the first
 * emphasis word in the chunk) in the accent colour, no spoken-word highlight.
 * The default mode (undefined / "karaoke") is unchanged.
 */
/** Balanced 2-4 word chunks: split at sentence/clause ends and pauses, then cut each run into near-equal pieces (no orphan words). */
export const balancedChunks = (words: Word[], maxWords = 4, maxChars = 22): Chunk[] => {
  const runs: Word[][] = [];
  let cur: Word[] = [];
  for (const w of words) {
    if (cur.length && w.start - cur[cur.length - 1].end > 0.3) (runs.push(cur), (cur = []));
    cur.push(w);
    if (/[.!?,;:]$/.test(w.text)) (runs.push(cur), (cur = []));
  }
  if (cur.length) runs.push(cur);
  const out: Chunk[] = [];
  for (const r of runs) {
    const chars = r.map((w) => w.text).join(' ').length;
    const k = Math.min(r.length, Math.max(Math.ceil(r.length / maxWords), Math.ceil(chars / maxChars)));
    let i = 0;
    for (let j = 0; j < k; j++) {
      const n = Math.round((r.length - i) / (k - j));
      const ws = r.slice(i, i + n);
      i += n;
      out.push({words: ws, start: ws[0].start, end: ws[ws.length - 1].end});
    }
  }
  out.forEach((c, i) => {
    const n = out[i + 1];
    c.end = n && n.start - c.end < 0.5 ? n.start : c.end + 0.25;
  });
  return out;
};

const ChunkCaptions: React.FC<{words: Word[]; t: number; style?: CaptionStyle; accent: string; font: string}> = ({words, t, style, accent, font}) => {
  const maxW = style?.maxWords ?? 4;
  const chunks = React.useMemo(() => balancedChunks(words, maxW, style?.maxChars ?? 22), [words, maxW, style?.maxChars]);
  const c = chunks.find((k) => t >= k.start && t < k.end);
  if (!c) return null;
  const pop = interpolate(t - c.start, [0, 0.1], [0.9, 1], {extrapolateRight: 'clamp', easing: EASE.decel});
  const emph = new Set((style?.emphasis ?? []).map((s) => s.replace(/[^\w']/g, '').toUpperCase()));
  const keyIdx = c.words.findIndex((w) => emph.has(w.text.replace(/[^\w']/g, '').toUpperCase()));
  const size = style?.size ?? 76;
  return (
    <div style={{position: 'absolute', left: 70, right: 70, top: (style?.y ?? 1350) - size / 2, display: 'flex', justifyContent: 'center'}}>
      <div
        style={{
          fontFamily: style?.font ?? font,
          fontWeight: 800,
          fontSize: size,
          lineHeight: 1.08,
          textAlign: 'center',
          color: '#fff',
          transform: `scale(${pop})`,
          WebkitTextStroke: '9px #101014',
          paintOrder: 'stroke fill',
          textShadow: '0 5px 10px rgba(0,0,0,0.45)',
          wordSpacing: '0.12em',
        }}
      >
        {c.words.map((w, i) => (
          <span key={i} style={{color: i === keyIdx ? style?.accent ?? accent : '#fff'}}>
            {w.text}
            {i < c.words.length - 1 ? ' ' : ''}
          </span>
        ))}
      </div>
    </div>
  );
};

export const Captions: React.FC<{words: Word[]; t: number; style?: CaptionStyle; accent: string; font: string; mode?: 'karaoke' | 'chunk'}> = ({words, t, style, accent, font, mode}) => {
  if (mode === 'chunk') return <ChunkCaptions words={words} t={t} style={style} accent={accent} font={font} />;
  return <KaraokeCaptions words={words} t={t} style={style} accent={accent} font={font} />;
};

const KaraokeCaptions: React.FC<{words: Word[]; t: number; style?: CaptionStyle; accent: string; font: string}> = ({words, t, style, accent, font}) => {
  const chunks = React.useMemo(() => chunkWords(words, style?.maxWords ?? 3, style?.maxChars ?? 18), [words, style?.maxWords, style?.maxChars]);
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
