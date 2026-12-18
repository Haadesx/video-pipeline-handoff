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
    elif name == "hiss":  # gas forced through a small orifice: bright noise, quick attack, long tail
        t = _t(1.3)
        x = _noise(len(t), 6, 2500, 11000) * np.minimum(1, t / 0.03) * np.exp(-t * 2.2) * (1 + 0.15 * np.sin(2 * np.pi * 23 * t))
        level = 0.09
    elif name == "door_open":  # gasket unsticks (soft pop), then a short low creak of the hinge
        t = _t(0.9)
        x = _sweep(t, 90, 60) * np.exp(-t * 9) * 0.6 + _noise(len(t), 7, 200, 1400) * np.exp(-t * 40) * 0.8
        x += np.sin(2 * np.pi * (340 + 60 * np.sin(2 * np.pi * 3 * t)) * t) * np.exp(-((t - 0.35) / 0.18) ** 2) * 0.25
        level = 0.2
    elif name == "door_close":  # padded thud and the latch click
        t = _t(0.5)
        x = _sweep(t, 110, 45) * np.exp(-t * 16) + _noise(len(t), 8, 150, 900) * np.exp(-t * 50) * 0.5
        k = int(0.06 * RATE)
        x[k:] += (_noise(len(t) - k, 10, 2000, 7000) * np.exp(-t[: len(t) - k] * 160)) * 0.5
        level = 0.24
    elif name == "compressor":  # a fridge compressor starting: mains hum with a mechanical rattle, swelling in
        t = _t(2.6)
        x = (np.sin(2 * np.pi * 50 * t) + 0.7 * np.sin(2 * np.pi * 100 * t) + 0.3 * np.sin(2 * np.pi * 150 * t))
        x = x * (1 + 0.25 * np.sign(np.sin(2 * np.pi * 25 * t))) + _noise(len(t), 11, 300, 1500) * 0.15
        x *= np.minimum(1, t / 0.4) * np.minimum(1, (t[-1] - t) / 0.6)
        level = 0.12
    else:
        return None
    return (x / np.abs(x).max() * level).astype(np.float32)


# ---------------------------------------------------------------- the film's mix (any renderer)
#
# mixdown(narration.wav, sfx events, out.wav) is the one mix every film path calls (the 2.5D world film through
# voice.mix, the 3D machine film directly): the voice on top, a continuous synthesised music bed that ducks a little
# under speech, a constant room tone so the track never drops to digital silence, the effects on top, then
# -14 LUFS integrated and a true-peak ceiling. Measured references (three Shorts we study) have 0-1 gaps of 0.3 s or
# more below -45 dB; a voice-only track has one between nearly every sentence.

PROGRESSIONS = (  # chord roots and qualities, low and consonant; one is picked per film by its seed
    ((57, "m"), (53, ""), (48, ""), (55, "")),   # Am F C G
    ((50, "m"), (46, ""), (53, ""), (48, "")),   # Dm Bb F C
    ((52, "m"), (48, ""), (55, ""), (50, "")),   # Em C G D
    ((48, ""), (55, ""), (57, "m"), (53, "")),   # C G Am F
)


def _hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _triad(root, quality):
    return [root, root + (3 if quality == "m" else 4), root + 7]


def music(n, seed=0, bpm=None):
    """A continuous music bed: a soft detuned pad on a four-chord loop, a sub bass that breathes with the beat, a quiet
    plucked arpeggio and a faint shaker. Chords change every bar (about 2.5 s), so the bed moves at the pace the
    pictures should. Deterministic for a seed; peak about 0.5, the mixer sets its level."""
    if n <= 0:
        return np.zeros(0, np.float32)
    rng = np.random.default_rng(seed)
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    bpm = bpm or float(rng.choice([92, 96, 100, 104]))
    beat = 60.0 / bpm
    bar = 4 * beat
    t = np.arange(n) / RATE
    out = np.zeros(n)
    fade = 0.35  # chords overlap this long, so a change never leaves a hole
    ease = lambda u: 0.5 - 0.5 * np.cos(np.pi * np.clip(u, 0.0, 1.0))
    for j in range(int(n / RATE / bar) + 2):
        root, quality = prog[j % len(prog)]
        lo, hi = j * bar - fade, (j + 1) * bar + fade
        a, b = max(0, int(lo * RATE)), min(n, int(hi * RATE))
        if b <= a:
            continue
        u = t[a:b]
        env = ease((u - lo) / (2 * fade)) * (1 - ease((u - hi + 2 * fade) / (2 * fade)))
        pad = np.zeros(b - a)
        for note in _triad(root - 12, quality) + [root]:
            f = _hz(note)
            for h in range(1, 7):  # a soft saw: harmonics falling fast, two voices detuned a few cents apart
                for cents in (-5, 5):
                    pad += np.sin(2 * np.pi * f * h * 2 ** (cents / 1200) * u + rng.uniform(0, 2 * np.pi)) / h ** 1.6
        sub = np.sin(2 * np.pi * _hz(root - 24) * u)
        since = (u % beat) / beat  # the bass dips just after each beat and swells back: a pulse without a drum
        sub *= 0.6 + 0.4 * ease(since * 1.6)
        arp = np.zeros(b - a)
        tones = _triad(root + 12, quality) + [root + 24]
        step = beat / 2
        for k in range(int((lo // step)) - 1, int(hi // step) + 2):
            s0 = k * step
            if s0 < lo or s0 >= hi:
                continue
            i0 = int((s0 - lo) * RATE)
            m = min(b - a - i0, int(0.6 * RATE))
            if m <= 0:
                continue
            v = np.arange(m) / RATE
            f = _hz(tones[(k * 3 + j) % len(tones)])
            arp[i0:i0 + m] += (np.sin(2 * np.pi * f * v) + 0.25 * np.sin(4 * np.pi * f * v)) * np.exp(-v * 7) * np.minimum(1, v / 0.004)
        out[a:b] += env * (pad * 0.11 + sub * 0.35 + arp * 0.10)
    shaker = _noise(n, seed + 77, 5000, 10000)
    eighth = (t % (beat / 2)) / (beat / 2)
    out += shaker * np.exp(-eighth * 18) * 0.025
    out *= 1 + 0.08 * np.sin(2 * np.pi * t / (2 * bar))  # a slow swell over two bars
    out *= np.minimum(1, t / 0.05) * np.minimum(1, (n / RATE - t) / 0.25)  # no click at either end
    return (out / (np.abs(out).max() or 1) * 0.5).astype(np.float32)


def load(path, seconds=None):
    """Any audio file as 48 kHz mono floats, cut or padded to `seconds` when given."""
    import subprocess
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(RATE), "-ac", "1", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    if seconds is not None:
        n = int(round(seconds * RATE))
        x = np.pad(x[:n], (0, max(0, n - len(x))))
    return x


def save_wav(path, x):
    import wave
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def measure(path_or_samples, gap_db=-45.0, gap_s=0.3):
    """Integrated loudness (LUFS), true peak (dBTP) and silent gaps, as ffmpeg's ebur128 and silencedetect see them."""
    import re
    import subprocess
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        path = path_or_samples
        if not isinstance(path, (str, Path)):
            path = Path(d) / "x.wav"
            save_wav(path, np.asarray(path_or_samples))
        err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                              f"ebur128=peak=true,silencedetect=n={gap_db}dB:d={gap_s}", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    summary = err[err.rfind("Summary:"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary).group(1))
    peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    starts = [float(v) for v in re.findall(r"silence_start: (-?[\d.]+)", err)]
    return dict(lufs=lufs, true_peak=float(peak.group(1)) if peak else None, gaps=len(starts), gap_starts=[round(s, 2) for s in starts])


def _slide_min(x, width):
    """Running minimum over `width` samples centred on each sample (log-steps, no scipy)."""
    out, span = x.copy(), 1
    while span < width:
        step = min(span, width - span)
        shifted = np.concatenate([out[step:], np.full(step, np.inf)])
        out = np.minimum(out, shifted)
        span += step
    half = width // 2
    return np.concatenate([np.full(half, out[0]), out[:len(out) - half]])


def _smooth(x, width):
    if width <= 1:
        return x
    c = np.cumsum(np.concatenate([[0.0], np.pad(x, (width // 2, width - width // 2 - 1), mode="edge")]))
    return (c[width:] - c[:-width]) / width


def true_peak_limit(x, ceiling_db=-1.2, over=4, window_ms=8):
    """Keep the inter-sample (4x oversampled) peak under the ceiling with a smooth look-ahead gain: the gain is the
    running minimum of what each sample needs, over twice the window, then averaged over the window, so it never
    exceeds what any sample needs and never clicks."""
    n = len(x)
    spec = np.fft.rfft(x)
    up = np.fft.irfft(np.concatenate([spec, np.zeros(len(spec) * (over - 1))]), n * over) * over
    peaks = np.abs(up).reshape(n, over).max(axis=1)
    ceiling = 10 ** (ceiling_db / 20)
    need = np.minimum(1.0, ceiling / np.maximum(peaks, 1e-9))
    if need.min() >= 1.0:
        return x
    w = max(2, int(window_ms / 1000 * RATE))
    gain = _smooth(_slide_min(need, 2 * w), w)
    return (x * np.minimum(gain, 1.0)).astype(np.float32)


def level(voice, lufs=-15.0, ceiling=-2.5):
    """The voice at `lufs` with its sharpest peaks held under `ceiling` dBTP by a 1.5 ms look-ahead limiter. Some
    voices (Piper's among them) peak 20 dB over their loudness; taken down here, alone, those peaks cost the voice
    nothing audible (about 2 % of the speaking time is touched by more than 3 dB), and the final limiter has little
    left to do."""
    x = voice.astype(np.float32)
    gain = 0.0
    for _ in range(3):  # the limiter takes some loudness back, so aim again
        now = measure(x * 10 ** (gain / 20))["lufs"] if gain == 0.0 else measure(y)["lufs"]
        if not np.isfinite(now):
            return x
        gain += lufs - now
        y = true_peak_limit(x * 10 ** (gain / 20), ceiling, window_ms=1.5)
        if abs(measure(y)["lufs"] - lufs) <= 0.3:
            break
    return y


def speaking(voice, hold=0.12):
    """0..1 per sample: how much the narrator is speaking here (50 ms RMS against the voice's own loud level)."""
    w = int(0.05 * RATE)
    rms = np.sqrt(_smooth(voice.astype(np.float64) ** 2, w))
    loud = np.percentile(rms[rms > 1e-5], 90) if np.any(rms > 1e-5) else 1.0
    on = (rms > loud * 10 ** (-30 / 20)).astype(np.float64)
    on = np.minimum(1, _smooth(on, int(2 * hold * RATE)) * 4)  # bridges the gaps between words
    return np.clip(on, 0, 1)


def mixdown(narration, events, out=None, duration=None, seed=0, target=-14.0, ceiling=-1.0, under=21.0, duck=5.0, room_under=40.0):
    """narration (path or 48 kHz floats) + sound effects ([{name, at, gain}] or the path of an sfx.json) -> one mix.

    The music sits `under` dB below the voice while it speaks and rises by `duck` dB between sentences; a room tone
    `room_under` dB below the voice is always there; effects keep their level relative to the voice (as in the
    factory's old mix). The sum is brought to `target` LUFS with its true peak under `ceiling` dBTP.
    Writes `out` (16-bit 48 kHz mono WAV) when given and returns the measurements."""
    import json
    from pathlib import Path
    voice = load(narration, duration) if isinstance(narration, (str, Path)) else np.asarray(narration, np.float32)
    if duration is not None and len(voice) != int(round(duration * RATE)):
        n = int(round(duration * RATE))
        voice = np.pad(voice[:n], (0, max(0, n - len(voice))))
    if isinstance(events, (str, Path)):
        events = json.loads(Path(events).read_text()) if Path(events).exists() else []
    n = len(voice)
    voice = level(voice)
    v_lufs = measure(voice)["lufs"]
    db = lambda x: 10 ** (x / 20)
    bed = music(n, seed)
    b_lufs = measure(bed)["lufs"]
    talk = speaking(voice)
    bed_gain = db(v_lufs - under - b_lufs) * db(duck * (1 - talk))  # under speech: -under dB; between: -under+duck
    floor = room(n)
    r_lufs = measure(floor)["lufs"]
    fx = np.zeros(n, np.float32)
    for e in events or []:
        sound = make(e.get("name", ""))
        at = e.get("at")
        if sound is None or not isinstance(at, (int, float)) or not 0 <= at * RATE < n:
            continue
        i = int(at * RATE)
        m = min(len(sound), n - i)
        fx[i:i + m] += sound[:m] * min(1.5, max(0.0, float(e.get("gain") or 1)))
    mix = voice + bed * bed_gain + floor * db(v_lufs - room_under - r_lufs) + np.clip(fx, -0.3, 0.3)
    gain = 0.0
    for _ in range(8):  # the limiter takes a little loudness back, so measure and correct
        y = true_peak_limit(mix * db(gain), ceiling - 0.3)
        m = measure(y)
        if abs(m["lufs"] - target) <= 0.2 and (m["true_peak"] is None or m["true_peak"] <= ceiling):
            break
        gain += target - m["lufs"]
    voice_out = voice * db(gain)
    report = dict(m, voice_lufs=round(measure(voice_out)["lufs"], 1), final_gain_db=round(gain, 2),
                  limiter_max_db=round(float(20 * np.log10((np.abs(mix * db(gain)).max() or 1) / (np.abs(y).max() or 1))), 1), music_under_speech_db=under, music_between_db=under - duck,
                  room_under_db=room_under, seconds=round(n / RATE, 3), seed=seed, effects=len(events or []))
    # what a listener hears: the bed's level while the voice speaks, measured, not assumed
    mask = talk > 0.9
    if mask.sum() > RATE:
        bed_part = (bed * bed_gain * db(gain))[mask]
        report["music_under_speech_db"] = round(measure(voice_out[mask])["lufs"] - measure(bed_part)["lufs"], 1)
    if out:
        save_wav(out, y)
    return report


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Mix narration + sfx.json into the film's sound: python3 -m factory.sound NARRATION SFX OUT [--duration S]")
    ap.add_argument("narration")
    ap.add_argument("sfx", help="sfx.json ([{name, at, gain}]); a missing file means no effects")
    ap.add_argument("out")
    ap.add_argument("--duration", type=float)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    print(json.dumps(mixdown(a.narration, a.sfx, a.out, a.duration, a.seed), indent=1))
