#!/usr/bin/env python3
"""ink_long.py — build the long-cut variant of the ink film.

Same 8 shots as world-ink.json, but each plays its WHOLE Wan clip on the RIFE
32 fps 1080x1920 tier (instagram_1080x1920_32fps_00001.mp4 from post_1080.py),
joined with an 8-frame cross-dissolve (0.25 s at 32 fps).

Usage: python3 tools/ink_long.py --src experiments/ink-pilot/wan32
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FADE = 8


def n_frames(p: Path) -> int:
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_frames", "-of", "default=nw=1:nk=1", str(p)],
                       capture_output=True, text=True).stdout.strip()
    return int(o)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "experiments/ink-pilot/wan32"))
    a = ap.parse_args()
    src = Path(a.src)
    world = json.loads((ROOT / "experiments/ink-pilot/world-ink.json").read_text())
    out_dir = ROOT / "remotion/public/ink/clips32"
    out_dir.mkdir(parents=True, exist_ok=True)

    shots = []
    for s in world["shots"]:
        c = src / f"s{s['n']}.mp4"
        if not c.exists():
            print(f"s{s['n']}: missing 32 fps clip — skipped")
            continue
        shutil.copyfile(c, out_dir / f"s{s['n']}.mp4")
        shots.append({"n": s["n"], "file": f"ink/s{s['n']}.png", "frames": n_frames(c),
                      "kind": s.get("kind", ""), "beat": s.get("beat", ""),
                      "clip": f"ink/clips32/s{s['n']}.mp4"})

    data = {"style": world["style"], "title": f"{world['title']} — long cut", "fps": 32,
            "crossfade": FADE, "shots": shots}
    out = ROOT / "remotion/src/data/world-ink-long.json"
    out.write_text(json.dumps(data, indent=1) + "\n")
    total = sum(s["frames"] for s in shots) - FADE * (len(shots) - 1)
    print(f"wrote {out}: {len(shots)} shots, {total} f @ 32 fps = {total/32:.2f} s, "
          f"crossfade {FADE} f ({FADE/32:.2f} s), per-shot {shots[0]['frames']} f = {shots[0]['frames']/32:.2f} s")


if __name__ == "__main__":
    main()
