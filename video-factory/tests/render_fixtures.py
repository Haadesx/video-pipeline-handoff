"""Fixtures shared by the G4 render tests (spec → components → compose).

Every fixture is tiny and fully deterministic: hand-built timings and captions
documents that satisfy the G3 contracts, so the render tests never touch ffmpeg.
"""

from __future__ import annotations

import json
from pathlib import Path

FPS = 30
SPF = 1600
SCENE_FRAMES = 60  # 2 s per scene


# --- props ----------------------------------------------------------------


def terminal_props() -> dict:
    return {
        "title": "agent-runner — retry log",
        "lines": [
            {"time": "00:01.0", "kind": "ok", "text": "attempt 1 finished in 240 ms"},
            {"time": "00:02.4", "kind": "warn", "text": "attempt 2 timed out after 2.0 s"},
            {"time": "00:04.9", "kind": "fail", "text": "attempt 3 returned 503"},
            {"time": "00:05.0", "kind": "info", "text": "retrying with backoff 1.6 s"},
        ],
        "counter": {"label": "retries this hour", "to": 47},
    }


def chart_props() -> dict:
    return {
        "title": "Cost per finished job",
        "x_label": "hours since deploy",
        "note": "illustrative data — not measured",
        "series": [
            {"name": "retry loop", "color_key": "danger", "points": [1.0, 2.6, 6.4, 11.8, 18.2]},
            {"name": "bounded", "color_key": "success", "points": [1.0, 1.1, 1.15, 1.2, 1.18]},
        ],
    }


def flow_props() -> dict:
    return {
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
    }


def kinetic_props() -> dict:
    return {"lines": ["Bounded. Visible. Cheap."]}


def scene(scene_id: str, component: str, props: dict, **extra) -> dict:
    payload = {
        "id": scene_id,
        "component": component,
        "narration": f"narration/{scene_id}.txt",
        "props": props,
    }
    payload.update(extra)
    return payload


def spec_document() -> dict:
    return {
        "schema": 1,
        "episode": "g4-fixture",
        "aspect": "16:9",
        "fps": FPS,
        "scenes": [
            scene("scene-01", "TerminalPanel", terminal_props()),
            scene("scene-02", "MetricLineChart", chart_props()),
            scene(
                "scene-03",
                "FlowDiagram",
                flow_props(),
                extras=[{"component": "KineticText", "props": kinetic_props()}],
            ),
        ],
    }


# --- timings and captions -------------------------------------------------


def timings_document(scene_ids=("scene-01", "scene-02", "scene-03"), frames: int = SCENE_FRAMES) -> dict:
    scenes = []
    cursor = 0
    for scene_id in scene_ids:
        scenes.append(
            {
                "scene_id": scene_id,
                "script": "One spoken line.",
                "script_hash": "0" * 64,
                "audio_hash": "1" * 64,
                "audio_samples": frames * SPF,
                "sample_rate": 48000,
                "start_frame": cursor,
                "duration_frames": frames,
                "residual_samples": 0,
                "resampled_wav": f"resampled/{scene_id}.wav",
            }
        )
        cursor += frames
    return {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": SPF,
        "fps": FPS,
        "total_frames": cursor,
        "scenes": scenes,
    }


CUE_TEXTS = ("The job retries.", "Nobody is watching.", "The bill climbs.")


def captions_document(timings: dict | None = None) -> dict:
    timings = timings or timings_document()
    entries = []
    for position, timing in enumerate(timings["scenes"]):
        base = int(timing["start_frame"])
        cues = [
            {
                "start_s": round((base + 3) / FPS, 6),
                "end_s": round((base + 27) / FPS, 6),
                "start_frame": base + 3,
                "end_frame": base + 27,
                "text": CUE_TEXTS[position % len(CUE_TEXTS)],
            },
            {
                "start_s": round((base + 27) / FPS, 6),
                "end_s": round((base + 57) / FPS, 6),
                "start_frame": base + 27,
                "end_frame": base + 57,
                "text": f"Cue {position + 1}.{2} — second beat.",
            },
        ]
        entries.append(
            {
                "scene_id": timing["scene_id"],
                "coverage": 1.0,
                "precision": "phrase",
                "cues": cues,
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


def write_episode(
    root: Path,
    *,
    spec: dict | None = None,
    timings: dict | None = None,
    captions: dict | None = None,
) -> Path:
    """Materialise episodes/g4-fixture with scenes.json + build/{timings,captions}.json."""
    spec = spec if spec is not None else spec_document()
    timings = timings if timings is not None else timings_document(
        tuple(item["id"] for item in spec["scenes"])
    )
    captions = captions if captions is not None else captions_document(timings)

    episode = Path(root) / "episodes" / spec["episode"]
    (episode / "build").mkdir(parents=True, exist_ok=True)
    (episode / "scenes.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings, indent=2) + "\n", encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions, indent=2) + "\n", encoding="utf-8")
    return episode
