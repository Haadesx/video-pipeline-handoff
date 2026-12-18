"""One file of checks for things that really broke once. Offline, about ten seconds: ./sf check"""
import fcntl
import json
import random
import re
import runpy
import subprocess
import tempfile
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageChops, ImageStat

from factory import art, film, llm, package, research, run, sound, story, voice


def truth():
    page = "The kettle switches off when steam bends the strip, but only when the lid is closed.\nLight moves at 3 × 10^8 metres per second."
    assert research.quoted("Kettle switches off, when STEAM bends the strip", page)
    assert not research.quoted("the kettle switches on when steam bends the strip", page)
    assert not research.quoted("steam bends", page), "too short to prove anything"
    assert "only when the lid" in research.sentence("kettle switches off when steam bends", page), "the limit must stay visible"
    assert research.publisher("https://news.bbc.co.uk/a") == "bbc.co.uk" and research.publisher("https://en.wikipedia.org/x") == "wikipedia.org"
    said = [dict(id="S1", publisher="a.com", title="", text="The weight does stand on the bottom spokes, they do not hang from the top.")]
    for answer, clash in ((dict(disputed=True, source="S1", quote="they do not hang from the top"), True), (dict(disputed=True, source="S1", quote="a sentence that nobody ever wrote"), False), (dict(disputed=False, source="S1", quote="they do not hang from the top"), False)):
        with mock.patch.object(research, "ask_json", lambda *a, **k: answer):
            assert bool(research.disputed("wheels hang", said)) == clash, answer
    long = "\n".join(["filler words about nothing in particular here"] * 200 + ["the magnet slides past the sensor"] * 5 + ["more filler at the end"] * 200)
    cut = research.relevant(long, "magnet sensor", 600)
    assert "magnet" in cut and cut.split("\n")[-1] in long.split("\n"), "a window must end at the end of a line"


def page():
    """One shaky line may not cost the whole YouTube page, and the owner is told when something had to be improvised."""
    folder, tries = Path(tempfile.mkdtemp(prefix="sf-page-")), []
    facts, script = [dict(fact="f")], dict(shots=[dict(say="The wheel hangs from its top spokes.")])

    def model(stage, prompt, check=None, **kw):
        if stage == "package-check":
            return dict(titles={"0": "", "1": "promised too much"}, description="no support" if len(tries) < 2 else "None.", cover="false")
        for _ in range(3):
            tries.append(1)
            v = dict(titles=[f"good {len(tries)}", f"bad {len(tries)}"], description=f"text {len(tries)}", tags=["a"], cover="lie", cover_shot=2)
            try:
                check(v)
                return v
            except ValueError:
                continue
        raise llm.ModelError("three tries")
    with mock.patch.object(llm, "ask_json", model), mock.patch.object(llm, "down", lambda e: False):
        w, note = package.words(folder, dict(object="wheel"), script, facts, lambda m: None)
        assert w["titles"] == ["good 1", "good 2", "good 3"] and w["description"] == "text 2" and w["cover"] == "" and note.endswith("no confirmed cover"), (w, note)
    assert package.words(folder, {}, script, facts, None) == (w, note), "asked again for words that were already written"


def keeps():
    """What was paid for is kept: the props when one cannot be drawn, the better film when a redo made it worse, the takes of a reopened film. And a true film beats a pretty one."""
    def prop(item, *rest):
        drawn.append(item["name"])
        if item["name"] == "c":
            raise llm.ModelError("nobody could draw c")
        return dict(name=item["name"])

    class Shot:
        begin = art.Shot.begin

        def __init__(self, i, *rest):
            self.i, self.best = i, rest[-1]

        weak = property(lambda s: s.best["score"] < 8)

        def meet(self, takes):
            judged.append(self.i)
            self.best = dict(takes[0], score=5)

        def improve(self, extra=()):
            self.best = dict(self.best, score=7 if worse[0] else 9, svg="new")
    take, judged, worse = dict(svg="old", js="", score=8, seen="", broken=False), [], [False]
    for lies, kept in (([[], []], ["old", "old"]), ([[dict(shot=2, problem="it glows while it is off")], []], ["new", "new"])):
        folder, drawn, scores = Path(tempfile.mkdtemp(prefix="sf-keep-")), [], [8, 6]
        worse[0] = kept == ["old", "old"]  # the first redo must sink the shot's own score too, so that version goes back
        for name, v in dict(pages=[dict(publisher=f"{i}.com") for i in range(3)], facts=[{}] * 6, script=dict(title="T", shots=[{}] * 2), clock=[dict(dur=2)] * 2,
                            plan=dict(world="lab", props=[dict(name=n) for n in "abc"], shots=[{}] * 2)).items():
            run.save(folder / f"{name}.json", v)
        view = lambda *a: dict(score=scores.pop(0), would_leave="", ending="", redo=[dict(shot=1, why="w", do="d")])
        with mock.patch.multiple(run, assemble=lambda *a: {}, watch=view, untrue=lambda *a: lies.pop(0), say=lambda *a, **k: None), mock.patch.object(llm, "down", lambda e: False), \
                mock.patch.multiple(art, prop=prop, rig=lambda p, *a: p, paint=lambda *a: {}, Shot=Shot, room=lambda: 1, animate=lambda *a: [Shot(i, take) for i in range(2)]), \
                mock.patch.object(run.stage, "render", lambda *a: {"sfx": []}), \
                mock.patch.object(package, "build", lambda *a, **k: dict(film="x.mp4", verdict="ready")):
            run.produce(dict(title="T", mechanism="m", searches=[]), folder)
        assert sorted(drawn) == ["a", "b", "c"] and set(run.load(folder / "cast.json")) == {"a", "b"}, drawn
        done = run.load(folder / "shots.json")
        assert [s["svg"] for s in done["shots"]] == kept and not scores and not done["view"]["false"], f"the wrong version of the film was kept: {done}"
    # the line went dead after filming and before judging; the next run must judge and repair, not give up
    for i in range(2):
        (folder / f"shot{i + 1:02d}").mkdir()
        (folder / f"shot{i + 1:02d}/best.json").write_text(json.dumps(dict(take, score=0)))
    with mock.patch.multiple(art, Shot=Shot, room=lambda: 1):
        assert [s.best["score"] for s in art.animate({}, {}, [{}] * 2, {}, folder, lambda m: None)] == [9, 9] and sorted(judged) == [0, 1]


def carries():
    """Every shot after the first is animated against the last frame of the shot before, and told to keep its colours, shapes and position; with nothing before it, the call is exactly as before."""
    root = Path(tempfile.mkdtemp(prefix="sf-carry-"))
    jpgs = []
    for k in range(3):
        p = root / f"frame{k}.jpg"
        Image.new("RGB", (54, 96), (20 + 60 * k, 120, 200)).save(p)
        jpgs.append(p)
    film = dict(shots=[dict(say="The record spins.", show="a"), dict(say="It wobbles.", show="b")])
    shot = dict(framing="front", start="it stands", action="it turns", end="it leans", props=[], states={}, label="")
    plan = dict(world="midnight", props=[], handles=[], true=["a record spins"], shots=[dict(shot), dict(shot)])
    clock = [dict(dur=2.0, start=2.0 * k, words=[dict(text="w", start=0.2)]) for k in range(2)]
    asks, word = [], "last frame of the shot before"

    def model(stage, prompt, *a, **kw):
        asks.append((stage, prompt, kw.get("images") or ()))
        if stage == "critic":
            return json.dumps(dict(pick="A", score=5 if "wobbles" in prompt else 9, seen="it moves", best="", fixes=[], contact="", happens="the record turns"))
        return "```svg\n<svg/>\n```\n```js\nS.cam({z: 1}, 0, 1);\n```"

    def photo(self, svg, js, n):  # no Chrome: two of these three pictures are the frames of every take, and no two shots end on the same one
        return dict(svg=svg, js=js, files=[jpgs[self.i], jpgs[self.i + 1]], problems=[], faults=[], broken=False, n=n)

    def make(folder, best=None):  # a two-shot film; shot 1 may already be judged
        for k in (1, 2):
            (folder / f"shot{k:02d}").mkdir(parents=True)
        if best is not None:
            (folder / "shot01/best.json").write_text(json.dumps(dict(svg="<svg/>", js="", seen="x", problems=[], faults=[], broken=False, n=1, **best)))
        asks.clear()
        with mock.patch.object(llm, "ask", model), mock.patch.object(art, "ask", model), \
                mock.patch.object(art.Shot, "photograph", photo), mock.patch.object(art, "room", lambda: 1):
            art.animate(film, plan, clock, {}, folder, lambda m: None)
        return [(p, im) for s, p, im in asks if s == "animate"]

    anim = make(root / "a")  # a fresh film: the first shot films with no picture and no word about one
    first = [(p, im) for p, im in anim if "SHOT 1 of 2" in p]
    second = [(p, im) for p, im in anim if "SHOT 2 of 2" in p]
    carries = lambda want, im: any(str(want) == str(x) for x in im)
    assert first and second and all(not im and word not in p for p, im in first), first[:2]
    assert all(carries(jpgs[1], im) and word in p for p, im in second), second[:2]
    assert any(len(im) == 2 for _, im in second), "a repair keeps the review sheet and adds the last frame"
    anim = make(root / "b", dict(score=8, files=[str(jpgs[0])]))  # shot 1 judged before the run: shot 2 goes on from that picture
    assert anim and all("SHOT 2 of 2" in p and carries(jpgs[0], im) for p, im in anim), anim[:2]
    frames = {str(j) for j in jpgs}
    anim = make(root / "c", dict(score=8, files=[]))  # the shot before has no frames: nothing breaks, and no picture of it is shown
    assert anim and all("SHOT 2 of 2" in p and word not in p and not frames & set(map(str, im)) for p, im in anim), anim[:2]


def rescues():
    """A redo may not sink the whole film with it: a shot that lifted its own score or fixed its false picture is kept even when the second look scored lower, the worse redos go back, the log says what was kept and what went back, and a stranger who asks for nothing is never looked at twice."""

    def produce(takes, improve_map, false_lies, scores, redos):
        """Run one whole produce() with the art department faked, like keeps() does: a fake
        Shot, patched assemble/watch/untrue, patched stage.render and package.build. takes is the
        chosen take of every shot; improve_map says what a redo turns shot i into; false_lies and
        scores are what untrue() and watch() answer on each look; redos is what the stranger asks to
        be redone on every look. Returns (the delivered shots.json, every log line)."""

        class Shot:
            begin = art.Shot.begin

            def __init__(self, i, *rest):
                self.i, self.best = i, rest[-1]

            weak = property(lambda s: s.best["score"] < 8)

            def meet(self, taken):
                self.best = dict(taken[0], score=5)

            def improve(self, extra=()):
                self.best = improve_map[self.i]

        folder, lines = Path(tempfile.mkdtemp(prefix="sf-redo-")), []
        for name, v in dict(pages=[dict(publisher=f"{i}.com") for i in range(3)], facts=[{}] * 6,
                            script=dict(title="T", shots=[{}] * len(takes)), clock=[dict(dur=2)] * len(takes),
                            plan=dict(world="lab", props=[dict(name=n) for n in "abc"], shots=[{}] * len(takes))).items():
            run.save(folder / f"{name}.json", v)
        watch = lambda *a: dict(score=scores.pop(0), would_leave="", ending="", redo=[dict(r) for r in redos])
        with mock.patch.multiple(run, assemble=lambda *a: {}, watch=watch, untrue=lambda *a: false_lies.pop(0),
                                 say=lambda *a, **k: lines.append(a[0])), \
                mock.patch.object(llm, "down", lambda e: False), \
                mock.patch.multiple(art, prop=lambda item, *rest: dict(name=item["name"]), rig=lambda p, *a: p,
                                    paint=lambda *a: {}, Shot=Shot, room=lambda: 1,
                                    animate=lambda *a: [Shot(i, t) for i, t in enumerate(takes)]), \
                mock.patch.object(run.stage, "render", lambda *a: {"sfx": []}), \
                mock.patch.object(package, "build", lambda *a, **k: dict(film="x.mp4", verdict="ready")):
            run.produce(dict(title="T", mechanism="m", searches=[]), folder)
        return run.load(folder / "shots.json"), lines

    # (a) the redo lifts the shot's own score from 5 to 9, but the stranger's second look scores the
    # whole film lower (7 -> 6): the improved shot is kept, and the log says how many were kept and
    # how many went back
    takes = [dict(svg="old", js="", score=5, seen="", broken=False),
             dict(svg="old", js="", score=8, seen="", broken=False)]
    done, lines = produce(takes, {0: dict(svg="new", js="", score=9, seen="", broken=False)},
                          [[], []], [7, 6], [dict(shot=1, why="w", do="d")])
    assert [s["svg"] for s in done["shots"]] == ["new", "old"], f"the improved shot was thrown away: {done}"
    assert not done["view"]["false"], done["view"]
    assert any("kept the 1 shot(s) that improved" in m and "the other 0 went back" in m for m in lines), lines

    # (b) the redo sinks the shot's own score from 8 to 4 and the whole film drops too (7 -> 6):
    # the worse shot goes back, exactly as the all-or-nothing revert used to deliver
    takes = [dict(svg="old", js="", score=8, seen="", broken=False),
             dict(svg="old", js="", score=8, seen="", broken=False)]
    done, lines = produce(takes, {0: dict(svg="new", js="", score=4, seen="", broken=False)},
                          [[], []], [7, 6], [dict(shot=1, why="w", do="d")])
    assert [s["svg"] for s in done["shots"]] == ["old", "old"], f"the worse shot was kept: {done}"
    assert any("kept the 0 shot(s) that improved" in m and "the other 1 went back" in m for m in lines), lines

    # (c) the stranger calls shot 2 false, the redo fixes it and the whole film is worth more
    # (one false fewer), so the redone film is delivered as it stands and the report carries no
    # false picture
    takes = [dict(svg="old", js="", score=8, seen="", broken=False)] * 2
    done, lines = produce(takes, {0: dict(svg="new", js="", score=9, seen="", broken=False),
                                  1: dict(svg="new", js="", score=9, seen="", broken=False)},
                          [[dict(shot=2, problem="it glows while it is off")], []], [8, 6],
                          [dict(shot=1, why="w", do="d")])
    assert [s["svg"] for s in done["shots"]] == ["new", "new"], f"the fixed picture was thrown away: {done}"
    assert not done["view"]["false"], f"the report still calls the film weak: {done['view']}"

    # (d) the stranger asks for nothing: the film is delivered as it was and the second look is
    # never paid for
    takes = [dict(svg="old", js="", score=8, seen="", broken=False)] * 2
    scores = [7, 8]
    done, lines = produce(takes, {0: dict(svg="new", js="", score=9, seen=""), 1: dict(svg="new", js="", score=9, seen="")},
                          [[], []], scores, [])
    assert [s["svg"] for s in done["shots"]] == ["old", "old"], f"the untouched film was altered: {done}"
    assert scores == [8] and not done["view"]["redo"] and not done["view"]["false"], (scores, done["view"])

    # (e) the whole film drops (the falsehood moves from shot 1 to shot 2 and the score sinks) but
    # shot 1's redo fixed its false picture even though it sank shot 1's own score (8 -> 4): shot 1
    # is kept anyway, shot 2's worse redo goes back, and the fixed complaint leaves the report
    takes = [dict(svg="old", js="", score=8, seen="", broken=False),
             dict(svg="old", js="", score=7, seen="", broken=False)]
    done, lines = produce(takes, {0: dict(svg="new", js="", score=4, seen="", broken=False),
                                  1: dict(svg="new", js="", score=4, seen="", broken=False)},
                          [[dict(shot=1, problem="it glows while it is off")],
                           [dict(shot=2, problem="now it is shot 2")]],
                          [7, 6], [dict(shot=2, why="w", do="d")])
    assert [s["svg"] for s in done["shots"]] == ["new", "old"], f"the shot that fixed its false picture was thrown away: {done}"
    assert not done["view"]["false"], f"the report still calls a fixed picture weak: {done['view']}"


def underscores():
    """The film's bed: a quiet pad that is the same on every call, moves under the voice, and never comes near the clip."""
    for n in (0, 480, 3 * sound.RATE, 45 * sound.RATE):
        x = sound.bed(n)
        assert len(x) == n and x.dtype == np.float32 and np.isfinite(x).all(), f"a broken bed at n={n}"
    x = sound.bed(3 * sound.RATE)
    peak, rms = float(np.abs(x).max()), float(np.sqrt(np.mean(x.astype(np.float64) ** 2)))
    assert 0.005 < peak < 0.05 and rms > 0, f"the bed is not a quiet sound: peak {peak}, rms {rms}"
    assert x.tobytes() == sound.bed(3 * sound.RATE).tobytes(), "two beds differ"
    early = float(np.sqrt(np.mean(x[:sound.RATE].astype(np.float64) ** 2)))
    late = float(np.sqrt(np.mean(x[-sound.RATE:].astype(np.float64) ** 2)))
    assert abs(late - early) > 0.05 * max(early, late), f"the bed does not move: {early} then {late}"
    assert np.abs(sound.room(len(x)) + x).max() < 0.3, "the bed fights the voice for headroom"


def thin():
    """The same pages give two facts one time and eight the next, so a thin answer is asked for once more and added to."""
    says = dict(S1="in this machine part number {} pushes the lever along", S2="the lever only goes forward because of number {} behind it")
    pages = [dict(id=i, publisher=i, title="", text=" ".join(t.format(n) for n in range(9))) for i, t in says.items()]
    rows = lambda ns: [dict(fact=f"Part {n} pushes the lever.", support=[dict(source=i, quote=t.format(n)) for i, t in says.items()]) for n in ns]
    answers, prompts = [rows([0, 1, 2, 3, 4, 20, 21, 22]), rows([5, 6, 7])], []  # nobody printed anything about parts 20 to 22

    def model(stage, prompt, check=None, **kw):
        if stage != "facts":
            return [dict(i=i, S1="yes", S2="yes") for i in range(9)]
        prompts.append(prompt)
        check(answers[0])  # three new ones are welcome the second time
        return answers.pop(0)
    with mock.patch.object(research, "ask_json", model):
        found = research.facts("machine", pages, lambda m: None)
    assert [f["id"] for f in found] == [f"F{n}" for n in range(1, 9)], found
    assert "Part 4 pushes" not in prompts[0] and "Part 4 pushes" in prompts[1], "the second question must say what is known"


def replies():
    assert llm._parse('Sure!\n```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
    assert llm._parse('{"i": 0, "S1": "yes"}\n{"i": 1, "S1": "no"}\n') == [{"i": 0, "S1": "yes"}, {"i": 1, "S1": "no"}], "a list written row by row is still a list"
    assert llm._parse('{"a": 1}\nThat is all.') == {"a": 1} == llm._parse('{"a": 1}\n[Note: frame 3 is blurry]')
    with mock.patch.object(llm, "ask", lambda *a, **k: '{"i": 0}'):
        assert llm.ask_json("x", "", rows=True) == [{"i": 0}], "a list with one row is still a list"
    assert llm.many("one fix") == ["one fix"] and llm.many(None) == [] and llm.many([1, 2]) == [1, 2]
    for bad in ("no data", "{broken", '{"i": 0}\n{"i": '):
        try:
            llm._parse(bad)
        except ValueError:
            continue
        raise AssertionError("a broken reply was accepted")
    good = {"title": "t", "shots": [dict(say="one two three", show="x", facts=[], tone="hook")] * 9}
    story._check_script(good)
    try:
        story._check_script({"title": "t", "shots": good["shots"][:3]})
    except ValueError:
        return
    raise AssertionError("a three-shot script was accepted")


def timing():
    words = "Touch it, and your skin steals some.".split()
    found = [["touch", 0.4, 0.6], ["it", 0.7, 0.8], ["skin", 1.5, 1.8], ["some", 2.2, 2.5]]
    at = voice.place(words, found, 0.4, 2.6)
    assert at == sorted(at) and at[0] == 0.4 and at[4] == 1.5 and 0.7 < at[2] < 1.5, at
    clock = [dict(start=0.0, dur=3.0, end_of_speech=2.6, words=[dict(text=w, start=t) for w, t in zip(words, at)]),
             dict(start=3.0, dur=3.0, end_of_speech=2.5, words=[dict(text=w, start=0.2 + i * 0.3) for i, w in enumerate("So it never had to press at all.".split())])]
    cues = voice.captions(clock)
    assert [w["text"] for c in cues for w in c["words"]] == [w["text"] for s in clock for w in s["words"]], "captions lost a word"
    assert all(a["end"] <= b["start"] + 1e-6 and a["end"] > a["start"] for a, b in zip(cues, cues[1:])), "captions overlap"
    for name in "click pop whoosh tick thud zap chime hum riser".split():
        x = sound.make(name)
        assert np.isfinite(x).all() and 0.05 < np.abs(x).max() <= 0.3, f"the {name} sound is broken"


def speaks():
    """The voice the owner picked really speaks on this Mac: the engine config names exists, Serena answers with the storyteller instruct, both lines are 16-bit mono speech under 4.5 s, and a tone speed shortens the line."""
    v = llm.CFG["voice"]
    assert v.get("name") and v.get("instruct"), "the voice block must name a speaker and carry an instruct"
    assert Path(v["python"]).exists() and Path(v["model"]).exists(), f"the voice engine is missing: {v['python']} / {v['model']}"
    d = Path(tempfile.mkdtemp(prefix="sf-speak-"))
    lines = [dict(text="A needle reads the shove back out.", speed=1.0, out=str(d / "slow.wav")),
             dict(text="A needle reads the shove back out.", speed=1.2, out=str(d / "fast.wav"))]
    done = subprocess.run([v["python"], str(Path(voice.__file__).with_name("speak.py"))],
                          input=json.dumps(dict(model=v["model"], voice=v["name"], instruct=v["instruct"], lines=lines)),
                          capture_output=True, text=True, timeout=600, env={"PATH": "/opt/homebrew/bin:/usr/bin:/bin"})
    assert done.returncode == 0, f"speak.py failed: {done.stderr[-500:]}"
    for out in (d / "slow.wav", d / "fast.wav"):
        assert out.exists(), f"{out.name} was never written"

    def probe(path):
        with wave.open(str(path)) as f:
            n, ch, sw, sr = f.getnframes(), f.getnchannels(), f.getsampwidth(), f.getframerate()
            x = np.frombuffer(f.readframes(n), "<i2").astype(np.float64) / 32768
        assert ch == 1 and sw == 2, f"{path.name} is not 16-bit mono"
        rms = float(np.sqrt(np.mean(x ** 2)))
        assert rms > 0.01, f"{path.name} is silent (rms {rms:.4f})"
        assert n / sr <= 4.5, f"{path.name} runs {n / sr:.2f} s"
        return n / sr
    slow, fast = probe(d / "slow.wav"), probe(d / "fast.wav")
    assert fast < slow, f"speed 1.2 did not shorten the line: {slow:.2f} s vs {fast:.2f} s"


def money():
    """The cap counts what the provider really asks, the owner's balance is never drawn on, and no film starts at double price."""
    book = llm.Ledger(None, 0.5)
    book.add("x", {"prompt_tokens": 1_000_000, "cost": 0, "opencode": {"list_cost": 0.3}}, 1)
    assert book.usd == 0.3, "the provider's own figure was ignored"
    book.check()
    assert not issubclass(llm.RealMoney, Exception), "a stage that catches everything would carry on paying"
    with mock.patch.object(llm, "PAID", Path(tempfile.mkdtemp(prefix="sf-paid-")) / "balance-charged"):
        book.add("x", {"prompt_tokens": 10, "cost": 0.01}, 1)
        book.add("x", {"prompt_tokens": 10, "cost": 0.02}, 1)
        assert run.hold()[0] and "took $0.03 from your own balance" in run.hold()[1], "the next night would pay again"
        try:
            llm.Ledger(None, 0.5).check()  # the next film opens a new ledger
            raise AssertionError("the balance was charged and the run went on")
        except llm.RealMoney:
            pass
    meter = lambda status: mock.Mock(json=lambda: {"usage": {"rolling": dict(status="ok", resetsAt="2026-12-16T05:25:14.000Z"), "monthly": dict(status=status, resetsAt="2026-12-27T18:09:25.000Z")}})
    with mock.patch.object(llm, "_token", lambda: ""), mock.patch.object(llm.requests, "get", lambda *a, **k: meter("ok")):
        assert llm.used_up() == ""
    with mock.patch.object(llm, "_token", lambda: ""), mock.patch.object(llm.requests, "get", lambda *a, **k: meter("rate-limited")):
        assert "monthly limit is reached until Sunday 27 December" in llm.used_up(), llm.used_up()
    at = lambda day, hour, minute: datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc).timestamp()  # the 16th is a Wednesday
    # dear() must follow whatever provider is live; test its boundary with a synthetic window, not the config's current hours
    with mock.patch.dict(llm.CFG["model"]["double_price"], utc_hours=[6, 7, 8, 9]):
        assert [run.dear(at(*t)) for t in ((16, 5, 59), (16, 6, 0), (16, 9, 59), (16, 10, 0), (19, 7, 0))] == [False, True, True, False, False]


def night():
    """A killed run, a torn history and an hour without a provider may not cost a film or a paid step."""
    root = Path(tempfile.mkdtemp(prefix="sf-night-"))
    half = root / "episodes/half"
    half.mkdir(parents=True)
    run.save(half / "topic.json", dict(title="Half made", mechanism="m", slug="half", retried=True))
    (root / "history.jsonl").write_text('{"date": "2026-12-1')
    tries, asked = [], []

    def produce(topic, folder):
        tries.append(topic["slug"])
        if len(tries) < 5:
            raise llm.ModelError("no usable take for shot [3]")  # what a dead line looks like from the art department
        return run.save(folder / "result.json", dict(film="x.mp4", title=topic["title"], verdict="ready", why="", score=8, would_leave="", seconds=45, minutes=1, usd=0.1))
    with mock.patch.multiple(run, ROOT=root, EPISODES=root / "episodes", HISTORY=root / "history.jsonl", produce=produce, say=lambda *a, **k: None), \
            mock.patch.object(llm, "down", lambda e: True), mock.patch.object(story, "topics", lambda *a: asked.append(1) or []), mock.patch.object(time, "sleep"), \
            mock.patch.object(run, "dear", lambda t: False), mock.patch.object(llm, "used_up", lambda: ""):
        assert run.make(1, 1) == 0 and tries == ["half"] * 5 and not asked, "the half-made film was not finished first"
        assert [h["status"] for h in run.history()] == ["finished"] and not run.unfinished()
        assert "1 ready" in (root / "MORNING.md").read_text()
    # weak films may not go on all night, a charge to the balance ends it, and the morning note says which it was
    idea, made = (lambda *a: [dict(title=f"Idea {len(made)}", mechanism="m")]), []

    def weak(topic, folder):
        made.append(topic["slug"])
        folder.mkdir(parents=True, exist_ok=True)
        return run.save(folder / "result.json", dict(film="x.mp4", title=topic["title"], verdict="weak", why="dull", score=4, would_leave="", seconds=45, minutes=1, usd=0.1))

    def charged(topic, folder):
        llm.PAID.write_text("0.17")  # calls that were under way when the first charge was noticed have been charged too
        raise llm.RealMoney("took $0.02")
    with mock.patch.multiple(run, ROOT=root, EPISODES=root / "episodes", HISTORY=root / "history.jsonl", produce=weak, say=lambda *a, **k: None, dear=lambda t: False), \
            mock.patch.object(story, "topics", idea), mock.patch.object(time, "sleep"), mock.patch.object(llm, "used_up", lambda: ""):
        said = lambda words: words in (root / "MORNING.md").read_text()
        assert run.make(2, 1) == 1 and len(made) == 4, f"{len(made)} weak films in one night"
        assert said("Stopped at 0 of 2: 4 films came out weak or failed")
        paid = []

        def broke(topic, folder):
            paid.append(1)
            raise llm.BudgetSpent("cap")
        with mock.patch.object(run, "produce", broke):
            assert run.make(2, 1) == 1 and len(paid) == 4, f"{len(paid)} films paid to the cap in one night"
        with mock.patch.object(run, "produce", charged), mock.patch.object(llm, "PAID", root / "balance-charged"):
            assert run.make(1, 1) == 1 and said("took $0.17 from your own balance")
        naps, clock = [], [0.0]  # half past midnight in the fake world is too close to a double price that lasts until five
        with mock.patch.object(run, "dear", lambda t: 3600 <= t < 5 * 3600), mock.patch.object(time, "time", lambda: clock[0] + 2400), \
                mock.patch.object(time, "sleep", lambda n: naps.append(n) or clock.__setitem__(0, clock[0] + n)):
            run.make(1, 8)
            assert len(naps) == 1 and 4.3 * 3600 < naps[0] < 4.5 * 3600, naps
            clock[0], made[:] = 0.0, []
            run.make(1, 2)
            assert sum(naps[1:]) <= 2 * 3600 and not made and said("Stopped at 0 of 1: the provider charges double"), naps
        naps, clock = [], [0.0]
        with mock.patch.object(time, "time", lambda: clock[0]), mock.patch.object(time, "sleep", lambda n: naps.append(n) or clock.__setitem__(0, clock[0] + n + 1)):
            with mock.patch.object(llm, "used_up", lambda: "your plan's monthly limit is reached until Sunday"):
                run.make(1, 8)
                assert not made and said("Stopped at 0 of 1: your plan's monthly limit") and clock[0] < 9 * 3600
            # a film's own trouble is no outage: no growing naps while the provider is fine
            naps.clear()
            tries = []

            def hopeless(topic, folder):
                tries.append(topic["slug"])
                raise llm.ModelError("nobody could draw it")
            with mock.patch.object(run, "produce", hopeless), mock.patch.object(llm, "down", lambda e: False):
                run.make(1, 8)
            assert max(naps) <= 30 and len(tries) == 4, (max(naps), tries)  # two films, each tried twice, and the night ends

            def thin(topic, folder):
                made.append(1)
                raise run.Drop("only 2 facts")
            clock[0], made[:] = 0.0, []
            with mock.patch.object(run, "produce", thin):
                run.make(1, 8)
            assert 20 < len(made) < 50, f"{len(made)} ideas burned in a night without research"
        # a run started by hand is still going when the timer fires: the night waits for it
        with (root / "logs/running.lock").open("w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            night_run = threading.Thread(target=lambda: made.append(run.make(0, 1)))
            night_run.start()
            night_run.join(0.5)
            assert night_run.is_alive(), "the timer gave its night away"
        night_run.join(5)
        assert made[-1] == 0 and not night_run.is_alive()
    # a damaged script is written again, and the voice and pictures made for the old one go with it
    for name in ("facts.json", "clock.json", "shots.json"):
        (half / name).write_text(json.dumps([name]))
    (half / "script.json").write_text('{"title": "T", "sho')
    assert run.step(half / "script.json", lambda: ["new"]) == ["new"] and run.step(half / "facts.json", None) == ["facts.json"]
    assert not (half / "clock.json").exists() and not (half / "shots.json").exists(), "an old voice under a new script"


def stage():
    where = Path(tempfile.mkdtemp(prefix="sf-check-"))
    scene = lambda i, start, dur, svg, js="": dict(id=f"s{i}", start=start, dur=dur, words=[], svg=f'<g class="world">{svg}</g>', js=js, enter="cut")
    show = lambda scenes, times, name: film.shoot(dict(world="midnight", cast={}, captions=[], scenes=scenes), times, where / name, width=270, png=True)
    green = lambda f: sum(1 for r, g, b in np.asarray(Image.open(f).convert("RGB")).reshape(-1, 3).tolist() if g > 200 and r < 90 and b < 90)
    # every frame belongs to exactly one shot, also right at the cuts
    rng, at, scenes, cuts = random.Random(3), 0, [], []
    for i in range(8):
        n = rng.randint(60, 200)
        scenes.append(scene(i + 1, round(at / 30, 4), round(n / 30, 4), f'<rect width="1080" height="1920" fill="{["#00ff00", "#ff0000"][i % 2]}"/>'))
        at += n
        cuts.append(at)
    files, _ = show(scenes, [(c + d) / 30 for c in cuts[:-1] for d in (-1, 0)], "cuts")
    assert all((green(f) > 50000) == ((k // 2 + k % 2) % 2 == 0) for k, f in enumerate(files)), "a blank or wrong frame at a cut"
    # a lid turns around its hinge, not around its middle
    files, _ = show([scene(1, 0, 2, '<rect id="r" x="400" y="400" width="300" height="60" fill="#00ff00"/>', "S.to('#r',{rotation:90,svgOrigin:'400 400',duration:.5},0)")], [1.5], "hinge")
    px = np.asarray(Image.open(files[0]).convert("RGB")).astype(int)
    ys, xs = np.nonzero((px[..., 1] > 200) & (px[..., 0] < 90))
    assert abs(ys.max() * 4 - 700) < 12 and abs(xs.min() * 4 - 340) < 12, "the hinge is wrong"
    # four browsers each film a quarter, so a frame may not depend on how it was reached
    clash = [scene(1, 0, 3, '<rect id="r" x="100" y="800" width="200" height="200" fill="#00ff00"/>', "S.to('#r',{x:600,duration:1},1); S.to('#r',{x:-50,duration:1},1.5)")]
    walked, jumped = show(clash, [k / 30 for k in range(51)], "walk")[0][-1], show(clash, [50 / 30], "jump")[0][0]
    assert sum(ImageStat.Stat(ImageChops.difference(Image.open(walked).convert("RGB"), Image.open(jumped).convert("RGB"))).mean) < 0.01, "frames depend on playback order"
    # a shot's mistakes are reported, not swallowed
    _, report = show([scene(1, 0, 1, "<circle r='3'/>", "S.sfx('click', undefined + 1); S.at('nope')")], [0.1], "errors")
    assert report["problems"] and not report["sfx"], report
    # The place, the main object and where its handles stand come from the plan, so no two shots can contradict each other. This lid begins down, because the plan
    # says 1, and it ends up although nobody moves it, or moves it halfway, or pushes it aside. And a take that places the film's own hand beats one that draws a hand.
    plan = dict(world="midnight", props=[dict(name="box"), dict(name="hand")], set=dict(far="", ground='<rect y="1240" width="1080" height="760" fill="#222222"/>'),
                shots=[dict(props=["box", "hand"], enter="cut", states=dict(lid=[1.0, 0.0]))])
    lid = '<g class="lid"><rect x="-60" y="-400" width="120" height="100" fill="#00ff00"/></g><g class="lamp"><rect x="-150" y="-60" width="30" height="30"/></g>'
    cast = dict(box=dict(svg=f'<rect x="-200" y="-100" width="400" height="200" fill="#888888"/>{lid}', box=[-200, -400, 200, 100],
                         rig="lid: (v) => P.move('.lid', 0, 200 * v), lamp: (v) => P.set('.lamp', 'fill', v > 0.5 ? '#ff0000' : '#222222'),"),
                hand=dict(svg='<rect width="40" height="40"/>', box=[0, 0, 40, 40]),
                deep=dict(svg='<rect x="-400" y="-500" width="800" height="1000" fill="#00ff00"/>', box=[-400, -500, 400, 500], inside=True))
    s = object.__new__(art.Shot)
    vars(s).update(i=0, plan=plan, cast=cast, clock=[dict(start=0, dur=1, words=[])], times=[0, 0.5, 0.95], folder=where / "shot", best=None, log=lambda m: None,
                   judge=lambda takes: dict(takes[0], score=5, seen=""))
    takes = [s.photograph(f'<g class="world">{svg}</g>', js, n) for n, (svg, js) in enumerate((
        ('<rect x="900" width="40" height="40"/>', ""),
        ('<g id="hand" data-cast="hand"></g>', "S.look('.lid', 0.5, 0, 0).look('.lid', 0.5, 0.3, 0.6); S.pose({lid: 0}, 0.3, 0.6)"),
        ('<g id="box" data-cast="box"></g>', ""),
        ("", "S.pose({lid: 0.5}, 0.2, 0.2); S.to('.lid', {x: 500, duration: 0.2}, 0.1); S.label('.lid', 'lid')")))]

    def seen(file, rgb=(0, 255, 0)):
        ys, xs = np.nonzero((abs(np.asarray(Image.open(file).convert("RGB")).astype(int) - rgb) < 90).all(axis=2))
        return [round(2 * float(x)) for x in (xs.mean(), ys.mean(), xs.max() - xs.min())] if len(xs) else None
    near = lambda a, b: all(abs(x - y) < 16 for x, y in zip(a, b))
    for t in (takes[0], takes[3]):
        assert near(seen(t["files"][0]), (540, 720, 254)) and near(seen(t["files"][2]), (540, 296, 254)), [seen(f) for f in t["files"]]
    assert any("only its handles move it" in f for f in takes[3]["faults"]), takes[3]["faults"]
    assert near(seen(takes[1]["files"][0]), (540, 720, 540)), seen(takes[1]["files"][0])
    assert any("never move it" in f for f in takes[0]["faults"]) and not takes[1]["faults"] and (takes[0]["lost"], takes[1]["lost"]) == (1, 0), [t.get("faults") for t in takes]
    assert takes[2]["broken"] and "already stands" in takes[2]["problems"][0], takes[2]
    s.meet(takes[:2])
    assert s.best["svg"] == takes[1]["svg"], "the film's own hand lost to a made-up one"

    def play(name, states, js, *times):
        one = dict(plan, shots=[dict(props=[name], enter="cut", states=states)])
        files, report = film.shoot(art.page(one, [dict(start=0, dur=2, words=[])], cast, {0: dict(svg="", js=js)}), times, where / f"{name}{len(states)}", width=540, png=True)
        assert not report["problems"], report["problems"]
        return files
    # the plan says that the lamp goes on first and the lid rises because of it; an animator who does it the other way round is put right
    early, late = play("box", dict(lamp=[0.0, 1.0], lid=[1.0, 0.0]), "S.pose({lid: 0}, 0.9, 0.2); S.pose({lamp: 1}, 1.4, 0.4)", 0.5, 0.9)
    assert seen(early, (255, 0, 0)) is None and seen(late, (255, 0, 0)), "the effect came before its cause"
    # a lamp too small to be seen is filmed from near when it goes on, and a view from inside never shows where the drawing ends
    lamp = seen(play("box", dict(lamp=[0.0, 1.0]), "S.pose({lamp: 1}, 1.2, 0.2)", 1.3)[0], (255, 0, 0))
    assert 180 < lamp[2] < 230, lamp
    # a hand's tip is on the part it presses, and how large an object is drawn does not depend on a lid that lies beside it
    cast["hand"]["tip"] = [20, 40, 0, -1]
    one = dict(plan, shots=[dict(props=["box", "hand"], enter="cut", states=dict(lid=[1.0, 1.0], lamp=[1.0, 1.0]))])
    files, report = film.shoot(art.page(one, [dict(start=0, dur=2, words=[])], {**cast, "hand": dict(cast["hand"], svg='<rect width="40" height="40" fill="#ff00ff"/>')}, {0: dict(
        svg='<g class="world"><g id="hand" data-cast="hand"></g></g>', js="S.touch('#hand', '.lamp', 1, 0.5)")}), [0.2, 1.2], where / "touch", width=540, png=True, parts=True)
    (x, y, _), (u, v, _) = seen(files[1], (255, 0, 0)), seen(files[1], (255, 0, 255))
    assert not report["problems"] and seen(files[0], (255, 0, 255)) is None and abs(x - u) < 8 and 0 < y - v < 70, (report["problems"], (x, y), (u, v))
    assert report["parts"][1]["*"] == [-200, -200, 200, 100], report["parts"][1]
    inside = Image.open(play("deep", {}, "S.cam({z: 0.6, x: 100}, 0, 0)", 0)[0]).convert("RGB")
    assert all(g > r + 60 and g > b + 60 for r, g, b in (inside.getpixel(at) for at in ((2, 2), (537, 2), (2, 957), (537, 957)))), "an edge of the view from inside is seen"


def plans():
    """A plan is held against the words and against reality before anything is drawn, and whoever repairs it sees the plan and the complaint."""
    film_ = dict(shots=[dict(say="The magnet holds the flap.", show="a"), dict(say="The coil goes dark.", show="b")])
    draw = lambda second: dict(world="midnight", place="", needs="", props=[dict(name="Valve open", what="w", known_by="k", parts="p", inside="true")],
                               handles=[dict(name=n, prop="valve-open", zero=f"{n} off", one=f"{n} on") for n in ("flap", "coil")],
                               shots=[dict(framing="f", start="s", action="a", end="e", props=["valve-open"], states=x) for x in (dict(flap=1, coil=["0", 1]), second)])
    versions, asked, up = [draw(dict(flap=0, coil=[1, 0])), draw(dict(coil=[1, 0]))], [], []

    def model(stage, prompt, **kw):
        if asked and not up:  # the line goes dead right after the first plan
            raise llm.ModelError("HTTP 503")
        asked.append((stage, prompt))
        rows = lambda letter, **row: [dict(row, **{letter: m}) for m in re.findall(rf"^({dict(moment='M', jump='J')[letter]}\d+): ", prompt, re.M)]
        return json.dumps(versions[min(1, sum(s == "plan" for s, _ in asked) - 1)] if stage == "plan"
                          else dict(lines=[dict(line=i, claim="", words="ok", picture="ok", why="", instead="") for i in (0, 1)]) if stage == "verify"
                          else dict(moments=rows("moment", ok="true"), jumps=rows("jump", ok=False, why="nobody shut it", do="keep it open"), shots=[dict(shot=i, seen_from="front", ok="yes") for i in (1, 2)]))
    draft = Path(tempfile.mkdtemp(prefix="sf-check-")) / "plan-draft.json"
    with mock.patch.object(llm, "ask", model), mock.patch.object(llm, "down", lambda e: not up):
        make = lambda: art.plan(film_, dict(title="t"), [dict(id="F1", fact="a magnet holds the flap", support=[])], [], lambda m: None, draft)
        try:
            make()
            raise AssertionError("a plan that nobody could check went on during an outage")
        except llm.ModelError:
            up.append(True)
        v = make()  # when the provider is back, the plan from before the outage is still there
    again = [p for s, p in asked if s == "plan"][1:]
    assert len(again) == 1 and "from shot 1 to shot 2: nobody shut it" in again[0] and '"flap": [0.0, 0.0]' in again[0], again
    assert v["shots"][1]["states"] == dict(coil=[1.0, 0.0], flap=[1.0, 1.0]) and not v["props"][0]["inside"], v


def settles():
    runpy.run_module("factory.story", run_name="__main__")


if __name__ == "__main__":
    for check in (settles, truth, thin, replies, timing, speaks, money, page, plans, keeps, carries, rescues, underscores, night, stage):
        check()
        print("ok", check.__name__)
