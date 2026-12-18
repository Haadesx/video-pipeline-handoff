#!/usr/bin/env python3
"""Lint a world.json before rendering: structure errors (missing anchors,
layers, files) fail; pacing against the sourced targets in
research/RETENTION-TARGETS.md warns. Exit 1 on any error.

usage: python3 tools/check_world.py src/data/world.json [--public public/]"""
import json, os, sys

w = json.load(open(sys.argv[1]))
pub = sys.argv[sys.argv.index("--public") + 1] if "--public" in sys.argv else os.path.join(os.path.dirname(__file__), "..", "public")
err, warn = [], []
layers = {L["id"]: L for L in w["set"]["layers"]}
for L in w["set"]["layers"]:
    if not (L.get("src") or L.get("proc")): err.append(f"layer {L['id']}: needs src or proc")
    if L.get("src") and not os.path.exists(os.path.join(pub, L["src"])): err.append(f"layer {L['id']}: file {L['src']} not in public/")
    if not 0 <= L["depth"] <= 1: err.append(f"layer {L['id']}: depth must be 0..1")
for k, a in w["anchors"].items():
    if a["layer"] not in layers: err.append(f"anchor {k}: unknown layer {a['layer']}")
    if not (0 <= a["x"] <= w["set"]["width"] and 0 <= a["y"] <= w["set"]["height"]): warn.append(f"anchor {k} lies outside the set")
def need(id_, where):
    if id_ not in w["anchors"]: err.append(f"{where}: anchor '{id_}' not defined")
total = 0.0
for i, s in enumerate(w["shots"]):
    d = s["duration"]; total += d
    if i == 0 and s.get("transition", {}).get("type", "cut") != "cut": err.append("first shot must start with a cut")
    if not (s["camera"].get("keys") or s["camera"].get("from") or s["camera"].get("to")): err.append(f"{s['id']}: no camera")
    for c in s.get("callouts", []):
        need(c["anchor"], f"{s['id']} callout")
        if c["at"] >= d: err.append(f"{s['id']} callout '{c['text']}' starts after the shot ends")
        if len(c["text"]) > 20: warn.append(f"{s['id']} callout '{c['text']}' is long (>20 chars) for a tag")
    for f in s.get("fx", []):
        for a in ([f["anchor"]] if "anchor" in f else []) + f.get("path", []) + f.get("poly", []): need(a, f"{s['id']} fx {f['type']}")
        if "layer" in f and f["layer"] not in layers: err.append(f"{s['id']} fx: unknown layer {f['layer']}")
    if d > 6: warn.append(f"{s['id']}: {d:.1f} s shot; target average 3-4 s (Cutting et al. 2011, PMC3485803)")
    ws = [x for x in w.get("words", []) if total - d <= x["start"] < total]
    cps = sum(len(x["text"]) + 1 for x in ws) / d
    if cps > 20: warn.append(f"{s['id']}: captions {cps:.1f} chars/s > 20 (Netflix timed-text guide)")
avg = total / len(w["shots"])
if not 3 <= avg <= 4.5: warn.append(f"average shot {avg:.2f} s; target 3-4 s (Cutting et al.)")
if not 55 <= total <= 75: warn.append(f"length {total:.1f} s; reference reels run 55-75 s (NoMargin 71 s, Battle Physics 61 s)")
first = min([sum(x["duration"] for x in w["shots"][:i]) + c["at"] for i, s in enumerate(w["shots"]) for c in s.get("callouts", [])] or [99])
if first > 3: warn.append(f"first callout at {first:.1f} s; the hook should land inside 3 s (Battle Physics heatmap drops to 0.28 by 3 s)")
if not w.get("words"): warn.append("no words: captions are always burned in (92 % watch muted, Verizon/Publicis 2019)")
for e in err: print("ERROR", e)
for x in warn: print("WARN ", x)
print(f"{len(err)} errors, {len(warn)} warnings; {total:.1f} s, {len(w['shots'])} shots, avg {avg:.2f} s")
sys.exit(1 if err else 0)
