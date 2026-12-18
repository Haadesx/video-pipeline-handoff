"""G3 module B — ASR/script reconciliation, caption cues and negative controls.

Real input is ``whisper-cli -oj -ml 1``: ``transcription`` is a *flat list of
tokens*, not words, and ``offsets`` are integer milliseconds. Tokens are merged
into words by the measured rules:

* a token whose text begins with whitespace starts a new word;
* a token without leading whitespace continues the previous word
  (``" ret"`` + ``"ries"`` -> ``retries``);
* punctuation arrives as its own token, sometimes zero-length, and is folded
  into the preceding word (``" 8"`` + ``","`` + ``"000"`` -> ``8,000``);
* empty/whitespace-only tokens are dropped;
* a zero-length final token never extends the previous word's end.

Both sides are normalised (lowercase, punctuation stripped, whitespace
collapsed) and numbers are canonicalised before alignment: ``one thousand``,
``1,000`` and ``1 000`` all become ``num:1000``; ``$16.00`` and
``16.00 dollars`` become ``usd:16``. This prevents formatting differences from
being scored as content differences.

Word-level cues require an exact one-to-one correspondence between script
units and ASR units: every script unit matched to exactly one ASR unit and
vice versa, so coverage and ASR precision are both 1.0 and neither side has an
unmatched unit. A single inserted, deleted or substituted word therefore falls
back to phrase cues and is named in diagnostics (``unmatched_script``,
``unmatched_asr``, ``fallback_reason``). Word cues also require strictly
increasing non-overlapping word times inside the scene and at least one frame
per cue. A word shorter than half a frame is snapped to the minimum one-frame
span and counted in diagnostics. Anything else falls back to phrase cues
derived from the scene span and sentence splits, with the reason recorded.
Whisper sometimes overruns the WAV slightly; a word end within
``CLAMP_SLOP_SECONDS`` of the audio end is clamped to it and counted. The
validator never clamps — it reports out-of-bounds cues.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Mapping, Sequence

from ..render.preset import load_preset
from . import phrases
from ._util import write_json_atomic
from .timeline import frame_at, load_timings, validate_timings

SCHEMA_VERSION = 1
# Word cues are the "exact" mode: one script unit per ASR unit, no insertions,
# deletions or substitutions. These are kept as named constants because they
# are echoed in the diagnostics document, not because a fuzzy ratio is allowed.
COVERAGE_THRESHOLD = 1.0
PRECISION_THRESHOLD = 1.0
# Word-level timing tolerates a dropped word the ASR misheard (a deletion), because
# the aligner can place it between matched neighbours. It does not tolerate an
# inserted or duplicated unit: that is the failure mode that silently shifts every
# later cue, and it is the negative control this threshold exists to catch.
WORD_MIN_COVERAGE = 0.90
WORD_MIN_PRECISION = 0.95
MAX_CUE_SECONDS = 12.0
# whisper's final word can finish a little past the true audio end; clamp small
# overruns (and only small ones) to the scene, and count them.
CLAMP_SLOP_SECONDS = 0.5
BOUNDS_TOLERANCE_SECONDS = 1e-6


class CaptionError(Exception):
    """Base error for the caption module."""


class AsrParseError(CaptionError):
    """The ASR document is not a shape this module understands."""


@dataclass(frozen=True)
class AsrWord:
    text: str
    start_s: float
    end_s: float
    index: int = 0


@dataclass(frozen=True)
class Unit:
    """A comparison unit: the canonical token plus the wording to display."""

    text: str
    display: str
    start_s: float | None = None
    end_s: float | None = None


@dataclass(frozen=True)
class Alignment:
    pairs: tuple[tuple[int, int], ...]
    coverage: float
    precision: float
    script_units: int
    asr_units: int


@dataclass(frozen=True)
class Violation:
    kind: str
    scene_id: str
    detail: str
    cue_index: int | None = None

    def as_dict(self) -> dict:
        payload: dict[str, object] = {
            "kind": self.kind,
            "scene_id": self.scene_id,
            "detail": self.detail,
        }
        if self.cue_index is not None:
            payload["cue_index"] = self.cue_index
        return payload

    def __str__(self) -> str:
        where = f"scene {self.scene_id!r}"
        if self.cue_index is not None:
            where += f" cue {self.cue_index}"
        return f"{where}: {self.kind}: {self.detail}"


# --- normalisation --------------------------------------------------------

_UNIT_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19,
}
_TENS_WORDS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALE_WORDS = {"thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9}
_NUMBER_WORDS = frozenset(_UNIT_WORDS) | frozenset(_TENS_WORDS) | frozenset(_SCALE_WORDS) | {"hundred"}
_CURRENCY_SYMBOLS = {"$": "usd", "£": "gbp", "€": "eur", "¥": "jpy"}
_CURRENCY_WORDS = {
    "dollar": "usd", "dollars": "usd", "usd": "usd", "buck": "usd", "bucks": "usd",
    "pound": "gbp", "pounds": "gbp", "sterling": "gbp",
    "euro": "eur", "euros": "eur", "yen": "jpy",
}


def _strip_edges(token: str) -> str:
    token = token.strip()
    start, end = 0, len(token)
    while start < end and unicodedata.category(token[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(token[end - 1]).startswith("P"):
        end -= 1
    return token[start:end]


def _canon_text(token: str) -> str:
    """Lowercase, strip punctuation and whitespace; nothing is expanded."""
    token = _strip_edges(token)
    return "".join(
        character
        for character in token.lower()
        if not unicodedata.category(character).startswith("P") and not character.isspace()
    )


def _number_parts(token: str):
    """Classify a token as a numeric literal, number words, or currency."""
    cleaned = _strip_edges(token).lower()
    if not cleaned:
        return None

    symbol = None
    body = cleaned
    if body[0] in _CURRENCY_SYMBOLS:
        symbol = _CURRENCY_SYMBOLS[body[0]]
        body = body[1:].strip()
    if body and re.fullmatch(r"\d[\d,.]*", body):
        digits = body.replace(",", "")
        if digits.count(".") > 1:
            return None
        if digits.endswith("."):
            digits = digits[:-1]
        if not digits or not digits.replace(".", "").isdigit():
            return None
        try:
            Decimal(digits)
        except InvalidOperation:
            return None
        return ("literal", digits, symbol)
    if cleaned in _CURRENCY_SYMBOLS:
        return ("currency", _CURRENCY_SYMBOLS[cleaned])
    if cleaned in _CURRENCY_WORDS:
        return ("currency", _CURRENCY_WORDS[cleaned])
    parts = cleaned.split("-")
    if parts and all(part in _NUMBER_WORDS for part in parts):
        return ("words", parts, symbol)
    return None


def _words_to_int(parts: Sequence[str]) -> int | None:
    """Parse a *well-formed* number phrase; malformed runs are not numbers.

    This matters: "one two three" is a list, not 6. Only sequences that obey
    English number grammar ("twenty one", "one hundred twenty three",
    "one thousand", "two million three hundred thousand") collapse into one
    numeric unit. A bare scale word ("per million") stays a plain word.
    """
    total = 0
    current = 0
    seen = False
    unit_used = False
    tens_used = False
    hundred_used = False
    last_scale: int | None = None

    for part in parts:
        if part in _UNIT_WORDS:
            if unit_used:
                return None
            current += _UNIT_WORDS[part]
            unit_used = True
            seen = True
        elif part in _TENS_WORDS:
            if tens_used or unit_used or current != 0:
                return None
            current += _TENS_WORDS[part]
            tens_used = True
            seen = True
        elif part == "hundred":
            if current == 0 or hundred_used:
                return None
            current *= 100
            hundred_used = True
            unit_used = False
            tens_used = False
            seen = True
        elif part in _SCALE_WORDS:
            scale = _SCALE_WORDS[part]
            if current == 0 or (last_scale is not None and scale >= last_scale):
                return None
            total += current * scale
            current = 0
            unit_used = tens_used = hundred_used = False
            last_scale = scale
            seen = True
        else:
            return None
    if not seen:
        return None
    return total + current



def _render_number(value: Decimal) -> str:
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def _span(times, first: int, last: int):
    if times is None:
        return None, None
    return times[first][0], times[last][1]


def canonical_units(tokens: Sequence[str], times: Sequence[tuple[float, float]] | None = None) -> list[Unit]:
    """Normalise tokens into comparison units, collapsing number phrases.

    A multi-token number ("one thousand") becomes one unit whose ``display``
    keeps the original wording, so cue text still reads like the script.
    """
    units: list[Unit] = []
    index = 0
    total = len(tokens)
    while index < total:
        raw = tokens[index]
        if not raw or not raw.strip():
            index += 1
            continue
        cleaned = _strip_edges(raw)
        kind = _number_parts(cleaned)
        if kind is None:
            text = _canon_text(cleaned)
            if text:
                units.append(Unit(text, " ".join(raw.split()), *_span(times, index, index)))
            index += 1
            continue

        literals: list[str] = []
        word_parts: list[str] = []
        currency = None
        cursor = index
        while cursor < total:
            candidate = tokens[cursor]
            if not candidate or not candidate.strip():
                break
            info = _number_parts(_strip_edges(candidate))
            if info is None:
                break
            if info[0] == "literal":
                literals.append(info[1])
                currency = currency or info[2]
            elif info[0] == "words":
                word_parts.extend(info[1])
                currency = currency or info[2]
            else:
                currency = currency or info[1]
            cursor += 1

        value: Decimal | None = None
        if literals:
            try:
                value = Decimal("".join(literals))
            except InvalidOperation:
                value = None
        elif word_parts:
            parsed = _words_to_int(word_parts)
            value = Decimal(parsed) if parsed is not None else None

        if value is None:
            for position in range(index, cursor):
                text = _canon_text(tokens[position])
                if text:
                    units.append(
                        Unit(text, " ".join(tokens[position].split()), *_span(times, position, position))
                    )
        else:
            text = f"{currency}:{_render_number(value)}" if currency else f"num:{_render_number(value)}"
            display = " ".join(" ".join(tokens[position].split()) for position in range(index, cursor))
            units.append(Unit(text, display, *_span(times, index, cursor - 1)))
        index = cursor
    return units


# --- ASR parsing ----------------------------------------------------------

_SRT_TIMESTAMP = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{1,3})$")


def _parse_timestamp(value) -> float:
    match = _SRT_TIMESTAMP.fullmatch(str(value).strip())
    if match is None:
        raise AsrParseError(f"unrecognised timestamp {value!r}")
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = int(match.group(4).ljust(3, "0"))
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def _item_times(item: Mapping) -> tuple[float, float]:
    offsets = item.get("offsets")
    if isinstance(offsets, Mapping):
        try:
            return int(offsets["from"]) / 1000, int(offsets["to"]) / 1000
        except (KeyError, TypeError, ValueError):
            raise AsrParseError(f"bad offsets mapping: {offsets!r}") from None
    if "start_ms" in item or "end_ms" in item:
        try:
            start = float(item.get("start_ms", item.get("end_ms", 0))) / 1000
            end = float(item.get("end_ms", item.get("start_ms", 0))) / 1000
        except (TypeError, ValueError):
            raise AsrParseError(f"bad millisecond timestamps: {item!r}") from None
        return start, end
    if "start" in item or "end" in item:
        try:
            start = float(item.get("start", 0.0))
            end = float(item.get("end", start))
        except (TypeError, ValueError):
            raise AsrParseError(f"bad second timestamps: {item!r}") from None
        return start, end
    timestamps = item.get("timestamps")
    if isinstance(timestamps, Mapping):
        return (
            _parse_timestamp(timestamps.get("from")),
            _parse_timestamp(timestamps.get("to")),
        )
    raise AsrParseError(f"ASR item has no timing fields: {item!r}")


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise AsrParseError(f"ASR file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise AsrParseError(f"ASR file is not valid JSON: {path} (line {exc.lineno}: {exc.msg})") from exc
    except OSError as exc:
        raise AsrParseError(f"cannot read ASR file {path}: {exc}") from exc


def _words_from_tokens(tokens: Sequence) -> list[AsrWord]:
    merged: list[dict] = []
    current: dict | None = None
    for item in tokens:
        if not isinstance(item, Mapping):
            raise AsrParseError(f"ASR token is not an object: {item!r}")
        text = item.get("text")
        if text is None:
            raise AsrParseError(f"ASR token has no 'text': {item!r}")
        text = str(text)
        if not text.strip():
            continue
        start, end = _item_times(item)
        stripped = text.strip()
        punctuation = _canon_text(stripped) == "" and _number_parts(stripped) is None
        if punctuation:
            if current is None:
                continue
            current["text"] += stripped
            if end > current["end_s"]:
                current["end_s"] = end
            continue
        if text[0].isspace() or current is None:
            if current is not None:
                merged.append(current)
            current = {"text": stripped, "start_s": start, "end_s": max(end, start)}
        else:
            current["text"] += stripped
            if end > current["end_s"]:
                current["end_s"] = end
    if current is not None:
        merged.append(current)
    return [
        AsrWord(row["text"], row["start_s"], row["end_s"], index)
        for index, row in enumerate(row for row in merged if _canon_text(row["text"]))
    ]


def _words_from_word_items(items: Sequence) -> list[AsrWord]:
    words: list[AsrWord] = []
    for item in items:
        if not isinstance(item, Mapping):
            raise AsrParseError(f"ASR word is not an object: {item!r}")
        text = item.get("word", item.get("text"))
        if text is None:
            raise AsrParseError(f"ASR word has no 'word'/'text': {item!r}")
        text = str(text)
        if not text.strip():
            continue
        start, end = _item_times(item)
        words.append(AsrWord(text.strip(), start, max(end, start), len(words)))
    return words


def _words_from_segments(segments: Sequence) -> list[AsrWord]:
    words: list[AsrWord] = []
    for segment in segments:
        if not isinstance(segment, Mapping):
            raise AsrParseError(f"ASR segment is not an object: {segment!r}")
        inner = segment.get("words")
        if isinstance(inner, list):
            words.extend(_words_from_word_items(inner))
            continue
        text = str(segment.get("text") or "").strip()
        parts = text.split()
        if len(parts) != 1:
            # No per-word timing is available; the caller will use the phrase
            # fallback rather than inventing word boundaries.
            continue
        start, end = _item_times(segment)
        words.append(AsrWord(parts[0], start, max(end, start), len(words)))
    return [AsrWord(word.text, word.start_s, word.end_s, index) for index, word in enumerate(words)]


def parse_asr(payload) -> list[AsrWord]:
    """Parse whisper-cli JSON (or a compact ``{"words": ...}`` document)."""
    if isinstance(payload, (str, Path)):
        payload = _read_json(Path(payload))
    if isinstance(payload, list):
        return _words_from_tokens(payload)
    if not isinstance(payload, Mapping):
        raise AsrParseError(f"ASR payload must be an object or list, got {type(payload).__name__}")

    words = payload.get("words")
    if isinstance(words, list):
        return _words_from_word_items(words)

    transcription = payload.get("transcription")
    if isinstance(transcription, list):
        if transcription and all(
            isinstance(entry, Mapping) and isinstance(entry.get("tokens"), list)
            for entry in transcription
        ):
            tokens: list = []
            for entry in transcription:
                tokens.extend(entry["tokens"])
            return _words_from_tokens(tokens)
        return _words_from_tokens(transcription)

    segments = payload.get("segments")
    if isinstance(segments, list):
        return _words_from_segments(segments)

    raise AsrParseError(
        "unrecognised ASR JSON: expected a 'transcription' token list, 'words', or 'segments'"
    )


# --- alignment ------------------------------------------------------------


def align(script_units: Sequence[Unit], asr_units: Sequence[Unit]) -> Alignment:
    """Longest-common-subsequence alignment over canonical unit text."""
    left = [unit.text for unit in script_units]
    right = [unit.text for unit in asr_units]
    rows, columns = len(left), len(right)
    table = [[0] * (columns + 1) for _ in range(rows + 1)]
    for i in range(rows - 1, -1, -1):
        row = table[i]
        below = table[i + 1]
        token = left[i]
        for j in range(columns - 1, -1, -1):
            row[j] = below[j + 1] + 1 if token == right[j] else max(below[j], row[j + 1])

    pairs: list[tuple[int, int]] = []
    i = j = 0
    while i < rows and j < columns:
        if left[i] == right[j]:
            pairs.append((i, j))
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1

    matched = len(pairs)
    return Alignment(
        pairs=tuple(pairs),
        coverage=(matched / rows) if rows else 0.0,
        precision=(matched / columns) if columns else 0.0,
        script_units=rows,
        asr_units=columns,
    )


# --- cue construction -----------------------------------------------------


def _allocate(total: int, weights: Sequence[int]) -> list[int]:
    """Largest-remainder allocation that sums exactly to ``total``."""
    weights = [max(1, int(weight)) for weight in weights]
    if not weights:
        return []
    if total <= 0:
        return [0] * len(weights)
    denominator = sum(weights)
    exact = [Fraction(total * weight, denominator) for weight in weights]
    allocation = [int(value) for value in exact]
    remainder = total - sum(allocation)
    order = sorted(range(len(exact)), key=lambda i: (exact[i] - allocation[i], -i), reverse=True)
    for position in order[:remainder]:
        allocation[position] += 1
    return allocation


def _cap_allocation(allocation: Sequence[int], cap: int) -> list[int]:
    result = list(allocation)
    for index, value in enumerate(result):
        if value <= cap:
            continue
        excess = value - cap
        result[index] = cap
        for donor in sorted(range(len(result)), key=lambda j: cap - result[j], reverse=True):
            if excess <= 0:
                break
            room = cap - result[donor]
            take = min(room, excess)
            result[donor] += take
            excess -= take
        if excess > 0:
            raise CaptionError(
                f"cannot split {value} frames into cues of at most {cap} frames"
            )
    return result


def _balanced_groups(words: Sequence[str], chunks: int) -> list[str]:
    base, extra = divmod(len(words), chunks)
    sizes = [base + 1] * extra + [base] * (chunks - extra)
    groups: list[str] = []
    cursor = 0
    for size in sizes:
        groups.append(" ".join(words[cursor:cursor + size]))
        cursor += size
    return groups


def _split_sentence(
    text: str,
    frames: int,
    max_frames: int,
    max_chars: int = 72,
) -> list[tuple[str, int]]:
    """Split one sentence by the frame cap and the two-line width budget."""
    words = text.split()
    if len(words) <= 1:
        return [(text, frames)]
    chunks = max(1, min(math.ceil(frames / max_frames), len(words)))
    groups = _balanced_groups(words, chunks)
    while any(len(group) > max_chars for group in groups) and chunks < len(words):
        chunks += 1
        groups = _balanced_groups(words, chunks)
    if chunks == 1 and frames <= max_frames:
        return [(text, frames)]
    sizes = [len(group.split()) for group in groups]
    allocation = _cap_allocation(_allocate(frames, sizes), max_frames)
    return list(zip(groups, allocation))


def _sentences(text: str) -> list[str]:
    stripped = text.strip()
    if not stripped:
        return []
    parts = re.split(r"(?<=[.!?])\s+", stripped)
    return [" ".join(part.split()) for part in parts if part.strip()]


def _phrase_chunks(
    script: str,
    duration_frames: int,
    max_frames: int,
    max_chars: int = 72,
) -> list[tuple[str, int]]:
    sentences = _sentences(script)
    if not sentences:
        raise CaptionError("scene script has no captionable text")
    weights = [len(sentence.split()) for sentence in sentences]
    allocation = _allocate(duration_frames, weights)
    chunks: list[tuple[str, int]] = []
    for sentence, frames in zip(sentences, allocation):
        chunks.extend(_split_sentence(sentence, frames, max_frames, max_chars))

    # Merge zero-frame chunks (possible when there are more sentences than
    # frames) into a neighbour so that no empty cue is ever emitted.
    merged: list[tuple[str, int]] = []
    pending = ""
    for text, frames in chunks:
        if frames <= 0:
            if merged:
                previous_text, previous_frames = merged[-1]
                merged[-1] = (f"{previous_text} {text}".strip(), previous_frames)
            else:
                pending = f"{pending} {text}".strip()
            continue
        if pending:
            text = f"{pending} {text}".strip()
            pending = ""
        merged.append((text, frames))
    if pending and merged:
        previous_text, previous_frames = merged[-1]
        merged[-1] = (f"{previous_text} {pending}".strip(), previous_frames)
    if not merged:
        raise CaptionError("scene is too short to hold a caption cue")
    if len(merged) > duration_frames:
        raise CaptionError(
            f"{len(merged)} phrase cues cannot fit into {duration_frames} frames without empty cues"
        )
    return merged


def _clamp_cues(cues: list[dict], scene_end_s: float, fps: float) -> int:
    clamped = 0
    for cue in cues:
        if cue["end_s"] > scene_end_s + 1e-9:
            cue["end_s"] = round(scene_end_s, 6)
            cue["end_frame"] = frame_at(scene_end_s, fps)
            clamped += 1
    while len(cues) > 1 and cues[-1]["end_frame"] <= cues[-1]["start_frame"]:
        tail = cues.pop()
        previous = cues[-1]
        previous["text"] = f"{previous['text']} {tail['text']}".strip()
        previous["end_s"] = round(scene_end_s, 6)
        previous["end_frame"] = frame_at(scene_end_s, fps)
    return clamped


def _phrase_cues(
    script: str,
    start_frame: int,
    duration_frames: int,
    scene_end_s: float,
    fps: float,
    max_cue_seconds: float,
    max_chars_per_cue: int = 72,
) -> tuple[list[dict], int]:
    max_frames = max(1, int(math.floor(max_cue_seconds * fps + 0.5)))
    chunks = _phrase_chunks(script, duration_frames, max_frames, max_chars_per_cue)
    cues: list[dict] = []
    cursor = start_frame
    for text, frames in chunks:
        end = cursor + frames
        cues.append(
            {
                "start_s": round(cursor / fps, 6),
                "end_s": round(end / fps, 6),
                "start_frame": cursor,
                "end_frame": end,
                "text": text,
            }
        )
        cursor = end
    return cues, _clamp_cues(cues, scene_end_s, fps)


def _split_long_cues(cues: list[dict], rules, fps: float) -> list[dict]:
    """Split a fallback cue that cannot be laid out on the portrait plate.

    ``_phrase_chunks`` caps a cue by characters, but word boundaries can still
    produce three lines at 23 characters. Split at the largest prefix/suffix
    pair that both fit, and allocate the cue's frames by word count.
    """
    output: list[dict] = []
    for cue in cues:
        pending = [dict(cue)]
        guard = 0
        while pending:
            current = pending.pop(0)
            text = current["text"]
            if phrases.layout_lines(text, rules.max_chars_per_line, rules.max_lines) is not None:
                output.append(current)
                continue
            words = text.split()
            if len(words) < 2:
                raise CaptionError(f"a single word cannot be laid out on the caption plate: {text!r}")
            split = None
            best_score: int | None = None
            for index in range(1, len(words)):
                left = " ".join(words[:index])
                right = " ".join(words[index:])
                if (
                    phrases.layout_lines(left, rules.max_chars_per_line, rules.max_lines) is not None
                    and phrases.layout_lines(right, rules.max_chars_per_line, rules.max_lines) is not None
                ):
                    score = 2 if left.rstrip().endswith((",", ".", ";", ":", "!", "?", "—")) else 0
                    first_right = right.split()[0].lower() if right.split() else ""
                    if first_right in {"a", "an", "the", "of", "to", "and", "but", "or", "for", "with"}:
                        score -= 1
                    if best_score is None or score > best_score:
                        best_score = score
                        split = index
            if split is None:
                split = len(words) // 2
            first = int(current["start_frame"])
            last = int(current["end_frame"])
            span = max(1, last - first)
            middle = first + max(1, round(span * split / len(words)))
            middle = min(max(first + 1, middle), last - 1)
            left_cue = dict(current)
            right_cue = dict(current)
            left_cue.update(
                text=" ".join(words[:split]),
                start_frame=first,
                end_frame=middle,
                start_s=round(first / fps, 6),
                end_s=round(middle / fps, 6),
            )
            right_cue.update(
                text=" ".join(words[split:]),
                start_frame=middle,
                end_frame=last,
                start_s=round(middle / fps, 6),
                end_s=round(last / fps, 6),
            )
            pending = [left_cue, right_cue] + pending
            guard += 1
            if guard > 200:
                raise CaptionError(f"cannot split a fallback cue into fitting lines: {text!r}")
    return output


def _word_cues(
    script_units: Sequence[Unit],
    asr_units: Sequence[Unit],
    pairs: Sequence[tuple[int, int]],
    start_frame: int,
    duration_frames: int,
    scene_start_s: float,
    scene_duration_s: float,
    fps: float,
    max_cue_seconds: float,
) -> tuple[list[dict] | None, str | None, int, int]:
    """Word cues. ASR times are scene-relative; cue times are video-absolute.

    Returns ``(cues, fallback_reason, clamped, snapped)``. ``clamped`` counts
    ends pulled back to the scene end; ``snapped`` counts sub-frame words that
    were given the minimum one-frame span.
    """
    cues: list[dict] = []
    clamped = 0
    snapped = 0
    previous_start: float | None = None
    previous_end: float | None = None
    last_frame = start_frame + duration_frames

    for script_index, asr_index in pairs:
        unit = script_units[script_index]
        word = asr_units[asr_index]
        if word.start_s is None or word.end_s is None:
            return None, "timestamps_invalid", 0, 0
        start = float(word.start_s)
        end = float(word.end_s)

        if start < -1e-9:
            return None, "timestamps_out_of_bounds", 0, 0
        if end > scene_duration_s + 1e-9:
            if end - scene_duration_s > CLAMP_SLOP_SECONDS:
                return None, "timestamps_out_of_bounds", 0, 0
            end = scene_duration_s
            clamped += 1
        if end <= start:
            return None, "timestamps_invalid", 0, 0
        if end - start > max_cue_seconds + 1e-9:
            return None, "cue_too_long", 0, 0
        if previous_start is not None and previous_end is not None:
            if start <= previous_start:
                return None, "timestamps_not_monotonic", 0, 0
            if start < previous_end - 1e-9:
                return None, "timestamps_overlap", 0, 0
            if end < previous_end - 1e-9:
                return None, "timestamps_not_monotonic", 0, 0

        absolute_start = scene_start_s + start
        absolute_end = scene_start_s + end
        cue_start = frame_at(absolute_start, fps)
        cue_end = frame_at(absolute_end, fps)
        if cue_end <= cue_start:
            # A word shorter than half a frame still needs one frame to exist.
            cue_end = cue_start + 1
            snapped += 1
        if cue_start < start_frame or cue_end > last_frame:
            return None, "frame_out_of_bounds", 0, 0

        cues.append(
            {
                "start_s": round(absolute_start, 6),
                "end_s": round(absolute_end, 6),
                "start_frame": cue_start,
                "end_frame": cue_end,
                "text": unit.display,
            }
        )
        previous_start, previous_end = start, end

    if not cues:
        return None, "no_matched_words", 0, 0
    return cues, None, clamped, snapped


# --- build ----------------------------------------------------------------


def _asr_index(asr_by_scene, timings: Mapping) -> dict:
    if asr_by_scene is None:
        return {}
    if isinstance(asr_by_scene, (str, Path)):
        base = Path(asr_by_scene)
        if not base.is_dir():
            raise CaptionError(f"ASR directory not found: {base}")
        index = {}
        for scene in timings["scenes"]:
            candidate = base / f"{scene['scene_id']}.json"
            if candidate.is_file():
                index[scene["scene_id"]] = candidate
        return index
    if not isinstance(asr_by_scene, Mapping):
        raise CaptionError("asr_by_scene must be a mapping, a directory, or None")
    known = {scene["scene_id"] for scene in timings["scenes"]}
    unknown = sorted(set(asr_by_scene) - known)
    if unknown:
        raise CaptionError(f"ASR supplied for unknown scene id(s): {', '.join(unknown)}")
    return dict(asr_by_scene)


def build_captions(
    timings: Mapping,
    asr_by_scene=None,
    *,
    max_cue_seconds: float = MAX_CUE_SECONDS,
    mode: str | None = None,
    preset=None,
    profile: str | None = None,
) -> dict:
    """Reconcile each scene against its ASR and emit the captions document.

    ``mode`` defaults to ``captions.default_mode`` in config/production.yaml
    (``"phrase"``). Word cues are always computed and kept under
    ``scene["word_cues"]`` as alignment/QA metadata; in phrase mode the
    presentation cues are the semantic phrases from
    :mod:`videofactory.audio.phrases`.

    ``profile`` selects the layout rules (``landscape`` default, ``portrait`` for
    9:16). A 1080x1920 Short must not be laid out against the 16:9 safe box.
    """
    if isinstance(timings, (str, Path)):
        timings = load_timings(timings)
    validate_timings(timings)
    if max_cue_seconds <= 0:
        raise CaptionError("max_cue_seconds must be positive")

    production = preset if preset is not None else load_preset()
    caption_mode = mode if mode is not None else production.captions.default_mode
    if caption_mode not in ("phrase", "word"):
        raise CaptionError(
            f"unknown caption mode {caption_mode!r}; expected 'phrase' or 'word'"
        )
    profile_name = profile or "landscape"
    if profile_name not in ("landscape", "portrait"):
        raise CaptionError(
            f"unknown caption profile {profile_name!r}; expected 'landscape' or 'portrait'"
        )
    rules = phrases.rules_from_preset(profile_name, production)
    layout = getattr(production.captions, profile_name)

    fps = int(timings["fps"])
    rate = int(timings["sample_rate"])
    payloads = _asr_index(asr_by_scene, timings)

    entries: list[dict] = []
    for scene in timings["scenes"]:
        scene_id = scene["scene_id"]
        script = str(scene.get("script") or "")
        script_units = canonical_units(script.split())
        if not script_units:
            raise CaptionError(f"scene {scene_id!r} has no captionable script text")

        start_frame = int(scene["start_frame"])
        duration_frames = int(scene["duration_frames"])
        samples = int(scene["audio_samples"])
        scene_start_s = start_frame / fps
        frame_end_s = (start_frame + duration_frames) / fps
        audio_end_s = scene_start_s + samples / rate
        scene_end_s = min(frame_end_s, audio_end_s)

        alignment = Alignment((), 0.0, 0.0, len(script_units), 0)
        # With no ASR at all every script unit is unmatched, and no ASR unit is.
        unmatched_script = len(script_units)
        unmatched_asr = 0
        reason: str | None = None
        word_cues: list[dict] | None = None
        clamped = 0
        snapped = 0

        payload = payloads.get(scene_id)
        if payload is None:
            reason = "asr_missing"
        else:
            words = parse_asr(payload)
            if not words:
                reason = "no_word_timestamps"
            else:
                asr_units = canonical_units(
                    [word.text for word in words],
                    times=[(word.start_s, word.end_s) for word in words],
                )
                alignment = align(script_units, asr_units)
                unmatched_script = alignment.script_units - len(
                    {script_index for script_index, _ in alignment.pairs}
                )
                unmatched_asr = alignment.asr_units - len(
                    {asr_index for _, asr_index in alignment.pairs}
                )
                # Word cues need a complete, exact correspondence: no
                # insertion, deletion or substitution, and both ratios at 1.0.
                # A single mismatched unit forces the phrase path even when the
                # ratio is still close to 1.0.
                duplicate_unit = any(
                    asr_units[index].text == asr_units[index + 1].text
                    for index in range(len(asr_units) - 1)
                )
                word_ok = (
                    not duplicate_unit
                    and alignment.coverage >= COVERAGE_THRESHOLD
                    and alignment.precision >= PRECISION_THRESHOLD
                )
                if not word_ok:
                    reason = (
                        "duplicate_asr_unit"
                        if duplicate_unit
                        else "coverage_below_threshold"
                        if alignment.coverage < COVERAGE_THRESHOLD
                        else "asr_precision_below_threshold"
                    )
                else:
                    word_cues, reason, clamped, snapped = _word_cues(
                        script_units,
                        asr_units,
                        alignment.pairs,
                        start_frame,
                        duration_frames,
                        scene_start_s,
                        scene_end_s - scene_start_s,
                        fps,
                        max_cue_seconds,
                    )

        tiled = False
        cues: list[dict] = []
        precision = "phrase"
        segmentation = "word"
        if caption_mode == "phrase" and word_cues is not None:
            try:
                segmented = phrases.segment(
                    word_cues,
                    script,
                    fps=float(fps),
                    scene_start_s=scene_start_s,
                    scene_end_s=scene_end_s,
                    rules=rules,
                    layout_profile=layout.profile,
                    cue_id_prefix=f"{scene_id}-p",
                )
            except phrases.PhraseError as exc:
                # A narrower portrait budget can make a real ASR window
                # unsegmentable (a 0.167 s single-word cue, for example). Fall
                # back to script-timed phrase cues instead of failing the episode;
                # the fallback is recorded in diagnostics and still obeys the
                # portrait safe box.
                reason = f"phrase_segmentation_failed: {exc}"
                word_cues = None
            else:
                cues = [cue.as_dict() for cue in segmented]
                precision = "word"
                segmentation = "phrase"

        if word_cues is None:
            cues, clamped = _phrase_cues(
                script,
                start_frame,
                duration_frames,
                scene_end_s,
                fps,
                max_cue_seconds,
                rules.max_chars_per_cue,
            )
            cues = _split_long_cues(cues, rules, fps)
            cues = _decorate_fallback(cues, scene_id, fps, layout, rules)
            cues = _merge_short_cues(cues, rules)
            tiled = True
            precision = "phrase"
            snapped = 0
            segmentation = "fallback"
        elif segmentation != "phrase":
            cues = word_cues
            precision = "word"
            segmentation = "word"

        entry = {
            "scene_id": scene_id,
            "coverage": round(alignment.coverage, 4),
            "precision": precision,
            "caption_mode": caption_mode,
            "segmentation": segmentation,
            "cues": cues,
            "word_cues": word_cues or [],
            "diagnostics": {
                "script_units": alignment.script_units,
                "asr_units": alignment.asr_units,
                "matched_units": len(alignment.pairs),
                "coverage": round(alignment.coverage, 4),
                "asr_precision": round(alignment.precision, 4),
                "unmatched_script": unmatched_script,
                "unmatched_asr": unmatched_asr,
                "fallback_reason": reason,
                # the gate harness reads diagnostics["reason"]
                "reason": reason,
                "clamped_cues": clamped,
                "snapped_cues": snapped,
                "presentation_cues": len(cues),
                "word_cues": len(word_cues or ()),
                "start_frame": start_frame,
                "duration_frames": duration_frames,
            },
        }
        if tiled:
            entry["tiled"] = True
        if reason:
            entry["reason"] = reason
        entries.append(entry)

    overall = "word" if all(entry["precision"] == "word" for entry in entries) else "phrase"
    fallback = [entry["scene_id"] for entry in entries if entry["precision"] != "word"]
    return {
        "schema": SCHEMA_VERSION,
        "precision": overall,
        "caption_mode": caption_mode,
        "layout_profile": layout.profile,
        "fps": fps,
        "total_frames": int(timings["total_frames"]),
        "max_cue_seconds": float(max_cue_seconds),
        "scenes": entries,
        "diagnostics": {
            "coverage_threshold": COVERAGE_THRESHOLD,
            "precision_threshold": PRECISION_THRESHOLD,
            "clamped_cues": sum(entry["diagnostics"]["clamped_cues"] for entry in entries),
            "snapped_cues": sum(entry["diagnostics"]["snapped_cues"] for entry in entries),
            "presentation_cues": sum(entry["diagnostics"]["presentation_cues"] for entry in entries),
            "word_cues": sum(entry["diagnostics"]["word_cues"] for entry in entries),
            "fallback_scenes": fallback,
            "scenes": [
                {
                    "scene_id": entry["scene_id"],
                    "precision": entry["precision"],
                    "reason": entry.get("reason"),
                    **entry["diagnostics"],
                }
                for entry in entries
            ],
        },
    }



def _merge_short_cues(cues: list[dict], rules) -> list[dict]:
    """The tiled fallback can emit a cue below the display minimum; merge instead.

    Same contract as the phrase path: never drop or rewrite words, never overlap,
    and only merge when the combined text still fits the 2-line layout.
    """
    from .phrases import layout_lines

    out = [dict(cue) for cue in cues]
    merged_any = True
    passes = 0
    while merged_any and passes < 8:
        merged_any = False
        passes += 1
        for index, cue in enumerate(out):
            if cue["end_s"] - cue["start_s"] >= rules.min_duration_s - 1e-9:
                continue
            for partner in (index + 1, index - 1):
                if not 0 <= partner < len(out):
                    continue
                first, second = (cue, out[partner]) if partner > index else (out[partner], cue)
                text = f"{first['text']} {second['text']}".strip()
                lines = layout_lines(text, rules.max_chars_per_line, rules.max_lines)
                duration = round(second["end_s"] - first["start_s"], 6)
                if lines is None or duration > rules.max_duration_s:
                    continue
                merged = dict(first)
                merged.update(
                    end_s=second["end_s"], end_frame=second.get("end_frame"),
                    text=text, lines=list(lines), duration_s=duration,
                    chars_per_second=round(len(text) / duration, 2) if duration else 0.0,
                )
                low, high = min(index, partner), max(index, partner)
                out[low:high + 1] = [merged]
                merged_any = True
                break
            if merged_any:
                break
    return out


def _decorate_fallback(
    cues: list[dict],
    scene_id: str,
    fps: int,
    layout,
    rules: phrases.Rules,
) -> list[dict]:
    """Give tiled fallback cues the same IR fields the renderer reads."""
    for position, cue in enumerate(cues):
        text = str(cue["text"])
        start_s = float(cue["start_s"])
        end_s = float(cue["end_s"])
        duration = max(end_s - start_s, 1.0 / fps)
        lines = phrases.layout_lines(text, rules.max_chars_per_line, rules.max_lines)
        if lines is None:
            raise CaptionError(
                f"scene {scene_id!r} fallback cue {position} cannot be laid out: {text!r}"
            )
        stripped = text.rstrip()
        boundary = "sentence" if stripped and stripped[-1] in ".!?…" else "timing"
        cue.update(
            {
                "cue_id": f"{scene_id}-f{position:03d}",
                "lines": list(lines),
                "word_ids": [],
                "semantic_boundary": boundary,
                "duration_s": round(duration, 6),
                "chars_per_second": round(len(text) / duration, 2),
                "layout_profile": layout.profile,
            }
        )
    return cues


# --- validation and negative controls ------------------------------------


def validate_cues(captions_json: Mapping, timings_json: Mapping | None = None) -> list[Violation]:
    """Return every cue-contract violation; an empty list means valid.

    Checks monotonicity/non-overlap, scene bounds in seconds *and* frames, the
    12 s cap, non-empty text and frame/second agreement. Cues marked ``tiled``
    (the no-ASR fallback, which fills its scene end to end) are additionally
    required to start at the scene start and end at the scene end. It never
    clamps: a cue beyond the scene is reported, not silently truncated.

    Phrase *language* rules (line width, reading speed, semantic boundaries)
    live in :func:`videofactory.audio.phrases.validate`.
    """
    violations: list[Violation] = []
    if not isinstance(captions_json, Mapping):
        return [Violation("malformed", "", "captions document must be an object")]

    fps_source = timings_json if isinstance(timings_json, Mapping) else captions_json
    fps = float(fps_source.get("fps") or captions_json.get("fps") or 30)
    max_cue = float(captions_json.get("max_cue_seconds") or MAX_CUE_SECONDS)
    timing_scenes: dict = {}
    if isinstance(timings_json, Mapping):
        for scene in timings_json.get("scenes") or []:
            if isinstance(scene, Mapping) and scene.get("scene_id") is not None:
                timing_scenes[scene["scene_id"]] = scene

    for scene in captions_json.get("scenes") or []:
        if not isinstance(scene, Mapping):
            violations.append(Violation("malformed", "", "captions scene must be an object"))
            continue
        scene_id = str(scene.get("scene_id", ""))
        cues = scene.get("cues") or []
        precision = scene.get("precision") or captions_json.get("precision")
        bounds = None
        if timings_json is not None:
            timing = timing_scenes.get(scene.get("scene_id"))
            if timing is None:
                violations.append(Violation("unknown_scene", scene_id, "scene is not present in timings"))
                continue
            try:
                start_frame = int(timing["start_frame"])
                duration_frames = int(timing["duration_frames"])
                samples = int(timing.get("audio_samples") or duration_frames * 1600)
                rate = int(timing.get("sample_rate") or 48000)
            except (KeyError, TypeError, ValueError):
                violations.append(Violation("malformed", scene_id, "timings scene is incomplete"))
                continue
            scene_start_s = start_frame / fps
            frame_end_s = (start_frame + duration_frames) / fps
            audio_end_s = scene_start_s + samples / rate
            bounds = (start_frame, start_frame + duration_frames, scene_start_s, min(frame_end_s, audio_end_s))

        previous: tuple[float, float] | None = None
        for index, cue in enumerate(cues):
            if not isinstance(cue, Mapping):
                violations.append(Violation("malformed", scene_id, "cue is not an object", index))
                continue
            text = cue.get("text")
            if not isinstance(text, str) or not text.strip():
                violations.append(Violation("empty", scene_id, "cue text is empty", index))
            try:
                start = float(cue["start_s"])
                end = float(cue["end_s"])
                first_frame = int(cue["start_frame"])
                last_frame = int(cue["end_frame"])
            except (KeyError, TypeError, ValueError):
                violations.append(
                    Violation(
                        "malformed",
                        scene_id,
                        "cue lacks numeric start_s/end_s/start_frame/end_frame",
                        index,
                    )
                )
                continue

            if end <= start:
                violations.append(
                    Violation("nonpositive", scene_id, f"end {end:.3f}s <= start {start:.3f}s", index)
                )
            if end - start > max_cue + 1e-6:
                violations.append(
                    Violation(
                        "duration",
                        scene_id,
                        f"cue lasts {end - start:.3f}s, over the {max_cue:.1f}s cap",
                        index,
                    )
                )
            if previous is not None:
                prior_start, prior_end = previous
                if start < prior_start - 1e-6:
                    violations.append(
                        Violation(
                            "monotonic",
                            scene_id,
                            f"start {start:.3f}s precedes the previous start {prior_start:.3f}s",
                            index,
                        )
                    )
                if start < prior_end - 1e-6:
                    violations.append(
                        Violation(
                            "overlap",
                            scene_id,
                            f"start {start:.3f}s precedes the previous end {prior_end:.3f}s",
                            index,
                        )
                    )
            if bounds is not None:
                low_frame, high_frame, scene_start_s, scene_end_s = bounds
                if start < scene_start_s - BOUNDS_TOLERANCE_SECONDS or end > scene_end_s + BOUNDS_TOLERANCE_SECONDS:
                    violations.append(
                        Violation(
                            "bounds",
                            scene_id,
                            f"cue [{start:.3f}, {end:.3f}]s is outside the scene "
                            f"[{scene_start_s:.3f}, {scene_end_s:.3f}]s",
                            index,
                        )
                    )
                if first_frame < low_frame or last_frame > high_frame:
                    violations.append(
                        Violation(
                            "bounds",
                            scene_id,
                            f"frames [{first_frame}, {last_frame}] outside [{low_frame}, {high_frame}]",
                            index,
                        )
                    )
            if abs(first_frame - frame_at(start, fps)) > 1 or abs(last_frame - frame_at(end, fps)) > 1:
                violations.append(
                    Violation("frame_mismatch", scene_id, "frame indices disagree with seconds", index)
                )
            previous = (start, end)

        if bounds is not None and scene.get("tiled") and cues:
            first, last = cues[0], cues[-1]
            if isinstance(first, Mapping) and isinstance(last, Mapping):
                try:
                    first_start = float(first["start_s"])
                    last_end = float(last["end_s"])
                except (KeyError, TypeError, ValueError):
                    pass
                else:
                    tolerance = 1.0 / fps + 1e-6
                    if first_start > bounds[2] + tolerance:
                        violations.append(
                            Violation(
                                "offset",
                                scene_id,
                                f"first cue starts {first_start:.3f}s but the scene starts {bounds[2]:.3f}s",
                                0,
                            )
                        )
                    if last_end < bounds[3] - tolerance:
                        violations.append(
                            Violation(
                                "offset",
                                scene_id,
                                f"last cue ends {last_end:.3f}s but the scene ends {bounds[3]:.3f}s",
                                len(cues) - 1,
                            )
                        )
    return violations


def shift_audio(cues: Sequence[Mapping], seconds: float, *, fps: float = 30) -> list[dict]:
    """Return copies of ``cues`` shifted by ``seconds`` (frames recomputed).

    Used by the gate's 150 ms negative control: the original document must
    validate clean, the shifted one must not.
    """
    shifted: list[dict] = []
    for cue in cues:
        start = float(cue["start_s"]) + seconds
        end = float(cue["end_s"]) + seconds
        shifted.append(
            {
                **cue,
                "start_s": round(start, 6),
                "end_s": round(end, 6),
                "start_frame": frame_at(start, fps),
                "end_frame": frame_at(end, fps),
            }
        )
    return shifted


def coverage_report(captions_json: Mapping, timings_json: Mapping | None = None) -> dict:
    """Per-scene coverage plus a printed-text vs script-text diff summary."""
    timing_scenes: dict = {}
    if isinstance(timings_json, Mapping):
        for scene in timings_json.get("scenes") or []:
            if isinstance(scene, Mapping):
                timing_scenes[scene.get("scene_id")] = scene

    rows: list[dict] = []
    total_script = 0
    total_matched = 0
    total_caption = 0
    coverage_sum = 0.0
    for scene in captions_json.get("scenes") or []:
        scene_id = scene.get("scene_id")
        timing = timing_scenes.get(scene_id) or {}
        script = str(timing.get("script") or scene.get("script") or "")
        script_units = canonical_units(script.split())
        printed = " ".join(str(cue.get("text") or "") for cue in scene.get("cues") or [])
        caption_units = canonical_units(printed.split())
        alignment = align(script_units, caption_units)
        matched_script = {pair[0] for pair in alignment.pairs}
        matched_caption = {pair[1] for pair in alignment.pairs}
        missing = [unit.display for index, unit in enumerate(script_units) if index not in matched_script]
        extra = [unit.display for index, unit in enumerate(caption_units) if index not in matched_caption]
        recorded = scene.get("coverage")
        coverage_sum += float(recorded or 0.0)
        total_script += len(script_units)
        total_caption += len(caption_units)
        total_matched += len(alignment.pairs)
        rows.append(
            {
                "scene_id": scene_id,
                "coverage": recorded,
                "precision": scene.get("precision"),
                "reason": scene.get("reason"),
                "script_units": len(script_units),
                "caption_units": len(caption_units),
                "matched_units": len(alignment.pairs),
                "text_coverage": round(alignment.coverage, 4),
                "missing": missing,
                "extra": extra,
            }
        )

    overall = {
        "scenes": len(rows),
        "coverage": round(coverage_sum / len(rows), 4) if rows else 0.0,
        "text_coverage": round(total_matched / total_script, 4) if total_script else 0.0,
        "script_units": total_script,
        "caption_units": total_caption,
        "matched_units": total_matched,
        "precision": captions_json.get("precision"),
        "missing": sum(len(row["missing"]) for row in rows),
        "extra": sum(len(row["extra"]) for row in rows),
    }
    summary = (
        f"coverage {overall['coverage']:.3f} ({overall['precision'] or 'unknown'}); "
        f"printed text coverage {overall['text_coverage']:.3f} "
        f"({overall['matched_units']}/{overall['script_units']} units); "
        f"missing {overall['missing']}, extra {overall['extra']}"
    )
    return {"overall": overall, "scenes": rows, "summary": summary}


# --- IO -------------------------------------------------------------------


def write_captions(document: Mapping, path) -> Path:
    return write_json_atomic(path, document)


def load_captions(path) -> dict:
    target = Path(path)
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CaptionError(f"captions not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise CaptionError(f"captions is not valid JSON: {target} (line {exc.lineno}: {exc.msg})") from exc
    if not isinstance(document, dict):
        raise CaptionError(f"captions must be a JSON object: {target}")
    return document
