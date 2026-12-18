// Procedural textures drawn on canvases with a seeded RNG: no downloaded art.
// Every texture is cached by key, so a scene builds each one once per tab.
import * as THREE from 'three';
import {seeded} from './eval';

const cache = new Map<string, THREE.Texture>();

const canvasTex = (key: string, w: number, h: number, draw: (g: CanvasRenderingContext2D, rnd: () => number) => void, color = true) => {
  const hit = cache.get(key);
  if (hit) return hit;
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const g = c.getContext('2d')!;
  draw(g, seeded(key.length * 977 + w));
  const t = new THREE.CanvasTexture(c);
  if (color) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  t.needsUpdate = true;
  cache.set(key, t);
  return t;
};

/** soft white radial blob: halos (fake bloom), particles, contact shadows */
export const glowTex = () =>
  canvasTex('glow', 128, 128, (g) => {
    const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    r.addColorStop(0, 'rgba(255,255,255,1)');
    r.addColorStop(0.18, 'rgba(255,255,255,0.65)');
    r.addColorStop(0.5, 'rgba(255,255,255,0.16)');
    r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r;
    g.fillRect(0, 0, 128, 128);
  });

export const shadowTex = () =>
  canvasTex('contact', 128, 128, (g) => {
    const r = g.createRadialGradient(64, 64, 4, 64, 64, 64);
    r.addColorStop(0, 'rgba(0,0,0,0.85)');
    r.addColorStop(0.55, 'rgba(0,0,0,0.35)');
    r.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = r;
    g.fillRect(0, 0, 128, 128);
  });

export const cloudTex = (variant: number) =>
  canvasTex(`cloud${variant}`, 256, 160, (g, rnd) => {
    for (let i = 0; i < 26 + variant * 3; i++) {
      const x = 40 + rnd() * 176;
      const y = 70 + rnd() * 50 - (Math.abs(x - 128) < 60 ? rnd() * 30 : 0);
      const rr = 18 + rnd() * 34;
      const grd = g.createRadialGradient(x, y - rr * 0.3, rr * 0.1, x, y, rr);
      grd.addColorStop(0, 'rgba(255,255,255,0.95)');
      grd.addColorStop(0.7, 'rgba(240,244,250,0.55)');
      grd.addColorStop(1, 'rgba(225,232,242,0)');
      g.fillStyle = grd;
      g.beginPath();
      g.arc(x, y, rr, 0, Math.PI * 2);
      g.fill();
    }
    // flat-ish grey underside
    const u = g.createLinearGradient(0, 90, 0, 160);
    u.addColorStop(0, 'rgba(150,160,175,0)');
    u.addColorStop(1, 'rgba(150,160,175,0.35)');
    g.globalCompositeOperation = 'source-atop';
    g.fillStyle = u;
    g.fillRect(0, 0, 256, 160);
  });

/** patchwork farmland seen from the air */
export const fieldsTex = () => {
  const t = canvasTex('fields', 1024, 1024, (g, rnd) => {
    const cols = ['#6f8a4a', '#87995a', '#a9a46a', '#5f7d43', '#9c8a5c', '#7d9452', '#b3ad78', '#6a7f4f'];
    g.fillStyle = '#7a8d55';
    g.fillRect(0, 0, 1024, 1024);
    const n = 9;
    const cell = 1024 / n;
    for (let i = 0; i < n; i++)
      for (let j = 0; j < n; j++) {
        const x = i * cell + (rnd() - 0.5) * 20;
        const y = j * cell + (rnd() - 0.5) * 20;
        g.fillStyle = cols[Math.floor(rnd() * cols.length)];
        g.beginPath();
        g.moveTo(x, y);
        g.lineTo(x + cell + rnd() * 16, y + rnd() * 14);
        g.lineTo(x + cell + rnd() * 10, y + cell + rnd() * 12);
        g.lineTo(x + rnd() * 12, y + cell + rnd() * 16);
        g.closePath();
        g.fill();
        g.strokeStyle = 'rgba(60,70,40,0.35)';
        g.lineWidth = 3;
        g.stroke();
      }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
};

/** vertical wooden planks with grain */
export const planksTex = (tone: 'light' | 'dark' = 'light') => {
  const t = canvasTex(`planks-${tone}`, 512, 512, (g, rnd) => {
    const base = tone === 'light' ? [150, 108, 72] : [104, 74, 52];
    const pw = 64;
    for (let x = 0; x < 512; x += pw) {
      const v = (rnd() - 0.5) * 26;
      g.fillStyle = `rgb(${base[0] + v},${base[1] + v * 0.8},${base[2] + v * 0.6})`;
      g.fillRect(x, 0, pw, 512);
      g.strokeStyle = 'rgba(40,24,12,0.18)';
      for (let k = 0; k < 9; k++) {
        g.lineWidth = 1 + rnd() * 1.5;
        g.beginPath();
        const gx = x + 6 + rnd() * (pw - 12);
        g.moveTo(gx, 0);
        for (let y = 0; y <= 512; y += 32) g.lineTo(gx + Math.sin(y * 0.02 + k) * 3 + (rnd() - 0.5) * 2, y);
        g.stroke();
      }
      g.fillStyle = 'rgba(25,14,6,0.55)';
      g.fillRect(x, 0, 3, 512);
      // a few nail dots
      g.fillStyle = 'rgba(30,20,10,0.6)';
      for (const y of [40, 296]) {
        g.beginPath();
        g.arc(x + pw / 2, y + rnd() * 8, 2.5, 0, Math.PI * 2);
        g.fill();
      }
    }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
};

/** square ceramic tiles with grout */
export const tilesTex = (kind: 'floor' | 'wall') => {
  const t = canvasTex(`tiles-${kind}`, 512, 512, (g, rnd) => {
    const n = kind === 'floor' ? 4 : 8;
    const s = 512 / n;
    g.fillStyle = kind === 'floor' ? '#8f8a82' : '#c9d4d2';
    g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < n; i++)
      for (let j = 0; j < n; j++) {
        const v = (rnd() - 0.5) * 14;
        const checker = kind === 'floor' && (i + j) % 2 === 1;
        const c = kind === 'floor' ? (checker ? [158, 92, 64] : [230, 218, 196]) : [226, 236, 233];
        g.fillStyle = `rgb(${c[0] + v},${c[1] + v},${c[2] + v})`;
        g.fillRect(i * s + 3, j * s + 3, s - 6, s - 6);
        const hl = g.createLinearGradient(i * s, j * s, i * s + s, j * s + s);
        hl.addColorStop(0, 'rgba(255,255,255,0.12)');
        hl.addColorStop(1, 'rgba(0,0,0,0.06)');
        g.fillStyle = hl;
        g.fillRect(i * s + 3, j * s + 3, s - 6, s - 6);
      }
  });
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
};

/** horizontal fine streaks: roughness map for brushed metal */
export const brushedTex = () => {
  const t = canvasTex(
    'brushed',
    256,
    256,
    (g, rnd) => {
      g.fillStyle = 'rgb(120,120,120)';
      g.fillRect(0, 0, 256, 256);
      for (let i = 0; i < 900; i++) {
        const y = rnd() * 256;
        const v = 90 + rnd() * 80;
        g.strokeStyle = `rgba(${v},${v},${v},0.5)`;
        g.lineWidth = 0.6 + rnd();
        g.beginPath();
        g.moveTo(rnd() * 256 - 80, y);
        g.lineTo(rnd() * 256 + 80, y + (rnd() - 0.5) * 2);
        g.stroke();
      }
    },
    false,
  );
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
};

/** frost crystals: bright where ice forms first. Used as an alphaMap with a sliding alphaTest. */
export const frostTex = () => {
  const t = canvasTex(
    'frost',
    512,
    512,
    (g, rnd) => {
      // base: low noise blotches, brighter towards the edges (frost starts at the rim of a plate)
      const img = g.createImageData(512, 512);
      const vn = (x: number, y: number) => {
        const s = (a: number, b: number) => {
          const v = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453;
          return v - Math.floor(v);
        };
        const xi = Math.floor(x),
          yi = Math.floor(y),
          xf = x - xi,
          yf = y - yi;
        const u = xf * xf * (3 - 2 * xf),
          w = yf * yf * (3 - 2 * yf);
        return s(xi, yi) * (1 - u) * (1 - w) + s(xi + 1, yi) * u * (1 - w) + s(xi, yi + 1) * (1 - u) * w + s(xi + 1, yi + 1) * u * w;
      };
      for (let y = 0; y < 512; y++)
        for (let x = 0; x < 512; x++) {
          const n = 0.5 * vn(x / 40, y / 40) + 0.3 * vn(x / 14, y / 14) + 0.2 * vn(x / 5, y / 5);
          const edge = Math.max(Math.abs(x - 256), Math.abs(y - 256)) / 256;
          const v = Math.min(1, n * 0.75 + edge * 0.45);
          const i = (y * 512 + x) * 4;
          img.data[i] = img.data[i + 1] = img.data[i + 2] = v * 255;
          img.data[i + 3] = 255;
        }
      g.putImageData(img, 0, 0);
      // crystal needles
      g.lineCap = 'round';
      for (let i = 0; i < 420; i++) {
        const x = rnd() * 512;
        const y = rnd() * 512;
        const a = rnd() * Math.PI;
        const l = 6 + rnd() * 26;
        const v = 180 + rnd() * 75;
        g.strokeStyle = `rgb(${v},${v},${v})`;
        g.lineWidth = 1 + rnd() * 1.5;
        for (let k = 0; k < 3; k++) {
          const b = a + (k * Math.PI) / 3;
          g.beginPath();
          g.moveTo(x - Math.cos(b) * l, y - Math.sin(b) * l);
          g.lineTo(x + Math.cos(b) * l, y + Math.sin(b) * l);
          g.stroke();
        }
      }
    },
    false,
  );
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
};

/** window view: bright sky over a green lawn (seen blurred through a window) */
export const windowTex = () =>
  canvasTex('window', 256, 256, (g) => {
    const sky = g.createLinearGradient(0, 0, 0, 170);
    sky.addColorStop(0, '#8fc2f0');
    sky.addColorStop(1, '#e8f3ff');
    g.fillStyle = sky;
    g.fillRect(0, 0, 256, 170);
    const grass = g.createLinearGradient(0, 170, 0, 256);
    grass.addColorStop(0, '#b6d48a');
    grass.addColorStop(1, '#6f9a45');
    g.fillStyle = grass;
    g.fillRect(0, 170, 256, 86);
    g.fillStyle = 'rgba(255,255,255,0.7)';
    for (const [x, y, r] of [
      [60, 60, 22],
      [84, 54, 28],
      [110, 64, 20],
      [190, 40, 16],
      [206, 36, 20],
    ])
      g.beginPath(), g.arc(x, y, r, 0, Math.PI * 2), g.fill();
  });

/** six-armed ice crystal with a soft core: frost sprites and snow motes */
export const crystalTex = () =>
  canvasTex('crystal', 128, 128, (g) => {
    g.translate(64, 64);
    const r = g.createRadialGradient(0, 0, 0, 0, 0, 22);
    r.addColorStop(0, 'rgba(255,255,255,0.95)');
    r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r;
    g.fillRect(-64, -64, 128, 128);
    g.strokeStyle = 'rgba(255,255,255,0.95)';
    g.lineCap = 'round';
    for (let i = 0; i < 6; i++) {
      g.save();
      g.rotate((i * Math.PI) / 3);
      g.lineWidth = 5;
      g.beginPath();
      g.moveTo(0, 0);
      g.lineTo(0, -56);
      g.stroke();
      g.lineWidth = 3;
      for (const [y, l] of [
        [-24, 13],
        [-40, 9],
      ]) {
        g.beginPath();
        g.moveTo(0, y);
        g.lineTo(-l, y - l);
        g.moveTo(0, y);
        g.lineTo(l, y - l);
        g.stroke();
      }
      g.restore();
    }
  });

/** printed plate: text centred on a coloured ground with a thin border (labels, badges, carton print) */
export const labelTex = (text: string, ground: string, ink: string, w = 512, h = 192) =>
  canvasTex(`label|${text}|${ground}|${ink}|${w}x${h}`, w, h, (g) => {
    g.fillStyle = ground;
    g.fillRect(0, 0, w, h);
    g.strokeStyle = ink;
    g.globalAlpha = 0.5;
    g.lineWidth = Math.max(3, h * 0.03);
    g.strokeRect(h * 0.08, h * 0.08, w - h * 0.16, h - h * 0.16);
    g.globalAlpha = 1;
    g.fillStyle = ink;
    const lines = text.split('\n');
    let size = (h * 0.62) / lines.length;
    g.font = `800 ${size}px "Inter", "Helvetica Neue", Arial, sans-serif`;
    const widest = Math.max(...lines.map((l) => g.measureText(l).width));
    if (widest > w * 0.84) size *= (w * 0.84) / widest;
    g.font = `800 ${size}px "Inter", "Helvetica Neue", Arial, sans-serif`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    lines.forEach((l, i) => g.fillText(l, w / 2, h / 2 + (i - (lines.length - 1) / 2) * size * 1.1));
  });
