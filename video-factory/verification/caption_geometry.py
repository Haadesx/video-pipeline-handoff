#!/usr/bin/env python3
"""Caption geometry gate — proves where the subtitle plate actually renders.

Method: both composition variants (with and without the caption layer) are
snapshotted to PNG at the same timestamps, so the comparison is lossless. The
pairs are differenced and the bounding box of the difference is the plate's real
position in composition coordinates — no CSS inspection, no geometry assumptions.

Hard gate (consult spec Q03/Q04/Q22): the plate must stay inside the landscape
safe box from config/production.yaml (x 240..1680, y 820..984).

Usage:
    python3 verification/caption_geometry.py --captioned <proj> --clean <proj>
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path("/Volumes/Auxilary/Hermes/video-factory")
PIN = "0.7.63"
CUE_FILE = ROOT / "episodes/retry-loop-pilot/build/captions.json"


def sample_times(step: int = 4) -> list[float]:
    """Cue midpoints, plus each scene's first and last cue, quantised to 0.1 s."""
    doc = json.loads(CUE_FILE.read_text())
    times: list[float] = []
    for scene in doc["scenes"]:
        cues = scene.get("cues") or []
        for index, cue in enumerate(cues):
            if index % step and index not in (0, len(cues) - 1):
                continue
            mid = (cue["start_s"] + cue["end_s"]) / 2
            times.append(round(mid, 1))
    return sorted(set(times))


def snapshot(project: Path, out: Path, times: list[float]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.png"):
        stale.unlink()
    cmd = ["npx", "--yes", f"hyperframes@{PIN}", "snapshot", str(project),
           "-o", str(out), "--at", ",".join(f"{t:.1f}" for t in times),
           "--no-end", "--describe", "false"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"snapshot failed for {project}: {proc.stderr[-500:]}")


def diff_bbox(a: Path, b: Path) -> dict | None:
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(a), "-i", str(b),
           "-filter_complex", "[0:v][1:v]blend=all_mode=difference,bbox=min_val=24",
           "-frames:v", "1", "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        m = re.search(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", line)
        if m:
            return {"x1": int(m.group(1)), "x2": int(m.group(2)),
                    "y1": int(m.group(3)), "y2": int(m.group(4))}
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--captioned", required=True)
    ap.add_argument("--clean", required=True)
    ap.add_argument("--step", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "verification/results/caption-geometry.json"))
    args = ap.parse_args()

    preset = yaml.safe_load((ROOT / "config/production.yaml").read_text())
    x0, y0, x1, y1 = preset["captions"]["landscape"]["safe_box"]

    times = sample_times(args.step)
    tmp = ROOT / "verification/caption-geometry/snaps"
    cap_dir, clean_dir = tmp / "captioned", tmp / "clean"
    snapshot(Path(args.captioned), cap_dir, times)
    snapshot(Path(args.clean), clean_dir, times)

    pairs = []
    for cap_png in sorted(cap_dir.glob("*.png")):
        clean_png = clean_dir / cap_png.name
        if clean_png.is_file():
            pairs.append((cap_png, clean_png))
    if not pairs:
        print("no matching snapshot pairs — nothing could be compared")
        return 2

    frames, outside = [], []
    for cap_png, clean_png in pairs:
        box = diff_bbox(cap_png, clean_png)
        if not box or box["x2"] <= box["x1"]:
            continue
        box["file"] = cap_png.name
        frames.append(box)
        if (box["x1"] < x0 - 2 or box["x2"] > x1 + 2
                or box["y1"] < y0 - 2 or box["y2"] > y1 + 2):
            outside.append(box)

    ys = sorted(f["y1"] for f in frames)
    bottoms = sorted(f["y2"] for f in frames)
    result = {
        "gate": "Q03/Q04/Q22",
        "name": "caption plate geometry",
        "status": "PASS" if frames and not outside else "FAIL",
        "safe_box": [x0, y0, x1, y1],
        "timestamps": len(times),
        "frames_with_caption": len(frames),
        "y_top_min": ys[0] if ys else None,
        "y_top_median": ys[len(ys) // 2] if ys else None,
        "y_bottom_max": bottoms[-1] if bottoms else None,
        "x_min": min((f["x1"] for f in frames), default=None),
        "violations": outside[:5],
        "violation_count": len(outside),
        "method": "lossless PNG snapshot pairs, difference bounding box (ffmpeg bbox)",
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in
                      ("status", "safe_box", "frames_with_caption", "y_top_min",
                       "y_top_median", "y_bottom_max", "violation_count")}, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
