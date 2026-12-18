"""Verify stage — every architecture §7 threshold, measured on ``final.mp4``.

Nothing here trusts an upstream stage's claim: duration/resolution/fps come from
ffprobe, loudness from the G2 loudnorm measurement, black runs from a real
blackdetect scan, caption coverage from the reconciled captions document. A
check that cannot run is reported as ``skipped`` with a reason — never green.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

from videofactory.audio import captions as caption_module

from ..contracts import StageContext, StageError, StageResult, sha256_file

REPO_ROOT = Path(__file__).resolve().parents[3]
G2_CHECK = REPO_ROOT / "verification" / "g2" / "g2_check.py"
COLLISION_GATE = REPO_ROOT / "verification" / "collision_gate.mjs"
NODE = shutil.which("node") or "node"

WIDTH = 1080
HEIGHT = 1920
FPS = 30.0
PIX_FMT = "yuv420p"
INTEGRATED_LUFS = -14.0
LUFS_TOLERANCE = 1.0
TRUE_PEAK_DBTP = -1.0
AV_OFFSET_S = 0.1
CAPTION_COVERAGE = 0.90
BLACK_FRAME_MAX_S = 0.5
CONTACT_FRAMES = 6
CONTACT_COLUMNS = 3
DEFAULT_MIN_SECONDS = 30.0
DEFAULT_MAX_SECONDS = 60.0
COLLISION_MIN_TEXT = 20
SRT_DRIFT_TOLERANCE_S = 0.05

PROBE_TIMEOUT_S = 120
LOUDNESS_TIMEOUT_S = 600
BLACKDETECT_TIMEOUT_S = 600
CONTACT_TIMEOUT_S = 300
COLLISION_TIMEOUT_S = 900


# --- helpers --------------------------------------------------------------


def _tail(text: str, limit: int = 12) -> str:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return "\n".join(lines[-limit:])


def _check(name: str, threshold: Any, measured: Any, passed: bool, detail: str = "") -> dict:
    return {
        "name": name,
        "threshold": threshold,
        "measured": measured,
        "status": "pass" if passed else "fail",
        "detail": detail,
    }


def _skipped(name: str, threshold: Any, reason: str) -> dict:
    return {
        "name": name,
        "threshold": threshold,
        "measured": None,
        "status": "skipped",
        "detail": reason,
    }


def _g2() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cf_g2_check", G2_CHECK)
    if spec is None or spec.loader is None:
        raise StageError(f"verify: cannot load the G2 checker at {G2_CHECK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe_video(path: Path) -> dict[str, Any]:
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        timeout=PROBE_TIMEOUT_S,
    )
    if completed.returncode != 0:
        raise StageError(f"verify: ffprobe failed for {path}:\n{_tail(completed.stderr)}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StageError(f"verify: ffprobe returned invalid JSON for {path}: {exc}") from exc

    streams = payload.get("streams") or []
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    if video is None:
        raise StageError(f"verify: {path} has no video stream")

    numerator, _, denominator = str(video.get("r_frame_rate") or "0/1").partition("/")
    try:
        fps = float(numerator) / float(denominator or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 0.0

    fmt = payload.get("format") or {}
    return {
        "video": video,
        "audio": audio,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(fps, 3),
        "pix_fmt": video.get("pix_fmt"),
        "video_codec": video.get("codec_name"),
        "video_duration_s": round(float(video.get("duration") or fmt.get("duration") or 0.0), 3),
        "audio_duration_s": round(float((audio or {}).get("duration") or 0.0), 3),
        "audio_sample_rate": int((audio or {}).get("sample_rate") or 0),
        "duration_s": round(float(fmt.get("duration") or 0.0), 3),
        "bytes": int(fmt.get("size") or path.stat().st_size),
    }


def black_runs(path: Path) -> list[float]:
    """Durations of black runs >= 0.5 s reported by ffmpeg's blackdetect."""
    completed = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats",
            "-i", str(path),
            "-vf", f"blackdetect=d={BLACK_FRAME_MAX_S}:pix_th=0.02",
            "-an", "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        timeout=BLACKDETECT_TIMEOUT_S,
    )
    if completed.returncode != 0:
        raise StageError(f"verify: blackdetect failed:\n{_tail(completed.stderr)}")
    runs = []
    for start, end in re.findall(
        r"black_start:([0-9.]+)\s+black_end:([0-9.]+)", completed.stderr
    ):
        runs.append(round(float(end) - float(start), 3))
    return runs


def contact_sheet(path: Path, output: Path, *, duration: float, fps: float) -> bool:
    """Six evenly spaced frames tiled 3x2 (architecture §7 review aid)."""
    output.parent.mkdir(parents=True, exist_ok=True)
    total = max(CONTACT_FRAMES, int(round(duration * fps)))
    picks = sorted(
        {
            min(total - 1, int(round((index + 0.5) * total / CONTACT_FRAMES)))
            for index in range(CONTACT_FRAMES)
        }
    )
    select = "+".join(f"eq(n\\,{frame})" for frame in picks)
    rows = (CONTACT_FRAMES + CONTACT_COLUMNS - 1) // CONTACT_COLUMNS
    completed = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(path),
            "-vf", f"select='{select}',scale=360:-1,tile={CONTACT_COLUMNS}x{rows}",
            "-fps_mode", "passthrough",
            "-frames:v", "1",
            str(output),
        ],
        capture_output=True,
        text=True,
        timeout=CONTACT_TIMEOUT_S,
    )
    if completed.returncode != 0:
        raise StageError(f"verify: contact sheet failed:\n{_tail(completed.stderr)}")
    return output.is_file() and output.stat().st_size > 0


def _caption_metrics(episode: Path) -> tuple[float | None, int | None, str | None, str]:
    """(printed-text coverage, unmatched units, precision, detail)."""
    captions_path = episode / "build" / "captions.json"
    if not captions_path.is_file():
        return None, None, None, "build/captions.json is missing — run the captions stage"
    try:
        document = json.loads(captions_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StageError(f"verify: build/captions.json is invalid: {exc}") from exc

    precision = document.get("precision")
    unmatched = 0
    for scene in document.get("scenes") or []:
        diagnostics = (scene or {}).get("diagnostics") or {}
        try:
            unmatched += int(diagnostics.get("unmatched_script") or 0)
            unmatched += int(diagnostics.get("unmatched_asr") or 0)
        except (TypeError, ValueError):
            pass

    timings_path = episode / "build" / "timings.json"
    if timings_path.is_file():
        try:
            timings = json.loads(timings_path.read_text(encoding="utf-8"))
            report = caption_module.coverage_report(document, timings)
            coverage = float(report["overall"]["text_coverage"])
            return coverage, unmatched, precision, ""
        except (json.JSONDecodeError, KeyError, TypeError, ValueError, caption_module.CaptionError) as exc:
            raise StageError(f"verify: cannot compute caption coverage: {exc}") from exc

    scene_coverages = [
        float(scene.get("coverage") or 0.0) for scene in document.get("scenes") or []
    ]
    coverage = sum(scene_coverages) / len(scene_coverages) if scene_coverages else 0.0
    return coverage, unmatched, precision, "build/timings.json missing; used recorded scene coverage"


def _srt_timestamp(seconds: float) -> str:
    total_ms = int(round(seconds * 1000))
    hours, rest = divmod(total_ms, 3600000)
    minutes, rest = divmod(rest, 60000)
    whole, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d},{millis:03d}"


def export_srt(episode: Path, output: Path) -> dict[str, Any]:
    captions_path = episode / "build" / "captions.json"
    if not captions_path.is_file():
        raise StageError("verify: build/captions.json is missing — cannot export a subtitle sidecar")
    try:
        document = json.loads(captions_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StageError(f"verify: build/captions.json is invalid: {exc}") from exc

    try:
        fps = float(document.get("fps") or FPS)
    except (TypeError, ValueError):
        fps = FPS
    if fps <= 0:
        fps = FPS

    timing_scenes: dict[Any, dict] = {}
    timings_path = episode / "build" / "timings.json"
    if timings_path.is_file():
        try:
            timings = json.loads(timings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise StageError(f"verify: build/timings.json is invalid: {exc}") from exc
        for scene in timings.get("scenes") or []:
            if isinstance(scene, dict):
                timing_scenes[scene.get("scene_id")] = scene

    try:
        total_frames = int(document.get("total_frames") or 0)
    except (TypeError, ValueError):
        total_frames = 0
    max_end = total_frames / fps if total_frames else None

    entries: list[dict] = []
    problems: list[str] = []
    relative_scenes: list[str] = []
    for scene in document.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        scene_id = scene.get("scene_id")
        timing = timing_scenes.get(scene_id) or {}
        try:
            scene_start_frame = int(timing.get("start_frame") or 0)
        except (TypeError, ValueError):
            scene_start_frame = 0
        scene_start_s = scene_start_frame / fps
        cues = [cue for cue in scene.get("cues") or [] if isinstance(cue, dict)]
        if not cues:
            problems.append(f"{scene_id}: no cues")
            continue
        framed = all(cue.get("start_frame") is not None and cue.get("end_frame") is not None for cue in cues)
        try:
            if framed:
                relative = scene_start_frame > 0 and any(
                    int(cue["start_frame"]) < scene_start_frame for cue in cues
                )
            else:
                relative = scene_start_s > 0 and any(
                    float(cue.get("start_s") or 0.0) < scene_start_s - SRT_DRIFT_TOLERANCE_S for cue in cues
                )
        except (TypeError, ValueError):
            problems.append(f"{scene_id}: cue offsets are not numeric")
            continue
        if relative:
            relative_scenes.append(str(scene_id))
        offset = scene_start_s if relative else 0.0
        for cue in cues:
            text = " ".join(str(cue.get("text") or "").split())
            try:
                if framed:
                    start = int(cue["start_frame"]) / fps + offset
                    end = int(cue["end_frame"]) / fps + offset
                else:
                    start = float(cue["start_s"]) + offset
                    end = float(cue["end_s"]) + offset
            except (TypeError, ValueError, KeyError):
                problems.append(f"{scene_id}: cue lacks numeric start/end offsets")
                continue
            if framed:
                for key, derived in (("start_s", start), ("end_s", end)):
                    if cue.get(key) is None:
                        continue
                    try:
                        seconds = float(cue[key]) + offset
                    except (TypeError, ValueError):
                        problems.append(f"{scene_id}: cue {key} is not numeric")
                        continue
                    if abs(seconds - derived) > SRT_DRIFT_TOLERANCE_S:
                        problems.append(
                            f"{scene_id}: inconsistent cue offsets "
                            f"({key} {seconds:.3f}s vs frames {derived:.3f}s)"
                        )
            if not text:
                problems.append(f"{scene_id}: empty cue text")
                continue
            if end <= start:
                problems.append(f"{scene_id}: cue ends before it starts ({start:.3f}-{end:.3f}s)")
                continue
            if start < 0:
                problems.append(f"{scene_id}: cue starts before zero ({start:.3f}s)")
                continue
            if max_end is not None and end > max_end + 1.0 / fps + SRT_DRIFT_TOLERANCE_S:
                problems.append(f"{scene_id}: cue ends beyond the episode ({end:.3f}s > {max_end:.3f}s)")
                continue
            if entries and start < entries[-1]["end"] - 1e-6:
                problems.append(
                    f"cue overlap: {text[:30]!r} starts at {start:.3f}s before {entries[-1]['end']:.3f}s"
                )
            entries.append({"start": start, "end": end, "text": text})

    if problems:
        raise StageError("verify: subtitle sidecar refused: " + "; ".join(problems[:5]))
    if not entries:
        raise StageError("verify: subtitle sidecar refused: no caption cues")

    blocks = [
        f"{index}\n{_srt_timestamp(entry['start'])} --> {_srt_timestamp(entry['end'])}\n{entry['text']}\n"
        for index, entry in enumerate(entries, start=1)
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(blocks), encoding="utf-8")
    return {
        "cues": len(entries),
        "duration_s": round(entries[-1]["end"], 3),
        "relative_scenes": sorted(set(relative_scenes)),
    }


def collision_check(episode: Path, output: Path, renderer: str | None = None) -> dict:
    composition = episode / "build" / "composition" / "index.html"
    threshold = f"zero in sampled frames, >= {COLLISION_MIN_TEXT} text fragments"
    if not composition.is_file():
        return _skipped(
            "text_collisions",
            threshold,
            "no HyperFrames composition at build/composition/index.html "
            f"(renderer: {renderer or 'unknown'})",
        )
    if not COLLISION_GATE.is_file():
        return _check(
            "text_collisions",
            threshold,
            None,
            False,
            f"collision gate script missing at {COLLISION_GATE}",
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    command = [
        NODE, str(COLLISION_GATE), str(composition),
        "--out", str(output), "--min-text", str(COLLISION_MIN_TEXT),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=COLLISION_TIMEOUT_S)
    except FileNotFoundError:
        return _check(
            "text_collisions", threshold, None, False,
            f"collision gate could not run: {NODE!r} not found",
        )
    except subprocess.TimeoutExpired:
        return _check(
            "text_collisions", threshold, None, False,
            f"collision gate timed out after {COLLISION_TIMEOUT_S}s",
        )
    if not output.is_file() or output.stat().st_size == 0:
        return _check(
            "text_collisions", threshold, None, False,
            f"collision gate produced no result (rc={completed.returncode}): {_tail(completed.stderr)}",
        )
    try:
        payload = json.loads(output.read_text(encoding="utf-8"))
        status = str(payload["status"])
        samples = int(payload["samples"])
        fragments = int(payload["max_text_fragments"])
        failures = list(payload["failures"])
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return _check(
            "text_collisions", threshold, None, False,
            f"collision gate result is unreadable: {exc}",
        )
    codes = sorted({str(failure.get("code")) for failure in failures if isinstance(failure, dict)})
    measured = {
        "samples": samples,
        "max_text_fragments": fragments,
        "result": str(output.relative_to(episode)),
    }
    if status != "PASS" or failures:
        return _check(
            "text_collisions", threshold, measured, False,
            f"{len(failures)} failure(s) {codes}; rc={completed.returncode}",
        )
    if samples <= 0 or fragments < COLLISION_MIN_TEXT:
        return _check(
            "text_collisions", threshold, measured, False,
            f"empty coverage: {fragments} text fragments (< {COLLISION_MIN_TEXT}) over {samples} samples",
        )
    return _check(
        "text_collisions", threshold, measured, True,
        f"{samples} samples, max {fragments} fragments",
    )


# --- stage ----------------------------------------------------------------


def run(ctx: StageContext) -> StageResult:
    final = ctx.path("artifacts", "final.mp4")
    if not final.is_file() or final.stat().st_size == 0:
        raise StageError(f"verify: missing {final} — run the render stage first")

    probe = probe_video(final)
    audio = probe["audio"]
    if audio is None:
        raise StageError(f"verify: {final} has no audio stream")

    fmt = (ctx.channel or {}).get("format") or {}
    min_seconds = float(fmt.get("min_seconds", DEFAULT_MIN_SECONDS))
    max_seconds = float(fmt.get("max_seconds", DEFAULT_MAX_SECONDS))

    try:
        measured_loudness = _g2().loudness(final)
    except Exception as exc:  # noqa: BLE001 - loudness is essential; fail loudly
        raise StageError(f"verify: loudness measurement failed: {exc}") from exc
    integrated = round(float(measured_loudness["input_i"]), 2)
    true_peak = round(float(measured_loudness["input_tp"]), 2)

    black = black_runs(final)
    max_black = max(black, default=0.0)
    coverage, unmatched, caption_precision, coverage_detail = _caption_metrics(ctx.episode_dir)
    av_offset = round(abs(probe["video_duration_s"] - probe["audio_duration_s"]), 3)
    video_sha256 = sha256_file(final)

    sheet = ctx.path("qa", "contact-sheet.jpg")
    try:
        sheet_ok = contact_sheet(
            final,
            sheet,
            duration=probe["duration_s"] or probe["video_duration_s"],
            fps=probe["fps"] or FPS,
        )
    except StageError as exc:
        ctx.log(str(exc))
        sheet_ok = False

    checks: list[dict] = [
        _check(
            "duration",
            f"{min_seconds:g}-{max_seconds:g} s",
            probe["duration_s"],
            min_seconds <= probe["duration_s"] <= max_seconds,
        ),
        _check(
            "resolution",
            f"{WIDTH}x{HEIGHT}",
            f"{probe['width']}x{probe['height']}",
            probe["width"] == WIDTH and probe["height"] == HEIGHT,
        ),
        _check("fps", FPS, probe["fps"], abs(probe["fps"] - FPS) <= 0.01),
        _check("pixel_format", PIX_FMT, probe["pix_fmt"], probe["pix_fmt"] == PIX_FMT),
        _check(
            "audio_stream",
            "48 kHz audio",
            f"{probe['audio_sample_rate']} Hz {audio.get('codec_name')}",
            probe["audio_sample_rate"] == 48000,
        ),
        _check(
            "loudness",
            f"{INTEGRATED_LUFS:g} LUFS +/- {LUFS_TOLERANCE:g}",
            integrated,
            abs(integrated - INTEGRATED_LUFS) <= LUFS_TOLERANCE,
        ),
        _check(
            "true_peak",
            f"<= {TRUE_PEAK_DBTP:g} dBTP",
            true_peak,
            true_peak <= TRUE_PEAK_DBTP,
        ),
        _check(
            "av_offset",
            f"<= {AV_OFFSET_S:g} s",
            av_offset,
            av_offset <= AV_OFFSET_S,
            detail=(
                f"video {probe['video_duration_s']:.3f}s, "
                f"audio {probe['audio_duration_s']:.3f}s"
            ),
        ),
    ]

    if coverage is None:
        checks.append(
            {
                "name": "caption_coverage",
                "threshold": f">= {CAPTION_COVERAGE:g}",
                "measured": None,
                "status": "fail",
                "detail": coverage_detail,
            }
        )
    else:
        passed = coverage >= CAPTION_COVERAGE
        detail = coverage_detail
        if passed and caption_precision == "word" and unmatched:
            passed = False
            detail = f"word mode requires zero unmatched units, found {unmatched}"
        checks.append(
            _check(
                "caption_coverage",
                f">= {CAPTION_COVERAGE:g}",
                round(coverage, 4),
                passed,
                detail=detail,
            )
        )

    checks.append(
        _check(
            "black_frames",
            f"no run longer than {BLACK_FRAME_MAX_S:g} s",
            max_black,
            max_black <= BLACK_FRAME_MAX_S,
            detail=f"{len(black)} run(s) detected",
        )
    )
    srt_path = ctx.path("qa", "captions.srt")
    srt_path.unlink(missing_ok=True)
    srt_measured = None
    try:
        srt_info = export_srt(ctx.episode_dir, srt_path)
        srt_measured = {
            "cues": srt_info["cues"],
            "duration_s": srt_info["duration_s"],
            "relative_scenes": srt_info["relative_scenes"],
            "path": "qa/captions.srt",
        }
        srt_ok = True
        srt_detail = ""
    except StageError as exc:
        srt_ok = False
        srt_detail = str(exc)
    checks.append(
        _check(
            "subtitle_sidecar",
            "SRT cues from absolute frame offsets, no overlaps",
            srt_measured,
            srt_ok,
            detail=srt_detail,
        )
    )
    renderer = (ctx.read_json("episode.json", {}) or {}).get("renderer")
    checks.append(
        collision_check(ctx.episode_dir, ctx.path("qa", "collision-gate.json"), renderer=renderer)
    )
    checks.append(
        _check(
            "contact_sheet",
            f"{CONTACT_FRAMES} frames tiled {CONTACT_COLUMNS}x{CONTACT_FRAMES // CONTACT_COLUMNS}",
            str(sheet.relative_to(ctx.episode_dir)) if sheet_ok else None,
            sheet_ok,
        )
    )

    failed = [check["name"] for check in checks if check["status"] == "fail"]
    skipped = [check["name"] for check in checks if check["status"] == "skipped"]
    overall = "fail" if failed else ("pass_with_skips" if skipped else "pass")

    report = {
        "schema": 1,
        "stage": "verify",
        "episode": ctx.slug,
        "file": "artifacts/final.mp4",
        "video_sha256": video_sha256,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "thresholds": {
            "min_seconds": min_seconds,
            "max_seconds": max_seconds,
            "width": WIDTH,
            "height": HEIGHT,
            "fps": FPS,
            "pix_fmt": PIX_FMT,
            "integrated_lufs": INTEGRATED_LUFS,
            "lufs_tolerance": LUFS_TOLERANCE,
            "true_peak_dbtp": TRUE_PEAK_DBTP,
            "av_offset_s": AV_OFFSET_S,
            "caption_coverage": CAPTION_COVERAGE,
            "black_frame_max_s": BLACK_FRAME_MAX_S,
            "contact_sheet_frames": CONTACT_FRAMES,
        },
        "measured": {
            "duration_s": probe["duration_s"],
            "video_duration_s": probe["video_duration_s"],
            "audio_duration_s": probe["audio_duration_s"],
            "width": probe["width"],
            "height": probe["height"],
            "fps": probe["fps"],
            "pix_fmt": probe["pix_fmt"],
            "video_codec": probe["video_codec"],
            "audio_codec": audio.get("codec_name"),
            "audio_sample_rate": probe["audio_sample_rate"],
            "integrated_lufs": integrated,
            "true_peak_dbtp": true_peak,
            "av_offset_s": av_offset,
            "caption_coverage": round(coverage, 4) if coverage is not None else None,
            "unmatched_units": unmatched,
            "black_runs_s": black,
            "bytes": probe["bytes"],
            "contact_sheet": str(sheet.relative_to(ctx.episode_dir)) if sheet_ok else None,
        },
        "checks": checks,
        "failed": failed,
        "skipped": skipped,
    }
    ctx.write_json("qa/report.json", report)
    ctx.log(
        f"verify: {overall} ({len(checks) - len(failed) - len(skipped)} pass, "
        f"{len(failed)} fail, {len(skipped)} skipped)"
    )

    outputs = ["qa/report.json", "qa/contact-sheet.jpg"]
    if srt_ok:
        outputs.append("qa/captions.srt")
    return StageResult(
        artifact="qa/report.json",
        outputs=tuple(outputs),
        metrics={
            "overall": overall,
            "checks": len(checks),
            "failed": len(failed),
            "skipped": len(skipped),
        },
    )


__all__ = [
    "black_runs",
    "collision_check",
    "contact_sheet",
    "export_srt",
    "probe_video",
    "run",
]
