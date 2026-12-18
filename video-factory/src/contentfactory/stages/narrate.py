"""Narrate stage — turn ``scenes.json`` into directed Kokoro narration WAVs.

The performance builder owns the editorial decisions; ``videofactory.audio.directed``
owns synthesis, the content-addressed chunk cache, silence layout and the
``build/directed-manifest.json`` receipt. This stage only wires them together
with the environment the pinned HyperFrames TTS CLI needs.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Mapping

from videofactory.audio import directed

from ..contracts import StageContext, StageError, StageResult
from ..performance import PerformanceBuildError, build_performance

REPO_ROOT = Path(__file__).resolve().parents[3]
ENGINE_PIN = "0.7.63"
DEFAULT_HYPERFRAMES_PYTHON = REPO_ROOT / ".venvs" / "tts" / "bin" / "python"
DEFAULT_HYPERFRAMES_CACHE = REPO_ROOT / ".cache" / "hyperframes"
MANIFEST_NAME = "build/directed-manifest.json"


@contextmanager
def tts_environment(
    *,
    python: str | None = None,
    cache_dir: str | None = None,
) -> Iterator[None]:
    """Expose the TTS interpreter/cache and drop the poisoned ``PYTHONPATH``.

    ``directed.hyperframes_engine`` copies ``os.environ`` for the child, so the
    variables have to be live while ``synthesize`` runs.
    """
    overrides = {
        "HYPERFRAMES_PYTHON": str(
            python
            or os.environ.get("HYPERFRAMES_PYTHON")
            or DEFAULT_HYPERFRAMES_PYTHON
        ),
        "HYPERFRAMES_CACHE_DIR": str(
            cache_dir
            or os.environ.get("HYPERFRAMES_CACHE_DIR")
            or DEFAULT_HYPERFRAMES_CACHE
        ),
    }
    saved = {key: os.environ.get(key) for key in (*overrides, "PYTHONPATH")}
    os.environ.update(overrides)
    os.environ.pop("PYTHONPATH", None)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _voice(ctx: StageContext) -> str:
    voice = (ctx.channel or {}).get("voice") or "af_heart"
    return str(voice).strip()


def _fps(scenes_doc: Mapping, ctx: StageContext) -> int:
    candidates = [
        scenes_doc.get("fps"),
        ((ctx.channel or {}).get("format") or {}).get("fps"),
        30,
    ]
    for value in candidates:
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    raise StageError(f"narrate: no usable fps in scenes.json or channel (got {candidates!r})")


def run(ctx: StageContext) -> StageResult:
    scenes_doc = ctx.require("scenes.json")
    if not isinstance(scenes_doc, Mapping):
        raise StageError("narrate: scenes.json must be a JSON object")

    try:
        performance = build_performance(
            scenes_doc,
            _voice(ctx),
            fps=_fps(scenes_doc, ctx),
            episode_dir=ctx.episode_dir,
        )
    except PerformanceBuildError as exc:
        raise StageError(f"narrate: {exc}") from exc

    performance_path = ctx.path("performance.json")
    if not performance_path.is_file():  # defensive: builder writes it
        raise StageError(f"narrate: performance manifest was not written: {performance_path}")

    ctx.log(
        f"narrate: {len(performance['scenes'])} scene(s), "
        f"{sum(len(scene['chunks']) for scene in performance['scenes'])} chunk(s)"
    )

    try:
        with tts_environment():
            manifest = directed.synthesize(
                performance_path,
                ctx.episode_dir,
                force=ctx.force,
                engine_pin=ENGINE_PIN,
            )
    except directed.DirectedError as exc:
        raise StageError(f"narrate: directed synthesis failed: {exc}") from exc

    if not isinstance(manifest, Mapping) or not manifest.get("scenes"):
        raise StageError("narrate: synthesis returned no scene records")

    manifest_path = ctx.episode_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        raise StageError(f"narrate: synthesis did not write {MANIFEST_NAME}")

    outputs: list[str] = []
    missing: list[str] = []
    for record in manifest["scenes"]:
        relative = record.get("wav") if isinstance(record, Mapping) else None
        if not isinstance(relative, str) or not relative:
            raise StageError(f"narrate: malformed scene record in {MANIFEST_NAME}: {record!r}")
        wav = ctx.episode_dir / relative
        if not wav.is_file() or wav.stat().st_size == 0:
            missing.append(relative)
        else:
            outputs.append(relative)
    if missing:
        raise StageError(f"narrate: missing narration WAV(s): {', '.join(sorted(missing))}")

    totals = manifest.get("totals") or {}
    metrics = {
        "scenes": len(manifest["scenes"]),
        "chunks": int(totals.get("chunks") or 0),
        "audio_seconds": float(totals.get("total_seconds") or 0.0),
        "speech_seconds": float(totals.get("speech_seconds") or 0.0),
        "cache_hits": int(totals.get("cache_hits") or 0),
        "cache_misses": int(totals.get("cache_misses") or 0),
    }
    return StageResult(
        artifact=MANIFEST_NAME,
        outputs=tuple(outputs),
        metrics=metrics,
    )
