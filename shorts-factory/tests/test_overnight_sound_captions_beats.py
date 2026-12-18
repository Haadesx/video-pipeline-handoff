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


# ---------------------------------------------------------------- caption chunks

def _e2w():
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2w", ROOT / "cutaway-kit/tools/episode_to_world.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _words(text, pace=0.32, pause=0.4):
    out, t = [], 0.1
    for w in text.split():
        out.append(dict(text=w, start=round(t, 3), end=round(t + pace * 0.9, 3)))
        t += pace + (pause if w[-1] in ".?!" else 0)
    return out


def test_chunks_are_two_to_four_words_and_never_flash():
    e = _e2w()
    words = _words("Your fridge can't make cold. Nothing can. It can only grab heat from your milk and carry it somewhere else. "
                   "So if you leave the door open to cool your kitchen, your kitchen gets warmer.")
    words[5]["end"] = words[5]["start"] + 0.1  # a word said fast
    chunks = e.caption_chunks(words, e.pick_keywords(words))
    assert [w for c in chunks for w in c["words"]] == [w["text"] for w in words]
    assert all(c["end"] - c["start"] >= 0.35 - 1e-9 for c in chunks)
    assert all(1 <= len(c["words"]) <= 5 for c in chunks)
    assert sum(len(c["words"]) in (2, 3, 4) for c in chunks) >= 0.8 * len(chunks)
    weak = {"a", "the", "of", "and", "your"}
    assert not any(c["words"][-1].lower().strip(",.") in weak for c in chunks[:-1])
    for c, n in zip(chunks, chunks[1:]):
        assert c["end"] <= n["start"] + 1e-9  # one chunk on screen at a time


def test_one_keyword_per_sentence_prefers_plan_keywords():
    e = _e2w()
    words = _words("The liquid boils at minus twenty-six. Boiling soaks up heat from your milk.")
    keys = e.pick_keywords(words)
    assert len(keys) == 2
    assert e.pick_keywords(words, prefer=["heat"]) >= {[w["text"] for w in words].index("heat")}


def test_episode_to_world_emits_chunk_mode_and_keeps_line_mode(tmp_path):
    ep = tmp_path / "ep"
    ep.mkdir()
    clock = [dict(start=0.0, dur=3.0, end_of_speech=2.6, words=[dict(text=w, start=0.1 + 0.3 * i) for i, w in enumerate("Your fridge can't make cold. Nothing can.".split())]),
             dict(start=3.0, dur=3.0, end_of_speech=2.7, words=[dict(text=w, start=0.1 + 0.3 * i) for i, w in enumerate("It only moves heat out the back.".split())])]
    (ep / "clock.json").write_text(json.dumps(dict(scenes=clock, beats=[])))
    shot = lambda i: dict(id=f"s{i}", camera=dict(keys=[dict(t=0, cx=500, cy=900, z=1.5), dict(t="end", cx=520, cy=920, z=1.7)]), callouts=[], fx=[])
    plan = dict(version=1, set=dict(width=1152, height=2048, layers=[dict(id="L0", depth=0.5, src="x.png")]), anchors={}, shots=[shot(1), shot(2)],
                keywords=["heat"])
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    tool = ROOT / "cutaway-kit/tools/episode_to_world.py"
    style = ROOT / "styles/cutaway-2.5d.json"
    for flag, mode in (([], "chunk"), (["--captions", "line"], "line")):
        subprocess.run([sys.executable, tool, ep, tmp_path / "plan.json", tmp_path / "w.json", "--public", tmp_path / "pub", "--style", style, *flag], check=True, capture_output=True)
        w = json.loads((tmp_path / "w.json").read_text())
        assert w["captions"]["mode"] == mode and "keywords" not in w
        if mode == "chunk":
            assert w["captions"]["y"] == round(1920 * 0.70)
            lit = [c["words"][c["key"]] for c in w["captions"]["chunks"] if c["key"] >= 0]
            assert "heat" in lit and len(lit) == 3
        else:
            assert "chunks" not in w["captions"]
