#!/usr/bin/env python3
"""Voice performance measurements — the numbers behind "it sounds flat".

Reports, per narration section: RMS level, crest factor, peak, pause count and
pause distribution, silence ratio, speaking rate. Then the spread across
sections, which is the direct indicator of whether the delivery changes energy
where the script changes intent.

Usage:
    python3 verification/voice_dynamics.py episodes/<ep>/artifacts/narration-mastered.wav \
        --timings episodes/<ep>/build/timings.json --out verification/results/voice-dynamics.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def astats(path: Path, start: float | None = None, dur: float | None = None) -> dict:
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", str(path), "-af", "astats=metadata=1:reset=0", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    out: dict[str, float] = {}
    for key, pattern in (
        ("rms_db", r"RMS level dB:\s*(-?[0-9.]+)"),
        ("peak_db", r"Peak level dB:\s*(-?[0-9.]+)"),
        ("crest", r"Crest factor:\s*(-?[0-9.]+)"),
        ("flat_factor", r"Flat factor:\s*(-?[0-9.]+)"),
    ):
        hits = re.findall(pattern, err)
        if hits:
            out[key] = float(hits[-1])
    return out


def pauses(path: Path, start: float | None = None, dur: float | None = None,
           noise_db: int = -35, min_s: float = 0.25) -> list[dict]:
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", str(path), "-af", f"silencedetect=n={noise_db}dB:d={min_s}", "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[0-9.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*(-?[0-9.]+)", err)]
    return [{"start": s, "end": e, "duration": round(e - s, 3)} for s, e in zip(starts, ends)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--timings")
    ap.add_argument("--out", default=None)
    ap.add_argument("--min-pause", type=float, default=0.25)
    args = ap.parse_args()

    wav = Path(args.wav)
    sections = []
    if args.timings:
        timings = json.loads(Path(args.timings).read_text())
        elapsed = 0.0
        for scene in timings["scenes"]:
            dur = scene["duration_frames"] / timings["fps"]
            sections.append({"id": scene["scene_id"], "start": round(elapsed, 3), "duration": round(dur, 3)})
            elapsed += dur

    report = {"file": str(wav), "sections": [], "whole": {}}
    report["whole"] = {**astats(wav), "pauses": len(pauses(wav, min_s=args.min_pause))}

    for sec in sections:
        stats = astats(wav, sec["start"], sec["duration"])
        ps = pauses(wav, sec["start"], sec["duration"], min_s=args.min_pause)
        speech = sec["duration"] - sum(p["duration"] for p in ps)
        report["sections"].append({
            **sec,
            **stats,
            "pause_count": len(ps),
            "pause_total_s": round(sum(p["duration"] for p in ps), 3),
            "pause_max_s": round(max((p["duration"] for p in ps), default=0.0), 3),
            "silence_ratio": round(1 - speech / sec["duration"], 4) if sec["duration"] else None,
        })

    if report["sections"]:
        rms = [s["rms_db"] for s in report["sections"] if "rms_db" in s]
        crest = [s["crest"] for s in report["sections"] if "crest" in s]
        pauses_pm = [s["pause_count"] / (s["duration"] / 60) for s in report["sections"]]
        report["spread"] = {
            "rms_db_range": round(max(rms) - min(rms), 3) if rms else None,
            "crest_range": round(max(crest) - min(crest), 3) if crest else None,
            "pauses_per_minute": [round(p, 1) for p in pauses_pm],
        }

    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
