#!/usr/bin/env python3
"""G4 smoke — build a 3-scene / 6 s episode and compose it.

Offline and self-contained: hand-written timings and captions (the same
contracts G3 emits), real props, no ffmpeg, no network. Run from the repo root::

    env -u PYTHONPATH python3 verification/g4-smoke/smoke.py
    cd verification/g4-smoke/composition && npx --yes hyperframes@0.7.63 check
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from videofactory.render import compose  # noqa: E402

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
OUT = HERE / "composition"
FPS = 30
SCENE_FRAMES = 60  # 2 s per scene
SCENE_IDS = ("scene-01", "scene-02", "scene-03")


def scenes_document() -> dict:
    return {
        "schema": 1,
        "episode": "g4-smoke",
        "aspect": "16:9",
        "fps": FPS,
        "scenes": [
            {
                "id": "scene-01",
                "component": "TerminalPanel",
                "narration": "narration/scene-01.txt",
                "props": {
                    "title": "agent-runner — retry log",
                    "lines": [
                        {"time": "00:01.0", "kind": "ok", "text": "attempt 1 finished in 240 ms"},
                        {"time": "00:02.4", "kind": "warn", "text": "attempt 2 timed out after 2.0 s"},
                        {"time": "00:04.9", "kind": "fail", "text": "attempt 3 returned 503"},
                    ],
                    "counter": {"label": "retries this hour", "to": 47},
                },
            },
            {
                "id": "scene-02",
                "component": "MetricLineChart",
                "narration": "narration/scene-02.txt",
                "props": {
                    "title": "Cost per finished job",
                    "x_label": "hours since deploy",
                    "note": "illustrative data — not measured",
                    "series": [
                        {
                            "name": "unbounded retry",
                            "color_key": "danger",
                            "points": [1.0, 2.6, 6.4, 11.8, 18.2],
                        },
                        {
                            "name": "bounded retry",
                            "color_key": "success",
                            "points": [1.0, 1.1, 1.15, 1.2, 1.18],
                        },
                    ],
                },
            },
            {
                "id": "scene-03",
                "component": "FlowDiagram",
                "narration": "narration/scene-03.txt",
                "props": {
                    "nodes": [
                        {"id": "attempt", "label": "attempt"},
                        {"id": "retry", "label": "bounded retry"},
                        {"id": "spend", "label": "spend limit"},
                        {"id": "stop", "label": "stop / escalate"},
                    ],
                    "edges": [
                        {"from": "attempt", "to": "retry", "label": "on failure"},
                        {"from": "retry", "to": "spend", "label": "each attempt billed"},
                        {"from": "spend", "to": "stop", "label": "cap hit"},
                    ],
                },
                "extras": [
                    {"component": "KineticText", "props": {"lines": ["Bounded. Visible. Cheap."]}}
                ],
            },
        ],
    }


def timings_document() -> dict:
    scenes = []
    cursor = 0
    for scene_id in SCENE_IDS:
        scenes.append(
            {
                "scene_id": scene_id,
                "script": "One spoken line.",
                "script_hash": "0" * 64,
                "audio_hash": "1" * 64,
                "audio_samples": SCENE_FRAMES * 1600,
                "sample_rate": 48000,
                "start_frame": cursor,
                "duration_frames": SCENE_FRAMES,
                "residual_samples": 0,
                "resampled_wav": f"resampled/{scene_id}.wav",
            }
        )
        cursor += SCENE_FRAMES
    return {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": FPS,
        "total_frames": cursor,
        "scenes": scenes,
    }


CUE_TEXTS = {
    "scene-01": ("The job fails.", "It tries again."),
    "scene-02": ("Every retry is billed.", "Nobody is watching."),
    "scene-03": ("Bounds stop the loop.", "Then it escalates."),
}


def captions_document(timings: dict) -> dict:
    entries = []
    for timing in timings["scenes"]:
        base = int(timing["start_frame"])
        windows = ((base + 6, base + 30), (base + 30, base + 57))
        entries.append(
            {
                "scene_id": timing["scene_id"],
                "coverage": 1.0,
                "precision": "phrase",
                "cues": [
                    {
                        "start_s": round(start / FPS, 6),
                        "end_s": round(end / FPS, 6),
                        "start_frame": start,
                        "end_frame": end,
                        "text": text,
                    }
                    for (start, end), text in zip(windows, CUE_TEXTS[timing["scene_id"]])
                ],
            }
        )
    return {
        "schema": 1,
        "precision": "phrase",
        "fps": FPS,
        "total_frames": int(timings["total_frames"]),
        "max_cue_seconds": 12.0,
        "scenes": entries,
    }


def main() -> int:
    for path in (WORK, OUT):
        shutil.rmtree(path, ignore_errors=True)

    episode = WORK / "episodes" / "g4-smoke"
    (episode / "build").mkdir(parents=True, exist_ok=True)
    (episode / "scenes.json").write_text(json.dumps(scenes_document(), indent=2) + "\n", encoding="utf-8")
    timings = timings_document()
    (episode / "build" / "timings.json").write_text(json.dumps(timings, indent=2) + "\n", encoding="utf-8")
    (episode / "build" / "captions.json").write_text(
        json.dumps(captions_document(timings), indent=2) + "\n", encoding="utf-8"
    )

    result = compose.compose_episode(episode, out_dir=OUT)
    print(
        json.dumps(
            {
                "scene_count": result.scene_count,
                "duration_s": result.duration_s,
                "out_dir": str(result.out_dir),
                "files": [str(path.relative_to(result.out_dir)) for path in result.files],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
