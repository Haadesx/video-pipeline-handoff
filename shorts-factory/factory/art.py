"""The art department: plans the film, builds the props, animates every shot, and sends weak ones back."""
import itertools
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import film as stage
from . import llm, story
from .llm import CFG, ROOT, BudgetSpent, ModelError, ask, ask_json, load, save

DIRECTOR = (ROOT / "prompts/director.md").read_text()
RIG = (ROOT / "prompts/rig.md").read_text()
PLACE = (ROOT / "prompts/place.md").read_text()
ANIMATOR = "\n\n".join(p.read_text() for p in [ROOT / "prompts/animator.md", *sorted((ROOT / "stage/examples").glob("*.md"))])  # with finished shots to learn from
CRITIC = (ROOT / "prompts/critic.md").read_text()
LIBRARY = ROOT / "library"
SAMPLES = ("toilet-tank-open", "pin-stack")  # a cutaway whose working parts fill it, and a close view that is one solid slab
ENTER = ("cut", "zoom", "rise", "slide")
REPAIR = 0.004  # dollars for two new attempts at a shot and the look that compares them
GROUND = 1240  # the main object stands on this line in every shot, and the place is painted to it


def block(text, *names):
    m = re.search(r"```(?:%s)\s*\n(.*?)```" % "|".join(names), text, re.S)
    return m[1].strip() if m else None


def slug(name, gap="-"):
    return re.sub(r"[^a-z0-9]+", gap, str(name).lower()).strip(gap)


def library():
    shelf = {}
    for p in sorted(LIBRARY.glob("*.json")):
        try:
            shelf[p.stem] = json.loads(p.read_text())
        except ValueError:  # one damaged file must not stop every later film
            continue
    return shelf


def artist():
    """What every prop artist is told, with two good drawings from the shelf: they copy what they see."""
    samples = [p for n, p in library().items() if n in SAMPLES]
    return (ROOT / "prompts/prop.md").read_text() + "\n\n".join(
        ["\n# Two finished drawings of this studio. Learn how they are built, how large the working parts are, how everything rests on something. Do not copy their subject."] * bool(samples)
        + [f"OBJECT: {p['what']}\n```svg\n{p['svg']}\n```\n```parts\n{p['parts']}\n```" for p in samples])


# ---------------------------------------------------------------- the plan

def plan(film, topic, facts, recent, log, draft):
    shelf = library()
    on_shelf = "\n".join(f"- {n}: {p['what']}" for n, p in shelf.items()) or "- nothing yet"
    allowed = {n: w for n, w in stage.WORLDS.items() if n not in recent}  # neighbours on the channel should not look alike
    worlds = "\n".join(f"- {n}: {w['mood']}" for n, w in allowed.items())
    shots = film["shots"]

    def check(v):
        v.update(props=llm.many(v["props"]), handles=llm.many(v["handles"]))
        if v["world"] not in allowed:
            raise ValueError(f"world must be one of {list(allowed)}")
        if not 1 <= len(v["props"]) <= 4:
            raise ValueError("choose 1 to 4 props")
        for p in v["props"]:
            p["name"] = slug(p["name"])
            p["inside"] = str(p.get("inside")).lower() in ("true", "yes") and not re.search("-(open|cutaway)$", p["name"])  # a thing cut open still stands on its table
            if p["name"] not in shelf:
                p["what"], p["parts"], p["known_by"]
            if re.search(r"\b(hands?|fingers?|fingertips?|fists?)\b", p["name"]) and p["name"] not in shelf:
                raise ValueError("hands and fingers come only from the shelf: " + ", ".join(n for n in shelf if "hand" in n or "finger" in n))
        names, views = {p["name"] for p in v["props"]}, {p["name"] for p in v["props"] if shelf.get(p["name"], p).get("inside")}
        if len(v["shots"]) != len(shots):
            raise ValueError(f"exactly {len(shots)} shots, one per script line")
        for h in v["handles"]:
            h.update(name=slug(h["name"], "_"), prop=slug(h["prop"]))
            h["zero"] + h["one"]
            if h["prop"] not in names:
                raise ValueError(f"the handle {h['name']} is on {h['prop']}, which is not one of your props")
        now = {h["name"]: 0.0 for h in v["handles"]}
        if not now:
            raise ValueError("name 2 to 7 handles")
        for s in v["shots"]:
            s["start"], s["action"], s["end"], s["framing"]
            s["props"] = [n for n in map(slug, llm.many(s.get("props"))) if n in names]
            s["props"] = s["props"][:1] + [n for n in s["props"][1:] if n not in views]  # a view from inside is a whole picture, never a detail in another one
            given = {slug(n, "_"): x if isinstance(x, list) else [x] for n, x in (s.get("states") or {}).items()}
            # what a shot does not mention stays as it was; what it mentions keeps its order, because that is the order of events
            ends = {**{n: x for n, x in given.items() if n in now and x}, **{n: [last] for n, last in now.items() if not given.get(n)}}
            s["states"] = {n: [min(1.0, max(0.0, float(x))) for x in (x[0], x[-1])] for n, x in ends.items()}
            now = {n: s["states"][n][1] for n in now}
            s["enter"] = s.get("enter") if s.get("enter") in ENTER else "cut"
            s["label"] = str(s.get("label") or "")[:24]
        v["place"] + str(v["needs"])
    script = "\n".join(f"{i}. \"{s['say']}\"\n   writer's picture: {s['show']}" for i, s in enumerate(shots))
    true = [f["fact"] for f in facts]
    task = f"""TOPIC: {topic['title']}

THE SCRIPT, one shot per line:
{script}

WHAT IS TRUE (the picture may not contradict this):
{chr(10).join(f"- {t}" for t in true)}

WORLDS, pick the one whose mood fits and in which the main object stands out: a dark machine drowns in a dark world, a white one in a pale world.
{worlds}

PROPS ALREADY ON THE SHELF (use the exact name to get it for free; new ones will be built):
{on_shelf}

First imagine the whole film playing without sound, find the two weakest pictures, and improve them. Then answer.
JSON: {{"world": "...", "look_of_the_invisible": "what the invisible thing looks like in every shot, its shape, colour variable and behaviour, or none",
"place": "the one place where the whole film happens: what the object stands on or hangs from, its material and colour, and two or three quiet things behind it",
"needs": "what needs what to go on, link by link, as in reality",
"props": [{{"name": "kettle-open", "what": "what to draw: the object, the upright view, what is cut away, and every inner part with its real position", "known_by": "the details that make a child name it at once", "parts": "the parts that must be able to move or light up", "inside": false}}],
"handles": [{{"name": "one word", "prop": "kettle-open", "zero": "what the eye sees at 0", "one": "what the eye sees at 1"}}],
"shots": [{{"view": "the drawing this shot plays in, the side it is seen from, and which way the thing that the words speak of moves in it", "framing": "which prop, which of its parts is in the middle, how much of the picture's width that part fills", "start": "the first frame, already composed", "action": "who moves, how, and what it does to what", "end": "what is visibly different at the end", "props": ["the main object of this shot first, then what else is in it"], "states": {{"handle": [0, 1]}}, "label": "", "enter": "cut|zoom|rise|slide"}}]}}
"inside" is false for every object that stands in the place, also when it is cut open. It is true only for a slab seen from within or a view of something tiny, which fills the picture from edge to edge so that nothing of the place is seen.
"states" says for each handle in this shot where it stands when the shot begins and when it ends. A handle you leave out stays where it was.
"enter" is how the shot arrives: cut almost always, zoom when going inside something, rise or slide rarely."""
    direct = lambda more="": ask_json("plan", task + more, check, system=DIRECTOR, temperature=0.7, effort="low", max_tokens=60000)

    def untrue(v):
        """The director may improve a picture, never the truth: whatever is staged is checked like the script was."""
        return story.inspect(dict(shots=[dict(say=w["say"], show=f"{s['start']} {s['action']} {s['end']}" + (f" The words on screen: {s['label']}" if s["label"] else ""))
                                         for w, s in zip(shots, v["shots"])]), facts)
    v, repairs = load(draft) or save(draft, [direct(), 0])  # kept as it grows, because it takes a quarter of an hour
    notes = ["not looked at yet"]
    for repairs in range(repairs, 2):  # cheap here, and beyond repair once it is drawn
        try:
            with ThreadPoolExecutor(2) as pool:
                true_, seen = pool.submit(untrue, v), pool.submit(doubts, v, shots, facts, shelf)
                notes = seen.result() + [f"shot {int(b['line']) + 1} shows something false: {b['why']}" for b in true_.result()]
        except ModelError as e:
            llm.serious(e)
            log(f"nobody could check the plan: {str(e)[:150]}")
            break
        log(f"the plan has {len(notes)} holes" + "".join(f"; {n[:150]}" for n in notes))
        if not notes:
            break
        try:
            v = direct(f"\n\nYOUR PLAN SO FAR:\n{json.dumps(v)}\n\nBefore anybody draws it, someone held every shot of it against the words and against reality, and found this:\n"
                       + "\n".join(f"- {n}" for n in notes) + "\nRepair each point in the plan, with other states, another handle or another drawing, never with words alone. Leave everything else as it is.")
            save(draft, [v, repairs + 1])
        except ModelError as e:
            llm.serious(e)
            break
    for bad in untrue(v) if notes else ():
        i = int(bad["line"])
        log(f"staging of shot {i + 1} went beyond the facts ({str(bad.get('why'))[:100]}); back to the checked picture")
        v["shots"][i].update(start=shots[i]["show"], action=shots[i]["show"], end="the result of that action is clearly visible", label="")
    v["true"] = true  # whoever draws or judges a shot needs to know how the thing really works
    for p in v["props"]:
        p["parts"] = "; ".join([str(p.get("parts") or ""), *(f"{h['name']}: from \"{h['zero']}\" to \"{h['one']}\"" for h in v["handles"] if h["prop"] == p["name"])])
    log(f"world {v['world']}; props {', '.join(p['name'] for p in v['props'])}; handles {', '.join(h['name'] for h in v['handles'])}")
    return v


def doubts(v, shots, facts, shelf):
    """A second pair of eyes on the plan: moments that cannot exist in reality, jumps that nobody explains, and shots in which nobody can see what the words say."""
    name, where = {}, {}
    for i in range(len(shots)):
        for end in (0, 1):
            m = name.setdefault(told(v, i, end), f"M{len(name) + 1}")
            where.setdefault(m, []).append(f"the {'end' if end else 'beginning'} of shot {i + 1}")
    cuts = {}
    for i, (a, b) in enumerate(itertools.pairwise(v["shots"]), 2):
        if jump := [h for h in v["handles"] if h["prop"] in b["props"] and a["states"][h["name"]][1] != b["states"][h["name"]][0]]:
            cuts[f"J{i}"] = (f"shot {i - 1} ends with {say_states(jump, {h['name']: a['states'][h['name']][1] for h in jump})} "
                             f"Shot {i} begins with {say_states(jump, {h['name']: b['states'][h['name']][0] for h in jump})} Its words: \"{shots[i - 1]['say']}\"")
    drawings = "\n".join(f"- {p['name']}: {p.get('what') or shelf[p['name']]['what']}" for p in v["props"])
    story_ = "\n".join(f"""{i + 1}. SAYS: "{w['say']}"
   DRAWING: {', '.join(s['props'])}. CAMERA: {s['framing']}
   BEGINS as {name[told(v, i, 0)]}, ENDS as {name[told(v, i, 1)]}
   ACTION: {s['action']}""" for i, (w, s) in enumerate(zip(shots, v["shots"])))

    def check(r):
        r.update({k: llm.many(r.get(k)) for k in ("moments", "jumps", "shots")})
        if [x["moment"] for x in r["moments"]] != list(name.values()) or [x["jump"] for x in r["jumps"]] != list(cuts) or [int(x["shot"]) for x in r["shots"]] != list(range(1, len(shots) + 1)):
            raise ValueError(f"one row for each of the moments {list(name.values())}, the jumps {list(cuts)} and the shots 1 to {len(shots)}")
        [x["ok"] for k in ("moments", "jumps", "shots") for x in r[k]], [x["seen_from"] for x in r["shots"]]
    r = ask_json("doubts", f"""You check the storyboard of an animated film before anybody animates it. The finished film must be understood with the sound off, and an engineer must find nothing false in it.

THE DRAWINGS. Each is drawn from one side and stays that way. The camera can go closer, but never around it:
{drawings}

HOW IT REALLY WORKS:
{chr(10).join(f"- {f['fact']}" for f in facts)}
What needs what, says the director: {v['needs']}

THE MOMENTS, every position in which the film shows its drawings:
{chr(10).join(f"{m}: {text or 'nothing that could change is in the picture'}" for text, m in name.items())}

THE JUMPS, where a shot does not begin as the shot before it ended:
{chr(10).join(f"{j}: {text}" for j, text in cuts.items()) or 'none'}

THE SHOTS. What changes in a shot is the difference between the moment it begins and the moment it ends, nothing else:
{story_}

First the moments. "ok": could the real thing look like this, all of it at the same time? False when a part that everybody could see or touch is where it cannot be while the others are as they are: a flame burns although its gas is shut off, a flap stays up after its magnet was seen to go dead, a lamp shines although its switch is open. Something invisible, such as heat, current or magnetism, that is not drawn yet is no mistake, but something invisible that still shows after its source has gone is one.
Then the jumps. "ok": true when only something invisible in reality, such as heat, current or magnetism, disappears so that it can be explained from the start, or when the words of the new shot begin another situation in which the thing really stands like that ("pull out the key", "if the pilot lights"). False when a part that one could see or touch is suddenly somewhere else and nobody has moved it: a valve that was open is shut, a flame that burned is out.
Then the shots:
"words": the event or the thing that the spoken line is about, in a few words.
"seen_from": the side from which the drawing of this shot is drawn (above, front, side, cut open from the side), and the direction in which the thing the line speaks of moves or reaches (up, down, across, toward us, turning).
"seen": what is different in the picture between its beginning and its end, in a few words.
"ok": true if the viewer sees what the words say while they are said. False in these cases only:
 1. The words tell an event (it swings, it cools, it lets go, it opens), and in this shot it does not happen: it happened before, comes later, or the end shows the opposite.
 2. From this side it cannot be seen: in a drawing seen from above nothing rises, sinks, floats or has a gap under it; in one seen from the side nothing swings across a disc; what is behind a wall is not seen.
 3. A part does what in reality something else does. A thing that only holds, keeps or blocks is never seen moving the other into place.
A line that names, compares or sums up is fine as soon as the thing it speaks of can be seen.
"why" and "do", for what is not ok: what is wrong, in one sentence, and the change to the plan that repairs it: which handle stands where in which shot, or which drawing from which side has to show it. The words stay as they are. Otherwise empty.
JSON: {{"moments": [{{"moment": "M1", "ok": true, "why": "", "do": ""}}], "jumps": [{{"jump": "J2", "ok": true, "why": "", "do": ""}}], "shots": [{{"shot": 1, "words": "...", "seen_from": "...", "seen": "...", "ok": true, "why": "", "do": ""}}]}}""",
                 check, temperature=0, effort="low", max_tokens=40000)
    still = [i for i, s in enumerate(v["shots"], 1) if all(a == b for a, b in s["states"].values())]
    bad = lambda k: [(x, f"{x.get('why') or ''} {x.get('do') or ''}") for x in r[k] if str(x["ok"]).lower() not in ("true", "yes")]
    return [f"{' and '.join(where[x['moment']])}: {what}" for x, what in bad("moments")] \
        + [f"the cut from shot {int(x['jump'][1:]) - 1} to shot {x['jump'][1:]}: {what}" for x, what in bad("jumps")] \
        + [f"shot {x['shot']}: {what}" for x, what in bad("shots")] \
        + ([f"in shots {still} no handle moves: let the viewer see each step begin in the shot that speaks of it, and something happen in the very first"] if len(still) > 2 or 1 in still else [])


def say_states(handles, at):
    """In words, what is seen when these handles stand where `at` says."""
    rows = []
    for h in handles:
        x = at[h["name"]]
        rows.append(f"{h['name']} at {x:g}: " + (h["one"] if x > 0.95 else h["zero"] if x < 0.05 else f"on the way from \"{h['zero']}\" to \"{h['one']}\""))
    return " ".join(r.rstrip(".") + "." for r in rows)


def told(plan_, i, end):
    """The same for the beginning (end=0) or the end (end=1) of a shot, for the drawings that are in it."""
    s = plan_["shots"][i]
    return say_states([h for h in plan_.get("handles", []) if h["prop"] in s["props"]], {n: x[end] for n, x in s["states"].items()})


# ---------------------------------------------------------------- the stage

def stand(p):
    """Scale and place of a drawing, the same in every shot: it stands on the ground, as large as the picture allows. A view from inside is the picture."""
    if p.get("inside"):
        return 1, 540, 720
    left, top, right, bottom = p["box"]
    k = min(960 / max(1, right - left), 1060 / max(1, bottom - top))
    return round(k, 3), round(540 - k * (left + right) / 2), round(GROUND - k * bottom)


def main(plan_, i, cast):
    return next((n for n in plan_["shots"][i]["props"] if n in cast), None)


def page(plan_, clock, cast, takes, captions=()):
    """These takes ({shot number: take}) as the stage wants them. An animator writes only what is special to a shot; the place,
    the main object and where the handles stand come from here, so they cannot differ from shot to shot."""
    scenes, first = [], clock[min(takes)]["start"]
    for i, t in sorted(takes.items()):
        s, hero = plan_["shots"][i], main(plan_, i, cast)
        full = bool(hero and cast[hero].get("inside"))
        scenes.append(dict(id=f"s{i + 1}", start=round(clock[i]["start"] - first, 4), dur=clock[i]["dur"], words=clock[i]["words"], svg=t["svg"], js=t["js"],
                           enter=s["enter"] if scenes else "cut", main=hero, full=full, set=bool(plan_.get("set")) and not full, states=s["states"]))
    places = {n: stand(p) for n, p in cast.items()}
    return dict(world=plan_["world"], cast={n: p["svg"] for n, p in cast.items()}, rigs={n: p["rig"] for n, p in cast.items() if p.get("rig")},
                at={n: f"translate({x} {y}) scale({k})" for n, (k, x, y) in places.items()},
                tips={n: p["tip"] for n, p in cast.items() if p.get("tip")},
                box={n: [places[n][1 + j % 2] + places[n][0] * e for j, e in enumerate(p["box"])] for n, p in cast.items()}, set=plan_.get("set"), scenes=scenes, captions=list(captions))


# ---------------------------------------------------------------- props

def _alone(svg, world, inside=False):
    return dict(world=world, cast=dict(prop=svg), captions=[],
                scenes=[dict(id="p", start=0, dur=1, words=[], enter="cut", js="",
                             svg=f'<g class="world"><g transform="translate({"540 720" if inside else "540 700) scale(1.15"})"><g id="it" data-cast="prop"></g></g></g>')])


def _parts(text):
    rows = [line.strip("- ").strip() for line in (text or "").splitlines() if ":" in line]
    return "; ".join(rows)[:1600]


def prop(item, world, folder, log, family=()):
    """Build one prop that belongs with its `family`, the props this film already has. It is finished when someone who was not told what it is can name it."""
    path, shelf = LIBRARY / f"{item['name']}.json", library()
    if item["name"] in shelf:
        log(f"prop {item['name']}: from the shelf")
        return shelf[item["name"]]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    full = item.get("inside")
    brief = (f"OBJECT: {item['what']}\nPEOPLE KNOW IT BY: {item['known_by']}\nMOVABLE PARTS NEEDED: {item['parts']}\nWORLD: {stage.WORLDS[world]['mood']}"
             + ("\n\nTHIS ONE IS A VIEW FROM INSIDE. It is the whole picture, not an object in it, so the box of 800 by 1000 does not hold: draw from x -620 to 620 and from y -820 to 1320. Every material runs out to these borders on all four sides, and nothing ends before them. "
                "The parts that act are large, between x -420 and 420 and between y -480 and 440. Below y 560 nothing happens, because words are written there." if full else "")
             + ("\n\nThis film already has the drawings below. Where your object is the same thing closed, cut open or seen from another side, or shares a part with it, nobody may doubt that it is the same thing: keep its outline, the way it stands, its proportions and its colours, and copy the code of the parts you share.\n"
                + "\n".join(f"{p['name']}: {p['what']}\n```svg\n{p['svg']}\n```" for p in family) if family else ""))

    system = artist()

    def draw(n, prompt=brief, images=(), think=False):
        try:
            reply = ask("prop", prompt, system=system, images=images, max_tokens=50000 if think else 16000, temperature=0.8, effort="low" if think else "none",
                        **(dict(tries=1, limit=400) if think else dict(tries=2, limit=180)))
        except ModelError as e:
            llm.serious(e)
            return None
        svg = block(reply, "svg", "xml", "html")
        if not svg:
            return None
        files, report = stage.shoot(_alone(svg, world, full), [0.5], folder / f"{item['name']}-{n}", width=540)
        if report["problems"] or not files:
            return None
        box = report["boxes"]["it"]
        shape = (box[2] - box[0]) / max(1, box[3] - box[1])
        return dict(shape=round(shape, 2), svg=svg, parts=_parts(block(reply, "parts", "text")) or item["parts"], photo=files[0], box=box)

    for think in (True, False):  # the whole film plays in these drawings, and one drawn without thinking has tiny or loose parts; it is only better than none
        with ThreadPoolExecutor(3) as pool:
            takes = [t for t in pool.map(lambda n: draw(n, think=think), range(3)) if t]
        if takes:
            break
    else:
        raise ModelError(f"nobody could draw {item['name']}")
    best = None
    for round_ in range(3):
        sheet = stage.sheet([t["photo"] for t in takes], folder / f"{item['name']}-round{round_}.jpg", cols=len(takes),
                            labels=[chr(65 + i) for i in range(len(takes))], width=400)

        def check(v):
            takes["ABC".index(v["pick"])], float(v["score"]), v.update(fixes=llm.many(v["fixes"]), wrong=llm.many(v["wrong"])), bool(v["named"])
        try:
            blind = ask_json("prop-blind", f"Each picture, marked {', '.join(chr(65 + i) for i in range(len(takes)))}, shows one object. For each, say in at most six words what it is, as a child would name it. If you are not sure, say what it looks like. JSON: {{\"A\": \"...\"}}",
                             lambda v: v["A"], images=[sheet], temperature=0, effort="none", max_tokens=1500)
            v = ask_json("prop-judge", f"""These are drawings of the same prop: {item['what']}
Someone who was not told what it is named them like this: {json.dumps(blind)}
{"It is a view from inside, so it must fill the picture from edge to edge: a drawing with a visible border or corner is wrong." if full else f"""Width divided by height: {', '.join(f"{'ABC'[i]} {t['shape']}" for i, t in enumerate(takes))}. The film is a tall window, so a compact or upright drawing is better, but only with true proportions: a squashed, stretched or overlapping object is worse than a wide one."""}
The parts that must be able to move or light up: {item['parts']}

Look before you judge. Pick the drawing that has the right parts in the right places, large, and looks most solid and attractive.
"wrong": for the one you pick, every part above that is missing, hangs in the air, does not touch what it acts on, or is too small to be seen when the drawing is as wide as a phone. Empty if there is none.
"named": true if the stranger's words for it mean this object or its obvious kind. For a view into a thing that nobody knows from inside, true if the stranger saw a mechanism of that kind; "a robot", "a lamp" or "a box" for anything else is false.
"score", 0 to 10: 8 means it could go on air, below 6 means a wrong or unclear object or a part that is wrong.
"fixes": at most four precise drawing corrections, the most important first, or none.
JSON: {{"pick": "A", "wrong": ["..."], "named": true, "score": 7, "fixes": ["..."]}}""", check, images=[sheet], temperature=0, effort="none", max_tokens=2500)
        except ModelError as e:
            llm.serious(e)  # otherwise a drawing that nobody could judge is still a drawing
            best = best or {**takes[0], "score": 5, "called": "nobody looked at it"}
            break
        best = {**takes["ABC".index(v["pick"])], "score": float(v["score"]), "called": blind.get(v["pick"], "")}
        if not v["named"]:  # the judge knows what it should be and is easily charmed; the stranger decides
            best["score"] = min(best["score"], 5)
            v["fixes"] = [f"Nobody recognises it: a stranger saw \"{best['called']}\". Make the outline and these details unmistakable: {item['known_by']}"] + v["fixes"]
        if v["wrong"]:
            best["score"] = min(best["score"], 6)
            v["fixes"] = v["wrong"] + v["fixes"]
        if best["score"] >= 8 or round_ == 2 or not v["fixes"]:
            break
        again = (f"{brief}\n\nThis is the current drawing, shown in the picture marked {v['pick']}. A stranger called it \"{best['called']}\". Correct these points and keep what is good:\n"
                 + "\n".join(f"- {f}" for f in v["fixes"]) + f"\n\n```svg\n{best['svg']}\n```")
        with ThreadPoolExecutor(2) as pool:
            fresh = [t for t in pool.map(lambda n: draw(f"{round_ + 1}{n}", again, [sheet]), "ab") if t]
        if not fresh:
            break
        takes = [best] + fresh
    done = dict(name=item["name"], what=item["what"], parts=best["parts"], box=best["box"], score=best["score"], svg=best["svg"], inside=bool(full))
    log(f"prop {item['name']}: {best['score']:.0f}/10, a stranger called it \"{best['called']}\"")
    if best["score"] >= 8:  # only good work goes on the shelf for later films
        LIBRARY.mkdir(exist_ok=True)
        save(path, done)
    return done


def rig(item, plan_, folder, log):
    """Connect the handles of one drawing. They are tried in exactly the positions in which the film will use them, because handles that are right one by one
    can be wrong together. The rigger sees the photographs and corrects what is not as planned. Returns the drawing with its handles and where its parts are at every moment."""
    mine, folder = [h for h in plan_["handles"] if h["prop"] == item["name"]], Path(folder)
    moments = []
    for s in plan_["shots"]:
        for end in (0, 1):
            at = {h["name"]: s["states"][h["name"]][end] for h in mine}
            if item["name"] in s["props"] and at not in moments:
                moments.append(at)
    moments = moments or [{h["name"]: 0.0 for h in mine}]
    letters = [chr(65 + k) for k in range(len(moments))]
    wanted = "\n".join(f"{x}: " + say_states(mine, at) for x, at in zip(letters, moments))
    prompt = (f"THE DRAWING: {item['what']}\nITS PARTS, says its maker: {item['parts']}\n```svg\n{item['svg']}\n```\n\nTHE HANDLES:\n"
              + "\n".join(f"{h['name']}: at 0: {h['zero'].rstrip('.')}. At 1: {h['one'].rstrip('.')}." for h in mine)
              + "\n\nMOMENTS, the positions the film uses:\n" + "\n".join(f"{x}: {json.dumps(at)}" for x, at in zip(letters, moments))
              + "\n\nHOW THE THING REALLY WORKS:\n" + "\n".join(f"- {t}" for t in plan_["true"]))

    def test(extra, code, n):
        one = _alone(item["svg"] + extra, plan_["world"], item.get("inside"))
        show = dict(one, rigs=dict(prop=code) if code else {},
                    scenes=[dict(one["scenes"][0], id=f"h{k}", start=k, states={h: [x, x] for h, x in at.items()}) for k, at in enumerate(moments)])
        files, report = stage.shoot(show, [k + 0.6 for k in range(len(moments))], folder / f"{item['name']}-rig{n}", width=540, parts=True)
        problems = [f"there is no function called {h['name']}" for h in mine if code and not re.search(rf"\b{h['name']}\s*[:(]", code)]
        problems = problems or report["problems"] or ([] if len(files) == len(moments) else ["it did not render"])
        return dict(extra=extra, code=code, files=files, problems=problems, good=-1, notes=problems, sheets=[],
                    moments=[dict(at=at, box=parts.pop("*", None), parts=parts) for at, parts in zip(moments, report.get("parts") or [{} for _ in moments])])

    def fitted(p):
        """As large as it looks in its most compact moment: a lid that lies beside it and a path that nobody sees do not make it smaller."""
        return {**p, "box": min((m["box"] for m in p["moments"] if m["box"] and None not in m["box"]), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=p["box"])}
    plain = fitted({**item, "moments": test("", "", "-plain")["moments"]})
    if not mine:
        return plain
    best = last = None
    for n in range(4):
        again = ""
        if last:
            again = (f"\n\nThis is what you wrote last:\n```svg\n{last['extra']}\n```\n```js\n{last['code']}\n```\n"
                     + ("The pictures show its moments. " if last["sheets"] else "") + "Correct these points and give both blocks again, complete:\n" + "\n".join(f"- {x}" for x in last["notes"]))
        try:
            reply = ask("rig", prompt + again, system=RIG, images=last["sheets"] if last else (), temperature=0.4, effort="low", max_tokens=50000, tries=1, limit=420)
        except ModelError as e:
            llm.serious(e)  # a dead line must not leave the film without handles for good
            continue
        code = block(reply, "js", "javascript")
        if not code:
            continue
        last = test(block(reply, "svg", "xml", "html") or "", code, n)
        if not last["problems"]:
            last["sheets"] = [stage.sheet(last["files"][k:k + 4], folder / f"{item['name']}-rig{n}-{k}.jpg", labels=letters[k:k + 4], width=480) for k in range(0, len(moments), 4)]

            def check(v):
                v["moments"] = llm.many(v["moments"])
                if [m["moment"] for m in v["moments"]] != letters:
                    raise ValueError(f"one row for each of the moments {letters}")
                [(m["ok"], m["wrong"] + m["do"]) for m in v["moments"]]
            try:
                v = ask_json("rig-judge", f"""This drawing, {item['what']}, is a puppet with handles. The photographs show it at {len(moments)} moments of a film; the letter is above each. What must be seen:
{wanted}

Look at each moment and say what you see. "ok" is true when everything that is listed for it is seen so clearly that nobody misses it, and nothing has come loose, slid through something solid or left the drawing. A still picture cannot show turning or flowing: drops on their way or a blur is enough. Judge nothing else, and not the beauty of it.
JSON: {{"moments": [{{"moment": "A", "sees": "...", "ok": true, "wrong": "", "do": "what to change, which way and how far"}}]}}""",
                             check, images=last["sheets"], temperature=0, effort="none", max_tokens=5000)
            except ModelError as e:
                llm.serious(e)
                v = dict(moments=[])  # it works, and nobody can say how well
            bad = [m for m in v["moments"] if m["ok"] is not True]
            last.update(good=len(moments) - len(bad), notes=[f"moment {m['moment']}: {m['wrong']} {m['do']}" for m in bad])
        if not best or last["good"] >= best["good"]:
            best = last
        if best["good"] == len(moments):
            break
    if not best or best["good"] < 0:  # the animators keep the drawing and lose its handles
        log(f"the handles of {item['name']} could not be connected: {(best or {}).get('problems')}")
        return plain
    log(f"handles of {item['name']}: {best['good']} of {len(moments)} moments are as planned" + "".join(f"; {x[:110]}" for x in best["notes"]))
    return fitted({**item, "svg": item["svg"] + best["extra"], "rig": best["code"], "moments": best["moments"]})


def paint(plan_, clock, cast, folder, log):
    """The one place of the film, painted once: what is far behind the object, and what it stands on. Empty if nobody could."""
    i = next((i for i in range(len(plan_["shots"])) if (hero := main(plan_, i, cast)) and not cast[hero].get("inside")), None)
    if i is None:
        return {}
    hero = cast[hero]
    k, x, _ = stand(hero)

    def take(n):
        try:
            reply = ask("place", f"THE PLACE: {plan_['place']}\nTHE MOOD: {stage.WORLDS[plan_['world']]['mood']}\nTHE OBJECT that will stand in front of your set: {hero['what']} It reaches from x {x + k * hero['box'][0]:.0f} to {x + k * hero['box'][2]:.0f} and stands at y {GROUND}.",
                        system=PLACE, temperature=0.8, effort="none", max_tokens=12000, tries=2, limit=180)
        except ModelError as e:
            llm.serious(e)
            return None
        far, ground = block(reply, "far"), block(reply, "ground")
        if not far or not ground:
            return None
        files, report = stage.shoot(page({**plan_, "set": dict(far=far, ground=ground)}, clock, cast, {i: dict(svg="", js="")}), [0.2], Path(folder) / f"place{n}", width=540)
        return None if report["problems"] or not files else dict(far=far, ground=ground, photo=files[0])
    with ThreadPoolExecutor(3) as pool:
        takes = [t for t in pool.map(take, range(3)) if t]
    if not takes:
        log("nobody could paint the place, so the object stands in the light alone")
        return {}
    sheet = stage.sheet([t["photo"] for t in takes], Path(folder) / "place.jpg", cols=len(takes), labels=list("ABC")[:len(takes)], width=480)
    try:
        v = ask_json("place-judge", f"""The same object stands in {len(takes)} painted sets for an animated film: {plan_['place']}
Pick the best one. The object stands firmly on its ground: its lower edge meets the lit top edge. The background is calm and does not compete with it. The set and the object look painted by one hand. A stranger can say where we are.
JSON: {{"pick": "A", "why": "..."}}""", lambda v: takes["ABC".index(v["pick"])], images=[sheet], temperature=0, effort="none", max_tokens=1000)
    except ModelError as e:
        llm.serious(e)
        v = dict(pick="A", why="nobody compared them")
    log(f"the place: {v.get('why', '')[:140]}")
    best = takes["ABC".index(v["pick"])]
    return dict(far=best["far"], ground=best["ground"])


# ---------------------------------------------------------------- shots

def brief(i, film, plan_, clock, cast):
    """Everything one animator needs to know about one shot."""
    s, shot, t = plan_["shots"][i], film["shots"][i], clock[i]
    prev, after = plan_["shots"][i - 1] if i else None, plan_["shots"][i + 1] if i + 1 < len(plan_["shots"]) else None
    hero, stage_, others = main(plan_, i, cast), "", ""
    if hero:
        p = cast[hero]
        k, x, y = stand(p)
        mine = [h for h in plan_["handles"] if h["prop"] == hero and p.get("rig")]

        def spots(end):  # where the parts are when the shot begins (0) or ends (1)
            at = {h["name"]: s["states"][h["name"]][end] for h in mine}
            parts = next((m["parts"] for m in p["moments"] if m["at"] == at), p["moments"][0]["parts"])
            return {n: f"x {x + k * a:.0f} to {x + k * c:.0f}, y {y + k * b:.0f} to {y + k * d:.0f}" for n, (a, b, c, d) in list(parts.items())[:45]}
        first, last = spots(0), spots(1)
        where = "; ".join(f".{n} {at}" + (f", at the end {last[n]}" if last.get(n, at) != at else "") for n, at in first.items())
        stage_ = f"""ON THE STAGE ALREADY
#{hero}: {p['what']}{" It is a view from inside: it fills the whole picture, and the camera never shows its edges." if p.get("inside") else ""}
It stands at translate({x} {y}) scale({k}), and its maker says about its parts, in its own coordinates: {p['parts']}
Its parts, and where they are in the picture at zoom 1 when the shot begins: {where}
{"Its handles:" if mine else "It has no handles: move its parts yourself with S.to."}
""" + "".join(f"{h['name']}: 0 is \"{h['zero']}\", 1 is \"{h['one']}\". In this shot it begins at {s['states'][h['name']][0]:g} and must end at {s['states'][h['name']][1]:g}.\n" for h in mine)
        if order := [n for n, (a, b) in s["states"].items() if a != b and any(h["name"] == n for h in mine)]:
            stage_ += f"The order of events, whatever the order of the words: {', then '.join(order)}.\n"
    for n in s["props"]:
        if n in cast and n != hero:
            p = cast[n]
            b, mine = p["box"], [h for h in plan_["handles"] if h["prop"] == n and p.get("rig")]
            others += (f"#{n}: {p['what']}\nPlace it with <g id=\"{n}\" data-cast=\"{n}\" transform=\"{'' if p.get('tip') else 'translate(X Y) '}scale(K)\"></g>, always empty. "
                       + (f"K gives the hand its real size beside the object, and S.touch('#{n}', '.the-part', at) brings its tip to the part. " if p.get("tip") else "")
                       + f"At scale 1 it reaches from x {b[0]} to {b[2]} and y {b[1]} to {b[3]} around its own middle 0,0. Its parts, in its own coordinates: {p['parts']}\n"
                       + "".join(f"Its handle {h['name']}: 0 is \"{h['zero']}\", 1 is \"{h['one']}\". Begins at {s['states'][h['name']][0]:g}, must end at {s['states'][h['name']][1]:g}.\n" for h in mine))
    return f"""{stage_}{f"""
READY-MADE, TO BE PLACED BY YOU. Never draw it yourself.
{others}""" if others else ""}
HOW IT REALLY WORKS
{chr(10).join(f"- {t}" for t in plan_.get("true", []))}

NARRATION: "{shot['say']}"
D = {t['dur']:.2f} s. Spoken words: {', '.join(f"{w['text']} {w['start']:.2f}" for w in t['words'])}
What the fact checker approved for this picture: {shot['show']}
WORLD: {plan_['world']}: {stage.WORLDS[plan_['world']]['mood']}
SHOT {i + 1} of {len(clock)}
Framing: {s['framing']}
First frame: {s['start']}
Action: {s['action']}
At the end: {s['end']}
The invisible thing, the same in every shot: {plan_.get('look_of_the_invisible', 'none')}
Words in the picture: {f"S.label(the part it names, {s['label']!r}, at its word)" if s['label'] else 'none'}
{f"The shot before ended on: {prev['end']}" if prev else "This is the opening of the film: the first frame must stop a thumb."}
{f"The next shot begins with: {after['start']}" if after else "This is the last shot: end on the whole object or on the part that the last words speak of, never on a detail nobody can name, and hold that picture."}"""


class Shot:
    """One shot and its takes. The best take so far is always usable."""

    def __init__(self, i, film, plan_, clock, cast, folder, log, best=None):
        self.i, self.film, self.plan, self.clock, self.cast, self.folder, self.log = i, film, plan_, clock, cast, Path(folder), log
        self.brief = brief(i, film, plan_, clock, cast)
        # takes of one shot are made side by side; a shot that was reloaded numbers on from 100, so it never films over its best take
        self.best, self.count, self.wanted = best, itertools.count(100 if best else 1), ""
        self.prev = None  # the shot before, wired by animate(): its last frame is the picture this shot goes on from
        dur = clock[i]["dur"]
        self.times = [round(dur * k / 6 * 0.99, 2) for k in range(7)]

    def prev_frame(self):
        """The last frame of the shot before, when that shot has a best take with frames: the picture this shot goes on from.
        A shot wired by animate() reads the shot before in memory; one rebuilt outside it reads that best from disk."""
        prev = getattr(self, "prev", None)
        best = prev.best if prev is not None else (load(self.folder.parent / f"shot{self.i:02d}" / "best.json") if self.i else None)
        files = (best or {}).get("files") or []
        return files[-1] if files else None

    def take(self, prompt=None, images=(), temperature=0.8, old=None):
        n = next(self.count)
        before = self.prev_frame()
        if before:  # the shot before ended on this picture: show it, so the object does not change between shots
            images = [*images, before]
            prompt = f"{prompt or self.brief}\nThe picture you are shown is the last frame of the shot before: the object keeps the same colours, shapes and position, and the shot goes on from exactly there."
        try:
            reply = ask("animate", prompt or self.brief, system=ANIMATOR, images=images, max_tokens=20000, temperature=temperature, effort="none", tries=2, limit=240)
        except BudgetSpent:
            raise
        except ModelError:
            return None
        svg, js = block(reply, "svg", "xml", "html"), block(reply, "js", "javascript")
        if old:  # a correction may leave one half alone
            svg = old["svg"] if not svg or svg.strip().upper().startswith("UNCHANGED") else svg
            js = old["js"] if not js or js.strip().upper().startswith("UNCHANGED") else js
        return self.photograph(svg, js, n) if svg and js else None

    def photograph(self, svg, js, n):
        files, report = stage.shoot(page(self.plan, self.clock, self.cast, {self.i: dict(svg=svg, js=js)}), self.times, self.folder / f"take{n}", width=540, lint=True, deadline=90)
        if len(files) < len(self.times):
            return dict(svg=svg, js=js, files=files, problems=report["problems"] or ["the shot did not render"], broken=True, n=n)
        faults = [f"{p} (at {', '.join(map(str, t[:3]))} s)" for p, t in report["lint"].items()]
        moves = stage.movement(files)
        still = [f"{self.times[k]} to {self.times[k + 1]} s" for k, m in enumerate(moves) if m < 0.6]
        if still:
            faults.append("the picture stands still during " + ", ".join(still))
        placed = re.findall(r'<g[^>]*?data-cast="([\w-]+)"[^>]*?(?:/>|>\s*</g>)', svg)
        lost = [p for p in self.plan["shots"][self.i]["props"] if p in self.cast and p not in [main(self.plan, self.i, self.cast), *placed]]
        faults += [f"the ready-made {p} is not in the picture. Take out your own version of it and place the ready-made one" for p in lost]
        return dict(svg=svg, js=js, files=files, problems=report["problems"], faults=faults, lost=len(lost), broken=bool(report["problems"]), n=n)

    def judge(self, takes):
        """The director looks at the takes side by side and keeps the best."""
        sheets = [stage.sheet(t["files"][::2], self.folder / f"review{next(self.count)}.jpg", labels=[f"{letter} {x:.1f}s" for x in self.times[::2]], width=480)
                  for letter, t in zip("ABCD", takes)]
        s = self.plan["shots"][self.i]

        def check(v):
            takes["ABCD".index(v["pick"])], float(v["score"]), v["seen"], v["best"], v["contact"], v["happens"]
            v["fixes"] = llm.many(v["fixes"])
            for f in v["fixes"]:
                f["what"], f["do"]
                f.setdefault("when", "?")
                f.setdefault("kind", "WEAK")
        try:
            v = ask_json("critic", f"""NARRATION: "{self.film['shots'][self.i]['say']}"
WHAT THE SHOT SHOULD SHOW: {s['start']} Then: {s['action']} At the end: {s['end']}
WHEN IT BEGINS: {told(self.plan, self.i, 0)}
WHEN IT ENDS: {told(self.plan, self.i, 1)}
HOW IT REALLY WORKS:
{chr(10).join(f"- {t}" for t in self.plan.get("true", []))}
{'Each picture is one take' if len(takes) > 1 else 'The picture is the only take'} of this shot: four frames in order, marked {', '.join('ABCD'[:len(takes)])} with their times.{' Pick the take that tells the action most clearly and looks best; put its letter in "pick" and judge that one.' if len(takes) > 1 else ' Put "A" in "pick".'}
{f"Someone who watched the whole film wants this changed: {self.wanted} The take that does it wins." if self.wanted else ""}
Add "pick" to your JSON.""", check, system=CRITIC, images=sheets, temperature=0.1, effort="none", max_tokens=4000, tries=3, limit=120)
        except ModelError:  # no director: a judged take stays, and a first take is better than none
            if self.best:
                return self.best
            v = dict(pick="A", score=0, seen="nobody looked at it", best="", fixes=[], contact="", happens="")
        at = "ABCD".index(v["pick"])
        best = takes[at]
        best.update(score=float(v["score"]), seen=v["seen"], keep=v["best"], fixes=v["fixes"], sheet=sheets[at], look=f"{v['happens']} {v['contact']}")
        return best

    def meet(self, takes):
        """New takes compete with the best one so far."""
        old = f"{self.best['score']:.0f} to " if self.best else ""
        takes = [self.best] * bool(self.best) + takes
        few = min(t.get("lost", 0) for t in takes)  # an object drawn anew looks like another object, which nobody can see who judges one shot at a time
        self.best = self.judge([t for t in takes if t.get("lost", 0) == few])
        save(self.folder / "best.json", self.best)
        self.log(f"shot {self.i + 1}: {old}{self.best['score']:.0f}/10, {self.best['seen'][:110]}")

    def begin(self):
        """Three takes side by side. If none works, the author sees the error; in the end the stage alone shows the object and moves its handles as planned."""
        if self.best and self.best["score"]:
            return  # judged before the run was interrupted
        if self.best:  # filmed, but the line went dead before anybody looked at it
            takes, self.best = [self.best], None
        else:
            with ThreadPoolExecutor(CFG["art"]["takes"]) as pool:
                takes = [t for t in pool.map(lambda _: self.take(), range(CFG["art"]["takes"])) if t]
            for _ in range(2):
                if takes and all(t["broken"] for t in takes):
                    takes += [t for t in [self.take(self._redo(takes[-1], takes[-1]["problems"]), temperature=0.4, old=takes[-1])] if t]
            if takes and all(t["broken"] for t in takes):
                takes.append(self.photograph("", "S.cam({z: 1.12}, 0, S.D, 'sine.inOut');", next(self.count)))
        takes = [t for t in takes if not t["broken"]]
        if takes:
            self.meet(takes)

    @property
    def weak(self):
        return bool(self.best) and (self.best["score"] < CFG["art"]["good"] or bool(self.best.get("faults")))

    def _redo(self, take, notes):
        return (f"{self.brief}\n\nYour current version is below. Correct every one of these points, then give the complete shot again, all three blocks:\n"
                + "\n".join(f"- {n}" for n in notes) + f"\n\n```svg\n{take['svg']}\n```\n```js\n{take['js']}\n```")

    def improve(self, extra=()):
        """Two new attempts against the director's notes, compared with the version we have. It can only get better."""
        b, self.wanted = self.best, " ".join(extra)
        notes = [f"{f['kind']} at {f['when']}: {f['what']} Instead: {f['do']}" for f in b["fixes"]] + [f"MEASURED: {f}" for f in b.get("faults", [])] + list(extra)
        prompt = self._redo(b, notes) + (f"\n\nThe picture shows your frames. Someone who saw only them says: {b.get('look', '')} The director gave it {b['score']:.0f}/10 and wants to keep this: {b['keep']}"
                                         " Look at the frames yourself and improve what looks clumsy or empty too.")
        with ThreadPoolExecutor(2) as pool:
            fresh = [t for t in pool.map(lambda temp: self.take(prompt, [b["sheet"]], temp, b), (0.4, 0.8)) if t and not t["broken"]]
        if fresh:
            self.meet(fresh)
        return self


def animate(film, plan_, clock, cast, folder, log):
    """Every shot gets three takes, and the best one is repaired against the critic's notes, the weakest shots first."""
    folder = Path(folder)
    kept = lambda f: json.loads(f.read_text()) if f.exists() else None
    shots = [Shot(i, film, plan_, clock, cast, d, log, kept(d / "best.json")) for i, d in enumerate(folder / f"shot{i + 1:02d}" for i in range(len(clock)))]
    for earlier, later in zip(shots, shots[1:]):
        later.prev = earlier  # the animator of each shot is shown the last frame of the shot before

    def safely(work):  # one shot's trouble is never the film's; its best take is untouched
        def go(s):
            try:
                work(s)
            except Exception as e:
                log(f"shot {s.i + 1}: {type(e).__name__}: {str(e)[:100]}")
        return go
    with ThreadPoolExecutor(len(shots)) as pool:
        for s in shots:  # one at a time, in order: the picture a shot goes on from is the last frame of the shot before, which only exists once that shot has been judged
            safely(Shot.begin)(s)
        for _ in range(CFG["art"]["rounds"]):
            weak = sorted((s for s in shots if s.weak), key=lambda s: s.best["score"])
            list(pool.map(safely(Shot.improve), weak[: max(0, int(room() / REPAIR) - 3)]))  # three repairs belong to the viewer of the whole film
    lost = [s.i + 1 for s in shots if not s.best]
    if lost:
        llm.ledger.check()  # out of money is a different story from out of luck
        raise ModelError(f"no usable take for shot {lost}")
    unseen = [s for s in shots if s.best["score"] == 0]
    if len(unseen) == len(shots) or unseen and llm.down(ModelError("nobody looked at it")):
        raise ModelError("the director could not be reached")
    return shots


def room():
    """Dollars left for this film, keeping a little for the review and the package."""
    return (llm.ledger.cap or 9) - llm.ledger.usd - 0.08
