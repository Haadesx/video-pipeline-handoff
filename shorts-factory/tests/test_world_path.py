"""The cutaway world path, end to end on a real episode, with the model, the painter, the depth model and the kit's renderer faked.

python3 -m pytest tests/test_world_path.py   (or: python3 tests/test_world_path.py)
Offline. The kit's own check_world.py runs for real; episode_to_world.py too once it exists.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from factory import llm, package, run, world  # noqa: E402

EPISODE = ROOT / "episodes/20261217-0206-how-touch-displays-work"
PICTURE = ROOT / "experiments/world-pilot-touch/world.png"
LAYERS = ROOT / "remotion/public/world/touch"
KIT = world.kit  # the real one, for the kit's tools that run here
PARTS = [dict(name="finger", where="top", shots=[1, 5]), dict(name="cover glass", where="upper", shots=[1, 3]),
         dict(name="electrode grid", where="middle", shots=[2, 4, 5]), dict(name="display layer", where="lower", shots=[3]),
         dict(name="circuit board", where="bottom", shots=[7])]
ANCHORS = {"glass": dict(x=520, y=640, part="the cover glass"), "grid": dict(x=420, y=1000, part="the electrode grid"),
           "contact": dict(x=600, y=560, part="where the finger presses"), "display": dict(x=560, y=1300, part="the display layer"),
           "board": dict(x=560, y=1600, part="the circuit board"), "chip": dict(x=700, y=1650, part="a chip on the board")}


def camera(cy, z, z2=None, cx=576, move="push", transition="move"):
    return dict(move=move, transition=transition, **{"from": dict(cx=cx, cy=cy, z=z), "to": dict(cx=cx, cy=cy + (0 if z2 else 60), z=z2 or z)})


def good_plan():
    shots = [camera(620, 1.6, 1.9, transition="cut"), camera(900, 1.5, move="tilt"), camera(1150, 1.4, move="tilt"), camera(950, 1.8, 2.2),
             camera(700, 1.8, move="tilt"), camera(650, 1.5, move="truck"), camera(1450, 1.6, move="tilt", transition="whip"),
             camera(800, 1.4, move="truck"), camera(1024, 1.3, 1.0)]
    shots[0].update(callouts=[dict(anchor="glass", text="cover glass", word=2)], fx=[dict(type="glow", anchor="contact", word=6)])
    shots[1].update(callouts=[dict(anchor="grid", text="ELECTRODE GRID", word=5)], fx=[dict(type="trace", path=["grid", "display"], word=8)])
    shots[4].update(callouts=[dict(anchor="contact", text="CHARGE SHIFTS", word=5)], fx=[dict(type="pulse", anchor="contact", word=3)])
    shots[6].update(callouts=[dict(anchor="chip", text="CHIP", word=1)], fx=[dict(type="particles", anchor="chip", preset="charge", word=3)])
    clock = json.loads((EPISODE / "clock.json").read_text())
    for s, c in zip(shots, clock):  # the style asks for a camera beat every 2 to 4 s: the long shots make two moves, the short ones keep the old from/to
        if c["dur"] >= 5:
            a, b = s.pop("from"), s.pop("to")
            mid = min(range(len(c["words"])), key=lambda k: abs(c["words"][k]["start"] - c["dur"] / 2))
            s.update(move=[s["move"], "push"], beats=[a, dict(cx=a["cx"], cy=(a["cy"] + b["cy"]) / 2, z=round(a["z"] * 1.1, 3), word=mid), dict(b, word="end")])
    return json.loads(json.dumps(dict(anchors=ANCHORS, shots=shots)))  # a fresh copy each time: a test spoils its own


class Model:
    """Plays the model: one answer per stage, the real ask_json parses and checks it."""

    def __init__(self, direct=None):
        self.asked, self.direct = [], list(direct or [good_plan()])

    def __call__(self, stage, prompt, system="", images=(), **kw):
        self.asked.append(stage)
        for p in images:
            assert Path(p).exists(), f"{stage} was shown a picture that is not there: {p}"
        if stage == "world-prompt":
            text = ("A smartphone touchscreen cut open from top to bottom: a flat stylised index finger at the top presses a thick cover glass, "
                    "beneath it a glowing cyan electrode grid of fine crossing wires, then a thin display layer lit from within, and at the bottom a dark "
                    "circuit board with tiny chips, all seated in a dark metallic frame, each layer apart from the next by a small gap, warm glow where the finger touches.")
            return json.dumps(dict(prompt=text, parts=PARTS))
        if stage == "world-look":
            return json.dumps(dict(parts=[dict(name=p["name"], seen=True) for p in PARTS]))
        if stage == "world-direct":
            return json.dumps(self.direct.pop(0) if len(self.direct) > 1 else self.direct[0])
        if stage == "verify":
            few = [int(x) for x in re.search(r"Judge ONLY these lines: ([\d, ]+)\.", prompt)[1].split(",")]
            return json.dumps(dict(lines=[dict(line=i, claim="c", words="ok", picture="false" if i == 4 else "ok", why="the pulse claims too much" if i == 4 else "",
                                               instead="") for i in few]))
        if stage == "watch":
            n = len(re.findall(r"^shot \d+:", prompt, re.M))
            return json.dumps(dict(shots=[dict(shot=i, shows="yes", wrong="") for i in range(1, n + 1)], changed=[], score=7, would_leave="I would stay",
                                   ending="the whole stack", redo=[]))
        if stage == "truth":
            n = len(re.findall(r"^shot \d+:", prompt, re.M))
            return json.dumps(dict(shots=[dict(shot=i, seen="the camera moves", true=True, problem="") for i in range(1, n + 1)]))
        raise AssertionError(f"nobody expected the model at {stage}")


def fake_kit(tool, *args, timeout=3600):
    """The depth model and the renderer run on the Mac; here they are copies and a test card. episode_to_world.py is real once it exists."""
    args = [str(a) for a in args]
    if tool == "build_layers.py":
        out = Path(args[args.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        info = json.loads((LAYERS / "layers.json").read_text())
        for L in info["layers"]:
            shutil.copy(LAYERS / Path(L["file"]).name, out / Path(L["file"]).name)
            L["file"] = Path(L["file"]).name
        (out / "layers.json").write_text(json.dumps(info))
        return subprocess.CompletedProcess([], 0, "", "")
    if tool == "episode_to_world.py" and not (world.TOOLS / tool).exists():
        folder, plan, out = Path(args[0]), json.loads(Path(args[1]).read_text()), Path(args[2])
        clock = json.loads((folder / "clock.json").read_text())
        for s, c in zip(plan["shots"], clock):
            s["duration"] = c["dur"]
        plan["words"] = [dict(text=w["text"], start=round(c["start"] + w["start"], 3), end=round(c["start"] + w["start"] + 0.3, 3)) for c in clock for w in c["words"]]
        plan["captions"] = dict(maxWords=3, maxChars=16, y=1688)
        plan["audio"] = dict(narration="episodes/x/narration.wav", sfxGainDb=-8, autoSfx=True)
        plan["set"].pop("plate"), plan["set"].pop("depthRange")
        out.write_text(json.dumps(plan))
        return subprocess.CompletedProcess([], 0, "", "")
    if tool == "render_world.py":
        w = json.loads(Path(args[0]).read_text())
        assert "narration" not in w["audio"] and w["audio"]["autoSfx"] is False, "the kit's own sound would be heard twice"
        for L in w["set"]["layers"]:
            assert (world.KIT / "public" / L["src"]).exists(), f"layer {L['src']} is not staged where the kit reads it"
        seconds = sum(s["duration"] for s in w["shots"])
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1080x1920:r=30:d={seconds:.4f}", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", args[1]], check=True)
        return subprocess.CompletedProcess([], 0, "", "")
    return KIT(tool, *args, timeout=timeout)


def fake_still(folder, w, frame, out):
    for L in w["set"]["layers"]:
        assert (world.KIT / "public" / L["src"]).exists()
    Image.open(PICTURE).convert("RGB").crop((36, 64, 1116, 1984)).save(out)


def copy():
    folder = Path(tempfile.mkdtemp(prefix="sf-world-test-")) / EPISODE.name
    shutil.copytree(EPISODE, folder, ignore=shutil.ignore_patterns("result.json", "cover", "out", "world*"))
    topic = json.loads((folder / "topic.json").read_text())
    return folder, {**topic, "style": "cutaway-2.5d"}


def patched(model):
    painter = [sys.executable, "-c", "import shutil, sys; shutil.copy(sys.argv[1], sys.argv[2])", str(PICTURE), "{out}"]
    return [mock.patch.object(llm, "ask", model), mock.patch.object(llm, "down", lambda e: False), mock.patch.object(world, "kit", fake_kit),
            mock.patch.object(world, "still", fake_still), mock.patch.dict(llm.CFG["art"], world_cmd=painter, world_tries=2)]


def test_world_film_end_to_end():
    folder, topic = copy()
    model = Model(direct=[{**good_plan(), "anchors": {**ANCHORS, "glass": dict(x=5000, y=640)}}, good_plan()])
    patches = patched(model)
    for p in patches:
        p.start()
    try:
        result = run.produce(topic, folder)
    finally:
        for p in reversed(patches):
            p.stop()
    leftovers = list((world.KIT / "public/world").glob("ep-*"))
    assert not leftovers, f"layers were left in the kit: {leftovers}"
    assert model.asked.count("world-direct") == 2, "an anchor outside the picture was not sent back"
    assert "plan" not in model.asked and "watch" in model.asked and "truth" in model.asked
    for name in ("world-prompt.json", "world-image.json", "world-layers.json", "world-plan.json", "world.json", "world-film.json", "world-review.json", "world-silent.json", "silent.mp4", "sfx.json", "film.json"):
        assert (folder / name).exists(), f"{name} is missing"
    painting = json.loads((folder / "world-prompt.json").read_text())
    assert painting["prompt"].endswith(run.look("cutaway-2.5d")["prompt_suffix"]) and painting["negative"]
    plan = json.loads((folder / "world-plan.json").read_text())
    clock = json.loads((folder / "clock.json").read_text())
    assert len(plan["shots"]) == len(clock) and plan["shots"][0]["transition"]["type"] == "cut"
    assert all(0 <= a["x"] <= 1152 and 0 <= a["y"] <= 2048 and a["layer"].startswith("L") for a in plan["anchors"].values())
    assert plan["shots"][0]["callouts"][0]["text"] == "COVER GLASS" and plan["shots"][0]["callouts"][0]["at"] == clock[0]["words"][2]["start"]
    assert not plan["shots"][4]["callouts"] and not plan["shots"][4]["fx"], "the shot the fact checker rejected kept its tags"
    assert all(len(c["text"]) <= world.TAG for s in plan["shots"] for c in s["callouts"])
    long = [i for i, c in enumerate(clock) if c["dur"] >= 5]
    assert all(len(plan["shots"][i]["camera"]["keys"]) == 3 for i in long) and all("from" in s["camera"] for i, s in enumerate(plan["shots"]) if i not in long)
    built = json.loads((folder / "world.json").read_text())
    for i in long:
        ts = [k["t"] for k in built["shots"][i]["camera"]["keys"]]
        assert ts[0] == 0 and ts == sorted(ts) and abs(ts[-1] - built["shots"][i]["duration"]) < 1e-3, ts
    sfx = json.loads((folder / "sfx.json").read_text())
    assert sfx and all(e["name"] in ("whoosh", "pop", "zap", "tick", "thud", "hum", "riser") for e in sfx), sfx
    film = json.loads((folder / "film.json").read_text())
    assert film["renderer"] == "WorldFilm" and film["captions"]
    out = folder / "out"
    final = Path(result["film"])
    assert final.exists() and final.parent == out
    m = package.measure(final)
    assert (m["width"], m["height"], m["fps"]) == (1080, 1920, "30/1") and abs(m["sound_minus_picture"]) <= 0.1 and abs(m["lufs"] + 14) <= 1.5, m
    for name in ("cover.png", "captions.srt", "contact-sheet.jpg", "youtube.json", "report.json", "sources.md"):
        assert (out / name).exists(), f"out/{name} is missing"
    page = json.loads((out / "youtube.json").read_text())
    assert page["synthetic_images"] and "image model" in page["description"]
    assert result["score"] == 7
    again = Model()
    patches = patched(again)
    for p in patches:
        p.start()
    try:
        (folder / "result.json").unlink()
        run.produce(topic, folder)
    finally:
        for p in reversed(patches):
            p.stop()
    assert not [s for s in again.asked if s.startswith("world")], f"a resumed world film asked again: {again.asked}"
    shutil.rmtree(folder.parent, ignore_errors=True)


def refused(change, why):
    """The director's plan with one thing wrong comes back three times, and the film stops with the reason."""
    folder, topic = copy()
    bad = good_plan()
    change(bad)
    model = Model(direct=[bad])
    patches = patched(model)
    for p in patches:
        p.start()
    try:
        clock = json.loads((folder / "clock.json").read_text())
        script = json.loads((folder / "script.json").read_text())
        facts = json.loads((folder / "facts.json").read_text())
        style = run.look("cutaway-2.5d")
        world.image(folder, dict(prompt="p", negative="", parts=PARTS), print)
        layout = world.layers(folder, style, print)
        try:
            world.direct(folder, dict(parts=PARTS), layout, script, facts, clock, style, print)
        except llm.ModelError as e:
            assert re.search(why, str(e)), f"refused for another reason: {e}"
        else:
            raise AssertionError(f"a plan with this fault went through: {why}")
        assert model.asked.count("world-direct") == 3
    finally:
        for p in reversed(patches):
            p.stop()
        shutil.rmtree(folder.parent, ignore_errors=True)


def test_director_is_held_to_the_picture():
    refused(lambda v: v["anchors"].update(grid=dict(x=420, y=2500)), "outside the")
    refused(lambda v: v["shots"].pop(), "exactly 9 shots")
    refused(lambda v: v["shots"][0].update(transition="move"), "first shot arrives with a cut")
    refused(lambda v: v["shots"][2].update(callouts=[dict(anchor="display", text="A", word=1)] * 4), "at most 3 callouts")
    refused(lambda v: v["shots"][1]["callouts"][0].update(text="THE ELECTRODE GRID WIRES"), "at most 18")
    refused(lambda v: v["shots"][3]["beats"][2].update(z=9), "z 1.0 to 4.0")
    refused(lambda v: v["shots"][2]["to"].update(z=9), "z 1.0 to 4.0")
    refused(lambda v: v["shots"][3].update(move="push", beats=None, **{"from": v["shots"][3]["beats"][0], "to": v["shots"][3]["beats"][2]}), "give it 2 to 3 camera moves")
    refused(lambda v: v["shots"][3]["beats"][1].update(word=1), "needs at least 1.2 s")
    refused(lambda v: v["shots"][3]["beats"][1].update(v["shots"][3]["beats"][0]), "hardly moves")
    refused(lambda v: v["shots"][1].update(transition="whip"), "whip is for a big jump")
    refused(lambda v: v["shots"][6]["callouts"][0].update(anchor="glass"), "out of the picture or under the captions")


def test_no_painter_no_world():
    folder, _ = copy()
    with mock.patch.dict(llm.CFG["art"], world_cmd=[]):
        try:
            world.image(folder, dict(prompt="p", negative="", parts=PARTS), print)
        except world.Elsewhere as e:
            assert "Mac" in str(e)
        else:
            raise AssertionError("a world was painted with no painter")
    shutil.rmtree(folder.parent, ignore_errors=True)


def test_drawn_films_are_untouched():
    assert run.look(None) == {} and run.look("drawn") == {} and run.look("cutaway-2.5d")["renderer"] == "WorldFilm"
    assert run.STEPS[:13] == ("pages.json", "facts.json", "script.json", "clock.json", "plan-draft.json", "plan.json", "cast.json", "set.json", "takes.json",
                              "shots.json", "silent.mp4", "sfx.json", "words.json"), "the drawn film's steps moved"
    try:
        run.look("no-such-style")
    except ValueError as e:
        assert "cutaway-2.5d" in str(e)
    else:
        raise AssertionError("an unknown style was accepted")
    folder, topic = copy()  # a drawn film, finished but for its package: it must be packaged as before, and never see the world
    topic.pop("style")
    with mock.patch.object(world, "make", side_effect=AssertionError("a drawn film went the world's way")), mock.patch.object(world, "cover", side_effect=AssertionError("a drawn film's cover went the world's way")), \
            mock.patch.object(llm, "ask", side_effect=AssertionError("a drawn film that was paid for asked the model again")), mock.patch.object(llm, "down", lambda e: False):
        result = run.produce(topic, folder)
    assert Path(result["film"]).exists() and not list(folder.glob("world*")), result
    page = json.loads((folder / "out/youtube.json").read_text())
    assert "synthetic_images" not in page and page["description"].endswith("Animated with code. Narrated by a synthetic voice.")
    shutil.rmtree(folder.parent, ignore_errors=True)

if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
