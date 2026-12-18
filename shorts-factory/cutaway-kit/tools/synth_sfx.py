#!/usr/bin/env python3
"""Synthesise the kit's sound effects. No downloads, no samples: every sound is
made from numpy oscillators and noise, deterministic (fixed seeds), 48 kHz mono
16-bit WAV. Peaks are normalised to -6 dBFS; the mix level is set in the
composition (sfxGain), not here.

usage: python3 tools/synth_sfx.py public/sfx
"""
import sys, wave, pathlib
import numpy as np

SR = 48000

def env(n, a, r, shape=2.0):
    t = np.arange(n) / SR
    att = np.clip(t / max(a, 1e-4), 0, 1)
    rel = np.clip((n / SR - t) / max(r, 1e-4), 0, 1) ** shape
    return att * rel

def lowpass(x, cutoff):
    """one-pole low-pass; cutoff may be an array (time-varying)"""
    cutoff = np.broadcast_to(np.asarray(cutoff, float), x.shape)
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x); acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y

def norm(x, db=-6.0):
    peak = np.max(np.abs(x)) or 1.0
    return x / peak * 10 ** (db / 20)

def whoosh(dur=0.55, seed=1):
    rng = np.random.default_rng(seed); n = int(dur * SR)
    x = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    sweep = 300 + 5200 * np.sin(np.pi * t) ** 2      # filter opens then closes
    y = lowpass(x, sweep) - lowpass(x, sweep * 0.25)  # crude band-pass
    return norm(y * np.sin(np.pi * t) ** 1.5)

def whip(dur=0.32, seed=2):
    rng = np.random.default_rng(seed); n = int(dur * SR)
    x = rng.standard_normal(n); t = np.linspace(0, 1, n)
    sweep = 800 + 9000 * t ** 0.6
    y = lowpass(x, sweep) - lowpass(x, sweep * 0.3)
    return norm(y * (t ** 0.4) * (1 - t) ** 2.2)

def pop(dur=0.12, f0=880, f1=420):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 45)
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) * env(n, 0.002, dur, 3.0)
    return norm(y)

def tick(dur=0.05, seed=3):
    rng = np.random.default_rng(seed); n = int(dur * SR); t = np.arange(n) / SR
    y = (np.sin(2 * np.pi * 2400 * t) * 0.6 + rng.standard_normal(n) * 0.4) * np.exp(-t * 160)
    return norm(y)

def zap(dur=0.45):
    n = int(dur * SR); t = np.arange(n) / SR
    mod = np.sin(2 * np.pi * 37 * t) * 220
    ph = 2 * np.pi * np.cumsum(520 + 380 * t / dur + mod) / SR
    y = np.sign(np.sin(ph)) * 0.35 + np.sin(ph * 2) * 0.3
    y = lowpass(y, 2600) * env(n, 0.01, dur * 0.8, 1.5)
    return norm(y)

def hum(dur=1.2):
    n = int(dur * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 110 * t) + 0.4 * np.sin(2 * np.pi * 220 * t) + 0.15 * np.sin(2 * np.pi * 330 * t)
    y *= (0.8 + 0.2 * np.sin(2 * np.pi * 6 * t)) * env(n, 0.15, 0.4, 1.0)
    return norm(y)

def riser(dur=1.0, seed=4):
    rng = np.random.default_rng(seed); n = int(dur * SR); t = np.linspace(0, 1, n)
    noise = lowpass(rng.standard_normal(n), 200 + 7000 * t ** 2)
    ph = 2 * np.pi * np.cumsum(200 + 900 * t ** 2) / SR
    y = (noise * 0.6 + np.sin(ph) * 0.4) * t ** 2 * (1 - np.clip((t - 0.97) / 0.03, 0, 1))
    return norm(y)

def thud(dur=0.35):
    n = int(dur * SR); t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t * 30)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)
    return norm(y)

SOUNDS = dict(whoosh=whoosh, whip=whip, pop=pop, tick=tick, zap=zap, hum=hum, riser=riser, thud=thud)

def write(path, x):
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "public/sfx"); out.mkdir(parents=True, exist_ok=True)
    for name, fn in SOUNDS.items():
        x = fn(); write(out / f"{name}.wav", x)
        print(f"{name:7s} {len(x)/SR:5.2f}s peak {20*np.log10(np.max(np.abs(x))):6.1f} dBFS")
