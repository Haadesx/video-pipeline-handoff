#!/usr/bin/env python3
"""Episode folder + world plan -> world.json (deterministic, no model calls).

The world plan is a kit World (src/world/types.ts) whose shots carry camera,
callouts, fx, anchors and layers but NO durations, words or audio. Shot i maps
to clock scene i. This fills:
  - shot.duration        <- clock[i].dur
  - world.words          <- clock word starts made global; end = next word start,
                            or the scene's end_of_speech for its last word, capped at MAX_WORD s
  - audio.narration      <- narration.wav copied to public/episodes/<slug>/narration.wav
  - shot.sfx             <- sfx.json cues (global s) moved into their shot, names mapped
                            to kit SfxKinds; unknown names are dropped and listed
  - captions             <- style file (caption_bottom_px, accent, keyword-bold emphasis); with
                            `--captions chunk` (or style type.caption_mode "chunk") the captions are
                            2-4 word chunks with one keyword per sentence in the accent colour, ~70 %
                            down the frame (see caption_chunks / pick_keywords below)

Plan conveniences, all resolved here so the renderer sees plain numbers:
  - a shot's camera is from/to (one move) or keys: timed poses, so a 6 s shot can make
    2-3 moves (a beat every 2-4 s); keys must run forward inside the shot
  - any `at` / `out` / camera key `t` may be "w:<word>" (first spoken word in the
    shot that matches, case and punctuation ignored), "w:<word>#2" (2nd match),
    with an optional "+0.2" / "-0.1" offset, or "end" (= shot duration)
  - anchor layer "auto" picks the depth band containing the anchor pixel, from the
    plan's set.layersJson (a layers.json written by tools/build_layers.py)
  - set.depthRange [lo, hi] linearly squeezes the layer depths into that range.
    Depth bands cut from ONE image have no hidden pixels behind them, so the full
    0..1 spread tears (gaps and doubled edges) once z > ~1.5; a span of ~0.1 keeps
    misregistration under ~10 px at z 2.5 while still giving some parallax
  - set.plate: path (relative to the plan file) of the full, opaque source image. It
    is copied to public/episodes/<slug>/plate.png and put under the bands as layer
    "plate" at the furthest depth. Feathered bands composited with "over" only reach
    1 - a + a^2 of full opacity at their seams (75 % at a = 0.5), which shows the
    background through as dark contour lines; an opaque plate underneath hides that
  - keys starting with "_" are notes and are dropped

usage: python3 tools/episode_to_world.py EPISODE_DIR WORLD_PLAN.json OUT_WORLD.json
           [--style ../styles/cutaway-2.5d.json] [--public public/] [--slug NAME] [--captions line|chunk]
"""
import json, os, re, shutil, sys

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAX_WORD = 1.2  # s; a word never holds longer than this (pauses stay blank-free via Captions' hold rule)

# his factory's sfx names -> kit SfxKinds (public/sfx/*.wav)
SFX_MAP = {
    "whoosh": "whoosh", "swoosh": "whoosh", "swish": "whoosh", "woosh": "whoosh", "transition": "whoosh",
    "whip": "whip", "whippan": "whip",
    "pop": "pop", "chime": "pop", "ding": "pop", "bell": "pop", "blip": "pop", "bubble": "pop",
    "tick": "tick", "click": "tick", "tap": "tick", "beep": "tick",
    "zap": "zap", "spark": "zap", "electric": "zap", "buzz": "zap", "glitch": "zap",
    "hum": "hum", "drone": "hum",
    "riser": "riser", "rise": "riser", "swell": "riser",
    "thud": "thud", "boom": "thud", "hit": "thud", "impact": "thud", "bass": "thud",
}


def arg(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def norm(s):
    return re.sub(r"[^\w']", "", s).lower()


def load_clock(ep):
    c = json.load(open(os.path.join(ep, "clock.json")))
    scenes = c["scenes"] if isinstance(c, dict) else c
    # word starts may be scene-local or global: local if, in any scene that starts
    # after its first word could, the first word sits before the scene start
    later = [s for s in scenes if s["start"] > 0.5 and s["words"]]
    local = any(s["words"][0]["start"] < s["start"] - 1e-3 for s in later) if later else True
    return scenes, local


def build_words(scenes, local):
    words, per_shot = [], []
    for s in scenes:
        off = s["start"] if local else 0.0
        eos = s["start"] + s.get("end_of_speech", s["dur"])
        send = s["start"] + s["dur"]
        ws = s["words"]
        mine = []
        for j, w in enumerate(ws):
            st = round(w["start"] + off, 3)
            nxt = ws[j + 1]["start"] + off if j + 1 < len(ws) else min(eos, send)
            end = round(min(nxt, st + MAX_WORD, send), 3)
            if end <= st:
                end = round(st + 0.05, 3)
            mine.append({"text": w["text"], "start": st, "end": end})
        words += mine
        per_shot.append(mine)
    return words, per_shot


def resolve_time(v, shot_start, shot_words, dur, where):
    if isinstance(v, (int, float)):
        return float(v)
    if v == "end":
        return dur
    m = re.fullmatch(r"w:(.+?)(?:#(\d+))?([+-]\d*\.?\d+)?", str(v).strip())
    if not m:
        raise SystemExit(f"{where}: can't read time {v!r}")
    target, nth, offs = norm(m.group(1)), int(m.group(2) or 1), float(m.group(3) or 0)
    hits = [w for w in shot_words if norm(w["text"]) == target]
    if len(hits) < nth:
        raise SystemExit(f"{where}: word {m.group(1)!r} #{nth} not spoken in this shot ({' '.join(w['text'] for w in shot_words)})")
    return round(max(0.0, min(dur - 0.05, hits[nth - 1]["start"] - shot_start + offs)), 3)


def strip_notes(o):
    if isinstance(o, dict):
        return {k: strip_notes(v) for k, v in o.items() if not k.startswith("_")}
    if isinstance(o, list):
        return [strip_notes(x) for x in o]
    return o


def auto_layers(world, pub):
    lj = world["set"].get("layersJson")
    autos = [k for k, a in world["anchors"].items() if a.get("layer") == "auto"]
    if not autos:
        return
    if not lj:
        raise SystemExit("anchors use layer 'auto' but set.layersJson is missing")
    from PIL import Image
    meta = json.load(open(os.path.join(pub, lj)))
    dep = Image.open(os.path.join(pub, meta["depth"])).convert("L")
    sx, sy = dep.size[0] / world["set"]["width"], dep.size[1] / world["set"]["height"]
    by_file = {L.get("src"): L["id"] for L in world["set"]["layers"]}
    for k in autos:
        a = world["anchors"][k]
        x = min(dep.size[0] - 1, max(0, int(a["x"] * sx)))
        y = min(dep.size[1] - 1, max(0, int(a["y"] * sy)))
        # median of a small patch so an anchor on an edge doesn't flip bands
        px = [dep.getpixel((min(dep.size[0] - 1, max(0, x + dx)), min(dep.size[1] - 1, max(0, y + dy)))) for dx in (-6, 0, 6) for dy in (-6, 0, 6)]
        d = sorted(px)[len(px) // 2] / 255.0
        band = next((L for L in meta["layers"] if L["lo"] <= d <= L["hi"]), meta["layers"][-1] if d > 0.5 else meta["layers"][0])
        lid = by_file.get(band["file"])
        if not lid:
            raise SystemExit(f"anchor {k}: band file {band['file']} is not one of set.layers")
        a["layer"] = lid
    world["set"].pop("layersJson", None)


# ---------------------------------------------------------------- caption chunks
# The references (Battle Physics, NoMargin) show 2-4 words at a time, bold white with a dark outline, one keyword
# of the sentence in yellow, about 70 % down the frame. These rules are ours, tuned to those reels.
CHUNK_MIN_S = 0.35  # a chunk shorter than this cannot be read; it joins a neighbour
CHUNK_MAX_WORDS = 4
STOP = set("""a an the and or but so if as at by for from in into of off on onto out over to up with without
is are was were be been being am do does did done has have had having can can't could will would shall should may might must
i you he she it we they me him her us them my your his its our their this that these those there here then than
what which who whom whose when where why how not no nor too very just only also even still yet ever again
it's that's there's here's you're they're we're i'm don't doesn't didn't won't isn't aren't wasn't weren't
some any all each every both either neither one more most much many such own same other""".split())


WEAK = set("a an the of to in on at for with from by into onto and or but so as that your my his her its our their this these is are was were be can will it's".split())


def split_clause(texts, max_words=CHUNK_MAX_WORDS):
    """Cut a clause into groups of 2-4 words where a speaker would: never after "a", "the", "of", "and" and the like,
    best in threes, a lone word only when the clause is one word. Returns group sizes."""
    n = len(texts)
    if n <= max_words:
        return [n]
    size_cost = {1: 10.0, 2: 1.0, 3: 0.0, 4: 0.6}
    best = [0.0] + [float("inf")] * n
    back = [0] * (n + 1)
    for j in range(1, n + 1):
        for k in range(1, max_words + 1):
            i = j - k
            if i < 0:
                break
            group = texts[i:j]
            cost = best[i] + size_cost[k] + (3.0 if j < n and _bare(group[-1]) in WEAK else 0.0) + (2.0 if len(" ".join(group)) > 22 else 0.0)
            if cost < best[j]:
                best[j], back[j] = cost, i
    sizes, j = [], n
    while j > 0:
        sizes.append(j - back[j])
        j = back[j]
    return sizes[::-1]


def _bare(text):
    return re.sub(r"[^\w'-]", "", text).strip("'-").lower()


def pick_keywords(words, prefer=(), tags=()):
    """One keyword per sentence: the index (into `words`) of its most important word. A word in `prefer` (the plan's
    keywords) wins, then the longest content word (adverbs in -ly count less; a word of a callout tag counts a little more).
    Returns a set of indices."""
    prefer = {_bare(w) for w in prefer}
    tags = {_bare(t) for t in tags}
    picked, sentence = set(), []
    for i, w in enumerate(words):
        sentence.append(i)
        if re.search(r"[.!?]['\")]*$", w["text"]) or i == len(words) - 1:
            best, score = None, -1e9
            for j in sentence:
                b = _bare(words[j]["text"])
                if not b or b in STOP or len(b) < 3:
                    continue
                sc = len(b) - (3 if b.endswith("ly") else 0) + (100 if b in prefer else 0) + (4 if b in tags else 0)
                if sc > score:
                    best, score = j, sc
            if best is not None:
                picked.add(best)
            sentence = []
    return picked


def caption_chunks(words, keywords=frozenset(), min_s=CHUNK_MIN_S, max_words=CHUNK_MAX_WORDS):
    """Words (global start/end) -> [{start, end, words: [text], key: index in the chunk or -1}].
    Breaks after punctuation, splits each clause into groups of 2-4 words where a speaker would (split_clause),
    holds a chunk until the next starts when the pause is short, and merges any chunk that would
    show for less than `min_s` seconds into its shorter neighbour."""
    clauses, part = [], []
    for i, w in enumerate(words):
        part.append(i)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if re.search(r"[.,!?;:\u2014\u2026]['\")]*$", w["text"]) or (nxt and nxt["start"] - w["end"] > 0.45):
            clauses.append(part)
            part = []
    if part:
        clauses.append(part)
    groups = []
    for c in clauses:
        at = 0
        for size in split_clause([words[i]["text"] for i in c], max_words):
            groups.append(c[at:at + size])
            at += size
    chunks = []
    for g in groups:
        chunks.append(dict(idx=g, start=words[g[0]]["start"], end=words[g[-1]]["end"]))
    for a, b in zip(chunks, chunks[1:]):
        if b["start"] - a["end"] < 0.5:
            a["end"] = b["start"]
        else:
            a["end"] = a["end"] + 0.25
    if chunks:
        chunks[-1]["end"] += 0.25
    i = 0
    while len(chunks) > 1 and i < len(chunks):
        c = chunks[i]
        if c["end"] - c["start"] >= min_s:
            i += 1
            continue
        left = chunks[i - 1] if i > 0 else None
        right = chunks[i + 1] if i + 1 < len(chunks) else None
        into = left if right is None or (left is not None and len(left["idx"]) <= len(right["idx"])) else right
        if into is left:
            left["idx"] += c["idx"]
            left["end"] = c["end"]
        else:
            right["idx"] = c["idx"] + right["idx"]
            right["start"] = c["start"]
        chunks.pop(i)
        i = max(0, i - 1)
    out = []
    for c in chunks:
        keys = [j for j, w in enumerate(c["idx"]) if w in keywords]
        out.append(dict(start=round(c["start"], 3), end=round(c["end"], 3), words=[words[w]["text"] for w in c["idx"]],
                        key=keys[0] if keys else -1))
    return out


def main():
    pos = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and not sys.argv[i - 1].startswith("--")]
    if len(pos) != 3:
        raise SystemExit(__doc__)
    ep, plan_path, out_path = pos
    ep = os.path.abspath(ep)
    pub = os.path.abspath(arg("--public", os.path.join(KIT, "public")))
    style_path = arg("--style", os.path.join(KIT, "..", "styles", "cutaway-2.5d.json"))
    slug = arg("--slug", re.sub(r"^\d{8}-\d{4}-", "", os.path.basename(ep.rstrip("/"))))
    style = json.load(open(style_path))
    plan = json.load(open(plan_path))
    notes = {k: v for k, v in plan.items() if k.startswith("_")}
    world = strip_notes(plan)

    scenes, local = load_clock(ep)
    if len(world["shots"]) != len(scenes):
        raise SystemExit(f"plan has {len(world['shots'])} shots, clock has {len(scenes)} scenes")
    words, per_shot = build_words(scenes, local)

    # shots: durations, word-relative times
    for i, (shot, sc) in enumerate(zip(world["shots"], scenes)):
        for k in ("duration", "words"):
            if k in shot:
                raise SystemExit(f"shot {i}: plan must not set '{k}' (the converter fills it)")
        dur = round(sc["dur"], 4)
        shot["duration"] = dur
        shot.setdefault("id", f"shot{i + 1}")
        shot.setdefault("beat", " ".join(w["text"] for w in sc["words"]))
        t0, sw = sc["start"], per_shot[i]
        R = lambda v, where: resolve_time(v, t0, sw, dur, f"{shot['id']} {where}")
        cam = shot["camera"]
        for j, key in enumerate(cam.get("keys", [])):
            key["t"] = R(key["t"], f"camera key {j}")
        ts = [k["t"] for k in cam.get("keys", [])]
        if ts and (ts != sorted(ts) or ts[0] < 0 or ts[-1] > dur + 1e-3 or len(set(ts)) < len(ts)):
            raise SystemExit(f"{shot['id']}: camera keys must run forward inside the shot's {dur:.2f} s; got times {ts}")
        for c in shot.get("callouts", []):
            c["at"] = R(c["at"], f"callout {c['text']}")
            if "out" in c:
                c["out"] = R(c["out"], f"callout {c['text']} out")
        for f in shot.get("fx", []):
            f["at"] = R(f["at"], f"fx {f['type']}")
            if "out" in f:
                f["out"] = R(f["out"], f"fx {f['type']} out")
        for c in shot.get("sfx", []):
            c["at"] = R(c["at"], "sfx")
    if world["shots"][0].get("transition", {}).get("type", "cut") != "cut":
        raise SystemExit("first shot must be a cut")

    # sfx cues from the episode, global seconds -> (shot, local)
    starts = [s["start"] for s in scenes]
    dropped = []
    sfx_path = os.path.join(ep, "sfx.json")
    for cue in (json.load(open(sfx_path)) if os.path.exists(sfx_path) else []):
        kind = SFX_MAP.get(norm(cue["name"]))
        if not kind:
            dropped.append(cue["name"])
            continue
        i = max(j for j, s in enumerate(starts) if s <= cue["at"] + 1e-6)
        loc = round(cue["at"] - starts[i], 3)
        if loc >= world["shots"][i]["duration"]:
            continue
        world["shots"][i].setdefault("sfx", []).append({"at": loc, "kind": kind, "gain": round(float(cue.get("gain", 1)), 3)})
    for s in world["shots"]:
        if s.get("sfx"):
            s["sfx"].sort(key=lambda c: c["at"])

    # narration
    nar = os.path.join(ep, "narration.wav")
    if os.path.exists(nar):
        rel = f"episodes/{slug}/narration.wav"
        os.makedirs(os.path.join(pub, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(nar, os.path.join(pub, rel))
        world.setdefault("audio", {})["narration"] = rel

    # captions from the style file
    H = world.get("height", 1920)
    typ, pal = style.get("type", {}), style.get("palette", {})
    cap = world.setdefault("captions", {})
    size = cap.get("size", 88)
    cap.setdefault("size", size)
    cap["y"] = H - typ.get("caption_bottom_px", 232) - size // 2
    cap.setdefault("maxWords", 3)
    cap.setdefault("maxChars", 16)
    accent = pal.get("accent", "#ffd84d")
    cap["accent"] = accent
    world.setdefault("style", {})["accent"] = accent
    prefer = list(world.pop("keywords", [])) + list(cap.pop("keywords", [])) + [k for s in world["shots"] for k in s.pop("keywords", [])]
    mode = arg("--captions", cap.get("mode", typ.get("caption_mode", "line")))
    if mode not in ("line", "chunk"):
        raise SystemExit(f"--captions is line or chunk, not {mode!r}")
    cap["mode"] = mode
    if mode == "chunk":
        tags = [t for s in world["shots"] for c in s.get("callouts", []) for t in c["text"].split()]
        cap["y"] = round(H * typ.get("caption_chunk_y", 0.70))
        cap["size"] = (plan.get("captions") or {}).get("size", typ.get("caption_chunk_size", 96))
        cap["chunks"] = caption_chunks(words, pick_keywords(words, prefer, tags))
        cap.pop("emphasis", None)
    elif typ.get("captions") == "keyword-bold":
        spoken = {norm(w["text"]).upper() for w in words}
        from_tags = {norm(t).upper() for s in world["shots"] for c in s.get("callouts", []) for t in c["text"].split()}
        cap["emphasis"] = sorted(({e.upper() for e in cap.get("emphasis", [])} | from_tags) & spoken - {"A", "THE", "AND", "OF", "YOUR", "IN", "TO", "IS"})

    world["words"] = words
    world.setdefault("version", 1)
    world.setdefault("fps", 30)
    world.setdefault("width", 1080)
    world.setdefault("height", 1920)
    auto_layers(world, pub)
    plate = world["set"].pop("plate", None)
    if plate:
        src = os.path.join(os.path.dirname(os.path.abspath(plan_path)), plate)
        rel = f"episodes/{slug}/plate{os.path.splitext(src)[1]}"
        os.makedirs(os.path.join(pub, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(src, os.path.join(pub, rel))
        dmin = min(L["depth"] for L in world["set"]["layers"])
        world["set"]["layers"].insert(0, {"id": "plate", "depth": dmin, "src": rel})
    rng = world["set"].pop("depthRange", None)
    if rng:
        ds = [L["depth"] for L in world["set"]["layers"]]
        d0, d1 = min(ds), max(ds)
        for L in world["set"]["layers"]:
            L["depth"] = round(rng[0] + (L["depth"] - d0) / ((d1 - d0) or 1) * (rng[1] - rng[0]), 4)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    json.dump(world, open(out_path, "w"), indent=1)
    total = sum(s["duration"] for s in world["shots"])
    print(f"wrote {out_path}: {len(world['shots'])} shots, {total:.2f} s, {len(words)} words "
          f"({'scene-local' if local else 'global'} starts), "
          f"{sum(len(s.get('sfx', [])) for s in world['shots'])} sfx cues" + (f", dropped {sorted(set(dropped))}" if dropped else ""))


if __name__ == "__main__":
    main()
