"""Measure a rendered video with the same instrument the Kai teardown used.

Lane 1 definitions (research/faceless-video-20261106/lanes/01-kai-explains.md §4):
  10 fps, downscale to 480 px wide, per-frame luma difference, threshold 18/255, buckets by the
  fraction of the frame that changed:
      cut    > 60 %
      layout 15-60 %
      element 3-15 %
      micro  0.1-3 %
      still  <= 0.1 %
  "moving" for the rhythm pass = > 0.4 % of pixels changed.

This exists so our render is graded against the reference channel's measured numbers instead of
against a consultant's opinion of what "should" look right.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

WIDTH = 480
FPS = 10
THRESHOLD = 18
MOVING_FRACTION = 0.004


def frames(path: Path):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,duration:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    meta = json.loads(probe.stdout)
    stream = meta["streams"][0]
    src_w, src_h = int(stream["width"]), int(stream["height"])
    height = int(round(WIDTH * src_h / src_w / 2)) * 2
    assert src_w > 0 and src_h > 0
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf",
         f"fps={FPS},scale={WIDTH}:{height},format=gray", "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE,
    )
    assert proc.stdout is not None
    size = WIDTH * height
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape(height, WIDTH)
    finally:
        proc.stdout.close()  # type: ignore[union-attr]
        proc.wait()


def measure(path: Path) -> dict:
    changed_fractions: list[float] = []
    previous = None
    for frame in frames(path):
        if previous is not None:
            diff = np.abs(frame.astype(np.int16) - previous.astype(np.int16)) > THRESHOLD
            changed_fractions.append(float(diff.mean()))
        previous = frame

    if not changed_fractions:
        raise SystemExit("no frame pairs decoded")

    n = len(changed_fractions)
    duration_s = n / FPS
    cuts = sum(1 for f in changed_fractions if f > 0.60)
    layouts = sum(1 for f in changed_fractions if 0.15 < f <= 0.60)
    elements = sum(1 for f in changed_fractions if 0.03 < f <= 0.15)
    micro = sum(1 for f in changed_fractions if 0.001 < f <= 0.03)
    still = sum(1 for f in changed_fractions if f <= 0.001)

    moving = [f > MOVING_FRACTION for f in changed_fractions]
    holds: list[float] = []
    bursts = 0
    run = 0
    for flag in moving:
        if flag:
            if run:
                holds.append(run / FPS)
            run = 0
            bursts += 1
        else:
            run += 1
    if run:
        holds.append(run / FPS)

    holds.sort()

    def pct(p):
        if not holds:
            return 0.0
        index = min(len(holds) - 1, int(round((len(holds) - 1) * p)))
        return round(holds[index], 2)

    minutes = duration_s / 60.0
    return {
        "video": str(path),
        "duration_s": round(duration_s, 2),
        "per_minute": {
            "cut": round(cuts / minutes, 2),
            "layout": round(layouts / minutes, 2),
            "element": round(elements / minutes, 2),
            "element_and_above": round((cuts + layouts + elements) / minutes, 2),
            "micro": round(micro / minutes, 2),
            "bursts": round(bursts / minutes, 2),
        },
        "share": {
            "still": round(still / n, 3),
            "moving_above_0.4pct": round(sum(moving) / n, 3),
        },
        "hold_s": {
            "median": pct(0.50),
            "p90": pct(0.90),
            "longest": round(max(holds), 2) if holds else 0.0,
        },
    }


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "final.mp4")
    result = measure(target)
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    text = json.dumps(result, indent=2)
    print(text)
    if out:
        out.write_text(text + "\n")
