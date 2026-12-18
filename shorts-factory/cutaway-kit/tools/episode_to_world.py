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
  - captions             <- style file (caption_bottom_px, accent, keyword-bold emphasis)

Plan conveniences, all resolved here so the renderer sees plain numbers:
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
           [--style ../styles/cutaway-2.5d.json] [--public public/] [--slug NAME]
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
    if typ.get("captions") == "keyword-bold":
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
