"""The cutaway world: one painted picture, split by depth into layers, filmed by the camera rig of the cutaway kit.

Used instead of drawings animated in a page when the film's style has the renderer WorldFilm (styles/cutaway-2.5d.json).
The picture is painted by backends.image (on the owner's machines: a ComfyUI workflow, see profiles/rig.json) and split by backends.depth;
everything else runs anywhere the kit runs.
"""
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import backends, llm, story, voice
from .film import FPS
from .llm import CFG, ROOT, ask_json, load, save

KIT = ROOT / "cutaway-kit"
TOOLS = KIT / "tools"
W, H = 1080, 1920  # the frame
ZOOM = (1.0, 4.0)  # 1 shows the whole picture's height; beyond 4 the painting turns to mush
TAG = 18  # characters on one callout tag
EFFECTS = ("glow", "pulse", "trace", "flow", "particles")
PARTICLES = ("sparks", "smoke", "charge", "dust")
SOUND = {"whip": "whoosh"}  # the kit's cue names that the factory's mixer calls otherwise
SAFE = (30, 150, 1050, 1560)  # where a callout's dot may sit: inside the frame and above the captions
SPREAD = (0.6, 0.7)  # layer depths are squeezed into this: bands cut from one picture have nothing behind them and tear when they slide far apart (episode_to_world.py)
# the pilot's prompt, which painted the touchscreen world that the style was built on
EXAMPLE = ("A smartphone touchscreen, exploded layers seen at a three-quarter angle: a thick clear glass sheet on top, beneath it a glowing cyan lattice "
           "of fine transparent electrodes, then a thin display layer, then a dark circuit board with tiny chips, all seated in a dark metallic frame. "
           "A single flat stylised index finger reaches in from the top right and presses the glass, with a soft warm glow at the contact point.")


class Elsewhere(RuntimeError):
    """This step runs on the owner's Mac. Nothing is wrong with the film; it waits there."""


def conf(key, default=None):
    return (CFG.get("art") or {}).get(key, default)


def kit(tool, *args, timeout=3600):
    """One of the kit's own tools, with the Python that runs this factory unless config names another. Its own words come back when it fails."""
    python = conf("layers_python") if tool == "build_layers.py" else None
    done = subprocess.run([str(a) for a in (python or sys.executable, TOOLS / tool, *args)], capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise RuntimeError(f"{tool} failed: {(done.stdout + done.stderr)[-800:]}")
    return done


def browser():
    """The kit finds Remotion's own Chrome on the Mac; elsewhere it needs one named."""
    path = conf("world_browser")
    return ["--browser", path] if path else []


def size(folder):
    return Image.open(folder / "world/world.png").size


# ---------------------------------------------------------------- the picture

def prompt(plan, script, facts, clock, style, log):
    """The one picture the whole film is filmed in, as words for the painter. Every part the script speaks of is in it, top to bottom."""
    shots = script["shots"]
    places = ("top", "upper", "middle", "lower", "bottom")

    def check(v):
        v["parts"] = llm.many(v["parts"])
        text = re.sub(r"\s+", " ", str(v["prompt"])).strip()
        if not 250 <= len(text) <= 1400:
            raise ValueError(f"the prompt has {len(text)} characters; write 250 to 1400")
        if re.search(r"\b(labels?|labell?ed|lettering|letters|captions?|writing|numbers|diagram|infographic)\b", text, re.I):
            raise ValueError("leave the words label, letters, numbers, caption, writing and diagram out of the prompt entirely, even to forbid them: a painter who reads them paints them, and the negative prompt already forbids text")
        if len(v["parts"]) < 2:
            raise ValueError("name every part the script needs, at least two")
        for p in v["parts"]:
            p["name"] = str(p["name"]).strip().lower()
            if p["where"] not in places:
                raise ValueError(f"where is one of {places}")
            p["shots"] = [int(s) for s in llm.many(p.get("shots"))]
            if not any(w in text.lower() for w in re.findall(r"[a-z]{4,}", p["name"]) or re.findall(r"[a-z0-9]+", p["name"])):
                raise ValueError(f"the part '{p['name']}' is not in the prompt")
        at = [places.index(p["where"]) for p in v["parts"]]
        if at != sorted(at):
            raise ValueError("list the parts from top to bottom, as they stand in the picture")
        v["prompt"] = text
    props = "\n".join(f"- {p['name']}: {p.get('what') or ''} Parts: {p.get('parts') or ''}" for p in plan.get("props", []))
    v = ask_json("world-prompt", f"""You paint the one picture a whole Short is filmed in. A camera pushes, tilts and trucks through this single tall picture for {clock[-1]['start'] + clock[-1]['dur']:.0f} seconds, and it is split by depth into layers, so near things slide against far ones. Nothing else is ever drawn: every part the narration speaks of must be in this picture, large enough to fill the screen when the camera comes close.

THE SCRIPT, one shot per line, with the picture its writer imagined:
{chr(10).join(f"{i}. \"{s['say']}\"{chr(10)}   writer's picture: {s.get('show', '')}" for i, s in enumerate(shots, 1))}

WHAT IS TRUE (the picture may not contradict it, and shows nothing that is not here or in the script):
{chr(10).join(f"- {f['fact']}" for f in facts)}

THE DIRECTOR'S NOTES
- the objects: {props or "- see the script"}
- what needs what: {plan.get('needs', '')}
- what the invisible thing looks like: {plan.get('look_of_the_invisible', 'none')}

How to paint it:
- One tall picture, 9 to 16, a cutaway of the object with its working parts open to view, the parts laid out from top to bottom in the order the story visits them, so the camera mostly travels one way through it.
- Exploded layers seen at a three-quarter angle, each part apart from its neighbour by a small gap so it reads alone. The part where the thing happens is the largest and sits near the middle.
- Every part stands where it really is and touches what it really touches. Invent no part.
- The invisible thing (charge, heat, light, pressure) is painted as one glow in one colour, where it really is.
- A hand or a finger only if the script has one. Never a face.
- No words, letters, numbers, labels, arrows or diagrams in the picture: the tags are put on it later, exactly.
- Do not describe a style. This is added to every prompt of the channel: "{style.get('prompt_suffix', '')}"

A prompt that painted a good world, for its subject only:
{EXAMPLE}

JSON: {{"prompt": "the picture, 60 to 200 words, plain English, what is where", "parts": [{{"name": "electrode grid", "where": "top|upper|middle|lower|bottom", "shots": [1, 3]}}]}}
"parts" lists every part the script needs, from the top of the picture to the bottom, with the shots that speak of it.""",
                 check, temperature=0.5, effort="low", max_tokens=8000)
    v["prompt"] = v["prompt"].rstrip(". ") + ". " + style.get("prompt_suffix", "")  # added here, so every world of the style looks alike
    v["negative"] = style.get("negative", "")
    log(f"the world: {', '.join(p['name'] for p in v['parts'])}")
    return v


def image(folder, painting, log):
    """Paints world.png with backends.image (a command in which {prompt}, {negative}, {out}, {seed}, {width} and {height} are filled in;
    the older art.world_cmd still works). A picture that misses a part the script needs is painted again with the next seed, and the one that misses least is kept."""
    painter = backends.image()
    if painter.use == "none":
        raise Elsewhere("no painter for the world picture here (the painter runs on the Mac or the rig): set backends.image in the settings (docs/BACKENDS.md), then ./sf resume this film")
    out = folder / "world/world.png"
    out.parent.mkdir(exist_ok=True)
    seed = int(conf("world_seed") or int(hashlib.sha1(folder.name.encode()).hexdigest()[:6], 16))
    best = None
    for n in range(max(1, int(conf("world_tries", 2)))):
        part = out.with_name(f"world-{seed + n}.png")
        painter.paint(painting["prompt"], painting["negative"], str(part), str(seed + n), "1152", "2048", timeout=conf("world_timeout"))
        if not part.exists():
            raise RuntimeError(f"the image backend wrote no picture at {part}")
        picture = Image.open(part).convert("RGB")
        if not 1.6 <= picture.height / picture.width <= 1.9 or np.asarray(picture.convert("L")).std() < 8:
            log(f"seed {seed + n} painted no usable tall picture")
            continue
        missing = absent(part, painting["parts"])
        log(f"seed {seed + n}: " + (f"missing {', '.join(missing)}" if missing else "every part is there"))
        if best is None or len(missing) < len(best[1]):
            best = (part, missing, seed + n)
        if not missing:
            break
    if best is None:
        raise RuntimeError("the image backend painted nothing usable")
    shutil.copyfile(best[0], out)
    return dict(image="world/world.png", seed=best[2], size=list(Image.open(out).size), missing=best[1])


def absent(path, parts):
    """The parts a stranger cannot find in the picture."""
    small = path.with_suffix(".look.jpg")
    Image.open(path).convert("RGB").resize((576, 1024), Image.LANCZOS).save(small, quality=88)

    def check(v):
        v["parts"] = llm.many(v["parts"])
        if [str(p["name"]).lower() for p in v["parts"]] != [p["name"] for p in parts]:
            raise ValueError(f"one row for each of {[p['name'] for p in parts]}, in that order")
        [p["seen"] for p in v["parts"]]
    v = ask_json("world-look", f"""This picture was painted for an explainer film. Find each of these parts in it, without guessing:
{chr(10).join(f"- {p['name']}" for p in parts)}
"seen" is true when a stranger who is told the name points at it at once, false when it is missing or cannot be told apart.
JSON: {{"parts": [{{"name": "{parts[0]['name']}", "seen": true}}]}}""", check, images=[small], temperature=0, effort="none", max_tokens=3000)
    return [p["name"] for p in v["parts"] if str(p["seen"]).lower() in ("false", "no")]


def layers(folder, style, log):
    """The picture split by depth into bands, far to near, by the kit's build_layers.py."""
    out = folder / "world/layers"
    n = int((style.get("world") or {}).get("layers", 6))
    try:
        backends.depth().layers(folder / "world/world.png", out, n, conf("layers_device", "auto"),
                                bool(conf("layers_sign_check")))  # that check knows only the pilot's hand in the top right
    except backends.Unavailable as e:
        raise Elsewhere(str(e)) from None
    info = load(out / "layers.json")
    if not info:
        raise RuntimeError(f"build_layers.py wrote no layers.json in {out}")
    rows = []
    for i, r in enumerate(info["layers"]):
        file = out / Path(r.get("file") or r.get("src") or r.get("path") or f"layer_{i}.png").name
        if not file.exists():
            raise RuntimeError(f"build_layers.py lists {file.name}, which is not there")
        rows.append(dict(id=f"L{i}", depth=round(float(r.get("center", r.get("depth", i / max(1, len(info["layers"]) - 1)))), 4), file=file.name))
    log(f"{len(rows)} layers, far to near")
    return dict(size=list(size(folder)), layers=rows)


def which(folder, layout):
    """For every pixel, the layer that owns it, read from the layers' own alpha. Quarter size."""
    w, h = layout["size"]
    alpha = [np.asarray(Image.open(folder / "world/layers" / L["file"]).convert("RGBA").resize((w // 4, h // 4)))[:, :, 3] for L in layout["layers"]]
    return np.argmax(np.stack(alpha), axis=0)


def maps(folder, layout):
    """Two pictures for the director: the world with a grid in picture pixels, and the same grid over which layer owns what."""
    w, h = layout["size"]
    font = ImageFont.load_default(28)
    owner = which(folder, layout)
    colors = [(70, 90, 255), (40, 200, 220), (60, 210, 90), (240, 220, 60), (255, 140, 40), (240, 60, 60), (220, 80, 220), (250, 250, 250)]
    tint = np.array([colors[i % len(colors)] for i in range(len(layout["layers"]))], np.uint8)[owner]
    world = Image.open(folder / "world/world.png").convert("RGB")
    layered = Image.blend(world.resize(tint.shape[1::-1]), Image.fromarray(tint), 0.55).resize((w, h))
    files = []
    for name, picture in (("grid", world.copy()), ("layers", layered)):
        draw = ImageDraw.Draw(picture)
        for x in range(0, w, 128):
            draw.line([(x, 0), (x, h)], fill=(255, 255, 255), width=1)
            draw.text((x + 4, 4), str(x), fill=(255, 255, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        for y in range(0, h, 128):
            draw.line([(0, y), (w, y)], fill=(255, 255, 255), width=1)
            draw.text((4, y + 4), str(y), fill=(255, 255, 0), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        if name == "layers":
            for i, L in enumerate(layout["layers"]):
                draw.rectangle([w - 260, 40 + 50 * i, w - 220, 76 + 50 * i], fill=colors[i % len(colors)])
                draw.text((w - 210, 40 + 50 * i), f"{L['id']} {'far' if i == 0 else 'near' if i == len(layout['layers']) - 1 else ''}", fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
        path = folder / f"world/{name}.jpg"
        picture.resize((w // 2, h // 2), Image.LANCZOS).save(path, quality=88)
        files.append(path)
    return files


# ---------------------------------------------------------------- the camera

def xform(pose, depth, w, h):
    """The kit's camera (src/world/camera.ts, depth parallax): where a layer's pixel lands on the screen."""
    k = 0.45 + 0.85 * depth
    s = H / h * 1.03 * pose["z"] * pose["z"] ** (0.1 * (k - 0.8))
    one = H / h * 1.03 * pose["z"]
    half_w, half_h = W / 2 / one, H / 2 / one
    cx = w / 2 if half_w * 2 >= w else min(max(pose["cx"], half_w), w - half_w)
    cy = h / 2 if half_h * 2 >= h else min(max(pose["cy"], half_h), h - half_h)
    lx = w / 2 + (cx - w / 2) * k + pose.get("px", 0) * k
    ly = h / 2 + (cy - h / 2) * k + pose.get("py", 0) * k
    return lambda x, y: (x * s + W / 2 - lx * s, y * s + H / 2 - ly * s)


def cam_keys(shot, dur=1.0):
    """A shot's camera as [(t in seconds, pose)], from any of its forms: the kit's camera.keys, camera.from/to, or the director's own keys or from/to."""
    cam = shot.get("camera") or shot
    if cam.get("keys"):
        return [(float(k["t"]), k) for k in sorted(cam["keys"], key=lambda k: float(k["t"]))]
    return [(0.0, cam["from"]), (float(dur), cam["to"])]


def pose_at(shot, u, dur=1.0):
    """The camera at fraction u of the shot, eased between its beats as the kit eases them (sine)."""
    keys, t = cam_keys(shot, dur), min(1, max(0, u)) * dur
    if t <= keys[0][0]:
        return {k: keys[0][1][k] for k in ("cx", "cy", "z")}
    for (t0, a), (t1, b) in zip(keys, keys[1:]):
        if t <= t1:
            ease = 0.5 - 0.5 * math.cos(math.pi * ((t - t0) / (t1 - t0) if t1 > t0 else 1))
            return dict(cx=a["cx"] + (b["cx"] - a["cx"]) * ease, cy=a["cy"] + (b["cy"] - a["cy"]) * ease,
                        z=math.exp(math.log(a["z"]) + (math.log(b["z"]) - math.log(a["z"])) * ease))
    return {k: keys[-1][1][k] for k in ("cx", "cy", "z")}


def beats(s, c, grammar, every, i, w, h):
    """The director's camera for one shot as timed keys. "beats" is a list of 2 to 4 poses: the first where the shot starts, each next one with
    the "word" (or "end") on which the camera arrives there. The older "from" and "to" is one move over the whole shot and still reads."""
    def pose(p, where):
        q = {k: float(p[k]) for k in ("cx", "cy", "z")}
        if not (0 <= q["cx"] <= w and 0 <= q["cy"] <= h and ZOOM[0] <= q["z"] <= ZOOM[1]):
            raise ValueError(f"shot {i} {where}: cx 0 to {w}, cy 0 to {h}, z {ZOOM[0]} to {ZOOM[1]}; got {q}")
        return q
    dur, words = c["dur"], c["words"]
    raw = s.get("beats") or s.get("keys")
    if not raw:
        keys = [dict(pose(s["from"], "from"), t=0.0), dict(pose(s["to"], "to"), t=round(dur, 3))]
    else:
        raw = llm.many(raw)
        if not 2 <= len(raw) <= 4:
            raise ValueError(f"shot {i}: beats are 2 to 4 camera poses (1 to 3 moves); got {len(raw)}")
        keys = [dict(pose(raw[0], "beat 1"), t=0.0)]
        for j, b in enumerate(raw[1:], 2):
            at = b.get("word", b.get("at", "end"))
            if str(at).lower() == "end":
                t = dur
            else:
                try:
                    t = words[int(at)]["start"]
                except (ValueError, TypeError, IndexError):
                    raise ValueError(f"shot {i} beat {j}: word is a number from 0 to {len(words) - 1}, or \"end\"")
            keys.append(dict(pose(b, f"beat {j}"), t=round(t, 3)))
    moves = list(zip(keys, keys[1:]))
    kinds = s.get("move")
    kinds = llm.many(kinds) if isinstance(kinds, list) else [kinds] * len(moves)
    if len(kinds) != len(moves) or any(k not in grammar for k in kinds):
        raise ValueError(f"shot {i}: move is one of {grammar}" + (f", or a list of {len(moves)} of them, one per move" if len(moves) > 1 else ""))
    lo, hi = every or (0, 0)
    span = max(1.0, 0.6 * lo)
    for j, (a, b) in enumerate(moves, 1):
        if b["t"] - a["t"] < span:
            raise ValueError(f"shot {i}: move {j} lasts {b['t'] - a['t']:.1f} s; each move needs at least {span:.1f} s, so put its beat on a later word")
        if len(moves) > 1 and abs(b["cx"] - a["cx"]) < 24 and abs(b["cy"] - a["cy"]) < 24 and max(a["z"], b["z"]) / min(a["z"], b["z"]) < 1.06:
            raise ValueError(f"shot {i}: move {j} hardly moves; each beat goes somewhere new (24 px or 6% zoom at least)")
    if every:
        if dur - keys[-1]["t"] > hi:
            raise ValueError(f"shot {i}: the camera stops {dur - keys[-1]['t']:.1f} s before the shot ends; put the last beat later")
        most = min(3, max(1, int(dur // lo)))
        need = min(most, max(1, math.ceil((dur - 1) / hi)))
        if not need <= len(moves) <= most:
            raise ValueError(f"shot {i} lasts {dur:.1f} s: give it {need if need == most else f'{need} to {most}'} camera move{'s' * (most > 1)}, a new beat every {lo:g} to {hi:g} s; it has {len(moves)}")
    s["move"] = kinds[0] if len(kinds) == 1 else kinds
    s["keys"], s["from"], s["to"] = keys, {k: keys[0][k] for k in ("cx", "cy", "z")}, {k: keys[-1][k] for k in ("cx", "cy", "z")}
    s.pop("beats", None)


def direct(folder, painting, layout, script, facts, clock, style, log):
    """The world plan: per shot a camera move through the picture, tags on real parts, and effects, each on the word that speaks of it.
    The kit's world.json format without durations, words or sound, which episode_to_world.py adds from the clock."""
    w, h = layout["size"]
    depth = dict(zip([L["id"] for L in layout["layers"]], spread([L["depth"] for L in layout["layers"]], style)))  # as the kit will film them
    owner = which(folder, layout)
    grammar = (style.get("motion") or {}).get("grammar") or ["push", "tilt", "truck"]
    every = (style.get("motion") or {}).get("beat_every")  # [shortest, longest] seconds between camera beats; unset: one move per shot is enough

    def check(v):
        anchors = {re.sub(r"[^a-z0-9_]+", "_", str(n).lower()).strip("_"): a for n, a in (v["anchors"].items() if isinstance(v["anchors"], dict) else ((a["name"], a) for a in v["anchors"]))}
        for n, a in anchors.items():
            a["x"], a["y"] = round(float(a["x"]), 1), round(float(a["y"]), 1)
            if not (0 <= a["x"] <= w and 0 <= a["y"] <= h):
                raise ValueError(f"anchor {n} at ({a['x']}, {a['y']}) lies outside the {w}x{h} picture")
            a["layer"] = layout["layers"][int(owner[min(int(a["y"]) // 4, owner.shape[0] - 1), min(int(a["x"]) // 4, owner.shape[1] - 1)])]["id"]  # the layer that owns that pixel
            a["part"] = str(a.get("part") or n)
        v["anchors"] = anchors
        v["shots"] = llm.many(v["shots"])
        if len(v["shots"]) != len(clock):
            raise ValueError(f"exactly {len(clock)} shots, one per line of the script")
        before = None
        for i, (s, c) in enumerate(zip(v["shots"], clock), 1):
            s["transition"] = str(s.get("transition") or "move").lower()
            if s["transition"] not in ("cut", "move", "whip"):
                raise ValueError(f"shot {i}: transition is cut, move or whip")
            if i == 1 and s["transition"] != "cut":
                raise ValueError("the first shot arrives with a cut")
            beats(s, c, grammar, every, i, w, h)
            if s["transition"] == "whip" and before and not (abs(s["from"]["cy"] - before["cy"]) > h / 4 or abs(s["from"]["cx"] - before["cx"]) > w / 3
                                                            or max(s["from"]["z"], before["z"]) / min(s["from"]["z"], before["z"]) > 1.8):
                raise ValueError(f"shot {i}: a whip is for a big jump across the picture; for this short one use move")
            before = s["to"]
            words = c["words"]
            s["callouts"], s["fx"] = llm.many(s.get("callouts")), llm.many(s.get("fx"))
            if len(s["callouts"]) > 3 or len(s["fx"]) > 3:
                raise ValueError(f"shot {i}: at most 3 callouts and 3 effects")
            for t in s["callouts"] + s["fx"]:
                t["word"] = int(t["word"])
                if not 0 <= t["word"] < len(words):
                    raise ValueError(f"shot {i}: word is a number from 0 to {len(words) - 1}")
                for a in [t.get("anchor")] * ("anchor" in t) + llm.many(t.get("path")):
                    if a not in anchors:
                        raise ValueError(f"shot {i}: no anchor called {a}; the anchors are {list(anchors)}")
            for t in s["callouts"]:
                t["text"] = re.sub(r"\s+", " ", str(t["text"])).strip().upper()
                if not 0 < len(t["text"]) <= TAG:
                    raise ValueError(f"shot {i}: the tag '{t['text']}' has {len(t['text'])} characters; at most {TAG}")
                a = anchors[t["anchor"]]
                x, y = xform(pose_at(s, words[t["word"]]["start"] / c["dur"], c["dur"]), depth[a["layer"]], w, h)(a["x"], a["y"])
                if not (SAFE[0] <= x <= SAFE[2] and SAFE[1] <= y <= SAFE[3]):
                    raise ValueError(f"shot {i}: when '{t['text']}' appears its part is at screen ({x:.0f}, {y:.0f}), out of the picture or under the captions; move the camera or the word")
            for f in s["fx"]:
                if f["type"] not in EFFECTS:
                    raise ValueError(f"shot {i}: effects are {EFFECTS}")
                if f["type"] in ("trace", "flow") and len(llm.many(f.get("path"))) < 2:
                    raise ValueError(f"shot {i}: a {f['type']} runs along a path of at least two anchors")
                if f["type"] in ("glow", "pulse", "particles") and "anchor" not in f:
                    raise ValueError(f"shot {i}: a {f['type']} sits on an anchor")
                if f["type"] == "particles" and f.get("preset") not in PARTICLES:
                    raise ValueError(f"shot {i}: particles are {PARTICLES}")
    lines = "\n".join(f"{i}. ({c['dur']:.1f} s) \"{s['say']}\"\n   words: " + " ".join(f"{k}:{x['text']}" for k, x in enumerate(c["words"]))
                      for i, (s, c) in enumerate(zip(script["shots"], clock), 1))
    parts = "\n".join(f"- {p['name']} ({p['where']}), spoken of in shots {p['shots']}" for p in painting["parts"])
    beat_rule = (f"A new beat every {every[0]:g} to {every[1]:g} seconds: a 3 s shot makes one move, a 6 s shot two or three, each to a different framing. "
                 if every else "One slow move per shot is enough; a long shot may make two or three. ")
    task = f"""You direct the camera of an explainer Short that is filmed inside ONE painted picture, {w} by {h} pixels, tall. The FIRST image is that picture with a grid in its own pixels. The SECOND is the same grid over the depth layers: each colour is one layer, L0 the farthest, {layout['layers'][-1]['id']} the nearest. The camera never leaves the picture; near layers slide against far ones as it moves.

THE SCRIPT, one shot per line, with its length and its words numbered from 0:
{lines}

WHAT IS TRUE (tags and effects may show nothing else):
{chr(10).join(f"- {f['fact']}" for f in facts)}

THE PARTS THE PAINTER WAS ASKED FOR (find them in the picture; a part you cannot see does not exist):
{parts}

Write:
"anchors": the points the film needs, each on a part you SEE in the picture, read off the grid: {{"name": {{"x": 0, "y": 0, "part": "what is at that pixel"}}}}.
"shots": one per line of the script, in order. Each:
- "beats": the camera's poses through the shot, 2 to 4 of them, so the shot makes 1 to 3 moves. A pose is "cx", "cy" (the picture pixel in the middle of the screen) and "z" (the zoom: {ZOOM[0]} shows the whole height of the picture, 2 shows half of it, at most {ZOOM[1]}). The first pose is where the shot starts. Every later pose has "word": the number of the word on which the camera arrives there, or "end" for the end of the shot.
- "move": for each move, in order, one of {" | ".join(grammar)}: a list, or one word when the shot makes one move. push goes closer or farther (z changes), tilt travels up or down (cy changes), truck travels sideways (cx changes).
- "transition": how the shot arrives. The first shot is "cut". Then "move" almost always: the camera glides on from where it was. "whip" only for a big jump to a far part of the picture. "cut" again only for a hard change of subject.
- "callouts": 0 to 3 tags, each {{"anchor": "...", "text": "SHORT UPPERCASE NAME, at most {TAG} characters", "word": the number of the word that names that part, or the one just after it}}. A tag names a part the line speaks of, in the line's own words or the plain name of the part. Never a claim the line does not make.
- "fx": 0 to 3 effects, each with "type" and "word": "glow" or "pulse" on an "anchor" where something happens, "trace" or "flow" along a "path" of two to five anchors that the thing really travels, "particles" on an "anchor" with "preset": {" | ".join(PARTICLES)}. An effect shows only what the line says happens, where the facts say it happens.

How to film it:
- The first shot is close on the part the first line is about, already moving in; within the next shots the camera shows what it belongs to.
- Every shot moves: a still camera is a photograph. {beat_rule}Each beat lands on the word it is about: push in as the line names a part, tilt on to the next part as the line turns to it, pull back on the payoff. The next shot starts near where this one ended.
- When a tag appears, its part is on the screen, not in the bottom fifth where the captions are.
- The last shot pulls back so the whole world is seen, with what the film explained now visible in it.

JSON: {{"anchors": {{"glass": {{"x": 520, "y": 640, "part": "the cover glass where the finger presses"}}}}, "shots": [{{"move": ["push", "tilt"], "beats": [{{"cx": 576, "cy": 700, "z": 2.2}}, {{"cx": 560, "cy": 760, "z": 2.6, "word": 4}}, {{"cx": 560, "cy": 980, "z": 2.5, "word": "end"}}], "transition": "cut", "callouts": [{{"anchor": "glass", "text": "COVER GLASS", "word": 2}}], "fx": [{{"type": "glow", "anchor": "glass", "word": 5}}]}}]}}"""
    v = ask_json("world-direct", task, check, images=maps(folder, layout), temperature=0.4, effort="low", max_tokens=24000)

    def shows(s):
        tags = "; ".join(f"the tag \"{t['text']}\" points at {v['anchors'][t['anchor']]['part']}" for t in s["callouts"])
        fx = "; ".join(f"a {f['type']} " + (f"at {v['anchors'][f['anchor']]['part']}" if "anchor" in f else "from " + " to ".join(v["anchors"][a]["part"] for a in f["path"])) for f in s["fx"])
        return f"The camera {" then ".join(dict(push='pushes in or out', tilt='tilts up or down', truck='trucks sideways').get(m, 'moves') for m in llm.many(s['move']))} through the painted cutaway. " + (tags + ". " if tags else "") + (f"Effects: {fx}." if fx else "")
    for bad in story.inspect(dict(shots=[dict(say=w_["say"], show=shows(s)) for w_, s in zip(script["shots"], v["shots"])]), facts):
        i = int(bad["line"])
        log(f"the tags and effects of shot {i + 1} went beyond the facts ({str(bad.get('why'))[:100]}); they go")
        v["shots"][i].update(callouts=[], fx=[])
    return world_plan(folder, v, layout, script, clock, style)


def spread(depths, style):
    lo, hi = (style.get("world") or {}).get("depth_range") or SPREAD
    d0, d1 = min(depths), max(depths)
    return [round(lo + (d - d0) / ((d1 - d0) or 1) * (hi - lo), 4) for d in depths]


def key(folder):
    return "ep-" + re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")


def camera(s, c):
    """One move over the whole shot stays the kit's from/to, as before; beats become the kit's timed keys, each eased in and out."""
    keys = s.get("keys") or []
    if len(keys) <= 2 and (not keys or abs(keys[-1]["t"] - c["dur"]) < 1e-3):
        return {"from": s["from"], "to": s["to"], "shake": 0.3}
    return {"keys": [dict({k: b[k] for k in ("cx", "cy", "z")}, t=round(min(b["t"], c["dur"]), 3), ease="sine") for b in keys], "shake": 0.3}


def world_plan(folder, v, layout, script, clock, style):
    """The director's answer in the kit's own format: times in seconds of the shot, anchors on the layer that owns them."""
    palette = style.get("palette") or {}
    shots = []
    for i, (s, c) in enumerate(zip(v["shots"], clock), 1):
        at = lambda t: round(min(c["words"][t["word"]]["start"], c["dur"] - 0.4), 3)
        fx = []
        for f in s["fx"]:
            e = dict(type=f["type"], at=at(f))
            if "anchor" in f:
                e["anchor"] = f["anchor"]
            if f["type"] in ("trace", "flow"):
                e.update(path=list(f["path"]), layer=v["anchors"][f["path"][0]]["layer"])
            if f["type"] == "particles":
                e["preset"] = f["preset"]
            fx.append(e)
        shots.append(dict(id=f"shot{i}", beat=script["shots"][i - 1]["say"], _move=s["move"], transition=dict(type=s["transition"]),
                          camera=camera(s, c),
                          callouts=[dict(anchor=t["anchor"], text=t["text"], at=at(t)) for t in s["callouts"]], fx=fx))
    return dict(version=1, title=script.get("title", ""), fps=FPS, width=W, height=H,
                set=dict(width=layout["size"][0], height=layout["size"][1], background=palette.get("bg", "#04060e"), plate="world/world.png",  # the whole picture under the bands hides their seams
                         depthRange=list((style.get("world") or {}).get("depth_range") or SPREAD),
                         layers=[dict(id=L["id"], depth=L["depth"], src=f"world/{key(folder)}/{L['file']}") for L in layout["layers"]]),
                anchors={n: dict(x=a["x"], y=a["y"], layer=a["layer"], _part=a["part"]) for n, a in v["anchors"].items()}, shots=shots, style=dict(accent=palette.get("accent", "#ffd84d"), paper=palette.get("paper", "#f4f8ff")))


# ---------------------------------------------------------------- the film

@contextmanager
def staged(folder, world):
    """The kit reads pictures from its public/ folder, so the episode's layers stand there while it renders, and go again after."""
    made = []
    try:
        for L in world["set"]["layers"]:
            target = KIT / "public" / L["src"]
            mine = folder / "world/world.png" if L["id"] == "plate" else folder / "world/layers" / Path(L["src"]).name
            if mine.exists() and not target.exists():
                top = target.parent
                while not top.parent.exists():
                    top = top.parent
                if not top.exists():
                    made.append(top)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(mine, target)
                made.append(target)
        yield
    finally:
        for p in reversed(made):
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def assemble(folder, style):
    """The kit's episode_to_world.py fills in what the clock knows: shot lengths, words and the caption style.
    It is shown only the clock: the sound is the factory's (see silent), and whatever it would copy lands in a folder that is thrown away."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "episode").mkdir()
        shutil.copyfile(folder / "clock.json", Path(d) / "episode/clock.json")
        kit("episode_to_world.py", Path(d) / "episode", folder / "world-plan.json", Path(d) / "world.json", "--public", Path(d) / "public",
            "--style", ROOT / "styles" / f"{style['id']}.json", "--slug", key(folder), timeout=300)
        return json.loads((Path(d) / "world.json").read_text())


def cues(world):
    """The kit's sound cues (src/kit/Sfx.tsx collectCues), as events for the factory's mixer."""
    rank = dict(whip=5, whoosh=4, zap=3, pop=2, thud=2, riser=1, tick=1, hum=0)
    raw, start = [], 0.0
    auto = (world.get("audio") or {}).get("autoSfx") is not False
    for i, s in enumerate(world["shots"]):
        raw += [dict(t=start + c["at"], kind=c["kind"], gain=c.get("gain", 1), why="explicit") for c in s.get("sfx", [])]
        if auto:
            move = (s.get("transition") or {}).get("type") or ("cut" if i == 0 else "move")
            raw += [dict(t=start, kind="whoosh", gain=0.8, why="move")] * (i > 0 and move == "move") + [dict(t=start, kind="whip", gain=1, why="whip")] * (move == "whip")
            raw += [dict(t=start + c["at"], kind="pop", gain=0.7, why="callout") for c in s.get("callouts", [])]
            for f in s.get("fx", []):
                kind = dict(trace="zap", highlight="tick", glow="tick", pulse="thud").get(f["type"])
                raw += [dict(t=start + f["at"], kind=kind, gain=0.7 if kind != "tick" else 0.8, why=f["type"])] * bool(kind)
        start += s["duration"]
    raw.sort(key=lambda c: (c["t"], -rank[c["kind"]]))
    kept = []
    for c in raw:
        if kept and c["t"] - kept[-1]["t"] < 0.25:
            if c["why"] == "explicit" or rank[c["kind"]] > rank[kept[-1]["kind"]]:
                kept[-1] = c
            continue
        kept.append(c)
    return [dict(name=SOUND.get(c["kind"], c["kind"]), at=round(c["t"], 3), gain=c["gain"]) for c in kept]


def silent(world):
    """The same world without its own sound: the factory's mixer lays the voice, the bed and these cues under it, once."""
    return {**world, "audio": {"autoSfx": False}, "shots": [{k: x for k, x in s.items() if k != "sfx"} for s in world["shots"]]}


def shoot(folder, world, clock, style, log):
    """silent.mp4 and sfx.json, as package.build wants them from any film."""
    plain = save(folder / "world-silent.json", silent(world))
    seconds = sum(s["duration"] for s in plain["shots"])
    if abs(seconds - (clock[-1]["start"] + clock[-1]["dur"])) > 0.1:
        raise RuntimeError(f"the world lasts {seconds:.2f} s and the narration {clock[-1]['start'] + clock[-1]['dur']:.2f} s")
    part = folder / "silent.part.mp4"
    log("filming the world")
    with staged(folder, plain):
        lint = kit("check_world.py", folder / "world-silent.json", "--public", KIT / "public", timeout=120)
        for line in lint.stdout.splitlines():
            if line.startswith("WARN"):
                log(f"kit: {line[5:].strip()[:160]}")
        kit("render_world.py", folder / "world-silent.json", part, *browser(), "--concurrency", conf("world_workers", 4), timeout=int(conf("world_render_timeout", 3600)))
    probe = json.loads(voice.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "json", part]).stdout)["streams"][0]
    if (probe["width"], probe["height"]) != (W, H) or abs(float(probe["duration"]) - seconds) > 0.15:
        raise RuntimeError(f"the kit rendered {probe['width']}x{probe['height']}, {float(probe['duration']):.2f} s; wanted {W}x{H}, {seconds:.2f} s")
    part.replace(folder / "silent.mp4")
    save(folder / "sfx.json", cues(world))
    return dict(renderer="WorldFilm", style=style.get("id"), video="silent.mp4", world="world.json",
                scenes=[dict(start=c["start"], dur=c["dur"]) for c in clock], captions=voice.captions(clock))


def make(topic, script, facts, clock, plan, style, folder, step, log):
    """Picture, layers, camera plan, world.json and the silent film, each kept on disk so a killed run picks up where it stopped."""
    painting = step(folder / "world-prompt.json", lambda: prompt(plan, script, facts, clock, style, log))
    step(folder / "world-image.json", lambda: image(folder, painting, log))
    layout = step(folder / "world-layers.json", lambda: layers(folder, style, log))
    step(folder / "world-plan.json", lambda: direct(folder, painting, layout, script, facts, clock, style, log))
    world = step(folder / "world.json", lambda: assemble(folder, style))
    return step(folder / "world-film.json", lambda: shoot(folder, world, clock, style, log))


# ---------------------------------------------------------------- for the reviewers and the package

def frames(folder):
    """A camera for the viewers: photographs of the rendered film at the times they ask for."""
    def take(film, times, out, width=1080, **_):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        files = []
        for i, t in enumerate(times):
            path = out / f"{i:05d}.jpg"
            voice.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", folder / film["video"], "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", 3, path])
            files += [path] * path.exists()
        return files, dict(problems=[] if len(files) == len(times) else [f"{len(times) - len(files)} frames could not be read"])
    return take


def still(folder, world, frame, out):
    """One frame of the world through the kit, without captions."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(dict(world={**silent(world), "words": []}, debug=False), f)
    try:
        flags = [f"--browser-executable={conf('world_browser')}", "--gl=swiftshader"] if conf("world_browser") else []
        voice.run(["npx", "remotion", "still", "src/index.ts", "WorldScene", out, f"--props={f.name}", f"--frame={frame}", *flags], cwd=KIT, timeout=600)
    finally:
        Path(f.name).unlink(missing_ok=True)


def cover(folder, film, words, at, log=print):
    """The cover: the world at that moment, the cover words large on it. [] when it cannot be made; the film is complete without it."""
    out = folder / "cover/world-cover.png"
    out.parent.mkdir(exist_ok=True)
    try:
        world = load(folder / film["world"])
        with staged(folder, world):
            still(folder, world, min(round(at * FPS), round(sum(s["duration"] for s in world["shots"]) * FPS) - 1), out)
        picture = Image.open(out).convert("RGB")
        if words:
            draw = ImageDraw.Draw(picture)
            text = str(words).upper()
            lines, size_ = [], 150
            while size_ > 60:
                font = face(size_)
                lines = wrap(draw, text, font, W - 140)
                if len(lines) <= 3:
                    break
                size_ -= 10
            y = 260
            for line in lines:
                box = draw.textbbox((0, 0), line, font=font, stroke_width=8)
                draw.text(((W - (box[2] - box[0])) / 2, y), line, font=font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
                y += box[3] - box[1] + 24
        picture.save(out)
        return [out]
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        log(f"no cover from the kit: {type(e).__name__}: {str(e)[:200]}")
        return []


def face(size_):
    for path in (conf("world_font"), "/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if path and Path(path).exists():
            return ImageFont.truetype(path, size_)
    return ImageFont.load_default(size_)


def wrap(draw, text, font, width):
    lines = []
    for word in text.split():
        if lines and draw.textlength(lines[-1] + " " + word, font=font) <= width:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines
