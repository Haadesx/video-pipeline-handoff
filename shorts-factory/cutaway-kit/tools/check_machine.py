#!/usr/bin/env python3
"""Lint a machine.json scene (src/machine/types.ts) before rendering.

Errors (exit 1): unknown part / material / preset / anim / move / ease names,
missing or duplicate ids, bad references, shots or anims outside the film,
more than 4 callouts in a shot, callout tags over 18 characters, a camera that
starts or ends inside a solid part's bounding box (cheap static check: rest
poses, rotations ignored).
Also checks the optional v3 fields: cam.spin/punch, shot.fg and env.fg kinds, grades
(shot.grade, grade.to, scene.grade), flow trail/jitter/glow, frost crystals, render.bloom.
Warnings: shots outside 2-4.5 s (the reference cuts every 2-4 s), long pills,
captions past the end, flows on parts that never show.

The name lists are read from src/machine/types.ts, so this never drifts from
the renderer.

usage: python3 tools/check_machine.py SCENE.json [--json]
"""
import json, math, os, re, sys

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TYPES = re.sub(r"//[^\n]*", "", open(os.path.join(KIT, "src", "machine", "types.ts")).read())


def ts_list(name):
    m = re.search(r"export const %s(?::[^=]+)? = \[(.*?)\]" % name, TYPES, re.S)
    if not m:
        raise SystemExit(f"check_machine: could not read {name} from types.ts")
    return re.findall(r"'([a-z_]+)'", m.group(1))


PART_TYPES = set(ts_list("PART_TYPES"))
MATERIALS = set(ts_list("MATERIALS"))
PRESETS = set(ts_list("ENV_PRESETS"))
EASES = set(ts_list("EASES"))
MOVES = set(ts_list("CAM_MOVES"))
ANIMS = set(ts_list("ANIM_TYPES"))
SFX = set(ts_list("SFX_NAMES"))
FG = set(ts_list("FG_KINDS"))
CURVE_TYPES = {"tube", "path", "coil", "condenser", "spring"}
SOLID = {"box", "cylinder", "can", "compressor", "valve", "fins", "gear", "carton", "apple", "rod", "bottle", "figure", "piston", "jar", "eggs", "lettuce", "carrot"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_TAG = 18
MAX_CALLOUTS = 4

errors, warnings = [], []
err = errors.append
warn = warnings.append


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def v3(v):
    return isinstance(v, list) and len(v) == 3 and all(num(x) for x in v)


def half_extent(p):
    """approximate half sizes of a part at rest (mirrors builder defaults)"""
    t = p["type"]
    s = p.get("size")
    r = p.get("radius")
    if s and v3(s):
        if t in ("cylinder", "bottle"):
            return [s[0] / 2, s[1] / 2, s[0] / 2]
        return [s[0] / 2, s[1] / 2, s[2] / 2]
    if t == "compressor":
        R = r or 0.12
        return [R, (p.get("height") or R * 2.1) / 2, R]
    if t in ("cylinder", "can", "bottle", "rod", "piston"):
        R = r or 0.1
        L = (p.get("height") or p.get("length") or 0.3) / 2
        ax = p.get("axis", "x" if t == "rod" else "y")
        return [L, R, R] if ax == "x" else [R, R, L] if ax == "z" else [R, L, R]
    if t == "jar":
        R = r or 0.04
        return [R, (p.get("height") or 0.1) / 2, R]
    if t in ("apple", "valve", "gear", "fan", "propeller", "lettuce"):
        R = r or 0.05
        return [R, R, R]
    if t == "figure":
        h = p.get("height") or 1.75
        return [0.25 * h / 1.75, h / 2, 0.15 * h / 1.75]
    return [0.2, 0.2, 0.2]


def check_fg(f, where):
    if f is None:
        return
    if not isinstance(f, dict) or f.get("kind") not in FG:
        err(f"{where}: fg.kind must be one of {sorted(FG)}")
        return
    if "color" in f and not HEX.match(str(f["color"])):
        err(f"{where}: fg.color must be '#rrggbb'")
    for k in ("count", "size", "speed", "opacity"):
        if k in f and not (num(f[k]) and f[k] >= 0):
            err(f"{where}: fg.{k} must be a number >= 0")
    if num(f.get("count")) and f["count"] > 160:
        warn(f"{where}: fg.count over 160 is capped")


def check_grade(g, where):
    if g is None:
        return
    if not isinstance(g, dict):
        err(f"{where}: grade must be an object")
        return
    for k in ("exposure", "saturation", "contrast"):
        if k in g and not (num(g[k]) and 0 < g[k] <= 3):
            err(f"{where}: grade.{k} must be in (0, 3]")
    if "tintAmount" in g and not (num(g["tintAmount"]) and 0 <= g["tintAmount"] <= 1):
        err(f"{where}: grade.tintAmount must be 0..1")
    if "tint" in g and not HEX.match(str(g["tint"])):
        err(f"{where}: grade.tint must be '#rrggbb'")
    if "to" in g:
        check_grade(g["to"], where + ".to")


def main():
    path = sys.argv[1]
    s = json.load(open(path))
    if s.get("version") != 1:
        err("version must be 1")
    env = s.get("env") or {}
    if env.get("preset") not in PRESETS:
        err(f"env.preset {env.get('preset')!r} not one of {sorted(PRESETS)}")
    check_fg(env.get("fg"), "env")
    check_grade(s.get("grade"), "scene")
    bl = (s.get("render") or {}).get("bloom")
    if bl is not None:
        if not isinstance(bl, dict):
            err("render.bloom must be an object")
        else:
            for k in ("strength", "radius", "threshold"):
                if k in bl and not (num(bl[k]) and bl[k] >= 0):
                    err(f"render.bloom.{k} must be a number >= 0")
    parts = s.get("parts") or []
    by = {}
    for p in parts:
        pid = p.get("id")
        if not pid or not isinstance(pid, str):
            err(f"part without id: {p}")
            continue
        if pid in by:
            err(f"duplicate part id {pid}")
        by[pid] = p
        if p.get("type") not in PART_TYPES:
            err(f"part {pid}: unknown type {p.get('type')!r}")
        if "material" in p and p["material"] not in MATERIALS:
            err(f"part {pid}: unknown material {p['material']!r} (one of {sorted(MATERIALS)})")
        if "color" in p and not HEX.match(str(p["color"])):
            err(f"part {pid}: color must be '#rrggbb'")
        for k in ("pos", "rot", "size"):
            if k in p and not v3(p[k]):
                err(f"part {pid}: {k} must be [x, y, z] numbers")
        for k in ("radius", "height", "length", "thickness", "wall", "wire", "stroke"):
            if k in p and not (num(p[k]) and (p[k] > 0 or (k == "wire" and p[k] == 0 and p.get("type") == "condenser"))):
                err(f"part {pid}: {k} must be a positive number")
        if p.get("type") == "hand" and p.get("grip", "open") not in ("open", "grip", "point"):
            err(f"part {pid}: grip must be open, grip or point")
        if "ink" in p and not HEX.match(str(p["ink"])):
            err(f"part {pid}: ink must be '#rrggbb'")
        if p.get("type") in ("tube", "path"):
            pts = p.get("points") or []
            if len(pts) < 2 or not all(v3(q) for q in pts):
                err(f"part {pid}: {p.get('type')} needs >= 2 points [x, y, z]")
    for p in parts:
        seen, cur = set(), p
        while cur.get("parent"):
            if cur["parent"] not in by:
                err(f"part {cur['id']}: unknown parent {cur['parent']!r}")
                break
            if cur["parent"] in seen:
                err(f"part {p['id']}: parent cycle")
                break
            seen.add(cur["parent"])
            cur = by[cur["parent"]]

    shots = s.get("shots") or []
    total = sum(sh.get("duration", 0) for sh in shots if num(sh.get("duration")))
    if not shots:
        err("no shots")
    ids = set()
    for a_i, a in enumerate(s.get("anims") or []):
        tag = f"anim #{a_i} ({a.get('type')})"
        if a.get("type") not in ANIMS:
            err(f"{tag}: unknown anim type (one of {sorted(ANIMS)})")
            continue
        if not num(a.get("at")):
            err(f"{tag}: needs 'at' (global seconds)")
        elif a["at"] > total:
            err(f"{tag}: at {a['at']} is after the film ends ({total:.2f} s)")
        if "out" in a and num(a.get("at")) and (not num(a["out"]) or a["out"] < a["at"]):
            err(f"{tag}: out must be >= at")
        if "dur" in a and not (num(a["dur"]) and a["dur"] > 0):
            err(f"{tag}: dur must be > 0")
        if "ease" in a and a["ease"] not in EASES:
            err(f"{tag}: unknown ease {a['ease']!r}")
        refs = a.get("parts") if a["type"] in ("section", "explode") else [a.get("part")]
        for r in refs or []:
            if r not in by:
                err(f"{tag}: unknown part {r!r}")
        if not refs:
            err(f"{tag}: needs part(s)")
        tgt = by.get(a.get("part")) if a.get("part") else None
        if a["type"] == "flow" and tgt and tgt["type"] not in CURVE_TYPES:
            err(f"{tag}: flow needs a {sorted(CURVE_TYPES)} part, {tgt['id']} is a {tgt['type']}")
        if a["type"] in ("open", "close") and tgt and tgt["type"] != "door":
            err(f"{tag}: open/close drive doors; {tgt['id']} is a {tgt['type']}")
        if a["type"] == "pump" and tgt and tgt["type"] not in ("piston", "compressor"):
            err(f"{tag}: pump drives piston/compressor parts")
        if a["type"] == "section" and a.get("axis", "z") not in ("x", "y", "z"):
            err(f"{tag}: axis must be x, y or z")
        for c in a.get("colors") or []:
            if not HEX.match(str(c)):
                err(f"{tag}: colour {c!r} must be '#rrggbb'")
        if a.get("stops") and len(a["stops"]) != len(a.get("colors") or []):
            err(f"{tag}: stops must match colors one to one")
        if "trail" in a and not (num(a["trail"]) and 0 <= a["trail"] <= 6):
            err(f"{tag}: trail must be 0..6")
        if "jitter" in a and not (num(a["jitter"]) and 0 <= a["jitter"] <= 1):
            err(f"{tag}: jitter must be 0..1")
        if "glow" in a and not (num(a["glow"]) and a["glow"] >= 0):
            err(f"{tag}: glow must be >= 0")
        if "crystals" in a and not (num(a["crystals"]) and 0 <= a["crystals"] <= 600):
            err(f"{tag}: crystals must be 0..600")

    t0 = 0.0
    for sh in shots:
        sid = sh.get("id")
        if not sid or sid in ids:
            err(f"shot id missing or duplicate: {sid!r}")
        ids.add(sid)
        d = sh.get("duration")
        if not (num(d) and d > 0):
            err(f"shot {sid}: duration must be > 0")
            continue
        if d < 2.0 or d > 4.5:
            warn(f"shot {sid}: {d} s (reference cuts to a new setup every 2-4 s)")
        cam = sh.get("cam") or {}
        look = cam.get("look")
        if isinstance(look, str):
            if look not in by:
                err(f"shot {sid}: cam.look part {look!r} unknown")
        elif not v3(look):
            err(f"shot {sid}: cam.look must be a part id or [x, y, z]")
        if "pos" not in cam and not num(cam.get("dist", 3)):
            err(f"shot {sid}: cam needs pos or dist/yaw/pitch")
        if cam.get("move", "push") not in MOVES:
            err(f"shot {sid}: unknown move {cam.get('move')!r} (one of {sorted(MOVES)})")
        if cam.get("move") == "to" and not cam.get("to"):
            err(f"shot {sid}: move 'to' needs cam.to")
        if "ease" in cam and cam["ease"] not in EASES:
            err(f"shot {sid}: unknown ease {cam['ease']!r}")
        if "fov" in cam and not (num(cam["fov"]) and 10 <= cam["fov"] <= 90):
            err(f"shot {sid}: fov must be 10..90 degrees")
        if "spin" in cam and not (num(cam["spin"]) and abs(cam["spin"]) <= 90):
            err(f"shot {sid}: spin must be -90..90 degrees per second")
        if "punch" in cam and not (num(cam["punch"]) and 0 <= cam["punch"] <= 2):
            err(f"shot {sid}: punch must be 0..2")
        if "punchDur" in cam and not (num(cam["punchDur"]) and cam["punchDur"] > 0):
            err(f"shot {sid}: punchDur must be > 0")
        check_fg(sh.get("fg"), f"shot {sid}")
        check_grade(sh.get("grade"), f"shot {sid}")
        cos = sh.get("callouts") or []
        if len(cos) > MAX_CALLOUTS:
            err(f"shot {sid}: {len(cos)} callouts (max {MAX_CALLOUTS})")
        for c in cos:
            if c.get("part") not in by:
                err(f"shot {sid}: callout part {c.get('part')!r} unknown")
            if len(str(c.get("text", ""))) > MAX_TAG:
                err(f"shot {sid}: callout {c.get('text')!r} is over {MAX_TAG} characters")
            if num(c.get("at", 0.3)) and c.get("at", 0.3) >= d:
                err(f"shot {sid}: callout {c.get('text')!r} starts after the shot ends (at is shot-local)")
        if sh.get("pill"):
            if len(sh["pill"].get("text", "")) > 32:
                warn(f"shot {sid}: pill text over 32 characters")
        for when, spec in (("start", cam), ("end", cam.get("to") if cam.get("move") == "to" else None)):
            if not spec:
                continue
            eye = camera_eye(spec, by, cam)
            if eye is None:
                continue
            for p in parts:
                if p.get("type") not in SOLID or p.get("hidden"):
                    continue
                c = world_pos(p, by)
                h = half_extent(p)
                if all(abs(eye[i] - c[i]) < h[i] for i in range(3)):
                    err(f"shot {sid}: camera {when} {tuple(round(x, 2) for x in eye)} is inside part {p['id']}")
        t0 += d

    cap = s.get("captions") or {}
    for w in cap.get("words") or []:
        if not (num(w.get("start")) and num(w.get("end"))) or w["end"] < w["start"]:
            err(f"caption word {w} has bad times")
        elif w["start"] > total + 0.5:
            warn(f"caption word {w.get('text')!r} starts after the film ends")
    for l in cap.get("lines") or []:
        if not num(l.get("at")):
            err(f"caption line {l} needs at")
        elif l["at"] > total:
            warn(f"caption line {l.get('text')!r} starts after the film ends")
    for c in s.get("sfx") or []:
        if c.get("kind") not in SFX:
            err(f"sfx {c}: kind must be one of {sorted(SFX)}")
        if num(c.get("at")) and c["at"] > total:
            warn(f"sfx {c} after the film ends")

    out = {"ok": not errors, "duration": round(total, 2), "shots": len(shots), "parts": len(parts), "anims": len(s.get("anims") or []), "errors": errors, "warnings": warnings}
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
    else:
        print(f"{path}: {out['duration']} s, {out['shots']} shots, {out['parts']} parts, {out['anims']} anims")
        for e in errors:
            print("ERROR  ", e)
        for w in warnings:
            print("warning", w)
        print("OK" if not errors else f"{len(errors)} error(s)")
    sys.exit(0 if not errors else 1)


def world_pos(p, by):
    x = list(p.get("pos") or [0, 0, 0])
    cur = p
    while cur.get("parent") and cur["parent"] in by:
        cur = by[cur["parent"]]
        q = cur.get("pos") or [0, 0, 0]
        x = [x[i] + q[i] for i in range(3)]
    return x


def camera_eye(spec, by, base):
    look = spec.get("look", base.get("look"))
    if isinstance(look, str):
        if look not in by:
            return None
        tgt = world_pos(by[look], by)
    elif v3(look):
        tgt = look
    else:
        return None
    if v3(spec.get("pos")):
        return spec["pos"]
    d = spec.get("dist", base.get("dist", 3))
    yaw = math.radians(spec.get("yaw", base.get("yaw", 0)))
    pit = math.radians(spec.get("pitch", base.get("pitch", 12)))
    return [tgt[0] + d * math.cos(pit) * math.sin(yaw), tgt[1] + d * math.sin(pit), tgt[2] + d * math.cos(pit) * math.cos(yaw)]


if __name__ == "__main__":
    main()
