"""Content-factory verify stage: every §7 threshold, honestly reported.

The videos here are generated locally with ffmpeg lavfi sources — a real decode
and a real loudness measurement, not a mocked one. The 2 s clip must fail the
duration/resolution gates while still producing a contact sheet; the 30 s clip
is built to spec and must pass every executed check.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import verify as stage

SCRIPT = "Retries are not progress and your budget can stop them today"
WORDS = SCRIPT.split()


def make_video(path: Path, *, seconds: float, width: int, height: int, lufs: float | None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=0x304050:s={width}x{height}:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
    ]
    if lufs is not None:
        command += ["-af", f"loudnorm=I={lufs}:TP=-2:LRA=11"]
    command += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", str(path),
    ]
    subprocess.run(command, check=True)
    return path


def make_episode(tmp_path: Path, *, seconds: float, width: int, height: int, lufs: float | None) -> Path:
    episode = tmp_path / "episode"
    (episode / "artifacts").mkdir(parents=True)
    (episode / "build").mkdir()
    make_video(episode / "artifacts" / "final.mp4", seconds=seconds, width=width, height=height, lufs=lufs)
    return episode


def write_captions(episode: Path, *, seconds: float) -> None:
    frames = int(round(seconds * 30))
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": 30,
        "total_frames": frames,
        "scenes": [
            {
                "scene_id": "scene-01",
                "script": SCRIPT,
                "script_hash": "0" * 64,
                "audio_hash": "1" * 64,
                "audio_samples": frames * 1600,
                "sample_rate": 48000,
                "start_frame": 0,
                "duration_frames": frames,
                "residual_samples": 0,
                "resampled_wav": "resampled/00-scene-01.wav",
            }
        ],
    }
    captions = {
        "schema": 1,
        "precision": "word",
        "caption_mode": "phrase",
        "layout_profile": "landscape",
        "fps": 30,
        "total_frames": frames,
        "max_cue_seconds": 12.0,
        "scenes": [
            {
                "scene_id": "scene-01",
                "coverage": 1.0,
                "precision": "word",
                "caption_mode": "phrase",
                "segmentation": "word",
                "cues": [
                    {
                        "start_s": 0.0,
                        "end_s": seconds,
                        "start_frame": 0,
                        "end_frame": frames,
                        "text": SCRIPT,
                    }
                ],
                "word_cues": [],
                "diagnostics": {
                    "script_units": len(WORDS),
                    "asr_units": len(WORDS),
                    "matched_units": len(WORDS),
                    "coverage": 1.0,
                    "asr_precision": 1.0,
                    "unmatched_script": 0,
                    "unmatched_asr": 0,
                    "fallback_reason": None,
                    "reason": None,
                    "clamped_cues": 0,
                    "snapped_cues": 0,
                    "presentation_cues": 1,
                    "word_cues": 0,
                    "start_frame": 0,
                    "duration_frames": frames,
                },
            }
        ],
        "diagnostics": {
            "coverage_threshold": 1.0,
            "precision_threshold": 1.0,
            "clamped_cues": 0,
            "snapped_cues": 0,
            "presentation_cues": 1,
            "word_cues": 0,
            "fallback_scenes": [],
            "scenes": [],
        },
    }
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")


def context(episode: Path) -> StageContext:
    return StageContext(
        episode_dir=episode,
        slug="episode",
        channel={"voice": "af_heart", "format": {"min_seconds": 30, "max_seconds": 60}},
        config={"render": {"default": "hyperframes"}},
        stage="verify",
    )


def checks_by_name(report: dict) -> dict[str, dict]:
    return {check["name"]: check for check in report["checks"]}


def test_tiny_video_fails_the_gates_but_still_reports_everything(tmp_path):
    episode = make_episode(tmp_path, seconds=2.0, width=1920, height=1080, lufs=None)

    result = stage.run(context(episode))

    report_path = episode / "qa" / "report.json"
    assert report_path.is_file()
    report = json.loads(report_path.read_text(encoding="utf-8"))

    assert report["overall"] == "fail"
    assert result.artifact == "qa/report.json"
    assert result.metrics["overall"] == "fail"
    assert result.metrics["checks"] == len(report["checks"])

    checks = checks_by_name(report)
    assert checks["duration"]["status"] == "fail"
    assert checks["resolution"]["status"] == "fail"
    assert checks["fps"]["status"] == "pass"
    assert checks["contact_sheet"]["status"] == "pass"
    assert checks["text_collisions"]["status"] == "skipped"

    # thresholds mirror architecture §7 and are visible in the report
    thresholds = report["thresholds"]
    assert thresholds["width"] == 1080 and thresholds["height"] == 1920
    assert thresholds["fps"] == 30
    assert thresholds["integrated_lufs"] == -14.0
    assert thresholds["lufs_tolerance"] == 1.0
    assert thresholds["true_peak_dbtp"] == -1.0
    assert thresholds["av_offset_s"] == 0.1
    assert thresholds["caption_coverage"] == 0.9
    assert thresholds["black_frame_max_s"] == 0.5

    assert (episode / "qa" / "contact-sheet.jpg").is_file()
    assert (episode / "qa" / "contact-sheet.jpg").stat().st_size > 0

    # no check is silently green: each is pass, fail, or an explicit skip
    assert {check["status"] for check in report["checks"]} <= {"pass", "fail", "skipped"}
    # loudness was actually measured (a number), not skipped
    assert isinstance(report["measured"]["integrated_lufs"], float)
    assert isinstance(report["measured"]["true_peak_dbtp"], float)


def test_spec_video_passes_every_executed_check(tmp_path):
    episode = make_episode(tmp_path, seconds=30.0, width=1080, height=1920, lufs=-14.0)
    write_captions(episode, seconds=30.0)

    result = stage.run(context(episode))

    report = json.loads((episode / "qa" / "report.json").read_text(encoding="utf-8"))
    checks = checks_by_name(report)

    assert report["overall"] in {"pass", "pass_with_skips"}
    assert result.metrics["overall"] == report["overall"]

    for name in (
        "duration",
        "resolution",
        "fps",
        "pixel_format",
        "audio_stream",
        "loudness",
        "true_peak",
        "av_offset",
        "caption_coverage",
        "black_frames",
        "contact_sheet",
    ):
        assert checks[name]["status"] == "pass", f"{name}: {checks[name]}"

    assert abs(report["measured"]["integrated_lufs"] + 14.0) <= 1.0
    assert report["measured"]["true_peak_dbtp"] <= -1.0
    assert report["measured"]["caption_coverage"] >= 0.90


def test_missing_video_fails_closed(tmp_path):
    episode = tmp_path / "episode"
    (episode / "artifacts").mkdir(parents=True)

    with pytest.raises(StageError) as error:
        stage.run(context(episode))
    assert "final.mp4" in str(error.value)
