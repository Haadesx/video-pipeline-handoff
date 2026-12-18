"""G3 module A — sample-accurate, integer-frame timeline at 48 kHz.

A scene's length is derived from its *decoded* sample count, never from a
header duration string: ffprobe reports ``duration_ts`` with the stream's
``time_base`` (or ``nb_samples`` when the demuxer exposes it), which is exact
for PCM WAV. Every WAV is re-encoded to canonical 48 kHz mono PCM s16le, and
frames are ``round(samples / 1600)``. Global offsets are cumulative integer
frames — no float seconds are ever accumulated.

Contract (``timings.json``)::

    {"schema": 1, "sample_rate": 48000, "samples_per_frame": 1600, "fps": 30,
     "total_frames": N, "scenes": [{scene_id, script, script_hash, audio_hash,
     audio_samples, sample_rate, start_frame, duration_frames,
     residual_samples, resampled_wav}]}

``residual_samples = audio_samples - duration_frames * samples_per_frame`` is
signed and bounded by half a frame for nearest rounding.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Mapping, Sequence

from ._util import sha256_file, sha256_text, write_json_atomic

SCHEMA_VERSION = 1
DEFAULT_SAMPLE_RATE = 48000
DEFAULT_SAMPLES_PER_FRAME = 1600
DEFAULT_FRAME_RATE = 30
TIMINGS_NAME = "timings.json"
RESAMPLED_DIR = "resampled"

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


class TimelineError(Exception):
    """Base error for the timeline module."""


class ProbeError(TimelineError):
    """ffprobe could not report an exact sample count."""


class ResampleError(TimelineError):
    """ffmpeg could not produce the canonical 48 kHz WAV."""


class TimelineValidationError(TimelineError):
    """A timings document violates the frame contract."""


@dataclass(frozen=True)
class AudioSpec:
    """The audio/frame contract. 48000 == 1600 samples/frame * 30 fps."""

    sample_rate: int = DEFAULT_SAMPLE_RATE
    samples_per_frame: int = DEFAULT_SAMPLES_PER_FRAME
    frame_rate: int = DEFAULT_FRAME_RATE

    def __post_init__(self) -> None:
        for name in ("sample_rate", "samples_per_frame", "frame_rate"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise TimelineError(f"{name} must be a positive integer, got {value!r}")
        exact = self.samples_per_frame * self.frame_rate
        if exact != self.sample_rate:
            raise TimelineError(
                f"inconsistent audio contract: {self.samples_per_frame} samples/frame x "
                f"{self.frame_rate} fps = {exact} Hz, not sample_rate={self.sample_rate}"
            )

    @property
    def fps(self) -> int:
        return self.frame_rate

    @classmethod
    def from_factory(cls, factory: Mapping) -> "AudioSpec":
        """Build from the ``limits.audio`` block of config/factory.yaml."""
        limits = (factory or {}).get("limits") or {}
        audio = limits.get("audio") or {}
        return cls(
            sample_rate=int(audio.get("sample_rate", DEFAULT_SAMPLE_RATE)),
            samples_per_frame=int(audio.get("samples_per_frame", DEFAULT_SAMPLES_PER_FRAME)),
            frame_rate=int(audio.get("frame_rate", DEFAULT_FRAME_RATE)),
        )


@dataclass(frozen=True)
class WavProbe:
    path: Path
    sample_rate: int
    samples: int
    codec: str
    channels: int

    @property
    def duration_s(self) -> float:
        return self.samples / self.sample_rate

    def as_dict(self) -> dict:
        return {
            "path": str(self.path),
            "sample_rate": self.sample_rate,
            "samples": self.samples,
            "duration_s": round(self.duration_s, 6),
            "codec": self.codec,
            "channels": self.channels,
        }


# --- probing --------------------------------------------------------------


def probe_wav(path) -> WavProbe:
    """Exact sample count and rate for one audio file.

    ``duration_ts``/``time_base`` is preferred over any formatted duration:
    the header's decimal ``format.duration`` is a rounded convenience value.
    """
    target = Path(path)
    if not target.is_file():
        raise ProbeError(f"audio file not found: {target}")

    exe = shutil.which("ffprobe")
    if exe is None:
        raise ProbeError("ffprobe not found on PATH")

    completed = subprocess.run(
        [
            exe, "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=sample_rate,duration_ts,time_base,nb_samples,codec_name,channels",
            "-of", "json", str(target),
        ],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip().splitlines()
        raise ProbeError(f"ffprobe failed for {target}: {detail[-1] if detail else 'unknown error'}")

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError(f"ffprobe returned invalid JSON for {target}: {exc}") from exc

    streams = payload.get("streams") or []
    if not streams:
        raise ProbeError(f"no audio stream in {target}")
    stream = streams[0]

    try:
        sample_rate = int(stream["sample_rate"])
    except (KeyError, TypeError, ValueError):
        raise ProbeError(f"{target}: audio stream has no usable sample_rate") from None
    if sample_rate <= 0:
        raise ProbeError(f"{target}: invalid sample_rate {sample_rate!r}")

    samples = _stream_samples(stream, sample_rate, target)
    return WavProbe(
        path=target,
        sample_rate=sample_rate,
        samples=samples,
        codec=str(stream.get("codec_name") or "unknown"),
        channels=int(stream.get("channels") or 1),
    )


def _stream_samples(stream: dict, sample_rate: int, target: Path) -> int:
    reported = stream.get("nb_samples")
    if reported not in (None, "", "N/A"):
        try:
            value = int(reported)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value

    duration_ts = stream.get("duration_ts")
    time_base = stream.get("time_base")
    if duration_ts is None or not time_base:
        raise ProbeError(
            f"{target}: ffprobe exposes neither nb_samples nor duration_ts/time_base; "
            "an exact sample count cannot be established"
        )
    try:
        numerator, denominator = (int(part) for part in str(time_base).split("/", 1))
        ticks = int(duration_ts)
    except (TypeError, ValueError):
        raise ProbeError(f"{target}: unusable time_base {time_base!r} / duration_ts {duration_ts!r}") from None
    if ticks <= 0 or numerator <= 0 or denominator <= 0:
        raise ProbeError(f"{target}: non-positive duration_ts={ticks} time_base={time_base}")

    exact = Fraction(ticks * numerator * sample_rate, denominator)
    samples = int(exact) if exact.denominator == 1 else int(exact + Fraction(1, 2))
    if samples <= 0:
        raise ProbeError(f"{target}: audio stream contains no samples")
    return samples


# --- resampling -----------------------------------------------------------


def resample_wav(source, destination, spec: AudioSpec | None = None) -> WavProbe:
    """Re-encode ``source`` as canonical 48 kHz mono PCM s16le and re-probe it."""
    spec = spec or AudioSpec()
    source_path = Path(source)
    target = Path(destination)
    if not source_path.is_file():
        raise ResampleError(f"source audio not found: {source_path}")

    exe = shutil.which("ffmpeg")
    if exe is None:
        raise ResampleError("ffmpeg not found on PATH")
    target.parent.mkdir(parents=True, exist_ok=True)

    completed = subprocess.run(
        [
            exe, "-v", "error", "-y", "-i", str(source_path),
            "-ar", str(spec.sample_rate), "-ac", "1", "-c:a", "pcm_s16le", str(target),
        ],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        detail = (completed.stderr or "").strip().splitlines()
        raise ResampleError(
            f"ffmpeg failed to resample {source_path} -> {target}: "
            f"{detail[-1] if detail else 'no output written'}"
        )

    probe = probe_wav(target)
    if probe.sample_rate != spec.sample_rate:
        raise ResampleError(
            f"resampled {target} reports {probe.sample_rate} Hz, expected {spec.sample_rate}"
        )
    return probe


# --- build ----------------------------------------------------------------


def build_timeline(
    scenes: Sequence[Mapping],
    build_dir,
    *,
    spec: AudioSpec | None = None,
    resample: bool = True,
) -> dict:
    """Probe, resample and lay out scenes on the integer frame grid.

    Writes ``<build_dir>/timings.json`` and returns the document. Scene start
    frames are cumulative sums of previous *integer* durations.
    """
    spec = spec or AudioSpec()
    build = Path(build_dir)
    build.mkdir(parents=True, exist_ok=True)
    entries: list[Mapping] = list(scenes)
    if not entries:
        raise TimelineValidationError("timeline needs at least one scene")

    resampled_dir = build / RESAMPLED_DIR
    seen: set[str] = set()
    rows: list[dict] = []
    cursor = 0

    for index, scene in enumerate(entries):
        if not isinstance(scene, Mapping):
            raise TimelineValidationError(f"scene {index}: expected a mapping, got {type(scene).__name__}")
        scene_id = str(scene.get("scene_id") or "").strip()
        if not scene_id:
            raise TimelineValidationError(f"scene {index}: missing scene_id")
        if scene_id in seen:
            raise TimelineValidationError(f"duplicate scene_id {scene_id!r}")
        seen.add(scene_id)

        wav_path = scene.get("wav_path")
        if not wav_path:
            raise TimelineValidationError(f"scene {scene_id!r}: missing wav_path")
        script = scene.get("script")
        script_text = "" if script is None else str(script)

        source = probe_wav(wav_path)
        if resample:
            destination = resampled_dir / f"{index:02d}-{_safe_name(scene_id)}.wav"
            canonical = resample_wav(wav_path, destination, spec)
        else:
            if source.sample_rate != spec.sample_rate:
                raise ResampleError(
                    f"scene {scene_id!r}: source is {source.sample_rate} Hz, expected {spec.sample_rate}"
                )
            destination = Path(wav_path)
            canonical = source

        samples = canonical.samples
        frames = (samples + spec.samples_per_frame // 2) // spec.samples_per_frame
        drift = abs(frames - samples / spec.samples_per_frame)
        if frames <= 0 or drift > 1:
            raise TimelineValidationError(
                f"scene {scene_id!r}: {samples} samples at {canonical.sample_rate} Hz is shorter "
                f"than one frame ({spec.samples_per_frame} samples)"
            )
        residual = samples - frames * spec.samples_per_frame

        rows.append(
            {
                "scene_id": scene_id,
                "script": script_text,
                "script_hash": sha256_text(script_text),
                "audio_hash": sha256_file(destination),
                "audio_samples": samples,
                "sample_rate": spec.sample_rate,
                "start_frame": cursor,
                "duration_frames": frames,
                "residual_samples": residual,
                "resampled_wav": _relative(destination, build),
                "source_sample_rate": source.sample_rate,
                "source_samples": source.samples,
            }
        )
        cursor += frames

    document = {
        "schema": SCHEMA_VERSION,
        "sample_rate": spec.sample_rate,
        "samples_per_frame": spec.samples_per_frame,
        "fps": spec.frame_rate,
        "total_frames": cursor,
        "scenes": rows,
    }
    validate_timings(document, spec)
    write_json_atomic(build / TIMINGS_NAME, document)
    return document


def _safe_name(scene_id: str) -> str:
    cleaned = _SAFE.sub("-", scene_id).strip("-")
    return cleaned or "scene"


def _relative(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


# --- validation -----------------------------------------------------------


def validate_timings(document, spec: AudioSpec | None = None) -> None:
    """Raise :class:`TimelineValidationError` unless the frame contract holds."""
    if not isinstance(document, dict):
        raise TimelineValidationError("timings must be a JSON object")

    problems: list[str] = []
    if document.get("schema") != SCHEMA_VERSION:
        problems.append(f"schema must be {SCHEMA_VERSION}, got {document.get('schema')!r}")

    try:
        rate = int(document["sample_rate"])
        spf = int(document["samples_per_frame"])
        fps = int(document["fps"])
    except (KeyError, TypeError, ValueError):
        raise TimelineValidationError(
            "timings must define integer sample_rate, samples_per_frame and fps"
        ) from None
    if rate != spf * fps:
        problems.append(f"sample_rate {rate} != samples_per_frame {spf} x fps {fps}")
    if spec is not None and (rate, spf, fps) != (spec.sample_rate, spec.samples_per_frame, spec.frame_rate):
        problems.append(
            f"timings contract ({rate}/{spf}/{fps}) != expected "
            f"({spec.sample_rate}/{spec.samples_per_frame}/{spec.frame_rate})"
        )

    scenes = document.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise TimelineValidationError("timings needs a non-empty 'scenes' list")

    cursor = 0
    seen: set[str] = set()
    for index, scene in enumerate(scenes):
        where = f"scenes[{index}]"
        if not isinstance(scene, dict):
            problems.append(f"{where}: expected an object")
            continue
        scene_id = scene.get("scene_id")
        if not isinstance(scene_id, str) or not scene_id:
            problems.append(f"{where}: missing scene_id")
        elif scene_id in seen:
            problems.append(f"{where}: duplicate scene_id {scene_id!r}")
        else:
            seen.add(scene_id)

        try:
            frames = int(scene["duration_frames"])
            samples = int(scene["audio_samples"])
            start = int(scene["start_frame"])
            residual = int(scene["residual_samples"])
            scene_rate = int(scene["sample_rate"])
        except (KeyError, TypeError, ValueError):
            problems.append(f"{where}: needs integer duration_frames/audio_samples/start_frame/residual_samples/sample_rate")
            continue

        if frames <= 0:
            problems.append(f"{where}: duration_frames must be > 0, got {frames}")
        if samples <= 0:
            problems.append(f"{where}: audio_samples must be > 0, got {samples}")
        if scene_rate != rate:
            problems.append(f"{where}: sample_rate {scene_rate} != document rate {rate}")
        if start != cursor:
            problems.append(f"{where}: start_frame {start} is not contiguous (expected {cursor})")
        expected_residual = samples - frames * spf
        if residual != expected_residual:
            problems.append(
                f"{where}: residual_samples {residual} != audio_samples - duration_frames*spf ({expected_residual})"
            )
        if abs(residual) > spf:
            problems.append(f"{where}: |residual_samples| {abs(residual)} exceeds one frame ({spf})")
        if "script" in scene and not isinstance(scene["script"], str):
            problems.append(f"{where}: script must be a string")
        cursor = start + max(frames, 0)

    total = document.get("total_frames")
    total_int = -1
    if isinstance(total, (int, str)) and not isinstance(total, bool):
        try:
            total_int = int(total)
        except ValueError:
            total_int = -1
    if total_int != cursor:
        problems.append(f"total_frames {total!r} != sum(duration_frames) {cursor}")

    if problems:
        shown = "; ".join(problems[:5])
        more = "" if len(problems) <= 5 else f" (+{len(problems) - 5} more)"
        raise TimelineValidationError(f"invalid timings: {shown}{more}")


def load_timings(path, spec: AudioSpec | None = None) -> dict:
    target = Path(path)
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise TimelineValidationError(f"timings not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise TimelineValidationError(
            f"timings is not valid JSON: {target} (line {exc.lineno}: {exc.msg})"
        ) from exc
    except OSError as exc:
        raise TimelineValidationError(f"cannot read timings {target}: {exc}") from exc
    validate_timings(document, spec)
    return document


def timings_path(build_dir) -> Path:
    return Path(build_dir) / TIMINGS_NAME


def frame_at(seconds: float, fps: float) -> int:
    """Nearest frame index for a duration in seconds (half-up, never banker's)."""
    return int(math.floor(seconds * fps + 0.5))
