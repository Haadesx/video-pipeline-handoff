"""The production line. `make` keeps going until the films are done or the time is up; nothing that fails ends the night."""
import argparse
import fcntl
import json
import re
import runpy
import shutil
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import art, backends, film as stage, llm, machine, package, research, story, voice, world
from .llm import CFG, ROOT, BudgetSpent, ModelError, RealMoney, load, save

PATHS = CFG.get("paths") or {}  # where films and their history go; a profile can send a trial run elsewhere
EPISODES, HISTORY, STYLES = backends.where(PATHS.get("episodes", "episodes")), backends.where(PATHS.get("history", "history.jsonl")), ROOT / "styles"
LOW, HIGH = 32, 58  # seconds
STEPS = ("pages.json", "facts.json", "script.json", "clock.json", "plan-draft.json", "plan.json", "cast.json", "set.json", "takes.json", "shots.json", "silent.mp4", "sfx.json", "words.json",
         "world-prompt.json", "world-image.json", "world-layers.json", "world-plan.json", "world.json", "world-film.json", "world-review.json",  # the cutaway world's own steps, after everything the drawn film has, so switching a film's style never deletes what was paid for
         "machine-plan.json", "machine.json", "machine-film.json", "machine-review.json")  # and the 3D machine's


class Drop(Exception):
    """This topic will not become a film. The next one might."""


def say(*lines, file=None):
    for line in lines:
        text = f"{datetime.now():%H:%M:%S} {line}"
        print(text, flush=True)
        if file:
            try:
                with file.open("a") as f:
                    f.write(text + "\n")
            except OSError:  # a full disk may cost a log line, not the night
                pass


def step(path, make):
    """Do the work once. A film that was interrupted picks up at the first missing or damaged file."""
    value = load(path)
    if value is None:
        for later in STEPS[STEPS.index(path.name):]:  # whatever was built on the lost file no longer fits the new one
            (path.parent / later).unlink(missing_ok=True)
        if STEPS.index(path.name) < STEPS.index("takes.json"):  # kept takes belong to the old plan
            shutil.rmtree(path.parent / "shots", ignore_errors=True)
        value = save(path, make())
    return value


def history():
    return llm.rows(HISTORY)


def remember(topic, slug, status, why=""):
    try:
        llm.append(HISTORY, dict(date=f"{datetime.now():%Y-%m-%d %H:%M}", slug=slug, status=status, title=topic["title"],
                                 mechanism=topic["mechanism"], why=why, world=(load(EPISODES / slug / "plan.json") or {}).get("world", "")))
    except OSError as e:  # the film counts as unfinished, so the next run reopens it for free and writes the line then
        say(f"could not write history.jsonl: {e}")


def unfinished():
    """Films that were begun and never reached history.jsonl: killed, out of time, or cut off by an outage."""
    known = {h["slug"] for h in history()}
    return [{**t, "slug": p.parent.name} for p in sorted(EPISODES.glob("*/topic.json")) if p.parent.name not in known and (t := load(p))]


def assemble(plan, clock, cast, shots):
    """The whole film as one page."""
    return art.page(plan, clock, cast, dict(enumerate(shots)), voice.captions(clock))


def watch(script, film, clock, folder, log, shoot=None):
    """A stranger watches the whole film once, start to finish, and says where they would have left."""
    times = [round(c["start"] + c["dur"] * k, 2) for c in clock for k in (0.08, 0.5, 0.92)]
    files, report = (shoot or stage.shoot)(film, times, folder / "watch", width=540)
    if len(files) < len(times):
        raise ModelError(f"the assembled film does not play: {report['problems']}")
    sheets = [stage.sheet(files[a:a + 9], folder / "watch" / f"sheet-{a}.jpg", cols=3, width=330, labels=[f"shot {1 + (a + k) // 3}" for k in range(len(files[a:a + 9]))])
              for a in range(0, len(files), 9)]

    def check(v):
        v["score"] = float(v["score"])
        if len(v["shots"]) != len(clock):
            raise ValueError(f"one row for each of the {len(clock)} shots")
        [s["shows"] + s["wrong"] for s in v["shots"]], list(v["changed"])
        v["would_leave"] + "", v["ending"]
        v["redo"] = [r for r in llm.many(v["redo"]) if 1 <= int(r["shot"]) <= len(clock) and r["why"] + "" and r["do"]][:3]
    lines = "\n".join(f"shot {i + 1}: {s['say']}" for i, s in enumerate(script["shots"]))
    anchors = [ROOT / "stage/anchors" / n for n in ("bad.jpg", "good.jpg")]  # without them every film scores 6
    v = llm.ask_json("watch", f"""You are the toughest viewer of a Shorts channel: you scroll, and you leave the moment a film stops earning your time.

The FIRST picture is a film worth 2 out of 10: boxes with labels instead of objects, nothing physically happens, and the ending repeats the beginning.
The SECOND picture is a film worth 9 out of 10: a real object you recognise at once, you see with your own eyes how the thing happens, every shot belongs to the same world, and the last picture shows something new.
Use these two as the ends of your scale.

The OTHER pictures are the film you must rate, from start to finish, three frames per shot, in order. The big words low in the frame are captions. This is what you hear:
{lines}

Look before you judge.
"shots": for each shot, does the picture show what the words say at that moment? "yes", "partly" or "no", and what is missing or wrong: a named thing that is not there, an event that does not happen, parts that should touch and do not.
"changed": every object or part that is drawn differently in another shot, with another shape, other colours or other parts, so that a stranger would take it for another thing. The same drawing seen from nearer or farther has not changed.

Then judge the film as a whole against the two references. Does the first frame stop you? Do you recognise the objects without words? Do you SEE the cause and the effect happen, or only read about it? Does it look like one film by one hand? Does the last picture pay off?
Then name at most three shots that most need to be redone, and only if something is clearly wrong with them: a false or confusing picture, an object that changed its look between shots, an ugly or empty frame, a picture that does not match the words. Leave the list empty if none is.
JSON: {{"shots": [{{"shot": 1, "shows": "yes", "wrong": ""}}], "changed": ["..."], "score": 0 to 10 on that scale, "would_leave": "when and why you would swipe away, or 'I would stay'", "ending": "what the last shot leaves you with", "redo": [{{"shot": 1, "why": "...", "do": "what to draw instead"}}]}}""",
                     check, images=[*anchors, *sheets], temperature=0.1, effort="none", max_tokens=6000)
    log(f"a stranger watched it: {float(v['score']):.0f}/10. {v['would_leave']}")
    return v


def untrue(script, facts, film, clock, folder, log, shoot=None):
    """The shots whose picture is not how the thing really works. The viewer judges taste; this reader judges only truth, and has to think for it: without thinking it sees nothing."""
    count = [max(4, min(8, round(1.6 * c["dur"]))) for c in clock]
    times = [round(c["start"] + c["dur"] * (k + 0.5) / n, 2) for c, n in zip(clock, count) for k in range(n)]
    files, report = (shoot or stage.shoot)(film, times, folder / "truth", width=540)
    if len(files) < len(times):
        raise ModelError(f"the assembled film does not play: {report['problems']}")
    sheets, at = [], 0
    for i, n in enumerate(count, 1):
        sheets.append(stage.sheet(files[at:at + n], folder / "truth" / f"shot-{i}.jpg", cols=4, width=420, labels=[f"shot {i}, {t:.1f} s" for t in times[at:at + n]]))
        at += n

    def check(v):
        v["shots"] = llm.many(v["shots"])
        if [int(s["shot"]) for s in v["shots"]] != list(range(1, len(clock) + 1)):
            raise ValueError(f"one row for each of the shots 1 to {len(clock)}")
        [(s["seen"], s["true"]) for s in v["shots"]]
    v = llm.ask_json("truth", f"""You are an engineer who knows this subject, and you check an animated explainer film for truth before it is published. Ignore taste and beauty.

What is confirmed:
{chr(10).join(f"- {f['fact']}" for f in facts)}

The whole narration:
{chr(10).join(f"shot {i}: {s['say']}" for i, s in enumerate(script["shots"], 1))}

The pictures show the film shot by shot, in order, the time above each frame.
For each shot:
"seen": describe in two or three sentences what moves, lights up, touches or goes out, and in which order, from the pictures alone.
"true": false if somebody who believes this picture would be wrong about how the thing works: the wrong part acts, the effect comes before its cause, something runs without what it needs, the picture contradicts the spoken words. Simplified but right is true. Colours, sizes, glow and everything that is merely unrealistic decoration are true.
"problem": if false, what is wrong, at which second, and what really happens. Otherwise empty.
JSON: {{"shots": [{{"shot": 1, "seen": "...", "true": true, "problem": ""}}]}}""", check, images=sheets, temperature=0, effort="low", max_tokens=40000)
    false = [dict(shot=int(s["shot"]), problem=str(s.get("problem") or "the picture is not how it really works")) for s in v["shots"] if str(s["true"]).lower() in ("false", "no")]
    for s in false:
        log(f"not true in shot {s['shot']}: {s['problem'][:220]}")
    return false


def look(name):
    """The style a film is made in, from styles/<name>.json. No name, or "drawn", is the factory's own: drawings animated in a page."""
    if not name or name == "drawn":
        return {}
    style = load(STYLES / f"{name}.json")
    if style is None:
        raise ValueError(f"no style called {name}; there are {', '.join(sorted(p.stem for p in STYLES.glob('*.json')))} and drawn")
    return style


def reviewed(script, facts, film, clock, folder, log):
    """The same two readers as for a drawn film, on photographs of the rendered world. Nothing is redone: a world film they do not like is kept and marked weak."""
    view = dict(score=0, would_leave="nobody watched it", ending="", redo=[], false=[], shots=[])
    if backends.vision_off():
        log("no critic: backends.vision is none, so nobody watched the film")
        return dict(shots=[dict(score=None, seen="") for _ in clock], view=view)
    try:
        view = watch(script, film, clock, folder, log, world.frames(folder))
        view["false"] = untrue(script, facts, film, clock, folder, log, world.frames(folder))
    except Exception as e:  # the film is complete without a second opinion
        if llm.down(e):
            raise
        log(f"the review stopped early: {type(e).__name__}: {e}")
    rows = view.get("shots") or [{}] * len(clock)
    return dict(shots=[dict(score=None, seen=": ".join(x for x in (str(r.get("shows") or ""), str(r.get("wrong") or "")) if x)) for r in rows], view=view)


def sourced(facts):
    """The pages a hand-made episode's facts quote, as research.gather would have listed them."""
    pages = {}
    for f in facts:
        for q in f.get("support", []):
            if q.get("url"):
                pages.setdefault(q["source"], dict(id=q["source"], url=q["url"], publisher=research.publisher(q["url"]), title=research.publisher(q["url"]), text=""))
    return list(pages.values())


def respeak(script, clock, folder, log):
    """Speaks a script whose clock exists but whose narration.wav does not, with the voice the settings choose.
    A second reading never lasts exactly as long as the first, so the clock's visual beats move with the words."""
    import numpy as np
    log("the narration is not on disk: speaking it again")
    new = voice.narrate(script["shots"], folder)
    old = clock if isinstance(clock, dict) else {"scenes": clock}
    glob = lambda scenes: [s["start"] + w["start"] for s in scenes for w in s["words"]]
    a, b = glob(old["scenes"]), glob(new)
    if old.get("beats") and len(a) == len(b):
        end_a, end_b = old["scenes"][-1]["start"] + old["scenes"][-1]["dur"], new[-1]["start"] + new[-1]["dur"]
        xs, ys = [0.0, *a, end_a], [0.0, *b, end_b]
        for bt in old["beats"]:
            bt["t0"], bt["t1"] = (round(float(np.interp(bt[k], xs, ys)), 3) for k in ("t0", "t1"))
        log(f"the beats moved with the words: {end_a:.2f} s became {end_b:.2f} s")
    elif old.get("beats"):
        log("the new reading has other words than the old clock, so its visual beats are dropped")
        old.pop("beats")
    return save(folder / "clock.json", {**old, "scenes": new})


def produce(topic, folder):
    """One topic, all the way to a finished package. Raises Drop when the topic cannot carry a film."""
    receipt = folder / "result.json"
    result = load(receipt)
    if result and Path(result["film"]).exists():
        return result  # reopening a finished film costs nothing
    folder.mkdir(parents=True, exist_ok=True)
    log = lambda m: say(m, file=folder / "log.txt")
    llm.use_ledger(folder / "llm.jsonl", CFG["usd_per_film"])
    began = time.time()
    save(folder / "topic.json", topic)
    log(f"=== {topic['title']}")

    subject = f"{topic['title']}: {topic['mechanism']}"
    if not (folder / "pages.json").exists() and load(folder / "facts.json"):  # a hand-made episode: its facts carry their own sources
        save(folder / "pages.json", sourced(load(folder / "facts.json")))
    pages = step(folder / "pages.json", lambda: research.gather(subject, topic["searches"], log))
    if len({p["publisher"] for p in pages}) < 3:
        raise Drop("too few independent pages about it")

    def look_up():
        if clash := research.disputed(subject, pages):
            raise Drop(f"its own sources disagree about it: {clash[:160]}")
        return research.facts(subject, pages, log)
    facts = step(folder / "facts.json", look_up)
    if len(facts) < research.ENOUGH:
        raise Drop(f"only {len(facts)} facts have two independent publishers")

    def write():
        film = story.verify(story.script(topic, facts, log), topic, facts, log)
        if not film:
            raise Drop("the story could not be told with confirmed facts")
        return film
    script = step(folder / "script.json", write)

    def speak():
        nonlocal script
        for attempt in range(3):
            clock = voice.narrate(script["shots"], folder)
            seconds = clock[-1]["start"] + clock[-1]["dur"]
            log(f"spoken: {seconds:.1f} s")
            if LOW <= seconds <= HIGH:
                break
            if attempt == 2:
                raise Drop(f"{seconds:.0f} s long after two edits")
            script = story.verify(story.fit(script, seconds, LOW, HIGH), topic, facts, log)
            if not script:
                raise Drop("the story fell apart while being cut to length")
        save(folder / "script.json", script)
        return clock
    clock = step(folder / "clock.json", speak)
    if not (folder / "narration.wav").exists():  # a hand-made episode from git keeps its clock but not its sound
        clock = respeak(script, clock, folder, log)
    if isinstance(clock, dict):  # the hand-made episodes keep their scenes beside visual beats and voice notes: {"scenes": [...], "beats": [...]}
        clock = clock["scenes"]

    style = look(topic.get("style"))
    if style.get("renderer") == "MachineFilm":  # a 3D machine built from code parts: the text model plans it, nothing is painted
        film = save(folder / "film.json", machine.make(topic, script, facts, clock, style, folder, step, log))
        done = step(folder / "machine-review.json", lambda: reviewed(script, facts, film, clock, folder, log))
        result = package.build(folder, folder / "out", topic, script, facts, pages, clock, film, done, minutes=(time.time() - began) / 60, log=log)
        for junk in ("watch", "truth"):
            shutil.rmtree(folder / junk, ignore_errors=True)
        log(f"{result['verdict'].upper()} in {(time.time() - began) / 60:.0f} min, ${llm.ledger.usd:.2f} at list price: {result['film']}")
        return save(receipt, result)

    recent = [h.get("world") for h in history() if h["status"] == "finished"][-2:]
    plan = step(folder / "plan.json", lambda: art.plan(script, topic, facts, recent, log, folder / "plan-draft.json"))

    if style.get("renderer") == "WorldFilm":  # one painted world filmed by the cutaway kit's camera, instead of drawings animated in a page
        film = save(folder / "film.json", world.make(topic, script, facts, clock, plan, style, folder, step, log))
        done = step(folder / "world-review.json", lambda: reviewed(script, facts, film, clock, folder, log))
        result = package.build(folder, folder / "out", topic, script, facts, pages, clock, film, done, minutes=(time.time() - began) / 60, log=log)
        for junk in ("watch", "truth"):
            shutil.rmtree(folder / junk, ignore_errors=True)
        log(f"{result['verdict'].upper()} in {(time.time() - began) / 60:.0f} min, ${llm.ledger.usd:.2f} at list price: {result['film']}")
        return save(receipt, result)

    def build():
        (folder / "props").mkdir(exist_ok=True)
        cast, shelf, rigged = {}, art.library(), {}
        kept = lambda path, make: load(path) or save(path, make())  # a run that is killed here keeps every drawing and every handle it paid for
        with ThreadPoolExecutor(4) as pool:
            # one drawing after the other, what exists first: every new one is made by someone who sees those it must match. Its handles are connected meanwhile.
            for item in sorted(plan["props"], key=lambda p: p["name"] not in shelf):
                name, family = item["name"], [p for n, p in cast.items() if not re.search("hand|finger", n)]
                try:
                    cast[name] = kept(folder / f"props/{name}.json", lambda: art.prop(item, plan["world"], folder / "props", log, family))
                except ModelError as e:
                    llm.serious(e)
                    if item is plan["props"][0]:
                        raise
                    log(f"the film goes on without its own drawing of {name}: {e}")  # the animators draw it where they need it
                    continue
                rigged[name] = pool.submit(lambda p: kept(folder / f"props/{p['name']}-rigged.json", lambda: art.rig(p, plan, folder / "props", log)), cast[name])
            return {n: f.result() for n, f in rigged.items()}
    cast = step(folder / "cast.json", build)
    plan["handles"] = [h for h in plan.get("handles", []) if cast.get(h["prop"], {}).get("rig")]  # nobody is told to pull a handle that is not connected
    plan["set"] = step(folder / "set.json", lambda: art.paint(plan, clock, cast, folder / "props", log))

    def shoot():
        # nearly all the money is in the takes, so they are safe before anybody reviews them
        takes = step(folder / "takes.json", lambda: [s.best for s in art.animate(script, plan, clock, cast, folder / "shots", log)])
        shots = [art.Shot(i, script, plan, clock, cast, folder / f"shots/shot{i + 1:02d}", log, best) for i, best in enumerate(takes)]
        parts = [dict(svg=s.best["svg"], js=s.best["js"], score=s.best["score"], seen=s.best["seen"]) for s in shots]
        view = dict(score=0, would_leave="nobody watched it", ending="", redo=[], false=[])

        def look():
            film = assemble(plan, clock, cast, parts)
            view = watch(script, film, clock, folder, log)
            view["false"] = untrue(script, facts, film, clock, folder, log)
            wishes = {**{int(r["shot"]): r for r in view["redo"]}, **{s["shot"]: dict(s, why=s["problem"], do="show it as it really happens") for s in view["false"]}}
            view["redo"] = sorted(wishes.values(), key=lambda r: "problem" not in r)  # what is false goes first
            return view
        try:
            try:
                view = look()
            except Exception as e:  # one hiccup may not send a good film away unseen
                llm.serious(e)
                view = look()

            def redo(r):
                s = shots[int(r["shot"]) - 1]
                log(f"redo shot {r['shot']}: {r['why'][:120]}")
                s.improve([f"A viewer of the whole film said: {r['why']} Instead: {r['do']}"])
                parts[s.i] = dict(svg=s.best["svg"], js=s.best["js"], score=s.best["score"], seen=s.best["seen"])
            view["redo"] = view["redo"][: max(0, int(art.room() / art.REPAIR))]
            before = list(parts)
            with ThreadPoolExecutor(3) as pool:
                list(pool.map(redo, view["redo"]))
            if view["redo"]:
                save(folder / "takes.json", [s.best for s in shots])  # paid for, so an outage from here on may not lose them
                again = look()
                worth = lambda v: (-len(v["false"]), v["score"])  # a true film beats a pretty one
                if worth(again) < worth(view):
                    redone = [int(r["shot"]) - 1 for r in view["redo"]]
                    was_false = {int(f["shot"]) for f in view.get("false", [])}
                    now_false = {int(f["shot"]) for f in again.get("false", [])}
                    kept = []
                    for i in redone:
                        if (i + 1 in was_false and i + 1 not in now_false) or parts[i].get("score", 0) >= before[i].get("score", 0):
                            kept.append(i)  # it fixed a false picture or did not sink the shot's own score
                        else:
                            parts[i] = before[i]
                    view["false"] = [f for f in view["false"] if int(f["shot"]) not in {i + 1 for i in kept if i + 1 in was_false and i + 1 not in now_false}]
                    log(f"the film was better before the redo; kept the {len(kept)} shot(s) that improved, the other {len(redone) - len(kept)} went back")
                else:
                    view = again  # the verdict belongs to the film as it will be delivered
        except Exception as e:  # the film is complete without a second opinion
            if llm.down(e):
                raise  # nothing is wrong with the film; it is reviewed when the provider is back
            log(f"the review stopped early: {type(e).__name__}: {e}")
        return dict(shots=parts, view=view)
    done = step(folder / "shots.json", shoot)

    film = assemble(plan, clock, cast, done["shots"])
    save(folder / "film.json", film)
    silent = folder / "silent.mp4"
    if not (silent.exists() and (folder / "sfx.json").exists()):
        log("filming every frame")
        save(folder / "sfx.json", stage.render(film, silent, CFG["art"]["browsers"])["sfx"])
    out = folder / "out"
    result = package.build(folder, out, topic, script, facts, pages, clock, film, done, minutes=(time.time() - began) / 60, log=log)
    for junk in ("shots", "props", "watch", "truth"):  # the takes; the chosen code is in film.json
        shutil.rmtree(folder / junk, ignore_errors=True)
    log(f"{result['verdict'].upper()} in {(time.time() - began) / 60:.0f} min, ${llm.ledger.usd:.2f} at list price: {result['film']}")
    return save(receipt, result)


def alone(patient=False):
    """Two runs must never work on the same films. Keep the returned file open for as long as the run lasts."""
    (ROOT / "logs").mkdir(exist_ok=True)
    lock = (ROOT / "logs/running.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        if not patient:
            sys.exit("another run is already going")
        say("another run is going, so this one waits for it to end")  # the timer may not lose its night to a run started by hand
        fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def dear(t):
    """Does the provider charge double at this moment?"""
    t = datetime.fromtimestamp(t, timezone.utc)
    return t.weekday() < 5 and t.hour in ((backends.spec("llm").get("double_price") or {}).get("utc_hours") or [])


def hold():
    """Minutes until a film may start, and why. A film takes up to three quarters of an hour; at double price it would reach its cap half made."""
    if spent := llm.charged() or llm.used_up():
        return 20, spent
    now = time.time()
    return next(m for m in range(0, 600, 5) if not dear(now + 60 * m) and not dear(now + 60 * (m + 45))), "the provider charges double now or soon"


def ready(renderer, note=print):
    """What stops a run before it spends anything: settings that are wrong, programs that are missing, a model server that does not answer.
    An unreachable server stops it only when the settings say so (backends.llm.on_unreachable "fail", the profiles' choice);
    the old config.json waits an outage out, as the night run always did."""
    missing = [t for t in ("node", "ffmpeg", "ffprobe") if not shutil.which(t)]
    if not renderer:
        missing += [stage.CHROME] * (not Path(stage.CHROME).exists())
    search = CFG.get("search")
    if search and search.get("hermes"):
        missing += [p for p in (search["python"], search["hermes"] + "/plugins/web/keyless_mcp.py") if not Path(p).exists()]
    if renderer == "WorldFilm":  # a new film would stop at its first picture, after an hour of paid work
        missing += [str(p) for p in (world.KIT / "node_modules", *(world.TOOLS / t for t in ("build_layers.py", "episode_to_world.py", "check_world.py", "render_world.py"))) if not p.exists()]
        missing += ["a painter: backends.image (or art.world_cmd) in the settings"] * (backends.image().use == "none")
    if renderer == "MachineFilm":
        missing += machine.needs()
    problems, (unreachable, then) = backends.preflight(renderer)
    missing += problems
    if unreachable:
        if then == "wait":
            note(f"the text model does not answer yet ({unreachable}); waiting it out as an outage")
        else:
            missing.append(f"the text model does not answer: {unreachable} (backends.llm in {backends.SOURCE})")
    return missing


def make(films, hours, wish=None, style=None):
    """Keep making films until there are enough of them, twice as many were tried, or the time is up."""
    finish = time.time() + hours * 3600  # counted from now, so a run that had to wait for another does not spill into the day
    lock = alone(patient=True)
    log_file = ROOT / f"logs/run-{datetime.now():%Y%m%d-%H%M}.log"
    note = lambda m: say(m, file=log_file)
    style = style or CFG.get("style")
    note(backends.describe())
    missing = ready(look(style).get("renderer"), note)
    since = f"{datetime.now() - timedelta(hours=12):%Y-%m-%d %H:%M}"  # a night that was killed and started again is still one night
    if missing:  # waiting will not bring these back, unlike a network
        morning(since, f"Could not start. Missing: {'; '.join(missing)}.")
        sys.exit("cannot start:\n- " + "\n- ".join(missing))
    finished, weak, queue, outages, crashes, dry, trouble = 0, 0, [], 0, 0, 0, ""
    begun = [{**t, "retried": False} for t in unfinished()]  # paid for already, so they go first
    rest = lambda: time.sleep(max(0, min(1200, 30 * 2 ** outages, finish - time.time())))
    while finished < films and finished + weak < 2 * films and time.time() < finish:
        morning(since, f"Still working when this was written, and due to stop by {datetime.fromtimestamp(finish):%H:%M}. If you read this later than that, the run was cut off.")
        wait, reason = hold()
        if wait:
            trouble = reason
            note(f"waiting {wait} min: {reason}")
            time.sleep(max(0, min(60 * wait, finish - time.time())))
            continue
        topic = None
        try:
            known = [t for t in begun if wish and wish.strip().lower() in (t["title"].strip().lower(), t["slug"])]
            if known:  # your idea already has a folder: it goes on there, in the style you asked for
                topic, wish = known[0], None
                begun.remove(topic)
                topic["style"] = style or topic.get("style")
            elif wish:
                topic, wish = dict(title=wish, belief="unknown", mechanism=wish, last_line="unknown", object="whatever the story is about",
                                   searches=[wish, f"how does it work {wish}", f"{wish} explained mechanism"]), None
            elif begun:
                topic = begun.pop(0)
            elif not queue:
                llm.use_ledger(ROOT / "logs/topics.jsonl", None)
                queue = story.topics([f"{h['title']} ({h['mechanism']})" for h in history()], list(art.library()), note)[:5]
                if not queue:
                    outages += 1
                    rest()
                    continue
            topic = topic or queue.pop(0)
            if style and "slug" not in topic:  # a new film; one that was begun keeps the style it was begun in
                topic["style"] = style
            slug = topic.setdefault("slug", f"{datetime.now():%Y%m%d-%H%M}-" + re.sub(r"[^a-z0-9]+", "-", topic["title"].lower()).strip("-")[:48].strip("-"))
            result = produce(topic, EPISODES / slug)
            remember(topic, slug, "finished" if result["verdict"] == "ready" else "weak", result["why"])
            finished, weak = finished + (result["verdict"] == "ready"), weak + (result["verdict"] != "ready")
            outages, crashes, dry, trouble = 0, 0, 0, ""
            queue = []  # fresh ideas for the next film, so two in one night are never cousins
        except Drop as e:
            note(f"dropped: {topic['title']}: {e}")
            remember(topic, slug, "dropped", str(e))
            dry += 1
            outages, trouble = max(0, dry - 8), ""  # the provider answered, so an earlier outage is over
            if outages:  # eight in a row is bad luck; more means research does not work tonight, and good ideas should not be burned on it
                rest()
        except BudgetSpent as e:
            note(f"out of money on {topic['title']}: {e}")
            weak += 1  # it cost as much as a weak film, so it counts as one
            remember(topic, slug, "dropped", str(e))
            outages, trouble = 0, ""
        except RealMoney as e:
            trouble = llm.charged() or str(e)  # asked now, so it includes the calls that were still under way
            note(trouble)
            break
        except (backends.Offline, backends.ConfigError) as e:  # the settings cannot do this here; waiting will not change them
            trouble = f"{type(e).__name__}: {e}"
            note(f"stopped: {trouble}")
            if topic and "slug" in topic:
                remember(topic, topic["slug"], "failed", trouble[:200])
            break
        except Exception as e:  # the night goes on; the log says what happened
            note(f"trouble: {traceback.format_exc()}")
            trouble = f"{type(e).__name__}: {str(e)[:200]}"
            outage = llm.down(e)
            if topic and (outage or not topic.get("retried")):  # its finished steps are saved, so the next try starts where it stopped
                topic["retried"] = not outage  # an outage says nothing about the film, however long it lasts
                begun.insert(0, topic)
            elif topic:
                remember(topic, slug, "failed", f"{type(e).__name__}: {str(e)[:200]}")
                weak += 1  # tried twice and paid for twice, so it counts toward the night's limit as well
            if isinstance(e, ModelError):
                outages, crashes = outages + 1 if outage else 0, 0
                rest()  # an outage passes, and the waits grow; one bad reply needs only a moment
            else:
                crashes += 1
                if crashes >= 5:
                    note("five crashes in a row: something is broken that waiting will not fix")
                    break
    note(f"ready: {finished} of {films}; weak: {weak}")
    why = trouble or ("the time was up" if time.time() >= finish else f"{weak} films came out weak or failed, and a night stops there")
    morning(since, "Finished." if finished >= films else f"Stopped at {finished} of {films}: {why}.")
    lock.close()
    return 0 if finished >= films else 1


def morning(since, state):
    """What the owner reads first. Rewritten after every film from what is on disk, so a killed run loses nothing."""
    rows = {h["slug"]: h for h in history() if h["date"] >= since}.values()  # the last word on each film counts
    ready, weak = ([f for h in rows if h["status"] == s and (f := load(EPISODES / h["slug"] / "result.json"))] for s in ("finished", "weak"))
    out = [f"# {datetime.now():%A %d %B, %H:%M}", "", f"{state} {len(ready)} ready for your review, {len(weak)} weak. Nothing was uploaded.", ""]
    for title, films in (("Ready", ready), ("Weak, kept so you can judge for yourself", weak)):
        out += [f"## {title}"] * bool(films)
        for f in films:
            out += [f"**{f['title']}** ({f['seconds']:.0f} s, viewer {f['score']:.0f}/10, {f['minutes']:.0f} min, ${f['usd']:.2f} at list price)",
                    f"- film: {f['film']}", f"- the toughest viewer: {f['would_leave']}"] + [f"- why weak: {f['why']}"] * bool(f["why"]) + [f"- {f.get('page')}"] * bool(f.get("page")) + [""]
    gone = [r for r in rows if r["status"] in ("dropped", "failed")]
    out += ["## Not made"] * bool(gone) + [f"- {r['title']}: {r['why']}" for r in gone]
    half = unfinished()
    out += ["", "## Unfinished, the next `./sf make` continues these first"] * bool(half) + [f"- {t['title']}" for t in half]
    try:
        backends.where(PATHS.get("morning", ROOT / "MORNING.md")).write_text("\n".join(out) + "\n")
    except OSError as e:
        say(f"could not write MORNING.md: {e}")


def status():
    for h in history()[-25:]:
        print(f"{h['date']}  {h['status']:9} {h['title']}" + (f"  ({h['why'][:90]})" if h["why"] else ""))
    for t in unfinished():
        steps = [s for s in STEPS if (EPISODES / t["slug"] / s).exists()]
        print(f"unfinished: {t['slug']}, reached {steps[-1] if steps else 'nothing'}")


def main():
    p = argparse.ArgumentParser(prog="sf", description="Makes faceless animated Shorts, from no input at all to a folder ready for your review. Never uploads.")
    sub = p.add_subparsers(dest="do", required=True)
    m = sub.add_parser("make", help="make films until enough are finished or the time is up")
    m.add_argument("--films", type=int, default=2)
    m.add_argument("--hours", type=float, default=8)
    m.add_argument("--topic", help="make this one first instead of choosing")
    m.add_argument("subject", nargs="?", help="same as --topic")
    m.add_argument("--style", help="the look of new films: a name in styles/ (cutaway-2.5d) or drawn; default config.json style, else drawn")
    r = sub.add_parser("resume", help="continue an interrupted film")
    r.add_argument("slug")
    r.add_argument("--style", help="finish it in this style instead of the one it was begun in")
    sub.add_parser("status", help="what was made, dropped or left unfinished")
    sub.add_parser("check", help="ten seconds of self-checks, offline")
    a = p.parse_args()
    if a.do == "status":
        return status()
    if a.do == "check":
        runpy.run_path(str(ROOT / "check.py"), run_name="__main__")
        return
    if a.do == "resume":
        lock = alone()
        if missing := ready(look(a.style or json.loads((EPISODES / a.slug / "topic.json").read_text()).get("style")).get("renderer")):
            sys.exit("cannot start:\n- " + "\n- ".join(missing))
        wait, reason = hold()
        if wait:
            sys.exit(f"not now: {reason}. Try again in {wait} min, or leave it to ./sf make.")
        folder = EPISODES / a.slug
        topic = json.loads((folder / "topic.json").read_text())
        if a.style:
            look(a.style)
            topic["style"] = a.style
        result = produce(topic, folder)
        if a.slug not in {h["slug"] for h in history() if h["status"] in ("finished", "weak")}:
            remember(topic, a.slug, "finished" if result["verdict"] == "ready" else "weak", result["why"])
        return print(json.dumps(result, ensure_ascii=False, indent=1))
    if a.style:
        look(a.style)  # a typo is told now, not after the first film
    sys.exit(make(a.films, a.hours, a.topic or a.subject, a.style))


if __name__ == "__main__":
    main()
