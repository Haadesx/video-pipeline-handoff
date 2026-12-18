#!/usr/bin/env python3
"""G2 audio gate: validate, measure loudness, and master narration to broadcast targets.

Usage:
  g2_check.py analyze <wav>          -> JSON with duration, sample rate, integrated LUFS, true peak, verdict
  g2_check.py master <in> <out>      -> two-pass loudnorm to -14 LUFS / -1 dBTP at 48 kHz, then re-measure

Gates (from MISSION-V1 G2/G5):
  integrated loudness  -14 LUFS +/- 1 LU
  true peak            <= -1 dBTP
  file valid, non-empty, positive duration
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

TARGET_I = -14.0
TARGET_TP = -1.0        # gate: true peak must be at or below this
MASTER_TP = -2.0        # encode margin: aim below the gate so measurement noise cannot fail it
TOLERANCE_LU = 1.0


def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def probe(path: Path) -> dict:
    out = run([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,sample_rate,channels,duration,bits_per_sample",
        "-of", "json", str(path),
    ])
    streams = json.loads(out).get("streams") or []
    if not streams:
        return {"valid": False, "reason": "no audio stream"}
    s = streams[0]
    duration = float(s.get("duration") or 0)
    return {
        "valid": duration > 0,
        "codec": s.get("codec_name"),
        "sample_rate": int(s.get("sample_rate") or 0),
        "channels": int(s.get("channels") or 0),
        "bits_per_sample": int(s.get("bits_per_sample") or 0),
        "duration_s": round(duration, 3),
        "bytes": path.stat().st_size,
    }


def loudness(path: Path) -> dict:
    """Measure integrated loudness and true peak with the loudnorm analyser."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
         "-af", f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA=11:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True,
    )
    text = proc.stderr
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", text, re.S)
    if not m:
        raise RuntimeError(f"loudnorm produced no measurement:\n{text[-800:]}")
    raw = json.loads(m.group(0))
    return {
        "input_i": float(raw["input_i"]),
        "input_tp": float(raw["input_tp"]),
        "input_lra": float(raw["input_lra"]),
        "input_thresh": float(raw["input_thresh"]),
        "target_offset": float(raw["target_offset"]),
        "raw": raw,
    }


def verdict(info: dict, loud: dict) -> dict:
    checks = {
        "file_valid": bool(info.get("valid")),
        "duration_positive": info.get("duration_s", 0) > 0.5,
        "loudness_in_tolerance": abs(loud["input_i"] - TARGET_I) <= TOLERANCE_LU,
        "true_peak_ok": loud["input_tp"] <= TARGET_TP,
        "not_silent": loud["input_i"] > -50.0,
    }
    return {"checks": checks, "pass": all(checks.values())}


def analyze(path: Path) -> dict:
    info = probe(path)
    if not info["valid"]:
        return {"path": str(path), "info": info, "pass": False,
                "reason": "invalid or empty audio", "checks": {"file_valid": False}}
    loud = loudness(path)
    v = verdict(info, loud)
    return {
        "path": str(path),
        "info": info,
        "measured": {"integrated_lufs": loud["input_i"], "true_peak_dbtp": loud["input_tp"],
                     "lra_lu": loud["input_lra"]},
        "targets": {"integrated_lufs": TARGET_I, "tolerance_lu": TOLERANCE_LU,
                    "true_peak_dbtp": TARGET_TP},
        "checks": v["checks"],
        "pass": v["pass"],
    }


def master(src: Path, dst: Path) -> dict:
    first = loudness(src)
    af = (
        f"loudnorm=I={TARGET_I}:TP={MASTER_TP}:LRA=11:"
        f"measured_I={first['input_i']}:measured_TP={first['input_tp']}:"
        f"measured_LRA={first['input_lra']}:measured_thresh={first['input_thresh']}:"
        f"offset={first['target_offset']}:linear=true:print_format=json"
    )
    run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", str(src),
         "-af", af, "-ar", "48000", "-c:a", "pcm_s16le", str(dst)])
    after = analyze(dst)
    after["masters"] = {"source": str(src), "output": str(dst),
                        "source_lufs": first["input_i"], "source_tp": first["input_tp"]}
    return after


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd, path = sys.argv[1], Path(sys.argv[2])
    if cmd == "analyze":
        result = analyze(path)
    elif cmd == "master":
        result = master(path, Path(sys.argv[3]))
    else:
        print(f"unknown command: {cmd}")
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result.get("pass") else 1


if __name__ == "__main__":
    sys.exit(main())
