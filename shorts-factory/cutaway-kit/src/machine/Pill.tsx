import React from 'react';
import {interpolate, spring} from 'remotion';

// Top label for dates and names ("Louis Strange · May 1915"): black rounded
// pill, white bold text, thin accent rim. Pops in, eases out.
export const Pill: React.FC<{text: string; f: number; fOut: number; fps: number; accent: string; font: string; y?: number}> = ({text, f, fOut, fps, accent, font, y = 300}) => {
  if (f < 0 || f > fOut) return null;
  const s = spring({frame: f, fps, config: {damping: 14, stiffness: 240, mass: 0.6}});
  const o = interpolate(f, [fOut - 7, fOut], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <div style={{position: 'absolute', left: 0, right: 0, top: y - 34, display: 'flex', justifyContent: 'center', opacity: o}}>
      <div
        style={{
          transform: `scale(${0.6 + 0.4 * s}) translateY(${(1 - s) * -14}px)`,
          background: 'rgba(12,12,14,0.92)',
          border: `3px solid ${accent}`,
          borderRadius: 40,
          padding: '12px 30px',
          color: '#fff',
          fontFamily: font,
          fontWeight: 800,
          fontSize: 38,
          letterSpacing: 0.3,
          whiteSpace: 'nowrap',
          boxShadow: '0 6px 18px rgba(0,0,0,0.35)',
        }}
      >
        {text}
      </div>
    </div>
  );
};
