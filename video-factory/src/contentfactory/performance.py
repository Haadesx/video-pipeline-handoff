"""Build a directed performance (chunks, speed, pauses) from ``scenes.json``.

Kokoro exposes text, voice and speed only. This module owns the editorial
layer: one chunk per sentence, a small pause between beats, a longer one at a
sentence end, and a marginally faster hook. The output is the manifest
``videofactory.audio.directed`` consumes — so the validation here mirrors that
module's contract exactly (3-40 words, speed 0.80-1.20, pauses <= 900 ms,
48 kHz mono).
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = 1
SAMPLE_RATE = 48000
DEFAULT_FPS = 30

WORDS_MIN = 3
WORDS_MAX = 40
SPEED_MIN = 0.80
SPEED_MAX = 1.20
PAUSE_MAX_MS = 900

HOOK_SPEED = 1.04
NEUTRAL_SPEED = 1.0
PAUSE_BEFORE_MS = 120
PAUSE_AFTER_SENTENCE_MS = 260
PAUSE_AFTER_CLAUSE_MS = 80

MANIFEST_NAME = "performance.json"

_SENTENCE_END = ".!?…"
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")


class PerformanceBuildError(Exception):
    """The scenes document cannot be turned into a valid performance."""


# --- text ---------------------------------------------------------------


def split_sentences(text: str) -> list[str]:
    """Split narration at sentence boundaries; whitespace is collapsed first."""
    collapsed = " ".join(str(text).split())
    if not collapsed:
        return []
    return [part.strip() for part in _SENTENCE_SPLIT.split(collapsed) if part.strip()]


def _words(text: str) -> int:
    return len(text.split())


def _ends_sentence(text: str) -> bool:
    stripped = text.rstrip()
    return bool(stripped) and stripped[-1] in _SENTENCE_END


def _merge_short(sentences: Sequence[str]) -> list[str]:
    """Fold sub-3-word sentences into a neighbour so no chunk violates the floor."""
    merged: list[str] = []
    pending = ""
    for sentence in sentences:
        text = f"{pending} {sentence}".strip() if pending else sentence
        pending = ""
        if _words(text) < WORDS_MIN:
            if merged:
                merged[-1] = f"{merged[-1]} {text}".strip()
            else:
                pending = text
            continue
        merged.append(text)
    if pending:
        if merged:
            merged[-1] = f"{merged[-1]} {pending}".strip()
        else:
            merged.append(pending)
    return merged


def _split_long(text: str) -> list[str]:
    """Split a long sentence into balanced <=40-word pieces at word boundaries."""
    words = text.split()
    if len(words) <= WORDS_MAX:
        return [text]
    pieces = max(1, math.ceil(len(words) / WORDS_MAX))
    base, extra = divmod(len(words), pieces)
    sizes = [base + 1] * extra + [base] * (pieces - extra)
    groups: list[str] = []
    cursor = 0
    for size in sizes:
        groups.append(" ".join(words[cursor : cursor + size]))
        cursor += size
    return groups


def _chunk_scene(text: str) -> list[dict[str, Any]]:
    """Return ordered chunk records with a sentence-end flag."""
    sentences = _merge_short(split_sentences(text))
    if not sentences:
        raise PerformanceBuildError("narration has no captionable text")

    chunks: list[dict[str, Any]] = []
    for sentence_index, sentence in enumerate(sentences):
        pieces = _split_long(sentence)
        for piece_index, piece in enumerate(pieces):
            last_piece = piece_index == len(pieces) - 1
            chunks.append(
                {
                    "text": piece,
                    "sentence_end": _ends_sentence(piece)
                    or (last_piece and sentence_index == len(sentences) - 1),
                }
            )
    return chunks


def _narration_text(scene: Mapping, scene_id: str, episode_dir: Path | None) -> str:
    inline = scene.get("narration_text")
    if isinstance(inline, str) and inline.strip():
        return inline

    relative = scene.get("narration")
    if not isinstance(relative, str) or not relative.strip():
        raise PerformanceBuildError(
            f"scene {scene_id!r}: neither 'narration' nor 'narration_text' is usable"
        )
    if episode_dir is None:
        raise PerformanceBuildError(
            f"scene {scene_id!r}: episode_dir is required to read {relative!r}"
        )

    path = Path(episode_dir) / relative
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PerformanceBuildError(
            f"scene {scene_id!r}: cannot read narration {path}: {exc}"
        ) from exc
    if not text.strip():
        raise PerformanceBuildError(f"scene {scene_id!r}: narration {path} is empty")
    return text


# --- validation ---------------------------------------------------------


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def validate_performance(document: Any) -> None:
    """Raise :class:`PerformanceBuildError` unless the manifest meets the contract."""
    problems: list[str] = []
    if not isinstance(document, Mapping):
        raise PerformanceBuildError("performance must be a JSON object")

    if document.get("schema") != SCHEMA_VERSION:
        problems.append(f"schema must be {SCHEMA_VERSION}, got {document.get('schema')!r}")
    voice = document.get("voice")
    if not isinstance(voice, str) or not voice.strip():
        problems.append("'voice' must be a non-empty string")
    if document.get("sample_rate") != SAMPLE_RATE:
        problems.append(f"sample_rate must be {SAMPLE_RATE}, got {document.get('sample_rate')!r}")

    scenes = document.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise PerformanceBuildError("; ".join(problems + ["'scenes' must be a non-empty list"]))

    seen: set[str] = set()
    for scene_index, scene in enumerate(scenes):
        if not isinstance(scene, Mapping):
            problems.append(f"scenes[{scene_index}] must be an object")
            continue
        scene_id = scene.get("scene_id")
        if not isinstance(scene_id, str) or not scene_id.strip():
            problems.append(f"scenes[{scene_index}]: scene_id must be a non-empty string")
            scene_id = f"scenes[{scene_index}]"
        elif scene_id in seen:
            problems.append(f"duplicate scene_id {scene_id!r}")
        seen.add(str(scene_id))

        chunks = scene.get("chunks")
        if not isinstance(chunks, list) or not chunks:
            problems.append(f"{scene_id}: 'chunks' must be a non-empty list")
            continue
        for chunk_index, chunk in enumerate(chunks):
            where = f"{scene_id} chunk {chunk_index}"
            if not isinstance(chunk, Mapping):
                problems.append(f"{where}: must be an object")
                continue
            text = chunk.get("text")
            if not isinstance(text, str) or not text.strip():
                problems.append(f"{where}: text must be a non-empty string")
                continue
            words = _words(" ".join(text.split()))
            if words < WORDS_MIN:
                problems.append(f"{where}: {words} words is below the {WORDS_MIN}-word floor")
            elif words > WORDS_MAX:
                problems.append(f"{where}: {words} words exceeds the {WORDS_MAX}-word maximum")

            speed = _number(chunk.get("speed"))
            if speed is None:
                problems.append(f"{where}: speed must be a number")
            elif not (SPEED_MIN - 1e-9 <= speed <= SPEED_MAX + 1e-9):
                problems.append(
                    f"{where}: speed {speed:.2f} is outside {SPEED_MIN:.2f}-{SPEED_MAX:.2f}"
                )

            for field_name in ("pause_before_ms", "pause_after_ms"):
                milliseconds = _number(chunk.get(field_name))
                if milliseconds is None:
                    problems.append(f"{where}: {field_name} must be a number")
                elif milliseconds < 0 or milliseconds > PAUSE_MAX_MS:
                    problems.append(
                        f"{where}: {field_name} {milliseconds:g} is outside 0-{PAUSE_MAX_MS} ms"
                    )

    if problems:
        shown = "; ".join(problems[:6])
        more = "" if len(problems) <= 6 else f" (+{len(problems) - 6} more)"
        raise PerformanceBuildError(f"invalid performance: {shown}{more}")


# --- build --------------------------------------------------------------


def build_performance(
    scenes_doc: Mapping | str | Path,
    voice: str,
    fps: int = DEFAULT_FPS,
    *,
    episode_dir: str | Path | None = None,
) -> dict:
    """Turn each scene's narration into directed chunks and write ``performance.json``.

    ``scenes_doc`` may be the parsed scenes document or a path to ``scenes.json``
    (in which case ``episode_dir`` defaults to the file's directory).
    """
    if isinstance(scenes_doc, (str, Path)):
        path = Path(scenes_doc)
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise PerformanceBuildError(f"cannot read scenes document {path}: {exc}") from exc
        if episode_dir is None:
            episode_dir = path.parent
    else:
        document = scenes_doc

    if not isinstance(document, Mapping):
        raise PerformanceBuildError("scenes document must be a JSON object")
    if not isinstance(voice, str) or not voice.strip():
        raise PerformanceBuildError("voice must be a non-empty string")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise PerformanceBuildError(f"fps must be a positive integer, got {fps!r}")

    scenes = document.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise PerformanceBuildError("scenes document has no 'scenes' list")

    base = Path(episode_dir) if episode_dir is not None else None
    built_scenes: list[dict] = []
    for scene_index, scene in enumerate(scenes):
        if not isinstance(scene, Mapping):
            raise PerformanceBuildError(f"scenes[{scene_index}] must be an object")
        scene_id = scene.get("id") or scene.get("scene_id")
        if not isinstance(scene_id, str) or not scene_id.strip():
            raise PerformanceBuildError(f"scenes[{scene_index}] needs a non-empty id")
        scene_id = scene_id.strip()

        text = _narration_text(scene, scene_id, base)
        try:
            chunks = _chunk_scene(text)
        except PerformanceBuildError as exc:
            raise PerformanceBuildError(f"scene {scene_id!r}: {exc}") from exc

        speed = HOOK_SPEED if scene_index == 0 else NEUTRAL_SPEED
        records = []
        for position, chunk in enumerate(chunks):
            records.append(
                {
                    "text": chunk["text"],
                    "speed": round(speed, 2),
                    "pause_before_ms": 0 if position == 0 else PAUSE_BEFORE_MS,
                    "pause_after_ms": (
                        PAUSE_AFTER_SENTENCE_MS
                        if chunk["sentence_end"]
                        else PAUSE_AFTER_CLAUSE_MS
                    ),
                }
            )
        built_scenes.append({"scene_id": scene_id, "chunks": records})

    result = {
        "schema": SCHEMA_VERSION,
        "voice": voice.strip(),
        "sample_rate": SAMPLE_RATE,
        "scenes": built_scenes,
    }
    validate_performance(result)

    if base is not None:
        _write_manifest(base / MANIFEST_NAME, result)
    return result


def _write_manifest(path: Path, document: Mapping) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    os.replace(temporary, path)
