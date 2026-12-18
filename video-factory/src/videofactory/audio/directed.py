"""Directed TTS — a performance, not a paragraph.

Kokoro exposes exactly three controls: text, voice and speed. Everything that
makes narration *act* — the breath before a reveal, the beat after a claim —
is editor-side timing. This module therefore synthesises narration in short
chunks, each with its own speed, and lays them out with silence it generates
itself rather than silence inherited from the TTS wrapper.

Layout rule (deterministic and additive)::

    scene = sum(pause_before[i] + audio[i] + pause_after[i])

so the gap between two chunks is the previous chunk's ``pause_after_ms`` plus
the next chunk's ``pause_before_ms``. Nothing is inferred and every millisecond
in the file is declared by the performance manifest.

Silence is written as canonical digital silence (all-zero PCM), which is what
``ffmpeg -f lavfi -i anullsrc`` would produce at 48 kHz mono s16le, but with an
exact sample count and no subprocess. The TTS file's own leading/trailing
silence is measured and removed first, with the trimmed amounts recorded in
the manifest.

Chunk audio is content-addressed: ``sha256(voice|speed|text|engine pin)``. A
cache hit never invokes the engine. The cache stores the *untrimmed* canonical
48 kHz WAV so a hit and a miss produce identical trim figures.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Sequence

from ._util import sha256_file, write_json_atomic
from .timeline import AudioSpec, TimelineError, resample_wav

SCHEMA_VERSION = 1
DEFAULT_SAMPLE_RATE = 48000
DEFAULT_ENGINE_PIN = "0.7.63"
HYPERFRAMES_ENGINE = "hyperframes"

SPEED_MIN = 0.80
SPEED_MAX = 1.20
PAUSE_MAX_MS = 900
WORDS_MIN = 3
WORDS_MAX = 40
WORDS_PREFERRED = (8, 22)

# -50 dBFS is comfortably below speech and above 16-bit dither/DC offset, so a
# Kokoro wrapper's digital-silence margin is removed without eating breath.
TRIM_THRESHOLD_DBFS = -50.0

CACHE_DIRNAME = Path(".cache") / "tts-chunks"
MANIFEST_NAME = "directed-manifest.json"
ARTIFACTS_DIR = "artifacts"
BUILD_DIR = "build"

REPO_ROOT = Path(__file__).resolve().parents[3]

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


class DirectedError(Exception):
    """Base error for the directed-TTS module."""


class PerformanceError(DirectedError):
    """The performance manifest is malformed or violates the contract."""


class SynthesisError(DirectedError):
    """The engine or the audio assembly failed."""


# --- performance model ----------------------------------------------------


@dataclass(frozen=True)
class ChunkSpec:
    index: int
    text: str
    speed: float
    pause_before_ms: int
    pause_after_ms: int


@dataclass(frozen=True)
class SceneSpec:
    scene_id: str
    chunks: tuple[ChunkSpec, ...]


@dataclass(frozen=True)
class Performance:
    voice: str
    sample_rate: int
    scenes: tuple[SceneSpec, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _number(value, where: str, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PerformanceError(f"{where}: {field_name} must be a number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise PerformanceError(f"{where}: {field_name} must be finite, got {value!r}")
    return number


def load_performance(path) -> Performance:
    """Parse and validate one episode's ``performance.json``."""
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PerformanceError(f"performance manifest not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise PerformanceError(
            f"performance manifest is not valid JSON: {target} (line {exc.lineno}: {exc.msg})"
        ) from exc
    except OSError as exc:
        raise PerformanceError(f"cannot read performance manifest {target}: {exc}") from exc

    if not isinstance(payload, Mapping):
        raise PerformanceError(f"{target}: top level must be a JSON object")

    voice = payload.get("voice")
    if not isinstance(voice, str) or not voice.strip():
        raise PerformanceError(f"{target}: 'voice' must be a non-empty string")
    voice = voice.strip()

    sample_rate = payload.get("sample_rate", DEFAULT_SAMPLE_RATE)
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, int):
        raise PerformanceError(f"{target}: 'sample_rate' must be an integer")
    if sample_rate != DEFAULT_SAMPLE_RATE:
        raise PerformanceError(
            f"{target}: sample_rate must be {DEFAULT_SAMPLE_RATE}, got {sample_rate}"
        )

    raw_scenes = payload.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise PerformanceError(f"{target}: 'scenes' must be a non-empty list")

    warnings: list[str] = []
    scenes: list[SceneSpec] = []
    seen: set[str] = set()
    safe_names: dict[str, str] = {}

    for scene_index, raw_scene in enumerate(raw_scenes):
        if not isinstance(raw_scene, Mapping):
            raise PerformanceError(f"scenes[{scene_index}]: expected an object")
        scene_id = raw_scene.get("scene_id")
        if not isinstance(scene_id, str) or not scene_id.strip():
            raise PerformanceError(f"scenes[{scene_index}]: 'scene_id' must be a non-empty string")
        scene_id = scene_id.strip()
        if scene_id in seen:
            raise PerformanceError(f"duplicate scene_id {scene_id!r}")
        seen.add(scene_id)

        safe = _safe_name(scene_id)
        if safe in safe_names:
            raise PerformanceError(
                f"scene_id {scene_id!r} collides with {safe_names[safe]!r} on disk as {safe!r}"
            )
        safe_names[safe] = scene_id

        raw_chunks = raw_scene.get("chunks")
        if not isinstance(raw_chunks, list) or not raw_chunks:
            raise PerformanceError(f"scene {scene_id!r}: 'chunks' must be a non-empty list")

        chunks: list[ChunkSpec] = []
        for chunk_index, raw_chunk in enumerate(raw_chunks):
            where = f"{scene_id} chunk {chunk_index}"
            if not isinstance(raw_chunk, Mapping):
                raise PerformanceError(f"{where}: expected an object")

            text = raw_chunk.get("text")
            if not isinstance(text, str) or not text.strip():
                raise PerformanceError(f"{where}: 'text' must be a non-empty string")
            text = " ".join(text.split())
            words = len(text.split())
            if words > WORDS_MAX:
                raise PerformanceError(
                    f"{where}: {words} words exceeds the {WORDS_MAX}-word maximum "
                    "(split the beat instead of speeding the voice up)"
                )
            if words < WORDS_MIN:
                warnings.append(
                    f"{where}: {words} {'word' if words == 1 else 'words'} is below the "
                    f"{WORDS_MIN}-word floor; verify the beat needs to be this short"
                )
            low, high = WORDS_PREFERRED
            if words < low or words > high:
                warnings.append(
                    f"{where}: {words} words is outside the preferred {low}-{high} word range"
                )

            speed = _number(raw_chunk.get("speed", 1.0), where, "speed")
            if speed < SPEED_MIN - 1e-9 or speed > SPEED_MAX + 1e-9:
                raise PerformanceError(
                    f"{where}: speed {speed:.2f} is outside the allowed "
                    f"{SPEED_MIN:.2f}-{SPEED_MAX:.2f} range"
                )
            speed = round(speed, 2)

            pauses = {}
            for field_name in ("pause_before_ms", "pause_after_ms"):
                milliseconds = _number(raw_chunk.get(field_name, 0), where, field_name)
                if milliseconds < 0 or milliseconds > PAUSE_MAX_MS:
                    raise PerformanceError(
                        f"{where}: {field_name} {milliseconds:g} is outside the allowed "
                        f"0-{PAUSE_MAX_MS} ms range"
                    )
                pauses[field_name] = int(round(milliseconds))

            chunks.append(
                ChunkSpec(
                    index=chunk_index,
                    text=text,
                    speed=speed,
                    pause_before_ms=pauses["pause_before_ms"],
                    pause_after_ms=pauses["pause_after_ms"],
                )
            )

        scenes.append(SceneSpec(scene_id=scene_id, chunks=tuple(chunks)))

    return Performance(
        voice=voice,
        sample_rate=sample_rate,
        scenes=tuple(scenes),
        warnings=tuple(warnings),
    )


def _safe_name(scene_id: str) -> str:
    cleaned = _SAFE.sub("-", scene_id).strip("-")
    return cleaned or "scene"


# --- cache ----------------------------------------------------------------


def cache_key(*, voice: str, speed: float, text: str, engine_pin: str) -> str:
    """Content address for one chunk: voice, speed, text and engine pin."""
    material = f"{voice}|{float(speed):.2f}|{text}|{engine_pin}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def default_cache_dir() -> Path:
    explicit = os.environ.get("VF_TTS_CACHE_DIR")
    if explicit:
        return Path(explicit)
    root = os.environ.get("VF_ROOT")
    base = Path(root) if root else REPO_ROOT
    return base / CACHE_DIRNAME


def default_engine_pin() -> str:
    return os.environ.get("HYPERFRAMES_CLI_PIN") or DEFAULT_ENGINE_PIN


def _cache_meta_path(cache: Path, key: str) -> Path:
    return cache / f"{key}.json"


def _cache_wav_path(cache: Path, key: str) -> Path:
    return cache / f"{key}.wav"


def _read_cached(cache: Path, key: str, *, voice: str, speed: float, text: str, engine_pin: str):
    """Return the cached canonical frames, or ``None`` for a miss/corrupt entry."""
    wav = _cache_wav_path(cache, key)
    meta_path = _cache_meta_path(cache, key)
    if not wav.is_file() or not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(meta, Mapping):
        return None
    if meta.get("voice") != voice or meta.get("text") != text or meta.get("engine_pin") != engine_pin:
        return None
    try:
        cached_speed = float(meta.get("speed"))
    except (TypeError, ValueError):
        return None
    if abs(cached_speed - speed) > 1e-9:
        return None

    try:
        frames, samples = _read_pcm(wav)
    except SynthesisError:
        return None
    if samples != meta.get("samples"):
        return None
    if sha256_file(wav) != meta.get("sha256"):
        return None
    return frames


def _store_cache(
    cache: Path,
    key: str,
    canonical: Path,
    *,
    voice: str,
    speed: float,
    text: str,
    engine_pin: str,
) -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    target = _cache_wav_path(cache, key)
    descriptor, tmp_name = tempfile.mkstemp(dir=str(cache), prefix=f".{key}.", suffix=".tmp")
    os.close(descriptor)
    try:
        shutil.copyfile(canonical, tmp_name)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise

    _frames, samples = _read_pcm(target)
    write_json_atomic(
        _cache_meta_path(cache, key),
        {
            "key": key,
            "voice": voice,
            "speed": round(speed, 2),
            "text": text,
            "engine_pin": engine_pin,
            "sample_rate": DEFAULT_SAMPLE_RATE,
            "samples": samples,
            "duration_s": round(samples / DEFAULT_SAMPLE_RATE, 9),
            "sha256": sha256_file(target),
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return target


# --- engine ---------------------------------------------------------------

Engine = Callable[..., None]


def build_command(
    text: str,
    *,
    voice: str,
    speed: float,
    output_path,
    engine_pin: str | None = None,
) -> list[str]:
    """Exact argv for the pinned HyperFrames TTS CLI."""
    pin = engine_pin or default_engine_pin()
    return [
        "npx",
        "--yes",
        f"hyperframes@{pin}",
        "tts",
        text,
        "--output",
        str(output_path),
        "--voice",
        voice,
        "--speed",
        f"{float(speed):.2f}",
        "--json",
    ]


def engine_env() -> dict[str, str]:
    """Child environment: no PYTHONPATH, HyperFrames variables inherited as set."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def hyperframes_engine(text: str, *, voice: str, speed: float, output_path) -> None:
    command = build_command(text, voice=voice, speed=speed, output_path=output_path)
    completed = subprocess.run(command, env=engine_env(), capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        raise SynthesisError(
            f"hyperframes tts failed ({completed.returncode}) for {text!r}: "
            f"{detail[-1] if detail else 'no output'}"
        )


ENGINES: dict[str, Engine] = {HYPERFRAMES_ENGINE: hyperframes_engine}


def register_engine(name: str, engine: Engine) -> None:
    """Register an alternative engine (tests, future local models)."""
    if not name or not callable(engine):
        raise DirectedError("register_engine needs a name and a callable")
    ENGINES[name] = engine


def _resolve_engine(engine) -> tuple[Engine, str]:
    if engine is None:
        return ENGINES[HYPERFRAMES_ENGINE], f"{HYPERFRAMES_ENGINE}@{default_engine_pin()}"
    if isinstance(engine, str):
        try:
            resolved = ENGINES[engine]
        except KeyError:
            known = ", ".join(sorted(ENGINES)) or "none"
            raise DirectedError(f"unknown engine {engine!r} (known: {known})") from None
        pin = default_engine_pin()
        label = f"{engine}@{pin}" if engine == HYPERFRAMES_ENGINE else engine
        return resolved, label
    if callable(engine):
        return engine, getattr(engine, "__name__", "custom")
    raise DirectedError(f"engine must be a name or a callable, got {type(engine).__name__}")


# --- WAV primitives -------------------------------------------------------


def _ms_to_samples(milliseconds: int) -> int:
    return milliseconds * DEFAULT_SAMPLE_RATE // 1000


def _seconds(samples: int) -> float:
    return round(samples / DEFAULT_SAMPLE_RATE, 9)


def _milliseconds(samples: int) -> float:
    return round(samples * 1000.0 / DEFAULT_SAMPLE_RATE, 3)


def _read_pcm(path) -> tuple[bytes, int]:
    try:
        with wave.open(str(path), "rb") as handle:
            if (
                handle.getnchannels() != 1
                or handle.getsampwidth() != 2
                or handle.getframerate() != DEFAULT_SAMPLE_RATE
            ):
                raise SynthesisError(
                    f"{path}: expected 48 kHz mono pcm_s16le, got "
                    f"{handle.getframerate()} Hz / {handle.getnchannels()} ch / "
                    f"{handle.getsampwidth() * 8} bit"
                )
            frames = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError) as exc:
        raise SynthesisError(f"unreadable WAV {path}: {exc}") from exc
    return frames, len(frames) // 2


def _wav_format(path) -> tuple[int, int, int] | None:
    try:
        with wave.open(str(path), "rb") as handle:
            return (handle.getnchannels(), handle.getsampwidth(), handle.getframerate())
    except (wave.Error, EOFError, OSError):
        return None


def _canonicalise(source: Path, destination: Path) -> None:
    """Rewrite an engine WAV as 48 kHz mono pcm_s16le (no-op when already canonical)."""
    if _wav_format(source) == (1, 2, DEFAULT_SAMPLE_RATE):
        shutil.copyfile(source, destination)
        return
    try:
        resample_wav(source, destination, AudioSpec())
    except TimelineError as exc:
        raise SynthesisError(f"cannot canonicalise engine output {source}: {exc}") from exc


def _trim_silence(frames: bytes, *, where: str) -> tuple[bytes, int, int, int]:
    """Strip digital silence from both edges; return (audio, lead, trail, total)."""
    values = array.array("h")
    values.frombytes(frames)
    if sys.byteorder == "big":
        values.byteswap()
    total = len(values)
    if total == 0:
        raise SynthesisError(f"{where}: engine produced an empty WAV")

    threshold = int(round(32767 * 10 ** (TRIM_THRESHOLD_DBFS / 20.0)))
    first = 0
    while first < total and abs(values[first]) <= threshold:
        first += 1
    if first == total:
        raise SynthesisError(
            f"{where}: engine output is entirely below {TRIM_THRESHOLD_DBFS:g} dBFS"
        )
    last = total - 1
    while last > first and abs(values[last]) <= threshold:
        last -= 1

    trimmed = frames[first * 2 : (last + 1) * 2]
    return trimmed, first, total - 1 - last, total


def _write_wav(path: Path, frames: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    os.close(descriptor)
    try:
        with wave.open(tmp_name, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(DEFAULT_SAMPLE_RATE)
            handle.writeframes(frames)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


# --- assembly -------------------------------------------------------------


def _prepare_chunk(
    chunk: ChunkSpec,
    *,
    scene_id: str,
    voice: str,
    engine: Engine,
    engine_pin: str,
    cache: Path,
    force: bool,
) -> tuple[bytes, bool, float, int, int]:
    """Return (trimmed audio, cache_hit, synthesis_seconds, lead, trail)."""
    where = f"{scene_id} chunk {chunk.index}"
    key = cache_key(voice=voice, speed=chunk.speed, text=chunk.text, engine_pin=engine_pin)

    frames = None if force else _read_cached(
        cache, key, voice=voice, speed=chunk.speed, text=chunk.text, engine_pin=engine_pin
    )
    cache_hit = frames is not None
    synthesis_seconds = 0.0

    if frames is None:
        tmp_dir = cache / ".tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        raw = tmp_dir / f"{key}.engine.wav"
        canonical = tmp_dir / f"{key}.canonical.wav"
        raw.unlink(missing_ok=True)
        canonical.unlink(missing_ok=True)

        started = time.perf_counter()
        engine(chunk.text, voice=voice, speed=chunk.speed, output_path=raw)
        synthesis_seconds = round(time.perf_counter() - started, 6)

        if not raw.is_file() or raw.stat().st_size == 0:
            raise SynthesisError(f"{where}: engine wrote no audio to {raw}")
        _canonicalise(raw, canonical)
        _store_cache(
            cache, key, canonical, voice=voice, speed=chunk.speed, text=chunk.text, engine_pin=engine_pin
        )
        frames, _samples = _read_pcm(_cache_wav_path(cache, key))
        raw.unlink(missing_ok=True)
        canonical.unlink(missing_ok=True)

    trimmed, lead, trail, _total = _trim_silence(frames, where=where)
    return trimmed, cache_hit, synthesis_seconds, lead, trail


def _render_scene(
    scene: SceneSpec,
    *,
    voice: str,
    engine: Engine,
    engine_pin: str,
    cache: Path,
    force: bool,
) -> tuple[dict, bytes]:
    output = bytearray()
    cursor = 0
    records: list[dict] = []
    hits = 0
    speech_samples = 0

    for chunk in scene.chunks:
        gap = _ms_to_samples(chunk.pause_before_ms)
        if gap:
            output += b"\x00\x00" * gap
            cursor += gap

        payload, cache_hit, synthesis_seconds, lead, trail = _prepare_chunk(
            chunk,
            scene_id=scene.scene_id,
            voice=voice,
            engine=engine,
            engine_pin=engine_pin,
            cache=cache,
            force=force,
        )
        start = cursor
        output += payload
        cursor += len(payload) // 2
        end = cursor
        hits += 1 if cache_hit else 0

        trailing = _ms_to_samples(chunk.pause_after_ms)
        if trailing:
            output += b"\x00\x00" * trailing
            cursor += trailing

        speech_samples += len(payload) // 2
        records.append(
            {
                "index": chunk.index,
                "text": chunk.text,
                "speed": chunk.speed,
                "synthesis_seconds": synthesis_seconds,
                "audio_seconds": _seconds(len(payload) // 2),
                "start_s": _seconds(start),
                "end_s": _seconds(end),
                "pause_before_ms": chunk.pause_before_ms,
                "pause_after_ms": chunk.pause_after_ms,
                "cache_hit": cache_hit,
                "trimmed_leading_ms": _milliseconds(lead),
                "trimmed_trailing_ms": _milliseconds(trail),
            }
        )

    record = {
        "scene_id": scene.scene_id,
        "wav": f"{ARTIFACTS_DIR}/{_safe_name(scene.scene_id)}.wav",
        "samples": cursor,
        "duration_s": _seconds(cursor),
        "speech_seconds": _seconds(speech_samples),
        "silence_seconds": _seconds(cursor - speech_samples),
        "cache_hits": hits,
        "cache_misses": len(scene.chunks) - hits,
        "chunks": records,
    }
    return record, bytes(output)


def _prepare_engine_plan(
    scene: SceneSpec, *, voice: str, engine_pin: str, cache: Path
) -> list[dict]:
    planned = []
    for chunk in scene.chunks:
        key = cache_key(voice=voice, speed=chunk.speed, text=chunk.text, engine_pin=engine_pin)
        hit = _read_cached(
            cache, key, voice=voice, speed=chunk.speed, text=chunk.text, engine_pin=engine_pin
        ) is not None
        output_path = cache / ".tmp" / f"{key}.engine.wav"
        planned.append(
            {
                "index": chunk.index,
                "text": chunk.text,
                "speed": chunk.speed,
                "cache_hit": hit,
                "cache_key": key,
                "output": str(output_path),
                "command": build_command(
                    chunk.text,
                    voice=voice,
                    speed=chunk.speed,
                    output_path=output_path,
                    engine_pin=engine_pin,
                ),
            }
        )
    return planned


def _select(scenes: Sequence[SceneSpec], only) -> list[SceneSpec]:
    if not only:
        return list(scenes)
    wanted = [only] if isinstance(only, str) else list(only)
    known = {scene.scene_id: scene for scene in scenes}
    missing = [name for name in wanted if name not in known]
    if missing:
        available = ", ".join(scene.scene_id for scene in scenes)
        raise DirectedError(f"unknown scene(s): {', '.join(missing)} (available: {available})")
    wanted_set = set(wanted)
    return [scene for scene in scenes if scene.scene_id in wanted_set]


def _previous_manifest(episode: Path) -> dict[str, dict]:
    path = episode / BUILD_DIR / MANIFEST_NAME
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    scenes = document.get("scenes")
    if not isinstance(scenes, list):
        return {}
    return {
        scene["scene_id"]: scene
        for scene in scenes
        if isinstance(scene, Mapping) and isinstance(scene.get("scene_id"), str)
    }


def _guard_targets(episode: Path, scenes: Sequence[SceneSpec], force: bool) -> None:
    """Refuse to overwrite narration this module did not produce."""
    managed = _previous_manifest(episode)
    for scene in scenes:
        target = episode / ARTIFACTS_DIR / f"{_safe_name(scene.scene_id)}.wav"
        if target.exists() and scene.scene_id not in managed and not force:
            raise SynthesisError(
                f"{target} already exists and was not produced by a directed performance; "
                "pass --force to overwrite"
            )


# --- public entry point ---------------------------------------------------


def synthesize(
    performance,
    episode_dir,
    *,
    engine=None,
    cache_dir=None,
    force: bool = False,
    dry_run: bool = False,
    only=None,
    engine_pin: str | None = None,
) -> dict:
    """Render every selected scene; write WAVs + ``build/directed-manifest.json``.

    ``dry_run`` prints nothing by itself (the CLI does that) and writes nothing:
    it returns a plan of exact commands and cache hits.
    """
    spec = load_performance(performance) if isinstance(performance, (str, Path)) else performance
    if not isinstance(spec, Performance):
        raise DirectedError(f"expected a Performance or path, got {type(performance).__name__}")

    episode = Path(episode_dir)
    if not episode.is_dir():
        raise DirectedError(f"episode directory not found: {episode}")

    engine_fn, engine_label = _resolve_engine(engine)
    pin = engine_pin or default_engine_pin()
    cache = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    scenes = _select(spec.scenes, only)

    warnings = list(spec.warnings)
    if "HYPERFRAMES_PYTHON" not in os.environ:
        warnings.append(
            "HYPERFRAMES_PYTHON is not set; hyperframes tts will resolve its own interpreter"
        )

    if dry_run:
        plan_scenes = [
            {
                "scene_id": scene.scene_id,
                "chunks": _prepare_engine_plan(
                    scene, voice=spec.voice, engine_pin=pin, cache=cache
                ),
            }
            for scene in scenes
        ]
        return {
            "dry_run": True,
            "episode": episode.name,
            "episode_dir": str(episode.resolve()),
            "voice": spec.voice,
            "sample_rate": spec.sample_rate,
            "engine": engine_label,
            "engine_pin": pin,
            "warnings": warnings,
            "scenes": plan_scenes,
            "commands": [
                shlex.join(chunk["command"])
                for scene in plan_scenes
                for chunk in scene["chunks"]
            ],
        }

    if not scenes:
        raise DirectedError("no scenes selected")

    _guard_targets(episode, scenes, force)

    rendered: list[dict] = []
    timeline_scenes: list[dict] = []
    totals = {
        "scenes": 0,
        "chunks": 0,
        "speech_seconds": 0.0,
        "silence_seconds": 0.0,
        "total_seconds": 0.0,
        "cache_hits": 0,
        "cache_misses": 0,
    }

    for scene in scenes:
        record, payload = _render_scene(
            scene,
            voice=spec.voice,
            engine=engine_fn,
            engine_pin=pin,
            cache=cache,
            force=force,
        )
        target = episode / record["wav"]
        _write_wav(target, payload)
        _written, samples = _read_pcm(target)
        if samples != record["samples"]:
            raise SynthesisError(
                f"{target}: wrote {samples} samples, expected {record['samples']}"
            )
        record["sha256"] = sha256_file(target)
        rendered.append(record)

        timeline_scenes.append(
            {
                "scene_id": scene.scene_id,
                "wav_path": str(target.resolve()),
                "script": " ".join(chunk.text for chunk in scene.chunks),
            }
        )

        totals["scenes"] += 1
        totals["chunks"] += len(scene.chunks)
        totals["speech_seconds"] += record["speech_seconds"]
        totals["silence_seconds"] += record["silence_seconds"]
        totals["total_seconds"] += record["duration_s"]
        totals["cache_hits"] += record["cache_hits"]
        totals["cache_misses"] += record["cache_misses"]

    for key in ("speech_seconds", "silence_seconds", "total_seconds"):
        totals[key] = round(totals[key], 9)

    document = {
        "schema": SCHEMA_VERSION,
        "kind": "directed-performance",
        "episode": episode.name,
        "episode_dir": str(episode.resolve()),
        "voice": spec.voice,
        "sample_rate": spec.sample_rate,
        "engine": engine_label,
        "engine_pin": pin,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "warnings": warnings,
        "scenes": rendered,
        "totals": totals,
        "timeline_scenes": timeline_scenes,
    }
    write_json_atomic(episode / BUILD_DIR / MANIFEST_NAME, document)
    return document
