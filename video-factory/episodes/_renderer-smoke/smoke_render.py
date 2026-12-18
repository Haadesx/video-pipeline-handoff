#!/usr/bin/env python3
"""Real smoke render for the FFmpeg field-notes renderer.

Usage (from the repo root):
    env -u PYTHONPATH /usr/local/bin/python3 episodes/_renderer-smoke/smoke_render.py

Renders the three-scene fixture at 1080x1920 / 30 fps with burned captions and
a silent AAC track, writes ``ffmpeg-smoke.mp4`` next to this script, ffprobes
it, and saves representative frames under ``build/frames/``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from contentfactory.contracts import RenderContext  # noqa: E402
from contentfactory.renderers import ffmpeg as renderer  # noqa: E402

OUT = HERE / "ffmpeg-smoke.mp4"


def main() -> int:
    scenes = json.loads((HERE / "scenes.json").read_text(encoding="utf-8"))
    timings = json.loads((HERE / "build" / "timings.json").read_text(encoding="utf-8"))
    captions = json.loads((HERE / "build" / "captions.json").read_text(encoding="utf-8"))

    ctx = RenderContext(
        episode_dir=HERE,
        scenes=scenes,
        timings=timings,
        captions=captions,
        out_path=OUT,
        quality="smoke",
        channel={"slug": "_renderer-smoke"},
        log=lambda message: print(message, flush=True),
    )

    ok, detail = renderer.available()
    print(f"available: {ok} :: {detail}")
    if not ok:
        print("BLOCKED: no usable ffmpeg/Pillow", file=sys.stderr)
        return 2

    started = time.monotonic()
    result = renderer.render(ctx)
    elapsed = time.monotonic() - started

    print(f"RESULT video={result.video}")
    print(f"RESULT engine={result.engine}")
    print(f"RESULT details={json.dumps(result.details, sort_keys=True)}")
    print(f"RESULT wall_seconds={elapsed:.3f}")
    print(f"RESULT bytes={result.video.stat().st_size}")

    probe = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries",
            "format=duration,size:stream=index,codec_name,codec_type,width,height,"
            "r_frame_rate,avg_frame_rate,pix_fmt,nb_frames,sample_rate,channels,duration",
            "-of", "json",
            str(result.video),
        ],
        capture_output=True,
        text=True,
    )
    print("PROBE " + probe.stdout.strip())
    if probe.returncode != 0:
        print(probe.stderr, file=sys.stderr)
        return 1

    data = json.loads(probe.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    duration = float(data["format"]["duration"])
    checks = {
        "video_stream": video is not None,
        "codec_h264": bool(video and video["codec_name"] == "h264"),
        "size_1080x1920": bool(video and video["width"] == 1080 and video["height"] == 1920),
        "fps_30": bool(video and video["r_frame_rate"] == "30/1"),
        "pix_fmt_yuv420p": bool(video and video["pix_fmt"] == "yuv420p"),
        "frames_120": bool(video and int(video.get("nb_frames", 0)) == 120),
        "duration_4s": abs(duration - 4.0) < 0.1,
        "silent_aac": audio is not None and audio["codec_name"] == "aac",
    }
    for name, passed in checks.items():
        print(f"CHECK {name}={'PASS' if passed else 'FAIL'}")
    if not all(checks.values()):
        print("SMOKE FAILED", file=sys.stderr)
        return 1
    print("SMOKE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
