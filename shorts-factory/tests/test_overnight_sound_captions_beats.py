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


# ---------------------------------------------------------------- camera beats (2.5D path)

def _shot_clock(dur=6.4, n=16):
    return dict(dur=dur, words=[dict(text=f"w{k}", start=round(0.1 + k * (dur - 0.6) / n, 3)) for k in range(n)])


def test_director_beats_become_kit_keys():
    from factory import world
    c = _shot_clock()
    s = dict(move=["push", "tilt"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=720, z=2.4, word=8), dict(cx=560, cy=1000, z=2.3, word="end")])
    world.beats(s, c, ["push", "tilt", "truck"], [2, 4], 2, 1152, 2048)
    assert [k["t"] for k in s["keys"]] == [0.0, c["words"][8]["start"], c["dur"]] and "beats" not in s
    assert s["from"] == dict(cx=576, cy=700, z=2.0) and s["to"] == dict(cx=560, cy=1000, z=2.3)
    cam = world.camera(s, c)
    assert "from" not in cam and len(cam["keys"]) == 3 and all(k["ease"] == "sine" for k in cam["keys"]) and cam["shake"] == 0.3
    at = world.pose_at(s, c["words"][8]["start"] / c["dur"], c["dur"])
    assert abs(at["z"] - 2.4) < 1e-9 and abs(at["cy"] - 720) < 1e-9, at
    half = world.pose_at(s, (c["words"][8]["start"] / 2) / c["dur"], c["dur"])  # half way through the first move, eased
    assert 2.0 < half["z"] < 2.4 and abs(half["z"] - (2.0 * 2.4) ** 0.5) < 1e-6
    assert world.pose_at(s, 1, c["dur"])["cy"] == 1000 and world.pose_at({"camera": cam}, 0.5, c["dur"]) == world.pose_at(s, 0.5, c["dur"])


def test_old_from_to_plans_still_read():
    from factory import world
    c = _shot_clock(4.0)
    old = {"move": "push", "from": dict(cx=576, cy=700, z=2.0), "to": dict(cx=576, cy=760, z=2.6)}
    s = json.loads(json.dumps(old))
    world.beats(s, c, ["push", "tilt", "truck"], [2, 4], 1, 1152, 2048)
    assert world.camera(s, c) == {"from": old["from"], "to": old["to"], "shake": 0.3}, "a one-move shot must stay the kit's from/to"
    for u in (0, 0.3, 0.5, 1):  # the kit's camera of a saved world-plan.json (from/to) reads as before
        ease = 0.5 - 0.5 * np.cos(np.pi * u)
        p = world.pose_at({"camera": world.camera(s, c)}, u)
        assert abs(p["cy"] - (700 + 60 * ease)) < 1e-9 and abs(np.log(p["z"]) - (np.log(2.0) + np.log(1.3) * ease)) < 1e-9


def test_beat_rules():
    from factory import world
    g, every = ["push", "tilt", "truck"], [2, 4]
    one = lambda dur: {"move": "push", "from": dict(cx=576, cy=700, z=2.0), "to": dict(cx=576, cy=760, z=2.6)}
    try:
        world.beats(one(6.4), _shot_clock(6.4), g, every, 3, 1152, 2048)
    except ValueError as e:
        assert "2 to 3 camera moves" in str(e)
    else:
        raise AssertionError("a 6.4 s shot with one move went through when the style asks for a beat every 2-4 s")
    world.beats(one(6.4), _shot_clock(6.4), g, None, 3, 1152, 2048)  # a style without the rule keeps one move per shot
    bad = [
        (dict(move="push", beats=[dict(cx=576, cy=700, z=2.0)]), "2 to 4 camera poses"),
        (dict(move=["push", "tilt"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=700, z=2.5, word=1), dict(cx=576, cy=900, z=2.5, word="end")]), "at least 1.2 s"),
        (dict(move=["push", "tilt"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=580, cy=705, z=2.02, word=8), dict(cx=576, cy=900, z=2.5, word="end")]), "hardly moves"),
        (dict(move=["push"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=700, z=2.5, word=8), dict(cx=576, cy=900, z=2.5, word="end")]), "one per move"),
        (dict(move="push", beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=900, z=2.5, word="end")]), "give it 3 camera moves"),
        (dict(move=["push", "zoom"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=700, z=2.5, word=8), dict(cx=576, cy=900, z=2.5, word="end")]), "move is one of"),
        (dict(move=["push", "tilt"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=700, z=2.5, word=99), dict(cx=576, cy=900, z=2.5, word="end")]), "word is a number"),
        (dict(move=["push", "tilt"], beats=[dict(cx=576, cy=700, z=2.0), dict(cx=576, cy=700, z=2.5, word=4), dict(cx=576, cy=900, z=2.5, word=8)]), "stops"),
    ]
    for s, why in bad:
        try:
            world.beats(s, _shot_clock(9.5), g, every, 4, 1152, 2048)
        except ValueError as e:
            assert why in str(e), (why, str(e))
        else:
            raise AssertionError(f"went through: {why}")


def test_episode_to_world_resolves_beats_by_word_and_refuses_backwards_keys(tmp_path):
    ep = tmp_path / "ep"
    ep.mkdir()
    words = "Hidden near the freezer a thin pipe carries a special liquid that boils".split()
    (ep / "clock.json").write_text(json.dumps([dict(start=0.0, dur=6.0, end_of_speech=5.6, words=[dict(text=w, start=round(0.1 + 0.42 * i, 3)) for i, w in enumerate(words)])]))
    keys = [dict(t=0, cx=500, cy=900, z=1.5), dict(t="w:pipe", cx=520, cy=1000, z=1.9), dict(t="w:boils-0.2", cx=540, cy=1200, z=1.8), dict(t="end", cx=560, cy=1250, z=1.6)]
    plan = dict(version=1, set=dict(width=1152, height=2048, layers=[dict(id="L0", depth=0.5, src="x.png")]), anchors={}, shots=[dict(id="s1", camera=dict(keys=keys), callouts=[], fx=[])])
    run = lambda: subprocess.run([sys.executable, ROOT / "cutaway-kit/tools/episode_to_world.py", ep, tmp_path / "plan.json", tmp_path / "w.json", "--public", tmp_path / "pub",
                                  "--captions", "line"], capture_output=True, text=True)
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    r = run()
    assert r.returncode == 0, r.stderr
    ts = [k["t"] for k in json.loads((tmp_path / "w.json").read_text())["shots"][0]["camera"]["keys"]]
    assert ts == [0.0, round(0.1 + 0.42 * 6, 3), round(0.1 + 0.42 * 12 - 0.2, 3), 6.0], ts
    keys[1]["t"] = "w:boils"  # after the third key: the camera would run backwards
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    r = run()
    assert r.returncode != 0 and "run forward" in r.stderr + r.stdout
