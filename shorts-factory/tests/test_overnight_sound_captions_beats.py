"""The film mix (factory/sound.mixdown), caption chunks (cutaway-kit episode_to_world.py --captions chunk) and camera
beats (several camera keys per scene, factory/world.py and episode_to_world.py). Offline and quick.

python3 -m pytest -q tests/test_overnight_sound_captions_beats.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from factory import sound  # noqa: E402  (sound imports no config)

RATE = sound.RATE


def speechy(seconds=8.0, seed=1):
    """Bursts of voiced, peaky noise with half-second pauses: what a narration looks like to a meter."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * RATE)) / RATE
    x = np.zeros_like(t)
    on = (t % 2.0) < 1.5
    x[on] = (np.sin(2 * np.pi * 140 * t[on]) * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t[on])) + 0.3 * rng.standard_normal(on.sum()))
    x[rng.integers(0, len(x), 40)] *= 6  # a few sharp peaks
    return (x / np.abs(x).max() * 0.9).astype(np.float32)


def test_mixdown_fills_gaps_and_meets_loudness():
    voice = speechy()
    assert sound.measure(voice)["gaps"] >= 3  # the pauses are real gaps before the mix
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "mix.wav"
        r = sound.mixdown(voice, [dict(name="whoosh", at=2.0, gain=1), dict(name="pop", at=3.1), dict(name="nope", at=1.0)], out)
        m = sound.measure(out)
    assert m["gaps"] == 0
    assert abs(m["lufs"] + 14) <= 0.5
    assert m["true_peak"] <= -1.0
    assert 18 <= r["music_under_speech_db"] <= 24


def test_mixdown_takes_paths_and_duration(tmp_path):
    sound.save_wav(tmp_path / "n.wav", speechy(4.0))
    (tmp_path / "sfx.json").write_text(json.dumps([dict(name="thud", at=1.0, gain=0.8)]))
    r = sound.mixdown(tmp_path / "n.wav", tmp_path / "sfx.json", tmp_path / "m.wav", duration=5.0)
    assert abs(r["seconds"] - 5.0) < 1e-3 and r["gaps"] == 0
    assert abs(len(sound.load(tmp_path / "m.wav")) / RATE - 5.0) < 0.01


def test_music_is_continuous_and_deterministic():
    a, b = sound.music(RATE * 12, seed=5), sound.music(RATE * 12, seed=5)
    assert np.array_equal(a, b)
    win = int(0.3 * RATE)
    rms = [np.sqrt(np.mean(a[i:i + win] ** 2)) for i in range(0, len(a) - win, win)]
    assert min(rms[1:-1]) > 0.02  # no window of the bed is close to silence
    assert not np.array_equal(a, sound.music(RATE * 12, seed=6))


def test_true_peak_limit_holds_ceiling():
    x = speechy(3.0) * 1.5
    y = sound.true_peak_limit(x, -2.0)
    assert sound.measure(y)["true_peak"] <= -1.8
