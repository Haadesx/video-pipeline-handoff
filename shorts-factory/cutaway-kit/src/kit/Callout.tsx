import React from 'react';
import {interpolate, spring} from 'remotion';
import {EASE} from '../world/camera';

// NoMargin-style callout: a dot on the part, a yellow leader line that draws
// out from it, then a black tag with white condensed caps. The dot rides the
// part's parallax layer (caller passes its projected screen position each
// frame); the tag keeps a fixed offset from the dot so the line never stretches
// during a camera move. Timing (frames @30): dot spring 0-6, line 3-11,
// tag pop 8-16; exit is ~70 % of the entrance (NN/g, see ANIMATION-STANDARDS).

export type CalloutView = {
  text: string;
  x: number; // dot, screen px
  y: number;
  dx: number; // tag centre offset from the dot, screen px
  dy: number;
  f: number; // frames since the callout's start
  fOut: number; // frame (same clock) at which it has fully left
  kind?: 'tag' | 'pill';
  accent: string;
  font: string;
  fps: number;
};

export const SAFE = {left: 54, right: 900, top: 230, bottom: 1440}; // tags stay clear of Shorts' right rail + bottom caption/UI band

export const Callout: React.FC<CalloutView> = ({text, x, y, dx, dy, f, fOut, kind = 'tag', accent, font, fps}) => {
  if (f < 0 || f > fOut) return null;
  const exitLen = 8;
  const exit = interpolate(f, [fOut - exitLen, fOut], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: EASE.accel});
  const dot = spring({frame: f, fps, config: {damping: 12, stiffness: 220, mass: 0.6}});
  const line = interpolate(f, [3, 11], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: EASE.standard});
  const tagIn = spring({frame: f - 8, fps, config: {damping: 14, stiffness: 260, mass: 0.7}});
  const fontSize = kind === 'pill' ? 40 : 46;
  const charW = fontSize * 0.74; // Inter Display Black caps, measured on the proof render
  const w = text.length * charW + 48;
  const h = fontSize + 26;
  // keep the tag inside the safe box; the line follows wherever it lands
  let tx = x + dx;
  let ty = y + dy;
  tx = Math.min(Math.max(tx, SAFE.left + w / 2), SAFE.right - w / 2);
  ty = Math.min(Math.max(ty, SAFE.top + h / 2), SAFE.bottom - h / 2);
  // leader ends at the tag edge nearest the dot
  const ex = Math.min(Math.max(x, tx - w / 2), tx + w / 2);
  const ey = Math.abs(x - tx) > w / 2 ? ty : y < ty ? ty - h / 2 : ty + h / 2;
  const lx = x + (ex - x) * line;
  const ly = y + (ey - y) * line;
  const o = 1 - exit;
  return (
    <div style={{position: 'absolute', inset: 0, opacity: o, pointerEvents: 'none'}}>
      <svg width={1080} height={1920} style={{position: 'absolute', inset: 0}}>
        <line x1={x} y1={y} x2={lx} y2={ly} stroke="#111" strokeWidth={11} strokeLinecap="round" opacity={0.55} />
        <line x1={x} y1={y} x2={lx} y2={ly} stroke={accent} strokeWidth={6} strokeLinecap="round" />
        <circle cx={x} cy={y} r={Math.max(0, 15 * dot)} fill={accent} stroke="#111" strokeWidth={4} />
        <circle cx={x} cy={y} r={Math.max(0, 30 * dot)} fill="none" stroke={accent} strokeWidth={3} opacity={0.6 * (1 - line)} />
      </svg>
      <div
        style={{
          position: 'absolute',
          left: tx - w / 2,
          top: ty - h / 2,
          width: w,
          height: h,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          background: kind === 'pill' ? accent : '#0B0B0B',
          color: kind === 'pill' ? '#0B0B0B' : '#FFFFFF',
          borderRadius: kind === 'pill' ? h / 2 : 6,
          border: kind === 'pill' ? '4px solid #0B0B0B' : `4px solid ${accent}`,
          fontFamily: font,
          fontWeight: 900,
          fontSize,
          letterSpacing: 1,
          whiteSpace: 'nowrap',
          transform: `scale(${Math.max(0, tagIn)})`,
          boxShadow: '0 8px 0 rgba(0,0,0,0.25)',
        }}
      >
        {text}
      </div>
    </div>
  );
};

/** Default tag offset: away from the frame centre, up, and fanned by index so several tags in one shot don't stack. */
export const autoOffset = (x: number, _y: number, side: string | undefined, index: number): {dx: number; dy: number} => {
  const s = side && side !== 'auto' ? side : x < 540 ? 'left' : 'right';
  const fan = index * 118;
  switch (s) {
    case 'left':
      return {dx: -230, dy: -150 + fan};
    case 'right':
      return {dx: 230, dy: -150 + fan};
    case 'up':
      return {dx: 0, dy: -260};
    default:
      return {dx: 0, dy: 260};
  }
};
