"""Render stage — dispatch to the episode's renderer, then master and mux.

The renderer owns pictures only (HyperFrames composes and renders; Remotion and
FFmpeg will do the same behind the same protocol). Audio is renderer-agnostic:
concatenate the resampled scene WAVs, master the narration to the broadcast
target with the proven G2 tool, then mux exactly as ``scripts/rebuild_episode.sh``.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

from .. import renderers
from ..contracts import RenderContext, RenderError, StageContext, StageError, StageResult

REPO_ROOT = Path(__file__).resolve().parents[3]
G2_CHECK = REPO_ROOT / "verification" / "g2" / "g2_check.py"
MASTER_TIMEOUT_S = 600
FFMPEG_TIMEOUT_S = 600
PROBE_TIMEOUT_S = 120
G2_TARGET_LUFS = -14.0
G2_TOLERANCE_LU = 1.0
G2_TRUE_PEAK_DBTP = -1.0
G2_SAFE_TRUE_PEAK_DBTP = -1.5


def episode_renderer(ctx: StageContext) -> str:
    """Episode renderer: episode.json / manifest.json → channel → global config."""
    for relative in ("episode.json", "manifest.json"):
        document = ctx.read_json(relative)
        if isinstance(document, Mapping):
            value = document.get("renderer")
            if isinstance(value, str) and value.strip():
                return value.strip().lower()

    channel = ctx.channel or {}
    value = channel.get("renderer")
    if isinstance(value, str) and value.strip():
        return value.strip().lower()

    render_config = (ctx.config or {}).get("render") or {}
    value = render_config.get("default") or render_config.get("renderer")
    return str(value or "hyperframes").strip().lower()


def _run(command: list[str], *, timeout: int, cwd: Path | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise StageError(f"render: command timed out after {timeout}s: {shlex.join(command)}") from exc


def _tail(text: str, limit: int = 20) -> str:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return "\n".join(lines[-limit:])


def assemble_narration(episode_dir: Path) -> Path:
    """Concat ``build/resampled/*.wav`` into one canonical 48 kHz mono WAV."""
    build = Path(episode_dir) / "build"
    pieces = sorted((build / "resampled").glob("*.wav"))
    if not pieces:
        raise StageError(
            f"render: no resampled narration in {build / 'resampled'} — run the captions stage first"
        )

    concat = build / "concat.txt"
    lines = []
    for piece in pieces:
        escaped = str(piece.resolve()).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    concat.write_text("\n".join(lines) + "\n", encoding="utf-8")

    raw = build / "narration-raw.wav"
    completed = _run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat),
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1", str(raw),
        ],
        timeout=FFMPEG_TIMEOUT_S,
    )
    if completed.returncode != 0 or not raw.is_file() or raw.stat().st_size == 0:
        raise StageError(f"render: narration concat failed:\n{_tail(completed.stderr)}")
    return raw


def _g2_analyze(path: Path) -> dict[str, Any]:
    """Run the G2 analyzer and parse its JSON verdict (exit 1 still prints it)."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [sys.executable, str(G2_CHECK), "analyze", str(path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=MASTER_TIMEOUT_S,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StageError(
            f"render: cannot analyse mastered narration {path}: {exc}\n"
            f"{_tail(completed.stderr or completed.stdout)}"
        ) from exc
    if not isinstance(payload, dict):
        raise StageError(f"render: unexpected G2 analysis for {path}: {payload!r}")
    return payload


def _apply_gain(path: Path, gain_db: float) -> None:
    """Single linear trim, written atomically over the mastered WAV."""
    temporary = path.with_suffix(".trim.wav")
    completed = _run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(path),
            "-af", f"volume={gain_db:.2f}dB",
            "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1",
            str(temporary),
        ],
        timeout=FFMPEG_TIMEOUT_S,
    )
    if completed.returncode != 0 or not temporary.is_file():
        temporary.unlink(missing_ok=True)
        raise StageError(f"render: loudness trim failed:\n{_tail(completed.stderr)}")
    os.replace(temporary, path)


def master_narration(episode_dir: Path) -> Path:
    """Two-pass loudnorm to -14 LUFS / -1 dBTP through the G2 gate tool.

    G2's dynamic loudnorm can under-shoot on short program material (measured:
    -15.05 LUFS on a 9 s smoke vs -14.9 on the 63 s pilot). When its own gate
    says the master is out of tolerance, one linear trim — capped by true-peak
    headroom — closes the gap; the 60 s path, where G2 already passes, is
    untouched.
    """
    episode = Path(episode_dir)
    raw = episode / "build" / "narration-raw.wav"
    mastered = episode / "artifacts" / "narration-mastered.wav"
    mastered.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [sys.executable, str(G2_CHECK), "master", str(raw), str(mastered)],
        env=env,
        capture_output=True,
        text=True,
        timeout=MASTER_TIMEOUT_S,
    )
    if not mastered.is_file() or mastered.stat().st_size == 0:
        raise StageError(
            f"render: narration mastering failed:\n{_tail(completed.stderr or completed.stdout)}"
        )

    analysis = _g2_analyze(mastered)
    if analysis.get("pass"):
        return mastered

    measured = analysis.get("measured") or {}
    try:
        integrated = float(measured["integrated_lufs"])
        true_peak = float(measured["true_peak_dbtp"])
    except (KeyError, TypeError, ValueError):
        raise StageError(
            f"render: mastered narration is unusable: {analysis.get('checks')}"
        ) from None

    gain = G2_TARGET_LUFS - integrated
    gain = min(gain, G2_SAFE_TRUE_PEAK_DBTP - true_peak)
    if abs(gain) < 0.05:
        raise StageError(
            "render: mastered narration is out of spec and cannot be corrected "
            f"(integrated {integrated:.2f} LUFS, true peak {true_peak:.2f} dBTP)"
        )

    _apply_gain(mastered, gain)
    corrected = _g2_analyze(mastered)
    if not corrected.get("pass"):
        raise StageError(
            "render: mastered narration is still out of spec after a "
            f"{gain:+.2f} dB trim: {corrected.get('measured')}"
        )
    return mastered


def mux(episode_dir: Path, video: Path, mastered: Path) -> Path:
    """Mux picture with mastered narration, limiting before the AAC encode."""
    final = Path(episode_dir) / "artifacts" / "final.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    completed = _run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-i", str(video),
            "-i", str(mastered),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-af", "alimiter=limit=0.70:level=disabled",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart",
            "-shortest",
            str(final),
        ],
        timeout=FFMPEG_TIMEOUT_S,
    )
    if completed.returncode != 0 or not final.is_file() or final.stat().st_size == 0:
        raise StageError(f"render: mux failed:\n{_tail(completed.stderr)}")
    return final


def conform_delivered_loudness(
    episode_dir: Path,
    video: Path,
    mastered: Path,
    final: Path,
    *,
    attempts: int = 2,
) -> Path:
    """Make the *delivered* file hit -14 LUFS / <= -1 dBTP.

    The mux limiter protects against AAC true-peak overshoot but costs loudness
    (measured: -0.55 LU on the 9 s smoke). Measure the muxed file, trim the
    master by the deficit capped at true-peak headroom, and re-mux — bounded.
    """
    for _attempt in range(attempts):
        analysis = _g2_analyze(final)
        if analysis.get("pass"):
            return final
        measured = analysis.get("measured") or {}
        try:
            integrated = float(measured["integrated_lufs"])
            true_peak = float(measured["true_peak_dbtp"])
        except (KeyError, TypeError, ValueError):
            raise StageError(
                f"render: delivered audio is unusable: {analysis.get('checks')}"
            ) from None

        gain = G2_TARGET_LUFS - integrated
        gain = min(gain, G2_SAFE_TRUE_PEAK_DBTP - true_peak)
        if abs(gain) < 0.05:
            raise StageError(
                "render: delivered audio is out of spec and cannot be corrected "
                f"(integrated {integrated:.2f} LUFS, true peak {true_peak:.2f} dBTP)"
            )
        _apply_gain(mastered, gain)
        final = mux(episode_dir, video, mastered)

    analysis = _g2_analyze(final)
    if analysis.get("pass"):
        return final
    raise StageError(
        f"render: delivered audio is still out of spec after {attempts} conform pass(es): "
        f"{analysis.get('measured')}"
    )


def probe(path: Path) -> dict[str, Any]:
    """Video + audio stream facts for the delivered file."""
    completed = _run(
        [
            "ffprobe", "-v", "error",
            "-show_streams", "-show_format", "-of", "json",
            str(path),
        ],
        timeout=PROBE_TIMEOUT_S,
    )
    if completed.returncode != 0:
        raise StageError(f"render: ffprobe failed for {path}:\n{_tail(completed.stderr)}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise StageError(f"render: ffprobe returned invalid JSON for {path}: {exc}") from exc

    streams = payload.get("streams") or []
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    if video is None or audio is None:
        missing = "video" if video is None else "audio"
        raise StageError(f"render: {path} has no {missing} stream")

    numerator, _, denominator = str(video.get("r_frame_rate") or "0/1").partition("/")
    try:
        fps = float(numerator) / float(denominator or 1)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 0.0

    duration = float((payload.get("format") or {}).get("duration") or 0.0)
    return {
        "duration_s": round(duration, 3),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(fps, 3),
        "pix_fmt": video.get("pix_fmt"),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "audio_sample_rate": int(audio.get("sample_rate") or 0),
        "bytes": path.stat().st_size,
    }


def run(ctx: StageContext) -> StageResult:
    name = episode_renderer(ctx)
    try:
        renderer = renderers.get(name)
    except ValueError as exc:
        raise StageError(f"render: {exc}") from exc

    ok, detail = renderer.available()
    if not ok:
        raise StageError(f"render: {name} is unavailable: {detail}")

    scenes = ctx.require("scenes.json")
    timings = ctx.require("build/timings.json")
    captions = ctx.require("build/captions.json")
    quality = str(((ctx.config or {}).get("render") or {}).get("quality") or "high")

    video = ctx.path("artifacts", "video.mp4")
    render_context = RenderContext(
        episode_dir=ctx.episode_dir,
        scenes=scenes,
        timings=timings,
        captions=captions,
        out_path=video,
        quality=quality,
        channel=ctx.channel,
        log=ctx.log,
    )
    try:
        rendered = renderer.render(render_context)
    except RenderError as exc:
        raise StageError(f"render: {exc}") from exc

    produced = Path(rendered.video)
    if not produced.is_file() or produced.stat().st_size == 0:
        raise StageError(f"render: {name} reported success but wrote no video to {produced}")

    raw = assemble_narration(ctx.episode_dir)
    mastered = master_narration(ctx.episode_dir)
    final = mux(ctx.episode_dir, produced, mastered)
    final = conform_delivered_loudness(ctx.episode_dir, produced, mastered, final)
    measured = probe(final)

    metrics = {
        "renderer": name,
        "duration_s": measured["duration_s"],
        "width": measured["width"],
        "height": measured["height"],
        "fps": measured["fps"],
        "bytes": measured["bytes"],
        "audio_seconds": round(measured["duration_s"], 3),
    }
    ctx.log(
        f"render: {final.name} {measured['width']}x{measured['height']} "
        f"{measured['duration_s']:.2f}s {measured['bytes']} bytes"
    )
    return StageResult(
        artifact="artifacts/final.mp4",
        outputs=(
            _relative(produced, ctx.episode_dir),
            _relative(mastered, ctx.episode_dir),
            _relative(raw, ctx.episode_dir),
            "artifacts/final.mp4",
        ),
        metrics=metrics,
    )


def _relative(path: Path, base: Path) -> str:
    try:
        return str(Path(path).relative_to(base))
    except ValueError:
        return str(path)


__all__ = [
    "assemble_narration",
    "conform_delivered_loudness",
    "episode_renderer",
    "master_narration",
    "mux",
    "probe",
    "run",
]
