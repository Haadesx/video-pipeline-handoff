#!/usr/bin/env python3
"""G3 gate harness — real assets, real negative controls.

Builds the timeline from the three pilot scene WAVs, builds captions from the
whisper JSON produced by whisper-cli, validates, then runs three negative
controls and writes verification/results/G3.json.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/Volumes/Auxilary/Hermes/video-factory")
sys.path.insert(0, str(ROOT / "src"))

from videofactory.audio import captions as cap  # noqa: E402
from videofactory.audio import timeline as tl  # noqa: E402

G3 = ROOT / "verification/g3"
SCENES = G3 / "scenes"
BUILD = G3 / "build"


def scene_specs(base: Path, padded_scene: Path | None = None) -> list[dict]:
    specs = []
    for n in ("01", "02", "03"):
        wav = SCENES / f"scene-{n}.wav"
        if padded_scene is not None and n == "02":
            wav = padded_scene
        specs.append({
            "scene_id": f"scene-{n}",
            "wav_path": str(wav),
            "script": (SCENES / f"scene-{n}.txt").read_text().strip(),
        })
    return specs


def asr_payloads() -> dict[str, dict]:
    return {f"scene-{n}": json.loads((SCENES / f"scene-{n}.json").read_text())
            for n in ("01", "02", "03")}


def main() -> int:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)

    timings = tl.build_timeline(scene_specs(BUILD), BUILD)
    (BUILD / "timings.json").write_text(json.dumps(timings, indent=2))
    caps = cap.build_captions(timings, asr_payloads())
    cap.write_captions(caps, BUILD / "captions.json")
    violations = cap.validate_cues(caps, timings)

    scenes = timings["scenes"]
    total_frames = timings["total_frames"]
    starts = [s["start_frame"] for s in scenes]
    durations = [s["duration_frames"] for s in scenes]
    precision = caps.get("precision")
    coverages = [round(s.get("coverage", 0), 4) for s in caps["scenes"]]
    cue_count = sum(len(s["cues"]) for s in caps["scenes"])

    # --- negative control A: a 150 ms shift must be detected ------------------
    def regroup(cues: list[dict]) -> dict:
        doc = json.loads(json.dumps(caps))
        i = 0
        for scene in doc["scenes"]:
            n = len(scene["cues"])
            scene["cues"] = cues[i:i + n]
            i += n
        return doc

    flat = [c for s in caps["scenes"] for c in s["cues"]]
    shifted = regroup(cap.shift_audio(flat, 0.150))
    shift_violations = cap.validate_cues(shifted, timings)
    shift_detected = len(shift_violations) > 0

    # --- negative control B: padded middle scene moves later offsets ---------
    padded = BUILD / "scene-02-padded.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(SCENES / "scene-02.wav"),
                    "-af", "apad=pad_dur=1.0", "-ar", "24000", "-c:a", "pcm_s16le", str(padded)],
                   check=True)
    timings_b = tl.build_timeline(scene_specs(BUILD, padded_scene=padded), BUILD / "padded")
    starts_b = [s["start_frame"] for s in timings_b["scenes"]]
    downstream_shifted = starts_b[0] == starts[0] and starts_b[2] > starts[2]
    shift_frames = starts_b[2] - starts[2]

    # --- negative control C: a duplicated ASR word forces the phrase fallback -
    dup = asr_payloads()
    tokens = dup["scene-01"]["transcription"]
    idx = next(i for i, t in enumerate(tokens) if t["text"].strip() and t["text"].startswith(" "))
    tokens.insert(idx + 1, dict(tokens[idx]))
    caps_c = cap.build_captions(timings, dup)
    phrase_fallback = caps_c.get("precision") == "phrase"
    fallback_reason = caps_c["scenes"][0].get("diagnostics", {}).get("reason")

    # --- negative control D: decreasing timestamps must be rejected ----------
    bad = json.loads(json.dumps(caps))
    cue = bad["scenes"][0]["cues"][1]
    cue["start_s"], cue["end_s"] = cue["start_s"] + 2.0, cue["start_s"] + 2.4
    bad_violations = cap.validate_cues(bad, timings)
    decreasing_detected = any(v.kind in {"monotonic", "overlap", "frame_mismatch", "out_of_bounds"}
                              for v in bad_violations)

    checks = {
        "total_frames_1975": total_frames == 1975,
        "starts_0_632_1307": starts == [0, 632, 1307],
        "durations_632_675_668": durations == [632, 675, 668],
        "word_precision": precision == "word",
        "coverage_all_1": all(c >= 0.999 for c in coverages),
        "no_validator_violations": len(violations) == 0,
        "cues_present": cue_count > 0,
        "neg_shift_detected": shift_detected,
        "neg_middle_scene_shifts_downstream": downstream_shifted,
        "neg_duplicate_word_phrase_fallback": phrase_fallback,
        "neg_decreasing_timestamps_detected": decreasing_detected,
    }

    result = {
        "gate": "G3",
        "name": "Sample-accurate sync and caption reconciliation",
        "at": "2026-11-06T17:48Z",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "measured": {
            "scenes": [{"scene_id": s["scene_id"], "audio_samples": s["audio_samples"],
                        "duration_frames": s["duration_frames"], "start_frame": s["start_frame"],
                        "residual_samples": s["residual_samples"]} for s in scenes],
            "total_frames": total_frames,
            "total_seconds": round(total_frames / 30, 3),
            "caption_precision": precision,
            "coverage_per_scene": coverages,
            "cue_count": cue_count,
            "violations": [v.as_dict() for v in violations],
            "diagnostics": [s.get("diagnostics", {}) for s in caps["scenes"]],
        },
        "thresholds": {
            "scene_boundary_tolerance_ms": 33.33,
            "cumulative_drift_max_frames": 1,
            "word_cue_tolerance_ms": 100,
            "pilot_duration_s": "65-75",
        },
        "negative_controls": {
            "shift_150ms_detected": {"detected": shift_detected,
                                     "violations": [v.as_dict() for v in shift_violations][:5]},
            "middle_scene_padding": {"detected": downstream_shifted,
                                     "scene03_shift_frames": shift_frames,
                                     "starts_before": starts, "starts_after": starts_b},
            "duplicate_word": {"detected": phrase_fallback, "precision": caps_c.get("precision"),
                               "reason": fallback_reason},
            "decreasing_timestamps": {"detected": decreasing_detected,
                                      "violations": [v.as_dict() for v in bad_violations][:5]},
        },
        "checks": checks,
        "artifacts": [
            "verification/g3/build/timings.json",
            "verification/g3/build/captions.json",
            "verification/results/G3.json",
        ],
        "blockers": [],
    }

    (ROOT / "verification/results/G3.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ("gate", "status", "measured", "checks")}, indent=2)[:2600])
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
