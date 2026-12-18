"""Small sound effects made from arithmetic, so there is nothing to license and nothing to download."""
import numpy as np

RATE = 48000


def _t(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def _noise(n, seed, low, high):
    """Band-limited noise."""
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / RATE)
    spectrum *= np.exp(-((np.log(np.maximum(f, 1)) - np.log((low * high) ** 0.5)) / np.log(high / low)) ** 2 * 2)
    x = np.fft.irfft(spectrum, n)
    return x / np.abs(x).max()


def room(n):
    """The faint air of a quiet room. Without it the sound drops to nothing between two sentences, as if the phone cut out."""
    return (_noise(n, 9, 90, 900) * 0.006).astype(np.float32)


def bed(n):
    """A slow pad under the voice: an A-minor-ish triad walking through closely related chords, so the film has a floor and a mood, not silence."""
    if n <= 0:
        return np.zeros(0, np.float32)
    t = np.arange(n) / RATE
    chords = ([110.0, 130.81, 164.81], [87.31, 110.0, 130.81], [98.0, 123.47, 146.83])  # Am, F, G — all low and consonant
    tones = [sum(a * np.sin(2 * np.pi * f * t) for f, a in zip(c, (1.0, 0.75, 0.6))) for c in chords]
    hold, blend = 6.0, 1.5  # a chord is held about six seconds, and two chords blend for one and a half
    ease = lambda u: 0.5 - 0.5 * np.cos(np.pi * np.clip(u, 0.0, 1.0))
    pad = np.zeros(n)
    for j in range(int(n / RATE / hold) + 2):
        lo, hi = j * hold - blend / 2, (j + 1) * hold + blend / 2
        a, b = max(0, int(lo * RATE)), min(n, int(np.ceil(hi * RATE)))
        if b <= a:
            continue
        env = np.ones(b - a)
        if j:
            env *= ease((t[a:b] - lo) / blend)
        if hi - blend < n / RATE:
            env *= 1 - ease((t[a:b] - hi + blend) / blend)
        pad[a:b] += tones[j % len(chords)][a:b] * env
    pad *= 1 + 0.15 * np.sin(2 * np.pi * 0.11 * t + 0.9)  # a slow tremolo, so the pad breathes
    pad *= ease(t / 0.5) * (1 - ease((t - (n / RATE - 1.5)) / 1.5))  # in softly, out softly
    return (pad / (np.abs(pad).max() or 1) * 0.02).astype(np.float32)


def _sweep(t, f0, f1):
    return np.sin(2 * np.pi * np.cumsum(f0 * (f1 / f0) ** (t / t[-1])) / RATE)


def make(name):
    if name == "click":
        t = _t(0.06)
        x = _noise(len(t), 1, 1800, 6000) * np.exp(-t * 130) * 0.8 + np.sin(2 * np.pi * 1900 * t) * np.exp(-t * 160) * 0.4
        level = 0.16
    elif name == "tick":
        t = _t(0.03)
        x, level = np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 220), 0.10
    elif name == "pop":
        t = _t(0.12)
        x, level = _sweep(t, 320, 900) * np.exp(-t * 38), 0.17
    elif name == "whoosh":
        t = _t(0.5)
        x, level = _noise(len(t), 2, 300, 2600) * np.sin(np.pi * t / t[-1]) ** 2, 0.11
    elif name == "thud":
        t = _t(0.35)
        x, level = _sweep(t, 130, 42) * np.exp(-t * 14) + _noise(len(t), 3, 100, 700) * np.exp(-t * 60) * 0.4, 0.26
    elif name == "zap":
        t = _t(0.28)
        x = np.sign(_sweep(t, 1500, 180)) * 0.35 * np.exp(-t * 13) + _noise(len(t), 4, 1500, 7000) * np.exp(-t * 20) * 0.6
        level = 0.10
    elif name == "chime":
        t = _t(1.1)
        x = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * k) * a for f, k, a in [(1046.5, 4.5, 1), (1568, 5.5, 0.6), (2093, 7, 0.35)])
        x, level = x * np.minimum(1, t / 0.004), 0.11
    elif name == "hum":
        t = _t(1.6)
        x = (np.sin(2 * np.pi * 110 * t) + 0.5 * np.sin(2 * np.pi * 220 * t) + 0.25 * np.sin(2 * np.pi * 331 * t)) * np.abs(np.sin(np.pi * t / t[-1])) ** 0.7
        level = 0.09
    elif name == "riser":
        t = _t(0.9)
        x, level = (_sweep(t, 220, 1300) * 0.5 + _noise(len(t), 5, 600, 5000) * 0.5) * (t / t[-1]) ** 2, 0.10
    else:
        return None
    return (x / np.abs(x).max() * level).astype(np.float32)
