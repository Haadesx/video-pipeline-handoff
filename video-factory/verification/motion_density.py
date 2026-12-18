#!/usr/bin/env python3
"""Motion density — how often the picture actually changes.

A 60 s explainer that holds one layout for 20 s measures as "static" no matter how
polished the typography is. This samples the encoded video, diffs consecutive
frames, and reports:

  * change events per minute (a peak above --threshold in mean abs diff)
  * longest run of near-identical frames (the "dead screen" measure)
  * coverage: share of the runtime that is in motion at all

Usage:
    python3 verification/motion_density.py episodes/<ep>/artifacts/final.mp4 \
        --out verification/results/motion-density.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

FPS_SAMPLE = 5
SIZE = "320x180"


def sample_frames(path: Path) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        pattern = str(Path(tmp) / "f%05d.png")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(path),
             "-vf", f"fps={FPS_SAMPLE},scale={SIZE}", pattern],
            check=True,
        )
        files = sorted(Path(tmp).glob("f*.png"))
        if not files:
            raise SystemExit("no frames decoded")
        try:
            from PIL import Image
        except ImportError:  # pragma: no cover
            raise SystemExit("Pillow required: pip install pillow")
        return np.stack([
            np.asarray(Image.open(f).convert("L"), dtype=np.float32) for f in files
        ])


def analyse(path: Path, threshold: float = 1.5) -> tuple[dict, list[float]]:
    frames = sample_frames(path)
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    duration = len(frames) / FPS_SAMPLE
    events = int((diffs > threshold).sum())

    longest = 0
    run = 0
    for d in diffs:
        if d <= threshold:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    moving = float((diffs > 0.05).mean())
    return {
        "duration_s": round(duration, 3),
        "sampled_frames": int(len(frames)),
        "sample_fps": FPS_SAMPLE,
        "threshold_mean_abs_diff": threshold,
        "change_events": events,
        "change_events_per_min": round(events / duration * 60, 2) if duration else None,
        "longest_static_run_s": round(longest / FPS_SAMPLE, 3),
        "motion_coverage": round(moving, 3),
        "mean_diff": round(float(diffs.mean()), 3),
        "p95_diff": round(float(np.percentile(diffs, 95)), 3),
    }, [round(float(d), 3) for d in diffs]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--threshold", type=float, default=1.5)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    video = Path(args.video)
    report, diffs = analyse(video, args.threshold)
    report["video"] = str(video)
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
