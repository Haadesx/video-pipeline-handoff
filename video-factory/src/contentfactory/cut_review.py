import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

EXIT_CLEAR = 0
EXIT_TOOL = 1
EXIT_HOLD = 2

INPUT_FILES = ("build/timings.json", "factcheck.json", "qa/report.json", "scenes.json", "script.json")
REQUIRED_CHECKS = (
    "duration",
    "resolution",
    "fps",
    "audio_stream",
    "loudness",
    "true_peak",
    "av_offset",
    "black_frames",
    "caption_coverage",
    "text_collisions",
)
DEFAULT_LUFS = -14.0
DEFAULT_LUFS_TOLERANCE = 1.0
DEFAULT_TRUE_PEAK = -1.0
AV_OFFSET_TOLERANCE_S = 0.1
DURATION_TOLERANCE_S = 0.25
FPS_TOLERANCE = 0.01
FINAL_REL = "artifacts/final.mp4"
DEFAULT_REVIEW_REL = "qa/cut-review-review.json"
REPORT_REL = "qa/cut-review.json"
SHEET_REL = "qa/cut-review-contact-sheet.png"
MUTED_REL = "qa/cut-review-muted.png"
COLLISION_EVIDENCE_REL = "qa/collision-gate.json"
COLLISION_MIN_TEXT = 20

CELL_W = 320
LABEL_H = 44
HEADER_H = 40
GAP = 6
MARGIN = 12
FONT_SCALE = 3
STATES = ("early", "mid", "settled")

CAPTION_DEFAULTS = {"portrait": (0.6615, 0.7969), "landscape": (0.7593, 0.9111)}
FONT = {
    " ": ("000", "000", "000", "000", "000"),
    "-": ("000", "000", "111", "000", "000"),
    ".": ("000", "000", "000", "000", "010"),
    ":": ("000", "010", "000", "010", "000"),
    "/": ("001", "001", "010", "100", "100"),
    "+": ("000", "010", "111", "010", "000"),
    "%": ("101", "001", "010", "100", "101"),
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "001", "001"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("111", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("111", "100", "100", "100", "111"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("101", "111", "101", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "Q": ("111", "101", "101", "111", "001"),
    "R": ("111", "101", "110", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
}


class ToolError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise SystemExit(EXIT_TOOL)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def ffmpeg_binary():
    found = shutil.which("ffmpeg")
    if not found:
        raise ToolError("ffmpeg not found on PATH")
    return found


def ffprobe_binary():
    found = shutil.which("ffprobe")
    if not found:
        raise ToolError("ffprobe not found on PATH")
    return found


def run_command(command, timeout=120, text=True):
    try:
        completed = subprocess.run(command, capture_output=True, text=text, timeout=timeout)
    except FileNotFoundError as exc:
        raise ToolError(str(exc))
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"command timed out: {' '.join(str(part) for part in command[:3])} ({exc})")
    return completed


def load_json(path):
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"{exc}"
    return document, ""


def inputs_fingerprint(episode):
    parts = []
    files = {}
    for rel in sorted(INPUT_FILES):
        path = episode / rel
        if path.is_file():
            value = sha256_file(path)
            files[rel] = value
        else:
            value = "missing"
            files[rel] = None
        parts.append(f"{rel}\t{value}")
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest(), files


def probe_video(ffprobe, video):
    completed = run_command(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
        timeout=120,
    )
    if completed.returncode != 0:
        raise ToolError(f"ffprobe failed for {video}: {completed.stderr.strip()[:400]}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ToolError(f"ffprobe returned invalid JSON for {video}: {exc}")
    streams = payload.get("streams") or []
    video_stream = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio_stream = next((item for item in streams if item.get("codec_type") == "audio"), None)
    if video_stream is None:
        raise ToolError(f"{video} has no video stream")
    numerator, _, denominator = str(video_stream.get("r_frame_rate") or "0/1").partition("/")
    try:
        fps = float(numerator) / float(denominator or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 0.0
    fmt = payload.get("format") or {}
    return {
        "width": int(video_stream.get("width") or 0),
        "height": int(video_stream.get("height") or 0),
        "fps": round(fps, 3),
        "duration": round(float(fmt.get("duration") or 0.0), 3),
        "video_duration": round(float(video_stream.get("duration") or fmt.get("duration") or 0.0), 3),
        "audio_duration": round(float((audio_stream or {}).get("duration") or 0.0), 3),
        "has_audio": audio_stream is not None,
        "audio_sample_rate": int((audio_stream or {}).get("sample_rate") or 0),
        "bytes": int(fmt.get("size") or 0),
    }


def measure_loudness(ffmpeg, video):
    completed = run_command(
        [
            ffmpeg, "-hide_banner", "-nostats", "-i", str(video),
            "-map", "0:a:0", "-af", "loudnorm=I=-14:TP=-1:print_format=json", "-f", "null", "-",
        ],
        timeout=300,
    )
    if completed.returncode != 0:
        return None, f"loudnorm measurement failed: {completed.stderr.strip()[-400:]}"
    text = completed.stderr or ""
    start = text.rfind("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None, "loudnorm produced no measurement block"
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        return None, f"loudnorm measurement unreadable: {exc}"
    try:
        integrated = float(payload.get("input_i"))
    except (TypeError, ValueError):
        integrated = None
    try:
        peak = float(payload.get("input_tp"))
    except (TypeError, ValueError):
        peak = None
    return {"input_i": integrated, "input_tp": peak}, ""


def caption_region(episode, width, height):
    profile = "portrait" if height > width else "landscape"
    candidate = Path(os.environ.get("VF_ROOT", "")) / "config" / "production.yaml"
    if not os.environ.get("VF_ROOT"):
        candidate = Path(__file__).resolve().parents[2] / "config" / "production.yaml"
    if candidate.is_file():
        try:
            import yaml

            document = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
            captions = (document.get("captions") or {}).get(profile) or {}
            box = captions.get("safe_box")
            declared = (document.get("video") or {}).get(profile) or {}
            if (
                isinstance(box, list) and len(box) == 4
                and all(isinstance(value, (int, float)) for value in box)
                and isinstance(declared.get("height"), (int, float)) and declared["height"] > 0
            ):
                y0 = float(box[1]) / float(declared["height"])
                y1 = float(box[3]) / float(declared["height"])
                if 0.0 <= y0 < y1 <= 1.0:
                    return {"y0": round(y0, 4), "y1": round(y1, 4),
                            "source": f"config/production.yaml:captions.{profile}.safe_box"}
        except Exception:
            pass
    y0, y1 = CAPTION_DEFAULTS[profile]
    return {"y0": y0, "y1": y1, "source": f"default:{profile}"}


def frame_times(start, end, fps):
    duration = max(0.0, end - start)
    step = 1.0 / fps if fps and fps > 0 else 1.0 / 30.0
    limit = max(start, end - step)
    early = min(start + min(0.4, duration * 0.15), limit)
    mid = min(start + duration * 0.5, limit)
    settled = min(start + max(0.2, duration * 0.85), limit)
    settled = max(settled, mid + 1e-4)
    return {"early_s": round(early, 3), "mid_s": round(mid, 3), "settled_s": round(min(settled, limit), 3)}


def extract_frame(ffmpeg, video, seconds, cell_w, cell_h):
    completed = run_command(
        [
            ffmpeg, "-v", "error", "-ss", f"{max(0.0, seconds):.3f}", "-i", str(video),
            "-frames:v", "1",
            "-vf",
            f"scale={cell_w}:{cell_h}:force_original_aspect_ratio=decrease,"
            f"pad={cell_w}:{cell_h}:(ow-iw)/2:(oh-ih)/2:color=black,format=rgb24",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        timeout=120,
        text=False,
    )
    data = completed.stdout or b""
    if completed.returncode != 0 or len(data) != cell_w * cell_h * 3:
        detail = (completed.stderr or b"").decode("utf-8", "replace").strip()[:200]
        raise ToolError(f"frame extraction at {seconds:.3f}s failed: {detail or 'short read'}")
    return bytearray(data)


def mask_region(rgb, width, height, y0, y1):
    top = max(0, min(height, int(round(height * y0))))
    bottom = max(0, min(height, int(round(height * y1))))
    if bottom > top:
        start = top * width * 3
        end = bottom * width * 3
        rgb[start:end] = b"\x00" * (end - start)
    return rgb


def luma_range(rgb):
    lowest = 255
    highest = 0
    for index in range(0, len(rgb) - 2, 21):
        red = rgb[index]
        green = rgb[index + 1]
        blue = rgb[index + 2]
        luma = (red * 299 + green * 587 + blue * 114) // 1000
        if luma < lowest:
            lowest = luma
        if luma > highest:
            highest = luma
    if highest < lowest:
        return 0
    return highest - lowest


def motion_between(first, second):
    if not first or not second or len(first) != len(second):
        return None
    total = 0
    count = 0
    for index in range(0, len(first), 33):
        total += abs(first[index] - second[index])
        count += 1
    if count == 0:
        return None
    return round(total / count / 255.0, 4)


def draw_text(canvas, canvas_w, canvas_h, x, y, text, color, scale=FONT_SCALE):
    cursor = x
    for char in text.upper():
        glyph = FONT.get(char, FONT[" "])
        for row_index, row in enumerate(glyph):
            for col_index, bit in enumerate(row):
                if bit != "1":
                    continue
                for dy in range(scale):
                    py = y + row_index * scale + dy
                    if py < 0 or py >= canvas_h:
                        continue
                    for dx in range(scale):
                        px = cursor + col_index * scale + dx
                        if px < 0 or px >= canvas_w:
                            continue
                        offset = (py * canvas_w + px) * 3
                        canvas[offset] = color[0]
                        canvas[offset + 1] = color[1]
                        canvas[offset + 2] = color[2]
        cursor += 4 * scale
    return cursor


def fill_rect(canvas, canvas_w, canvas_h, x, y, width, height, color):
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(canvas_w, x + width)
    y1 = min(canvas_h, y + height)
    for py in range(y0, y1):
        start = (py * canvas_w + x0) * 3
        end = (py * canvas_w + x1) * 3
        canvas[start:end] = bytes(color) * (x1 - x0)


def paste_rgb(canvas, canvas_w, canvas_h, x, y, rgb, width, height):
    for row in range(height):
        py = y + row
        if py < 0 or py >= canvas_h:
            continue
        source = row * width * 3
        target = (py * canvas_w + x) * 3
        canvas[target:target + width * 3] = rgb[source:source + width * 3]


def png_bytes(width, height, rgb):
    stride = width * 3
    raw = bytearray()
    for row in range(height):
        raw.append(0)
        raw.extend(rgb[row * stride:(row + 1) * stride])

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 3))
        + chunk(b"IEND", b"")
    )


def build_sheet(ffmpeg, video, beats, info, caption, slug, sheet_path, muted):
    cell_w = CELL_W
    cell_h = max(2, int(round(CELL_W * info["height"] / max(1, info["width"]))))
    columns = len(STATES)
    rows = len(beats)
    width = MARGIN * 2 + columns * cell_w + (columns - 1) * GAP
    row_h = LABEL_H + cell_h + GAP
    height = MARGIN * 2 + HEADER_H + max(rows, 1) * row_h - GAP
    canvas = bytearray(b"\x18\x1c\x22" * (width * height))
    header = f"{slug.upper()} | {info['duration']:.1f}S | SHA {sha256_file(video)[:10]}"
    if muted:
        header += " | MUTED"
    draw_text(canvas, width, height, MARGIN, MARGIN + 8, header, (240, 244, 248))
    metrics = {}
    for row_index, beat in enumerate(beats):
        row_y = MARGIN + HEADER_H + row_index * row_h
        times = beat["frames"]
        for column, state in enumerate(STATES):
            x = MARGIN + column * (cell_w + GAP)
            label_y = row_y
            fill_rect(canvas, width, height, x, label_y, cell_w, LABEL_H, (16, 20, 24))
            if column == 0:
                line_one = f"{beat['id'].upper()} {beat['start_s']:.2f}-{beat['end_s']:.2f}S"
            else:
                line_one = beat["id"].upper()
            draw_text(canvas, width, height, x + 4, label_y + 5, line_one, (240, 244, 248))
            line_two = f"{state.upper()} {times[state + '_s']:.2f}S"
            draw_text(canvas, width, height, x + 4, label_y + 23, line_two, (154, 167, 180))
            rgb = extract_frame(ffmpeg, video, times[state + "_s"], cell_w, cell_h)
            if state in ("early", "settled"):
                metrics[state] = bytes(rgb[:cell_w * cell_h * 3])
            if muted:
                rgb = mask_region(rgb, cell_w, cell_h, caption["y0"], caption["y1"])
            paste_rgb(canvas, width, height, x, label_y + LABEL_H, rgb, cell_w, cell_h)
    return {
        "path": sheet_path,
        "width": width,
        "height": height,
        "cell_width": cell_w,
        "cell_height": cell_h,
        "cells": rows * columns,
        "muted": bool(muted),
    }, metrics, png_bytes(width, height, canvas)


def add_issue(bucket, code, detail):
    bucket.append({"code": code, "detail": detail})


def check_inputs(episode, documents, technical):
    for rel in INPUT_FILES:
        document = documents.get(rel)
        if document is None:
            add_issue(technical, "missing_input", f"{rel} is missing")
        elif document == "malformed":
            add_issue(technical, "malformed_input", f"{rel} is not valid JSON or not an object")
    final = episode / FINAL_REL
    if not final.is_file() or final.stat().st_size == 0:
        add_issue(technical, "missing_input", f"{FINAL_REL} is missing or empty")


def check_ids(episode, script, scenes, timings, technical):
    beats = script.get("beats") if isinstance(script.get("beats"), list) else None
    scene_items = scenes.get("scenes") if isinstance(scenes.get("scenes"), list) else None
    timing_items = timings.get("scenes") if isinstance(timings.get("scenes"), list) else None
    if beats is None or scene_items is None or timing_items is None:
        add_issue(technical, "malformed_input", "script beats, scenes or timings are not lists")
        return
    beat_ids = [item.get("id") for item in beats if isinstance(item, dict)]
    scene_ids = [item.get("id") for item in scene_items if isinstance(item, dict)]
    timing_ids = [item.get("scene_id") for item in timing_items if isinstance(item, dict)]
    for label, values in (("script beat", beat_ids), ("scene", scene_ids), ("timing", timing_ids)):
        if len(values) != len(set(values)):
            add_issue(technical, "duplicate_id", f"duplicate ids in {label} list")
    missing_scenes = [value for value in beat_ids if value not in set(scene_ids)]
    extra_scenes = [value for value in scene_ids if value not in set(beat_ids)]
    if missing_scenes or extra_scenes:
        add_issue(
            technical,
            "scene_beat_mismatch",
            f"beats without scenes: {missing_scenes}; scenes without beats: {extra_scenes}",
        )
    missing_timings = [value for value in scene_ids if value not in set(timing_ids)]
    extra_timings = [value for value in timing_ids if value not in set(scene_ids)]
    if missing_timings or extra_timings:
        add_issue(
            technical,
            "timing_scene_mismatch",
            f"scenes without timings: {missing_timings}; timings without scenes: {extra_timings}",
        )
    if scene_ids and beat_ids and scene_ids != beat_ids and not missing_scenes and not extra_scenes:
        add_issue(technical, "id_order_mismatch", "scene order does not match script beat order")
    expected = 0
    total = 0
    for item in timing_items:
        if not isinstance(item, dict):
            add_issue(technical, "malformed_input", "timing entry is not an object")
            continue
        try:
            start = int(item.get("start_frame"))
            duration = int(item.get("duration_frames"))
        except (TypeError, ValueError):
            add_issue(technical, "invalid_timing", f"{item.get('scene_id')!r}: non-numeric frames")
            continue
        if duration <= 0:
            add_issue(technical, "invalid_timing", f"{item.get('scene_id')!r}: duration_frames <= 0")
        if start != expected:
            add_issue(
                technical,
                "timing_misaligned",
                f"{item.get('scene_id')!r}: start_frame {start} != expected {expected}",
            )
        expected = start + duration
        total += duration
    try:
        declared_total = int(timings.get("total_frames"))
    except (TypeError, ValueError):
        declared_total = None
    if declared_total is None or declared_total != total:
        add_issue(
            technical,
            "timing_total_mismatch",
            f"timings.total_frames {timings.get('total_frames')!r} != sum of durations {total}",
        )
    try:
        if int(scenes.get("fps")) != int(timings.get("fps")):
            add_issue(technical, "fps_declared_mismatch", "scenes.fps != timings.fps")
    except (TypeError, ValueError):
        add_issue(technical, "malformed_input", "scenes.fps or timings.fps is not an integer")
    for item in timing_items:
        if not isinstance(item, dict):
            continue
        wav = item.get("resampled_wav")
        if not isinstance(wav, str) or not wav:
            continue
        if not (episode / "build" / wav).is_file():
            add_issue(technical, "missing_narration_audio", f"{item.get('scene_id')!r}: {wav} is missing")


def check_video(ffmpeg, episode, scenes, timings, info, qa, technical):
    aspect = scenes.get("aspect")
    if aspect not in ("16:9", "9:16"):
        add_issue(technical, "unsupported_aspect", f"scenes.aspect {aspect!r} is not 16:9 or 9:16")
    else:
        expected_portrait = aspect == "9:16"
        actual_portrait = info["height"] > info["width"]
        if expected_portrait != actual_portrait:
            add_issue(
                technical,
                "wrong_aspect",
                f"declared {aspect} but the MP4 is {info['width']}x{info['height']}",
            )
    spec = {}
    episode_doc, _ = load_json(episode / "episode.json")
    if isinstance(episode_doc, dict) and isinstance(episode_doc.get("spec"), dict):
        spec = episode_doc["spec"]
    try:
        declared_w = int(spec["width"]) if spec.get("width") is not None else None
        declared_h = int(spec["height"]) if spec.get("height") is not None else None
    except (TypeError, ValueError):
        declared_w = declared_h = None
    if declared_w and declared_h and (declared_w, declared_h) != (info["width"], info["height"]):
        add_issue(
            technical,
            "wrong_aspect",
            f"episode spec is {declared_w}x{declared_h} but the MP4 is {info['width']}x{info['height']}",
        )
    try:
        declared_fps = float(scenes.get("fps"))
    except (TypeError, ValueError):
        declared_fps = None
    if declared_fps is None or abs(info["fps"] - declared_fps) > FPS_TOLERANCE:
        add_issue(technical, "wrong_fps", f"declared fps {scenes.get('fps')!r} vs measured {info['fps']}")
    if not info["has_audio"]:
        add_issue(technical, "missing_audio", "final.mp4 has no audio stream")
    else:
        drift = abs(info["video_duration"] - info["audio_duration"])
        if drift > AV_OFFSET_TOLERANCE_S:
            add_issue(
                technical,
                "av_drift",
                f"video {info['video_duration']:.3f}s vs audio {info['audio_duration']:.3f}s",
            )
    try:
        fps = float(timings.get("fps"))
        expected = float(timings.get("total_frames")) / fps
    except (TypeError, ValueError, ZeroDivisionError):
        fps = None
        expected = None
    if expected and abs(info["duration"] - expected) > DURATION_TOLERANCE_S:
        add_issue(
            technical,
            "duration_mismatch",
            f"timings imply {expected:.3f}s but the MP4 is {info['duration']:.3f}s",
        )
    thresholds = qa.get("thresholds") if isinstance(qa.get("thresholds"), dict) else {}
    lufs = thresholds.get("integrated_lufs", DEFAULT_LUFS)
    tolerance = thresholds.get("lufs_tolerance", DEFAULT_LUFS_TOLERANCE)
    peak_limit = thresholds.get("true_peak_dbtp", DEFAULT_TRUE_PEAK)
    if not all(isinstance(value, (int, float)) for value in (lufs, tolerance, peak_limit)):
        lufs, tolerance, peak_limit = DEFAULT_LUFS, DEFAULT_LUFS_TOLERANCE, DEFAULT_TRUE_PEAK
    measured, why = measure_loudness(ffmpeg, episode / FINAL_REL)
    if measured is None:
        add_issue(technical, "loudness_unmeasurable", why)
        return
    integrated = measured["input_i"]
    peak = measured["input_tp"]
    if integrated is None or not math.isfinite(integrated):
        add_issue(technical, "loudness_unmeasurable", "integrated loudness is not a finite number")
    elif abs(integrated - float(lufs)) > float(tolerance):
        add_issue(
            technical,
            "loudness_out_of_target",
            f"{integrated:.2f} LUFS outside {lufs:g} +/- {tolerance:g}",
        )
    if peak is None or not math.isfinite(peak):
        add_issue(technical, "true_peak_out_of_target", "true peak is not a finite number")
    elif peak > float(peak_limit):
        add_issue(
            technical,
            "true_peak_out_of_target",
            f"{peak:.2f} dBTP above the {peak_limit:g} dBTP target",
        )


def collision_evidence(episode):
    candidates = (episode / COLLISION_EVIDENCE_REL, episode / "qa" / "collision.json")
    path = next((item for item in candidates if item.is_file()), None)
    if path is None:
        return None, f"{COLLISION_EVIDENCE_REL} and qa/collision.json are missing"
    rel = str(path.relative_to(episode))
    document, why = load_json(path)
    if not isinstance(document, dict):
        return None, f"{rel} is unreadable: {why}"
    try:
        samples = int(document.get("samples") or 0)
        fragments = int(document.get("max_text_fragments") or 0)
    except (TypeError, ValueError):
        return None, f"{rel} has non-numeric measurements"
    failures = document.get("failures") or []
    if str(document.get("status") or "") != "PASS":
        return None, f"collision evidence status {document.get('status')!r} in {rel}"
    if samples <= 0 or fragments < COLLISION_MIN_TEXT:
        return None, f"collision evidence too thin (samples={samples}, fragments={fragments})"
    if failures:
        return None, f"collision evidence recorded failures in {rel}"
    return {"path": rel, "samples": samples, "max_text_fragments": fragments}, ""


def check_qa(episode, qa, info, video_sha, technical):
    if not isinstance(qa, dict):
        return
    declared_hash = qa.get("video_sha256")
    if not isinstance(declared_hash, str) or not declared_hash:
        add_issue(technical, "qa_hash_missing", "qa/report.json does not record the video hash")
    elif declared_hash != video_sha:
        add_issue(
            technical,
            "video_changed_since_qa",
            f"qa/report.json hashes {declared_hash[:16]} but the MP4 is {video_sha[:16]}",
        )
    if qa.get("file") not in (None, FINAL_REL):
        add_issue(technical, "qa_report_file_mismatch", f"qa/report.json covers {qa.get('file')!r}")
    measured = qa.get("measured") if isinstance(qa.get("measured"), dict) else {}
    checks = []
    if isinstance(measured.get("width"), (int, float)) and int(measured["width"]) != info["width"]:
        checks.append(("width", measured["width"], info["width"]))
    if isinstance(measured.get("height"), (int, float)) and int(measured["height"]) != info["height"]:
        checks.append(("height", measured["height"], info["height"]))
    if isinstance(measured.get("fps"), (int, float)) and abs(float(measured["fps"]) - info["fps"]) > FPS_TOLERANCE:
        checks.append(("fps", measured["fps"], info["fps"]))
    if isinstance(measured.get("duration_s"), (int, float)) and abs(float(measured["duration_s"]) - info["duration"]) > AV_OFFSET_TOLERANCE_S:
        checks.append(("duration", measured["duration_s"], info["duration"]))
    if checks:
        add_issue(
            technical,
            "qa_measurement_mismatch",
            "; ".join(f"qa {name} {value!r} vs measured {actual!r}" for name, value, actual in checks),
        )
    statuses = {}
    for item in qa.get("checks") or []:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            statuses.setdefault(item["name"], str(item.get("status") or ""))
    for name in REQUIRED_CHECKS:
        status = statuses.get(name)
        if status is None:
            add_issue(technical, "qa_check_missing", f"required check {name!r} is absent from qa/report.json")
        elif status == "fail":
            add_issue(technical, "qa_check_failed", f"qa/report.json marks {name!r} failed")
        elif status == "skipped":
            if name == "text_collisions":
                evidence, why = collision_evidence(episode)
                if evidence is None:
                    add_issue(technical, "qa_check_skipped_unverified", f"text_collisions skipped: {why}")
            else:
                add_issue(technical, "qa_check_skipped_unverified", f"required check {name!r} was skipped")
        elif status != "pass":
            add_issue(technical, "qa_check_failed", f"qa/report.json status {status!r} for {name!r}")
    if qa.get("overall") == "fail" and not any(issue["code"] == "qa_check_failed" for issue in technical):
        add_issue(technical, "qa_report_inconsistent", "qa/report.json overall fail with no failed check")


def check_factcheck(factcheck, editorial):
    if not isinstance(factcheck, dict):
        return
    claims = factcheck.get("claims") if isinstance(factcheck.get("claims"), list) else []
    failing = []
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        verdict = str(claim.get("verdict") or "")
        if verdict != "supported":
            failing.append(f"{claim.get('id')!r}:{verdict or 'none'}")
    if factcheck.get("pass") is not True or failing or not claims:
        detail = f"pass={factcheck.get('pass')!r}"
        if failing:
            detail += f"; unsupported claims: {failing}"
        if not claims:
            detail += "; no claims recorded"
        add_issue(editorial, "factcheck_failed", detail)


def validate_review(episode, review_path, video_sha, inputs_sha, beat_ids, editorial):
    status = "accepted"
    issues = []
    if not review_path.is_file():
        add_issue(issues, "review_missing", f"no reviewer judgments at {review_path}")
        editorial.extend(issues)
        return "missing", issues
    document, why = load_json(review_path)
    if not isinstance(document, dict):
        add_issue(issues, "review_malformed", f"{review_path} is not a readable JSON object: {why}")
        editorial.extend(issues)
        return "malformed", issues
    problems = []
    beats = document.get("beats")
    if not isinstance(beats, list):
        problems.append("beats is not a list")
        beats = []
    for field in ("reviewer", "reviewed_at", "opening_hook", "payoff"):
        value = document.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{field} is missing or empty")
    reviewed_at = document.get("reviewed_at")
    if isinstance(reviewed_at, str) and reviewed_at.strip():
        try:
            datetime.fromisoformat(reviewed_at)
        except ValueError:
            problems.append("reviewed_at is not an ISO timestamp")
    if problems:
        add_issue(issues, "review_partial", "; ".join(problems))
        status = "partial"
    declared_video = document.get("video_sha256")
    if not isinstance(declared_video, str) or declared_video != video_sha:
        add_issue(
            issues,
            "review_stale_video",
            f"review binds video {str(declared_video)[:16]!r} but the MP4 is {video_sha[:16]}",
        )
        if status == "accepted":
            status = "stale"
    declared_inputs = document.get("inputs_sha256")
    if not isinstance(declared_inputs, str) or declared_inputs != inputs_sha:
        add_issue(
            issues,
            "review_stale_inputs",
            f"review binds inputs {str(declared_inputs)[:16]!r} but the inputs are {inputs_sha[:16]}",
        )
        if status == "accepted":
            status = "stale"
    seen = []
    for item in beats:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            problems.append("a beat entry is not an object with an id")
            continue
        if item["id"] in seen:
            problems.append(f"duplicate beat id {item['id']!r}")
        seen.append(item["id"])
        for field in ("subject", "action", "consequence", "phone_legibility", "sync"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"{item['id']}.{field} is missing or empty")
        verdict = item.get("verdict")
        if verdict not in ("pass", "hold"):
            problems.append(f"{item['id']}.verdict is {verdict!r}, not pass|hold")
    unknown = [value for value in seen if value not in set(beat_ids)]
    missing = [value for value in beat_ids if value not in set(seen)]
    if unknown or missing:
        problems.append(f"unknown beat ids {unknown}; uncovered beat ids {missing}")
    if problems:
        if status == "accepted":
            status = "partial"
        add_issue(issues, "review_partial", "; ".join(problems[:8]))
    holds = [
        item.get("id") for item in beats
        if isinstance(item, dict) and item.get("verdict") == "hold"
    ]
    if holds:
        add_issue(issues, "reviewer_hold", f"reviewer holds beats {holds}")
        if status == "accepted":
            status = "hold"
    for issue in issues:
        editorial.append(issue)
    return status, issues


def beats_table(script, scenes, timings):
    script_beats = {}
    if isinstance(script, dict) and isinstance(script.get("beats"), list):
        for item in script["beats"]:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                script_beats[item["id"]] = item
    scene_props = {}
    if isinstance(scenes, dict) and isinstance(scenes.get("scenes"), list):
        for item in scenes["scenes"]:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                scene_props[item["id"]] = item
    rows = []
    if isinstance(timings, dict) and isinstance(timings.get("scenes"), list):
        try:
            fps = float(timings.get("fps"))
        except (TypeError, ValueError):
            fps = 0.0
        for item in timings["scenes"]:
            if not isinstance(item, dict):
                continue
            scene_id = item.get("scene_id")
            try:
                start_frame = int(item.get("start_frame"))
                duration_frames = int(item.get("duration_frames"))
            except (TypeError, ValueError):
                start_frame = duration_frames = 0
            start_s = round(start_frame / fps, 3) if fps else 0.0
            end_s = round((start_frame + duration_frames) / fps, 3) if fps else 0.0
            beat = script_beats.get(scene_id) or {}
            scene = scene_props.get(scene_id) or {}
            narration = beat.get("narration")
            if not isinstance(narration, str):
                narration = item.get("script") if isinstance(item.get("script"), str) else None
            words = len(narration.split()) if isinstance(narration, str) else 0
            duration = max(1e-6, end_s - start_s)
            rows.append({
                "id": scene_id,
                "start_s": start_s,
                "end_s": end_s,
                "duration_s": round(duration, 3),
                "component": scene.get("component"),
                "narration": narration,
                "on_screen": beat.get("on_screen"),
                "visual": beat.get("visual"),
                "frames": frame_times(start_s, end_s, fps or 30.0),
                "metrics": {
                    "motion": None,
                    "narration_words": words,
                    "words_per_second": round(words / duration, 3),
                },
            })
    return rows


def evaluate(episode, ffmpeg, ffprobe, review_override):
    documents = {}
    for rel in INPUT_FILES:
        path = episode / rel
        if not path.is_file():
            documents[rel] = None
            continue
        document, _ = load_json(path)
        documents[rel] = document if isinstance(document, dict) else "malformed"
    script = documents.get("script.json") if isinstance(documents.get("script.json"), dict) else {}
    scenes = documents.get("scenes.json") if isinstance(documents.get("scenes.json"), dict) else {}
    timings = documents.get("build/timings.json") if isinstance(documents.get("build/timings.json"), dict) else {}
    qa = documents.get("qa/report.json") if isinstance(documents.get("qa/report.json"), dict) else {}
    factcheck = documents.get("factcheck.json") if isinstance(documents.get("factcheck.json"), dict) else {}
    technical = []
    editorial = []
    check_inputs(episode, documents, technical)
    if script and scenes and timings:
        check_ids(episode, script, scenes, timings, technical)
    final = episode / FINAL_REL
    inputs_sha, input_files = inputs_fingerprint(episode)
    video_sha = sha256_file(final) if final.is_file() else None
    info = None
    probe_error = None
    if video_sha is not None:
        try:
            info = probe_video(ffprobe, final)
        except ToolError as exc:
            probe_error = str(exc)
            add_issue(technical, "video_probe_failed", probe_error)
    if info is not None:
        if scenes and timings:
            check_video(ffmpeg, episode, scenes, timings, info, qa, technical)
        if qa:
            check_qa(episode, qa, info, video_sha, technical)
    check_factcheck(factcheck, editorial)
    beats = beats_table(script, scenes, timings)
    slug = episode.name
    episode_doc, _ = load_json(episode / "episode.json")
    if isinstance(episode_doc, dict) and isinstance(episode_doc.get("slug"), str) and episode_doc["slug"]:
        slug = episode_doc["slug"]
    review_path = Path(review_override) if review_override else episode / DEFAULT_REVIEW_REL
    review_status, review_issues = validate_review(
        episode, review_path, video_sha, inputs_sha, [beat["id"] for beat in beats], editorial
    )
    sheets = {}
    sheet_payloads = []
    if info is not None:
        caption = caption_region(episode, info["width"], info["height"])
        for key, muted, rel in (("full", False, SHEET_REL), ("muted", True, MUTED_REL)):
            try:
                meta, metrics, payload = build_sheet(
                    ffmpeg, final, beats, info, caption, slug, rel, muted
                )
            except ToolError as exc:
                add_issue(technical, "contact_sheet_failed", f"{key}: {exc}")
                sheets[key] = {"path": None, "error": str(exc)}
                continue
            for beat in beats:
                first = metrics.get("early")
                last = metrics.get("settled")
                if first is not None and last is not None:
                    beat["metrics"]["motion"] = motion_between(first, last)
            sheets[key] = meta
            sheet_payloads.append((episode / rel, payload))
        if beats and "early_s" in beats[0]["frames"]:
            try:
                hook = extract_frame(ffmpeg, final, beats[0]["frames"]["early_s"], CELL_W, max(2, int(round(CELL_W * info["height"] / max(1, info["width"])))))
                spread = luma_range(hook)
                if spread < 16:
                    add_issue(
                        technical,
                        "blank_opening",
                        f"the early hook frame at {beats[0]['frames']['early_s']:.2f}s is uniform (luma range {spread})",
                    )
            except ToolError as exc:
                add_issue(technical, "blank_opening", f"could not inspect the early hook frame: {exc}")
    else:
        for key, rel in (("full", SHEET_REL), ("muted", MUTED_REL)):
            sheets[key] = {"path": None, "error": probe_error or f"{FINAL_REL} is missing"}
        caption = None
        add_issue(technical, "contact_sheet_failed", "no probeable MP4 to build contact sheets from")
    technical_status = "pass" if not technical else "fail"
    editorial_status = "pass" if not editorial else "hold"
    verdict = "clear_for_human_review" if technical_status == "pass" and editorial_status == "pass" else "hold"
    report = {
        "schema": 1,
        "tool": "contentfactory.cut_review",
        "episode": slug,
        "generated_at": now_iso(),
        "input_fingerprint": inputs_sha,
        "inputs": input_files,
        "video": {
            "path": FINAL_REL,
            "sha256": video_sha,
            "bytes": info["bytes"] if info else (final.stat().st_size if final.is_file() else None),
            "width": info["width"] if info else None,
            "height": info["height"] if info else None,
            "fps": info["fps"] if info else None,
            "duration_s": info["duration"] if info else None,
            "audio_duration_s": info["audio_duration"] if info else None,
            "has_audio": info["has_audio"] if info else None,
        },
        "aspect": {
            "declared": scenes.get("aspect") if scenes else None,
            "actual": f"{info['width']}x{info['height']}" if info else None,
        },
        "caption_region": caption,
        "review": {
            "path": str(review_path.relative_to(episode)) if str(review_path).startswith(str(episode)) else str(review_path),
            "status": review_status,
            "issues": review_issues,
        },
        "technical": {"status": technical_status, "issues": technical},
        "editorial": {"status": editorial_status, "issues": editorial},
        "beats": beats,
        "sheets": sheets,
        "diagnostics": {
            "motion": "mean absolute RGB difference between the early and settled frames; diagnostic only",
            "words": "narration words per second; diagnostic only",
        },
        "verdict": verdict,
        "exit_code": EXIT_CLEAR if verdict == "clear_for_human_review" else EXIT_HOLD,
        "limits": "Local evidence only. This review cannot predict views, retention or platform performance. A clear verdict means the cut is ready for a human editorial decision, not approved for release.",
    }
    return report, sheet_payloads


def main(argv=None):
    parser = Parser(prog="python -m contentfactory.cut_review",
                    description="Hold or clear an encoded cut for human review.")
    parser.add_argument("episode", help="episode directory containing script.json, scenes.json and artifacts/final.mp4")
    parser.add_argument("--review", default=None, help="path to reviewer judgments JSON")
    args = parser.parse_args(argv)
    episode = Path(args.episode)
    try:
        ffmpeg = ffmpeg_binary()
        ffprobe = ffprobe_binary()
    except ToolError as exc:
        sys.stderr.write(f"cut_review: {exc}\n")
        return EXIT_TOOL
    if not episode.is_dir():
        sys.stderr.write(f"cut_review: episode directory not found: {episode}\n")
        return EXIT_TOOL
    report, sheet_payloads = evaluate(episode, ffmpeg, ffprobe, args.review)
    try:
        for path, payload in sheet_payloads:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        report_path = episode / REPORT_REL
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"cut_review: cannot write outputs under {episode}: {exc}\n")
        return EXIT_TOOL
    print(f"episode: {report['episode']}")
    print(f"video: {report['video']['sha256']}")
    print(f"technical: {report['technical']['status']}")
    print(f"editorial: {report['editorial']['status']}")
    print(f"verdict: {report['verdict']}")
    print(f"report: {REPORT_REL}")
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
