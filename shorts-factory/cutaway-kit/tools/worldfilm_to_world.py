#!/usr/bin/env python3
"""Convert a WorldFilm world (shorts-factory/remotion/src/data/world-*.json:
frames, source-px anchors, per-callout k) into the kit's world.json (seconds,
set-px anchors tied to layer ids). The camera keeps WorldFilm's exact parallax
(set.parallax = "worldfilm") so the pilot renders the same, plus what the kit
adds: chunked captions, auto SFX, more callouts/FX when you add them.

usage: python3 tools/worldfilm_to_world.py IN.json OUT.json
"""
import json, sys

src = json.load(open(sys.argv[1]))
fps, bs = src["fps"], src["baseScale"]
SW, SH = src["stage"]
kOf = lambda c: 0.45 + 0.85 * c
layers = [{"id": f"L{i}", "depth": L["center"], "src": L["file"]} for i, L in enumerate(src["layers"])]
def layer_for_k(k):
    return min(layers, key=lambda L: abs(kOf(L["depth"]) - k))["id"]
anchors, shots, words = {}, [], []
def anchor(xy, k, name):
    anchors[name] = {"x": round(xy[0] * bs, 1), "y": round(xy[1] * bs, 1), "layer": layer_for_k(k)}
    return name
TAG_CHAR, TAG_H = 46 * 0.74, 46 + 26   # Callout.tsx tag size estimate
for si, s in enumerate(src["shots"]):
    dur = (s["to"] - s["from"]) / fps
    cam = {"keys": [{**s["cam"]["from"], "t": 0}, {**s["cam"]["to"], "t": dur, "ease": "sweep"}], "shake": 0}
    cos = []
    for ci, c in enumerate(s.get("callouts", [])):
        name = anchor(c["anchor"], c["k"], f"s{s['n']}_c{ci}")
        w = len(c["label"]) * TAG_CHAR + 48
        cos.append({"anchor": name, "text": c["label"], "at": c["at"] / fps, "tag": [c["lx"] + w / 2, c["ly"] + TAG_H / 2]})
    fx = []
    for fi, f in enumerate(src.get("fx", [])):
        if s["from"] <= f["from"] < s["to"]:
            name = anchor(f["anchor"], f["k"], f"fx{fi}")
            n = max(1, round((f["to"] - f["from"]) / f["period"]))
            fx.append({"type": "pulse", "anchor": name, "at": (f["from"] - s["from"]) / fps, "rings": n, "period": f["period"] / fps, "color": "#ffd84d"})
            fx.append({"type": "glow", "anchor": name, "at": (f["from"] - s["from"]) / fps, "out": (f["to"] - s["from"]) / fps, "radius": 90, "color": "#ffb347"})
    for c in s.get("captions", []):
        ws = c["text"].split()
        if ws and ws[-1][-1] not in ".!?,;:":
            ws[-1] += "."   # each WorldFilm caption is its own sentence; keep chunks from spanning two
        a, b = (s["from"] + c["from"]) / fps, (s["from"] + c["to"]) / fps
        st = (b - a) / len(ws)
        words += [{"text": w, "start": round(a + i * st, 3), "end": round(a + (i + 0.92) * st, 3)} for i, w in enumerate(ws)]
    shots.append({"id": f"shot{s['n']}", "duration": dur, "camera": cam, "callouts": cos, "fx": fx,
                  "transition": {"type": "cut"} if si == 0 else {"type": "move", "dur": 0.01}})
emph = sorted({w.upper().strip(".,") for s in src["shots"] for c in s.get("captions", []) for w in c["em"].split()} - {"A", "THE"})
out = {"version": 1, "title": src.get("title"), "fps": fps, "width": SW, "height": SH,
       "set": {"width": SW, "height": SH, "background": "#04060e", "layers": layers, "parallax": "worldfilm"},
       "anchors": anchors, "shots": shots, "words": words,
       "captions": {"maxWords": 3, "maxChars": 16, "y": SH - 232 - 44, "size": 88, "emphasis": emph},
       "style": {"accent": "#ffd84d"}, "audio": {"sfxGainDb": -8, "autoSfx": True}}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print("wrote", sys.argv[2], len(shots), "shots", len(anchors), "anchors", len(words), "words")
