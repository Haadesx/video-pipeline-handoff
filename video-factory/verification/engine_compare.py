#!/usr/bin/env python3
"""Render one identical 4 s portrait scene through all three engines.

Fair technical comparison only: same text, same 1080x1920 canvas, same 30 fps,
same 120 frames, no audio. Episode-specific videos are not comparable.
"""

from __future__ import annotations

import json
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentfactory import renderers  # noqa: E402
from contentfactory.contracts import RenderContext  # noqa: E402
from videofactory.audio import captions, timeline  # noqa: E402

EPISODE = ROOT / "episodes" / "_engine-compare"
RESULTS = ROOT / "verification" / "results"
SCRIPT = "Same scene. Three engines."
FPS = 30
SECONDS = 4


def build_fixture() -> tuple[dict, dict, dict]:
    if EPISODE.exists():
        shutil.rmtree(EPISODE)
    (EPISODE / "scenes").mkdir(parents=True)
    (EPISODE / "build").mkdir(parents=True)
    (EPISODE / "artifacts").mkdir(parents=True)
    (EPISODE / "scenes" / "scene-01.txt").write_text(SCRIPT + "\n", encoding="utf-8")
    scenes = {
        "schema": 1,
        "episode": "_engine-compare",
        "aspect": "9:16",
        "fps": FPS,
        "scenes": [
            {
                "id": "scene-01",
                "component": "KineticText",
                "narration": "scenes/scene-01.txt",
                "props": {"lines": ["Same scene.", "Three engines."]},
            }
        ],
    }
    (EPISODE / "scenes.json").write_text(json.dumps(scenes, indent=2), encoding="utf-8")
    wav = EPISODE / "artifacts" / "scene-01.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
         "-t", str(SECONDS), "-c:a", "pcm_s16le", str(wav)],
        check=True,
    )
    timings = timeline.build_timeline(
        [{"scene_id": "scene-01", "wav_path": str(wav), "script": SCRIPT}], EPISODE / "build"
    )
    document = captions.build_captions(timings, None, profile="portrait")
    captions.write_captions(document, EPISODE / "build" / "captions.json")
    return scenes, timings, document


def main() -> int:
    scenes, timings, caption_doc = build_fixture()
    RESULTS.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in ("hyperframes", "remotion", "ffmpeg"):
        out = EPISODE / "artifacts" / f"{name}.mp4"
        renderer = renderers.get(name)
        ok, detail = renderer.available()
        if not ok:
            rows.append({"engine": name, "status": "unavailable", "detail": detail})
            continue
        children_before = resource.getrusage(resource.RUSAGE_CHILDREN)
        started = time.monotonic()
        result = renderer.render(
            RenderContext(
                episode_dir=EPISODE,
                scenes=scenes,
                timings=timings,
                captions=caption_doc,
                out_path=out,
                quality="high",
                channel={"format": {"width": 1080, "height": 1920, "fps": FPS}},
                log=print,
            )
        )
        wall = time.monotonic() - started
        children_after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (children_after.ru_utime - children_before.ru_utime) + (
            children_after.ru_stime - children_before.ru_stime
        )
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_name,width,height,pix_fmt,r_frame_rate,nb_frames",
             "-show_entries", "format=duration,size", "-of", "json", str(result.video)],
            capture_output=True, text=True, check=True,
        )
        info = json.loads(probe.stdout)
        stream = info["streams"][0] if info.get("streams") else {}
        rows.append(
            {
                "engine": name,
                "status": "ok",
                "video": str(result.video),
                "wall_s": round(wall, 3),
                "child_cpu_s": round(cpu, 3),
                "bytes": int(info["format"]["size"]),
                "duration_s": float(info["format"]["duration"]),
                "codec": stream.get("codec_name"),
                "size": f"{stream.get('width')}x{stream.get('height')}",
                "pix_fmt": stream.get("pix_fmt"),
                "fps": stream.get("r_frame_rate"),
                "frames": stream.get("nb_frames"),
                "details": result.details,
            }
        )
        print(f"{name}: {wall:.2f}s wall, {cpu:.2f}s child CPU, {info['format']['size']} bytes")

    document = {
        "schema": 1,
        "scene": "KineticText: 'Same scene. Three engines.'",
        "canvas": "1080x1920, 30 fps, 120 frames, 4 s, no audio",
        "rows": rows,
    }
    (RESULTS / "engine-compare.json").write_text(json.dumps(document, indent=2), encoding="utf-8")
    lines = [
        "# Identical-scene engine comparison",
        "",
        "Canvas: 1080x1920, 30 fps, 120 frames (4 s), no audio.",
        "",
        "| Engine | Wall s | Child CPU s | Bytes | Codec | Size | FPS | Frames |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        if row["status"] != "ok":
            lines.append(f"| {row['engine']} | unavailable | — | — | — | — | — | — |")
            continue
        lines.append(
            f"| {row['engine']} | {row['wall_s']} | {row['child_cpu_s']} | {row['bytes']} | "
            f"{row['codec']} | {row['size']} | {row['fps']} | {row['frames']} |"
        )
    (RESULTS / "engine-compare.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
