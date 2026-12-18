#!/usr/bin/env python3
"""ink_animate.py — attach Wan 2.2 i2v clips to an ink world and pick the motion window.

For every shot in world.json that has a clip (experiments/ink-pilot/wan/sN.mp4,
720x1280 16 fps 49 f): measure the frame-diff motion curve (90x160 grey), choose
the window of the shot's own length that holds the most motion (so the gesture
lands inside the cut), copy the clip to remotion/public/ink/clips/sN.mp4, and write
the render data (remotion/src/data/world-ink.json) with `clip` + `clipStart`.

Usage: python3 tools/ink_animate.py experiments/ink-pilot/world-ink.json
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CLIP_FPS = 16


def motion_curve(path: Path):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=90:160", "-f", "rawvideo",
         "-pix_fmt", "gray", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 160, 90).astype(np.float32)
    return np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("world")
    ap.add_argument("--clips", default=str(ROOT / "experiments/ink-pilot/wan"))
    a = ap.parse_args()

    world = json.loads(Path(a.world).read_text())
    clips_src = Path(a.clips)
    out_dir = ROOT / "remotion/public/ink/clips"
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for s in world["shots"]:
        s.setdefault("file", f"ink/s{s['n']}.png")   # world.json from style_plan has no file field
        src = clips_src / f"s{s['n']}.mp4"
        if not src.exists():
            print(f"s{s['n']}: no clip — still only")
            continue
        dif = motion_curve(src)                      # length 48
        need = max(2, round(s["frames"] / 24 * CLIP_FPS))   # source frames to cover the shot
        need = min(need, len(dif))
        sums = np.convolve(dif, np.ones(need), "valid")     # window sums, indices = start
        start = int(np.argmax(sums))
        dst = out_dir / f"s{s['n']}.mp4"
        # pre-trim with ffmpeg: Remotion 4.0.548's OffthreadVideo trimBefore froze the
        # picture at the trim point in our render; a cut clip just plays from frame 0.
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start / CLIP_FPS:.5f}", "-i", str(src),
                        "-frames:v", str(need), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                        "-an", str(dst)], check=True)
        s["clip"] = f"ink/clips/s{s['n']}.mp4"
        s["clipStart"] = 0
        rows.append((s["n"], len(dif) + 1, need, start, round(float(sums[start]), 1),
                     round(float(dif.mean()), 1)))

    data = {"style": world["style"], "title": world["title"], "fps": world["fps"],
            "shots": [{k: s.get(k) for k in ("n", "file", "frames", "kind", "beat", "clip", "clipStart") if s.get(k) is not None}
                      for s in world["shots"]]}
    (ROOT / "remotion/src/data/world-ink.json").write_text(json.dumps(data, indent=1) + "\n")
    Path(a.world).write_text(json.dumps(world, indent=1) + "\n")
    for r in rows:
        print(f"s{r[0]}: clip 49f → need {r[2]} src f (={r[2]/CLIP_FPS:.2f}s) → start {r[3]} "
              f"(window motion {r[4]}, clip mean {r[5]})")
    print(f"clips attached: {len(rows)}/{len(world['shots'])}")


if __name__ == "__main__":
    main()
