"""Sidecar subtitle export from the caption IR.

SRT is the deliverable; WebVTT is the same data with a different header and a
dot in the timestamp. Both are pure functions of the IR, so the sidecar can
never disagree with the burned-in captions:

* sequential numbering from 1, no gaps;
* ``HH:MM:SS,mmm`` timestamps, rounded half-up to the millisecond;
* at most two lines per body, each inside the configured character limit —
  an over-wide line is an error, never a quiet truncation;
* CRLF line endings, UTF-8 without a BOM, one trailing newline (SRT);
* WebVTT uses LF and a ``WEBVTT`` header.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Mapping, Sequence

from ..render.preset import load_preset
from . import phrases

SRT = "srt"
VTT = "vtt"


class SubtitleError(Exception):
    """The caption IR cannot be exported as a faithful sidecar."""


def _flatten(document) -> list[Mapping]:
    if isinstance(document, Mapping):
        scenes = document.get("scenes")
        if isinstance(scenes, Sequence) and not isinstance(scenes, (str, bytes)):
            cues: list[Mapping] = []
            for scene in scenes:
                if not isinstance(scene, Mapping):
                    raise SubtitleError("captions scene is not an object")
                for cue in scene.get("cues") or ():
                    if not isinstance(cue, Mapping):
                        raise SubtitleError("caption cue is not an object")
                    cues.append(cue)
            return cues
        if isinstance(document.get("cues"), Sequence):
            return [cue for cue in document["cues"] if isinstance(cue, Mapping)]
        raise SubtitleError("expected a captions document with 'scenes'/'cues' or a cue list")
    if isinstance(document, Sequence) and not isinstance(document, (str, bytes)):
        cues = [cue for cue in document if isinstance(cue, Mapping)]
        if len(cues) != len(document):
            raise SubtitleError("every cue must be an object")
        return cues
    raise SubtitleError(f"cannot export subtitles from {type(document).__name__}")


def _limits(
    max_lines: int | None,
    max_chars_per_line: int | None,
    layout_profile: str,
) -> tuple[int, int]:
    if max_lines is not None and max_chars_per_line is not None:
        return max_lines, max_chars_per_line
    layout = load_preset().captions.layout(layout_profile)
    return (
        layout.max_lines if max_lines is None else max_lines,
        layout.max_chars_per_line if max_chars_per_line is None else max_chars_per_line,
    )


def _body(cue: Mapping, max_lines: int, max_chars_per_line: int) -> tuple[str, ...]:
    text = cue.get("text")
    if not isinstance(text, str) or not text.strip():
        raise SubtitleError("a cue has no text")
    lines = cue.get("lines")
    if lines:
        if not isinstance(lines, (list, tuple)):
            raise SubtitleError(f"cue lines are not a list: {lines!r}")
        resolved = tuple(str(line) for line in lines)
    else:
        wrapped = phrases.layout_lines(text, max_chars_per_line, max_lines)
        if wrapped is None:
            raise SubtitleError(
                f"cue text cannot be wrapped into {max_lines} lines of "
                f"{max_chars_per_line} characters: {text!r}"
            )
        resolved = wrapped
    if len(resolved) > max_lines:
        raise SubtitleError(
            f"cue has {len(resolved)} lines, over the {max_lines}-line limit: {text!r}"
        )
    for line in resolved:
        if not line.strip():
            raise SubtitleError(f"cue has an empty line: {text!r}")
        if len(line) > max_chars_per_line:
            raise SubtitleError(
                f"line is {len(line)} characters, over the {max_chars_per_line}-character "
                f"limit: {line!r}"
            )
    return resolved


def _timestamp(seconds: float, separator: str = ",") -> str:
    if not math.isfinite(seconds) or seconds < 0:
        raise SubtitleError(f"timestamp must be a finite value >= 0, got {seconds!r}")
    milliseconds = int(math.floor(seconds * 1000 + 0.5))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d}{separator}{millis:03d}"


def _cue_rows(document, max_lines, max_chars_per_line) -> list[tuple[str, str, tuple[str, ...]]]:
    rows: list[tuple[str, str, tuple[str, ...]]] = []
    for index, cue in enumerate(_flatten(document), start=1):
        try:
            start = float(cue["start_s"])
            end = float(cue["end_s"])
        except (KeyError, TypeError, ValueError):
            raise SubtitleError(f"cue {index} lacks numeric start_s/end_s") from None
        if end <= start:
            raise SubtitleError(
                f"cue {index} ends at {end:.3f}s, not after its start {start:.3f}s"
            )
        body = _body(cue, max_lines, max_chars_per_line)
        rows.append((_timestamp(start), _timestamp(end), body))
    return rows


def to_srt(
    document,
    *,
    max_lines: int | None = None,
    max_chars_per_line: int | None = None,
    layout_profile: str = "landscape",
) -> str:
    """Serialise cues (or a captions document) as SRT text with CRLF endings."""
    max_lines, max_chars_per_line = _limits(max_lines, max_chars_per_line, layout_profile)
    rows = _cue_rows(document, max_lines, max_chars_per_line)
    blocks = [
        f"{index}\r\n{start} --> {end}\r\n" + "\r\n".join(body) + "\r\n"
        for index, (start, end, body) in enumerate(rows, start=1)
    ]
    return "\r\n".join(blocks)


def write_srt(
    document,
    path,
    *,
    max_lines: int | None = None,
    max_chars_per_line: int | None = None,
    layout_profile: str = "landscape",
) -> Path:
    """Write the SRT sidecar as UTF-8 without a BOM; returns the path."""
    target = Path(path)
    text = to_srt(
        document,
        max_lines=max_lines,
        max_chars_per_line=max_chars_per_line,
        layout_profile=layout_profile,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return target


def to_vtt(
    document,
    *,
    max_lines: int | None = None,
    max_chars_per_line: int | None = None,
    layout_profile: str = "landscape",
) -> str:
    """WebVTT: LF endings, a WEBVTT header, dot-separated milliseconds."""
    max_lines, max_chars_per_line = _limits(max_lines, max_chars_per_line, layout_profile)
    rows = _cue_rows(document, max_lines, max_chars_per_line)
    blocks = []
    for index, (start, end, body) in enumerate(rows, start=1):
        start = start.replace(",", ".")
        end = end.replace(",", ".")
        blocks.append(f"{index}\n{start} --> {end}\n" + "\n".join(body))
    if not blocks:
        return "WEBVTT\n\n"
    return "WEBVTT\n\n" + "\n\n".join(blocks) + "\n"


def write_vtt(
    document,
    path,
    *,
    max_lines: int | None = None,
    max_chars_per_line: int | None = None,
    layout_profile: str = "landscape",
) -> Path:
    target = Path(path)
    text = to_vtt(
        document,
        max_lines=max_lines,
        max_chars_per_line=max_chars_per_line,
        layout_profile=layout_profile,
    )
    with target.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return target


__all__ = [
    "SRT",
    "VTT",
    "SubtitleError",
    "to_srt",
    "to_vtt",
    "write_srt",
    "write_vtt",
]
