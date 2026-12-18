#!/usr/bin/env python3
"""machine.json -> sfx.json for the factory mixer (factory/sound.py mixdown), so the final
sound is one continuous bed (music + room tone) under the narration, with effects on the
picture's events. Mirrors MachineFilm's auto cues: a whoosh on every cut (stronger on a
punch-in), a pop per callout, a tick per pill, a riser per section; explicit scene sfx win
within 0.25 s. Kit kind 'whip' becomes the mixer's whoosh.

usage: python3 tools/machine_sfx.py SCENE.json OUT_sfx.json
then:  cd shorts-factory && python3 -m factory.sound NARRATION.wav OUT_sfx.json mix.wav --duration S
"""
import json, sys

MIXER = {"whoosh", "pop", "tick", "riser", "thud", "zap", "hum", "chime", "click", "hiss", "door_open", "door_close", "compressor"}
ALIAS = {"whip": "whoosh"}


def cues(s):
    raw = [dict(at=c["at"], name=ALIAS.get(c["kind"], c["kind"]), gain=c.get("gain", 1), why="explicit") for c in s.get("sfx", [])]
    if (s.get("audio") or {}).get("autoSfx", True):
        t = 0.0
        for i, sh in enumerate(s["shots"]):
            if i > 0:
                raw.append(dict(at=t, name="whoosh", gain=1.0 if sh["cam"].get("punch") else 0.7, why=f"cut {sh['id']}"))
            for c in sh.get("callouts", []):
                raw.append(dict(at=t + c.get("at", 0.3), name="pop", gain=0.7, why=f"callout {c['text']}"))
            if sh.get("pill"):
                raw.append(dict(at=t + sh["pill"].get("at", 0.2), name="tick", gain=0.9, why="pill"))
            t += sh["duration"]
        for a in s.get("anims", []):
            if a["type"] == "section":
                raw.append(dict(at=a["at"], name="riser", gain=0.6, why="section"))
    raw = [c for c in raw if c["name"] in MIXER]
    raw.sort(key=lambda c: c["at"])
    kept = []
    for c in raw:
        # layered sounds (long beds like compressor/hiss) never collide with short ones
        if kept and c["at"] - kept[-1]["at"] < 0.25 and c["name"] not in ("compressor", "hiss") and kept[-1]["name"] not in ("compressor", "hiss"):
            if c["why"] == "explicit":
                kept[-1] = c
            continue
        kept.append(c)
    return [dict(name=c["name"], at=round(c["at"], 3), gain=c["gain"]) for c in kept]


if __name__ == "__main__":
    s = json.load(open(sys.argv[1]))
    out = cues(s)
    json.dump(out, open(sys.argv[2], "w"), indent=1)
    print(f"wrote {sys.argv[2]}: {len(out)} cues")
