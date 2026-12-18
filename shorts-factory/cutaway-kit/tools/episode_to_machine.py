#!/usr/bin/env python3
"""Episode folder + machine plan -> machine.json (deterministic, no model calls).

Mirrors tools/episode_to_world.py for the 3D MachineFilm (src/machine/types.ts).
The plan is a MachineScene whose shots have NO durations and whose captions have
NO words. This fills:
  - shot.duration     <- the episode clock. With clock "beats" (default when the plan
                         has exactly one shot per clock.json beat) shot i = beat i
                         (t0..t1, global s); with clock "scenes" shot i = scene i.
                         Boundaries are snapped to whole frames so the film length
                         equals the narration.
  - captions.words    <- clock word starts made global; end = next word start, or the
                         scene's end_of_speech for its last word, capped at MAX_WORD s.
                         Any captions.lines in the plan are dropped.
  - captions.emphasis <- plan emphasis + callout words, kept only if spoken
  - audio.narration   <- narration.wav copied to public/episodes/<slug>/narration.wav
  - sfx               <- sfx.json cues (global s, his factory names) mapped to kit kinds;
                         unknown names are dropped and listed

Time references (resolved here, the renderer sees plain numbers):
  anims[].at/out, sfx[].at (GLOBAL seconds) may be
      "w:<word>"          first spoken match in the whole narration
      "w:<word>#2"        second match
      "w:<word>@<shotId>" first match inside that shot
      "s:<shotId>"        that shot's start;  "e:<shotId>" its end
    each with an optional "+0.3" / "-0.2" offset.
  shots[].callouts[].at/out and shots[].pill.at/out (SHOT-LOCAL seconds) may be
      "w:<word>" / "w:<word>#2" (matched inside the shot) or "end", with offsets.
  Word matching ignores case and punctuation ("w:can't" matches "can't.").
  Keys starting with "_" are notes and are dropped.

usage: python3 tools/episode_to_machine.py EPISODE_DIR MACHINE_PLAN.json OUT.json
           [--public public/] [--slug NAME] [--clock beats|scenes]
"""
import json, os, re, shutil, sys

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FPS = 30
MAX_WORD = 1.2
STOP = {"A", "AN", "THE", "AND", "OF", "YOUR", "IN", "TO", "IS", "IT", "ITS", "ON", "AT", "SO", "THAT"}

SFX_MAP = {
    "whoosh": "whoosh", "swoosh": "whoosh", "swish": "whoosh", "woosh": "whoosh", "transition": "whoosh",
    "whip": "whip", "whippan": "whip",
    "pop": "pop", "chime": "pop", "ding": "pop", "bell": "pop", "blip": "pop", "bubble": "pop",
    "tick": "tick", "click": "tick", "tap": "tick", "beep": "tick",
    "zap": "zap", "spark": "zap", "electric": "zap", "buzz": "zap", "glitch": "zap",
    "hum": "hum", "drone": "hum", "motor": "hum",
    "riser": "riser", "rise": "riser", "swell": "riser",
    "thud": "thud", "boom": "thud", "hit": "thud", "impact": "thud", "bass": "thud",
    "hiss": "hiss", "steam": "hiss", "spray": "hiss",
    "dooropen": "door_open", "door_open": "door_open", "doorclose": "door_close", "door_close": "door_close", "slam": "door_close",
    "compressor": "compressor", "fridge": "compressor",
}
TREF = re.compile(r"(w|s|e):(.+?)(?:#(\d+))?(?:@(\w+))?([+-]\d*\.?\d+)?")
LREF = re.compile(r"w:(.+?)(?:#(\d+))?([+-]\d*\.?\d+)?")


def arg(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def norm(s):
    return re.sub(r"[^\w']", "", s).lower()


def snap(t):
    return round(round(t * FPS) / FPS, 4)


def strip_notes(o):
    if isinstance(o, dict):
        return {k: strip_notes(v) for k, v in o.items() if not k.startswith("_")}
    if isinstance(o, list):
        return [strip_notes(x) for x in o]
    return o


def load_clock(ep):
    c = json.load(open(os.path.join(ep, "clock.json")))
    scenes = c["scenes"] if isinstance(c, dict) else c
    beats = c.get("beats", []) if isinstance(c, dict) else []
    later = [s for s in scenes if s["start"] > 0.5 and s["words"]]
    local = any(s["words"][0]["start"] < s["start"] - 1e-3 for s in later) if later else True
    return scenes, beats, local


def build_words(scenes, local):
    words = []
    for s in scenes:
        off = s["start"] if local else 0.0
        eos = s["start"] + s.get("end_of_speech", s["dur"])
        send = s["start"] + s["dur"]
        ws = s["words"]
        for j, w in enumerate(ws):
            st = round(w["start"] + off, 3)
            nxt = ws[j + 1]["start"] + off if j + 1 < len(ws) else min(eos, send)
            end = round(min(nxt, st + MAX_WORD, send), 3)
            words.append({"text": w["text"], "start": st, "end": max(end, round(st + 0.05, 3))})
    return words


def main():
    pos = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith("--") and not sys.argv[i - 1].startswith("--")]
    if len(pos) != 3:
        raise SystemExit(__doc__)
    ep, plan_path, out_path = pos
    ep = os.path.abspath(ep)
    pub = os.path.abspath(arg("--public", os.path.join(KIT, "public")))
    plan = json.load(open(plan_path))
    scene = strip_notes(plan)
    meta_path = os.path.join(ep, "topic.json")
    topic = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    slug = arg("--slug", topic.get("slug") or re.sub(r"^\d{8}-\d{4}-", "", os.path.basename(ep.rstrip("/"))))

    scenes, beats, local = load_clock(ep)
    shots = scene["shots"]
    clock = arg("--clock", scene.pop("clock", None)) or ("beats" if beats and len(beats) == len(shots) else "scenes")
    if clock == "beats":
        if len(beats) != len(shots):
            raise SystemExit(f"plan has {len(shots)} shots, clock has {len(beats)} beats")
        spans = [(b["t0"], b["t1"]) for b in beats]
    else:
        if len(scenes) != len(shots):
            raise SystemExit(f"plan has {len(shots)} shots, clock has {len(scenes)} scenes (use one shot per beat, or per scene)")
        spans = [(s["start"], s["start"] + s["dur"]) for s in scenes]
    words = build_words(scenes, local)

    ids = {}
    for i, (sh, (t0, t1)) in enumerate(zip(shots, spans)):
        if "duration" in sh:
            raise SystemExit(f"shot {i}: plan must not set 'duration' (the converter fills it)")
        sh.setdefault("id", f"shot{i + 1}")
        a, b = snap(t0), snap(t1)
        sh["duration"] = round(b - a, 4)
        sh["_t0"], sh["_t1"] = a, b
        ids[sh["id"]] = sh
        mine = [w for w in words if a - 1e-3 <= w["start"] < b - 1e-3]
        sh["_words"] = mine
        if "beat" not in sh:
            sh["beat"] = " ".join(w["text"] for w in mine)

    def find(target, nth, pool, where):
        hits = [w for w in pool if norm(w["text"]) == norm(target)]
        if len(hits) < nth:
            raise SystemExit(f"{where}: word {target!r} #{nth} is not spoken there")
        return hits[nth - 1]["start"]

    def glob(v, where):
        if isinstance(v, (int, float)):
            return float(v)
        m = TREF.fullmatch(str(v).strip())
        if not m:
            raise SystemExit(f"{where}: can't read time {v!r}")
        kind, ref, nth, shot_id, offs = m.group(1), m.group(2), int(m.group(3) or 1), m.group(4), float(m.group(5) or 0)
        if kind in "se":
            if ref not in ids:
                raise SystemExit(f"{where}: unknown shot {ref!r}")
            return round((ids[ref]["_t0"] if kind == "s" else ids[ref]["_t1"]) + offs, 3)
        pool = words
        if shot_id:
            if shot_id not in ids:
                raise SystemExit(f"{where}: unknown shot {shot_id!r}")
            pool = ids[shot_id]["_words"]
        return round(find(ref, nth, pool, where) + offs, 3)

    def local_t(v, sh, where):
        if isinstance(v, (int, float)):
            return float(v)
        if v == "end":
            return sh["duration"]
        m = LREF.fullmatch(str(v).strip())
        if not m:
            raise SystemExit(f"{where}: can't read time {v!r}")
        t = find(m.group(1), int(m.group(2) or 1), sh["_words"], where) - sh["_t0"] + float(m.group(3) or 0)
        return round(max(0.0, min(sh["duration"] - 0.05, t)), 3)

    for j, a in enumerate(scene.get("anims", [])):
        for k in ("at", "out"):
            if k in a:
                a[k] = glob(a[k], f"anim #{j} ({a.get('type')} {a.get('part', a.get('parts'))}) {k}")
    for c in scene.get("sfx", []):
        c["at"] = glob(c["at"], f"sfx {c.get('kind')}")
    for sh in shots:
        for c in sh.get("callouts", []):
            for k in ("at", "out"):
                if k in c:
                    c[k] = local_t(c[k], sh, f"{sh['id']} callout {c['text']!r} {k}")
        if sh.get("pill"):
            for k in ("at", "out"):
                if k in sh["pill"]:
                    sh["pill"][k] = local_t(sh["pill"][k], sh, f"{sh['id']} pill {k}")

    # sfx cues from the episode (global s)
    dropped = []
    sfx_path = os.path.join(ep, "sfx.json")
    for cue in (json.load(open(sfx_path)) if os.path.exists(sfx_path) else []):
        kind = SFX_MAP.get(norm(cue["name"]))
        if not kind:
            dropped.append(cue["name"])
            continue
        scene.setdefault("sfx", []).append({"at": round(float(cue["at"]), 3), "kind": kind, "gain": round(float(cue.get("gain", 1)), 3)})
    if scene.get("sfx"):
        scene["sfx"].sort(key=lambda c: c["at"])

    # narration
    nar = os.path.join(ep, "narration.wav")
    if os.path.exists(nar):
        rel = f"episodes/{slug}/narration.wav"
        os.makedirs(os.path.join(pub, os.path.dirname(rel)), exist_ok=True)
        shutil.copyfile(nar, os.path.join(pub, rel))
        scene.setdefault("audio", {})["narration"] = rel

    cap = scene.setdefault("captions", {})
    cap.pop("lines", None)
    cap["words"] = words
    spoken = {norm(w["text"]).upper() for w in words}
    from_tags = {norm(t).upper() for s in shots for c in s.get("callouts", []) for t in c["text"].split()}
    cap["emphasis"] = sorted(({norm(e).upper() for e in cap.get("emphasis", [])} | from_tags) & spoken - STOP)
    if topic.get("title") and not scene.get("title"):
        scene["title"] = topic["title"]

    for sh in shots:
        for k in ("_t0", "_t1", "_words"):
            sh.pop(k, None)
    scene.setdefault("version", 1)
    scene.setdefault("fps", FPS)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    json.dump(scene, open(out_path, "w"), indent=1)
    total = sum(s["duration"] for s in shots)
    print(f"wrote {out_path}: {len(shots)} shots from clock {clock}, {total:.2f} s, {len(words)} words "
          f"({'scene-local' if local else 'global'} starts), narration {'copied' if os.path.exists(nar) else 'missing'}, "
          f"{len(scene.get('sfx', []))} sfx cues" + (f", dropped {sorted(set(dropped))}" if dropped else ""))


if __name__ == "__main__":
    main()
