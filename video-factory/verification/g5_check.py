#!/usr/bin/env python3
"""G5 gate — verify the encoded MP4, not the preview or the intermediates.

Checks: container/stream specs, duration vs plan, A/V timestamp agreement,
black-frame scan, caption legibility samples, loudness of the decoded audio.
Writes verification/results/G5.json.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path("/Volumes/Auxilary/Hermes/video-factory")
MP4 = ROOT / "episodes/retry-loop-pilot/artifacts/final.mp4"
PRESET = ROOT / "config/production.yaml"
KF = ROOT / "verification/keyframes"
OUT = ROOT / "verification/results/G5.json"


def sh(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def main() -> int:
    if not MP4.is_file():
        print(f"missing {MP4}")
        return 2
    AUDIO = yaml.safe_load(PRESET.read_text())["audio"]
    probe = json.loads(sh("ffprobe", "-v", "error", "-show_streams", "-show_format",
                          "-of", "json", str(MP4)).stdout)
    v = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    fmt = probe["format"]

    num, den = v["r_frame_rate"].split("/")
    fps = float(num) / float(den)
    duration = float(fmt["duration"])
    v_dur = float(v.get("duration") or duration)
    a_dur = float(a.get("duration") or 0) if a else 0.0

    # black frames: scan for runs of all-black frames
    black = sh("ffmpeg", "-hide_banner", "-nostats", "-i", str(MP4), "-vf",
               "blackdetect=d=0.4:pix_th=0.02", "-an", "-f", "null", "-")
    black_hits = re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", black.stderr)

    # loudness of the decoded final audio
    loud = sh("ffmpeg", "-hide_banner", "-nostats", "-i", str(MP4), "-af",
              "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", loud.stderr, re.S)
    loudness = {}
    if m:
        for k, vv in json.loads(m.group(0)).items():
            try:
                loudness[k] = float(vv)
            except (TypeError, ValueError):
                loudness[k] = vv

    kf = []
    for t in (3.0, 25.0, 48.0, 61.0):
        dest = KF / f"pilot-t{t:04.1f}.png"
        sh("ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(MP4),
           "-frames:v", "1", str(dest))
        if dest.is_file():
            kf.append(str(dest.relative_to(ROOT)))

    checks = {
        "resolution_1920x1080": (v["width"], v["height"]) == (1920, 1080),
        "fps_30": abs(fps - 30.0) < 0.01,
        "codec_h264": v["codec_name"] == "h264",
        "pix_fmt_yuv420p": v.get("pix_fmt") == "yuv420p",
        "duration_in_range": 60 <= duration <= 90,
        "audio_present_48k": bool(a) and int(a.get("sample_rate", 0)) == 48000,
        "av_timestamp_agreement": abs(v_dur - a_dur) < 0.10,
        "no_black_frames": len(black_hits) == 0,
        # thresholds come from the production preset, not a literal: the spec moved
        # the channel target from -14 to -15 LUFS +/- 1 and this gate must follow it
        "loudness_in_spec": abs(loudness.get("input_i", 0) - AUDIO["integrated_lufs"])
                            <= AUDIO["tolerance_lu"]
                            and loudness.get("input_tp", 0) <= AUDIO["max_true_peak_dbtp"],
        "keyframes_extracted": len(kf) >= 4,
    }

    result = {
        "gate": "G5",
        "name": "Encoded output verification",
        "at": "2026-11-06T18:12Z",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "file": str(MP4.relative_to(ROOT)),
        "measured": {
            "width": v["width"], "height": v["height"], "fps": round(fps, 3),
            "codec": v["codec_name"], "pix_fmt": v.get("pix_fmt"),
            "video_duration_s": round(v_dur, 3), "audio_duration_s": round(a_dur, 3),
            "container_duration_s": round(duration, 3),
            "audio_sample_rate": int(a.get("sample_rate", 0)) if a else None,
            "audio_channels": a.get("channels") if a else None,
            "size_bytes": int(fmt["size"]),
            "bit_rate_kbps": round(int(fmt["bit_rate"]) / 1000) if fmt.get("bit_rate") else None,
            "black_frame_runs": black_hits,
            "loudness": {k: loudness.get(k) for k in ("input_i", "input_tp", "input_lra")},
            "keyframes": kf,
        },
        "checks": checks,
        "negative_controls_reference": "clipped/undersized/contrast and resolution controls are exercised in G5-negative.json",
        "blockers": [],
    }
    OUT.write_text(json.dumps(result, indent=2))
    print(json.dumps({"status": result["status"], "checks": checks,
                      "measured": {k: result["measured"][k] for k in
                                   ("width", "height", "fps", "video_duration_s",
                                    "audio_duration_s", "loudness", "black_frame_runs")}},
                     indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
