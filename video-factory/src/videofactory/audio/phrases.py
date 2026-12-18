"""Semantic phrase segmentation — the canonical caption IR (consult spec A2).

Word timestamps are *metadata*: they prove where a word sits in the audio, not
what the viewer should read. The presentation unit is a phrase.

Pipeline::

    word cues + approved script -> segment() -> list[CaptionCue]  (the IR)
                                   -> srt.to_srt()   (sidecar)
                                   -> components.caption_overlay()  (burned in)

The segmenter is deterministic and rule-driven, all limits read from
``config/production.yaml`` via :mod:`videofactory.render.preset`:

* preferred 4–9 words, hard max 11, max 2 lines of 36 characters;
* 0.9 s … 5.0 s per cue, ≤ 20 characters per second;
* breaks prefer sentence end > strong punctuation > clause > syntax > width;
* a break is refused between an article/adjective/auxiliary/preposition and
  the word it governs, and between a number and its unit;
* no word is dropped, duplicated or reordered — a mismatch with the approved
  script is an error, never a silent fix-up;
* cue windows are padded (start lead, end pad), quantized to frames, clamped to
  the scene's audio bounds and to the previous cue so two cues never overlap.

A single-word cue is legal only at a genuine sentence end and counts toward the
configured 5% ceiling; :func:`validate` reports it otherwise.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Sequence

from ..render.preset import PROFILES, SegmentationRules, load_preset
from .timeline import frame_at

BOUNDARY_KINDS = ("sentence", "punctuation", "clause", "width", "timing")
_MAX_REPAIR_PASSES = 200


class PhraseError(Exception):
    """The words and the approved script cannot produce a valid caption IR."""


@dataclass(frozen=True)
class PhraseViolation:
    kind: str
    detail: str
    cue_id: str | None = None

    def as_dict(self) -> dict:
        payload: dict[str, object] = {"kind": self.kind, "detail": self.detail}
        if self.cue_id is not None:
            payload["cue_id"] = self.cue_id
        return payload

    def __str__(self) -> str:
        where = f"cue {self.cue_id}: " if self.cue_id else ""
        return f"{where}{self.kind}: {self.detail}"


# --- the IR ---------------------------------------------------------------


@dataclass(frozen=True)
class CaptionCue:
    cue_id: str
    start_s: float
    end_s: float
    start_frame: int
    end_frame: int
    text: str
    lines: tuple[str, ...]
    word_ids: tuple[int, ...]
    semantic_boundary: str
    duration_s: float
    chars_per_second: float
    layout_profile: str = "landscape"
    note: str = ""

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(self.text.split())

    def as_dict(self) -> dict:
        payload = {
            "cue_id": self.cue_id,
            "start_s": self.start_s,
            "end_s": self.end_s,
            "start_frame": self.start_frame,
            "end_frame": self.end_frame,
            "text": self.text,
            "lines": list(self.lines),
            "word_ids": list(self.word_ids),
            "semantic_boundary": self.semantic_boundary,
            "duration_s": self.duration_s,
            "chars_per_second": self.chars_per_second,
            "layout_profile": self.layout_profile,
        }
        if self.note:
            payload["note"] = self.note
        return payload


@dataclass(frozen=True)
class Rules:
    """Segmentation + layout limits, resolved once from the preset."""

    preferred_words: tuple[int, int]
    max_words: int
    max_lines: int
    max_chars_per_line: int
    min_duration_s: float
    preferred_duration_s: tuple[float, float]
    max_duration_s: float
    preferred_chars_per_second: tuple[float, float]
    max_chars_per_second: float
    max_single_word_ratio: float
    start_lead_ms: int
    end_pad_ms: int
    max_start_tolerance_ms: int
    max_end_tolerance_ms: int
    layout_profile: str = "landscape"

    @property
    def start_lead_s(self) -> float:
        return self.start_lead_ms / 1000.0

    @property
    def end_pad_s(self) -> float:
        return self.end_pad_ms / 1000.0

    @property
    def max_chars_per_cue(self) -> int:
        return self.max_chars_per_line * self.max_lines


def rules_from_preset(layout_profile: str = "landscape", preset=None) -> Rules:
    preset = preset if preset is not None else load_preset()
    layout = preset.captions.layout(layout_profile)
    segmentation: SegmentationRules = preset.captions.segmentation
    return Rules(
        preferred_words=segmentation.preferred_words,
        max_words=segmentation.max_words,
        max_lines=layout.max_lines,
        max_chars_per_line=layout.max_chars_per_line,
        min_duration_s=segmentation.min_duration_s,
        preferred_duration_s=segmentation.preferred_duration_s,
        max_duration_s=segmentation.max_duration_s,
        preferred_chars_per_second=segmentation.preferred_chars_per_second,
        max_chars_per_second=segmentation.max_chars_per_second,
        max_single_word_ratio=segmentation.max_single_word_ratio,
        start_lead_ms=segmentation.start_lead_ms,
        end_pad_ms=segmentation.end_pad_ms,
        max_start_tolerance_ms=segmentation.max_start_tolerance_ms,
        max_end_tolerance_ms=segmentation.max_end_tolerance_ms,
        layout_profile=layout_profile,
    )


# --- text normalisation ---------------------------------------------------


def _strip_edges(token: str) -> str:
    token = token.strip()
    start, end = 0, len(token)
    while start < end and unicodedata.category(token[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(token[end - 1]).startswith("P"):
        end -= 1
    return token[start:end]


def normalized_tokens(text: str) -> list[str]:
    """Lowercased, edge-punctuation-stripped tokens in order (the QA sequence)."""
    tokens: list[str] = []
    for raw in str(text).split():
        cleaned = _strip_edges(raw)
        if cleaned:
            tokens.append(cleaned.lower())
    return tokens


def _bare(token: str) -> str:
    """Lowercase a token, stripping trailing sentence punctuation only."""
    value = token.strip().lower()
    while value and value[-1] in ".,;:!?…\"'”’)]}":
        value = value[:-1]
    return value


_SENTENCE_MARKS = ".!?…"
_STRONG_MARKS = ";:—–"
_CLOSERS = "\"'”’)]}"


def _last_mark(text: str) -> str:
    value = text.rstrip()
    while value and value[-1] in _CLOSERS:
        value = value[:-1]
    return value[-1] if value else ""


def _ends_sentence(text: str) -> bool:
    return _last_mark(text) in _SENTENCE_MARKS


# Closed-class words that must never end a cue: the word they govern follows.
_BINDING_LEFT = frozenset(
    """
    a an the this that these those every each no any some my your our their its his her
    of to in on at for with from by about into onto over under after before between
    through throughout without within across during per as than
    and or but nor so then if when while because although though whether
    is are was were be been being am has have had do does did
    will would shall should can could may might must
    not very just also only more most less least
    million billion thousand hundred
    """.split()
)

_NUMBER = re.compile(r"^(?:[$£€¥])?\d[\d,]*(?:\.\d+)?$")
_UNITS = frozenset(
    """
    % s ms x tokens token dollars dollar cents second seconds minutes minute hours hour
    million billion thousand hundred percent frames frame attempts attempt retries retry
    jobs job words word chars characters pixels px mb gb kb tb
    """.split()
)

_ADJECTIVE_LEXICON = frozenset(
    """
    same first second third next last whole real flat finished missing visible cheap
    bounded new old small large big high low good bad own other only main single
    full empty open closed hard soft slow fast early late long short
    """.split()
)
_ADJECTIVE_SUFFIXES = (
    "ive", "ous", "able", "ible", "ical", "ic", "ful", "less", "al", "ent",
    "ant", "ary", "ish", "ed", "ing",
)


def _looks_adjective(token: str) -> bool:
    word = _bare(token)
    if not word:
        return False
    if word in _ADJECTIVE_LEXICON:
        return True
    return len(word) > 3 and word.endswith(_ADJECTIVE_SUFFIXES)


# --- layout ---------------------------------------------------------------


def _balance_cost(first: str, second: str) -> float:
    gap = len(first) - len(second)
    # the spec prefers the second line equal or slightly longer
    return abs(gap) + (gap * 0.5 if gap > 0 else 0.0)


def _binding_pair(left_token: str, right_token: str) -> bool:
    """True when two adjacent words form a unit that a break would split."""
    left = _bare(left_token)
    right = _bare(right_token)
    if not left or not right:
        return True
    if left in _BINDING_LEFT:
        return True
    if left.endswith("-") or left.endswith("—"):
        return True
    if _NUMBER.match(left) and right in _UNITS:
        return True
    if _looks_adjective(left) and right not in _BINDING_LEFT and not _NUMBER.match(right):
        return True
    return False


def layout_lines(text: str, max_chars_per_line: int, max_lines: int = 2) -> tuple[str, ...] | None:
    """Wrap ``text`` into at most ``max_lines`` lines, or return ``None``.

    One line is preferred. Two lines are balanced with no one-word widow and a
    second line that is equal or slightly longer. ``None`` means the cue must
    be split differently -- the text is never truncated to make it fit.
    """
    if max_chars_per_line < 1 or max_lines < 1:
        raise PhraseError("max_chars_per_line and max_lines must be positive")
    text = " ".join(str(text).split())
    if not text:
        return None
    if len(text) <= max_chars_per_line:
        return (text,)
    if max_lines < 2:
        return None

    words = text.split()
    if len(words) < 4:
        # a two-line split of fewer than four words always leaves a one-word widow
        return None

    best: tuple[float, str, str] | None = None
    fallback: tuple[float, str, str] | None = None
    for cut in range(2, len(words) - 1):
        first = " ".join(words[:cut])
        second = " ".join(words[cut:])
        if len(first) > max_chars_per_line or len(second) > max_chars_per_line:
            continue
        candidate = (_balance_cost(first, second), first, second)
        if _binding_pair(words[cut - 1], words[cut]):
            # only if no clean break exists: a line must not end on "the"
            if fallback is None or candidate[0] < fallback[0]:
                fallback = candidate
            continue
        if best is None or candidate[0] < best[0]:
            best = candidate
    chosen = best or fallback
    if chosen is None:
        return None
    return (chosen[1], chosen[2])


# --- words and breaks -----------------------------------------------------


@dataclass(frozen=True)
class _Word:
    text: str
    start_s: float
    end_s: float
    index: int


def _read_words(word_cues: Sequence[Mapping], first_word_id: int) -> list[_Word]:
    words: list[_Word] = []
    for position, cue in enumerate(word_cues):
        if not isinstance(cue, Mapping):
            raise PhraseError(f"word cue {position} is not an object")
        text = str(cue.get("text") or "").strip()
        if not text:
            raise PhraseError(f"word cue {position} has no text")
        try:
            start = float(cue["start_s"])
            end = float(cue["end_s"])
        except (KeyError, TypeError, ValueError):
            raise PhraseError(
                f"word cue {position} lacks numeric start_s/end_s"
            ) from None
        if not (math.isfinite(start) and math.isfinite(end)):
            raise PhraseError(f"word cue {position} has a non-finite time")
        if end < start:
            raise PhraseError(f"word cue {position} ends before it starts")
        words.append(_Word(text, start, end, first_word_id + position))

    for previous, word in zip(words, words[1:]):
        if word.start_s < previous.start_s - 1e-9:
            raise PhraseError(
                f"word cues are not ordered: {word.text!r} starts before {previous.text!r}"
            )
    return words


def _is_binding(words: Sequence[_Word], index: int) -> bool:
    """True when breaking *after* ``words[index]`` would split a tight unit."""
    if index + 1 >= len(words):
        return False
    return _binding_pair(words[index].text, words[index + 1].text)


def _break_kind(words: Sequence[_Word], index: int) -> str | None:
    """Kind of break after ``words[index]``; ``None`` means forbidden."""
    if index + 1 >= len(words):
        return None
    mark = _last_mark(words[index].text)
    if mark in _SENTENCE_MARKS:
        return "sentence"
    if mark in _STRONG_MARKS:
        return "punctuation"
    if mark == ",":
        return "clause"
    if _is_binding(words, index):
        return None
    return "syntactic"


def _label(kind: str | None) -> str:
    if kind == "syntactic" or kind is None:
        return "width"
    return kind


# --- the segmenter --------------------------------------------------------


def _text(words: Sequence[_Word], start: int, end: int) -> str:
    return " ".join(word.text for word in words[start:end])


def _window(
    words: Sequence[_Word],
    start: int,
    end: int,
    rules: Rules,
    scene_start_s: float,
    scene_end_s: float,
) -> tuple[float, float]:
    first = max(scene_start_s, words[start].start_s - rules.start_lead_s)
    last = min(scene_end_s, words[end - 1].end_s + rules.end_pad_s)
    return first, last


def _fits(
    words: Sequence[_Word],
    start: int,
    end: int,
    rules: Rules,
    scene_start_s: float,
    scene_end_s: float,
) -> bool:
    text = _text(words, start, end)
    if not text:
        return False
    if len(text.split()) > rules.max_words:
        return False
    if layout_lines(text, rules.max_chars_per_line, rules.max_lines) is None:
        return False
    first, last = _window(words, start, end, rules, scene_start_s, scene_end_s)
    duration = last - first
    if duration < rules.min_duration_s - 1e-9:
        return False
    if duration > rules.max_duration_s + 1e-9:
        return False
    if len(text) / duration > rules.max_chars_per_second + 1e-9:
        return False
    return True


def _size_penalty(count: int, rules: Rules) -> float:
    low, high = rules.preferred_words
    if count < low:
        return (low - count) * 1.2
    if count > high:
        return (count - high) * 0.8
    return 0.0


_KIND_COST = {"sentence": 0.0, "punctuation": 1.0, "clause": 2.0, "syntactic": 6.0}


def _score(start: int, end: int, cut: int, kind: str, rules: Rules) -> float:
    left, right = cut - start, end - cut
    cost = _KIND_COST[kind]
    cost += 1.4 * abs(left - right) / max(left, right)
    cost += _size_penalty(left, rules) + _size_penalty(right, rules)
    return cost


def _split_span(
    words: Sequence[_Word],
    start: int,
    end: int,
    rules: Rules,
    scene_start_s: float,
    scene_end_s: float,
    depth: int = 0,
) -> list[tuple[int, int, str]]:
    """Split ``words[start:end]`` into cue pieces, each ending with its boundary."""
    if depth > 40:
        raise PhraseError(f"segmentation did not converge over {end - start} words")
    if _fits(words, start, end, rules, scene_start_s, scene_end_s):
        return [(start, end, _final_label(words, end))]

    candidates: list[tuple[float, str, int]] = []
    if end - start > 1:
        for cut in range(start + 1, end):
            if cut - start < 2 or end - cut < 2:
                continue
            kind = _break_kind(words, cut - 1)
            if kind is None:
                continue
            candidates.append((_score(start, end, cut, kind, rules), kind, cut))

    if not candidates:
        if end - start <= 1:
            # a single word that cannot be shorter: its own boundary is final
            return [(start, end, _final_label(words, end))]
        # No legal boundary at all: take the widest split the hard caps allow.
        forced = _forced_cut(words, start, end, rules)
        if forced is None:
            return [(start, end, _final_label(words, end))]
        left = _split_span(words, start, forced, rules, scene_start_s, scene_end_s, depth + 1)
        right = _split_span(words, forced, end, rules, scene_start_s, scene_end_s, depth + 1)
        left[-1] = (left[-1][0], left[-1][1], "width")
        return left + right

    _, kind, cut = min(candidates, key=lambda item: (item[0], item[2]))
    left = _split_span(words, start, cut, rules, scene_start_s, scene_end_s, depth + 1)
    right = _split_span(words, cut, end, rules, scene_start_s, scene_end_s, depth + 1)
    left[-1] = (left[-1][0], left[-1][1], _label(kind))
    return left + right


def _forced_cut(words: Sequence[_Word], start: int, end: int, rules: Rules) -> int | None:
    """The least-bad cut when no rule-legal break exists (a width break)."""
    best: tuple[float, int] | None = None
    for cut in range(start + 1, end):
        left = cut - start
        right = end - cut
        if left < 1 or right < 1:
            continue
        cost = abs(left - right) / max(left, right) * 4.0
        if left > rules.max_words or right > rules.max_words:
            cost += 8.0
        candidate = (cost, cut)
        if best is None or candidate < best:
            best = candidate
    return best[1] if best is not None else None


def _final_label(words: Sequence[_Word], end: int) -> str:
    if end < len(words):
        return _label(_break_kind(words, end - 1))
    mark = _last_mark(words[end - 1].text)
    if mark in _SENTENCE_MARKS:
        return "sentence"
    if mark in _STRONG_MARKS:
        return "punctuation"
    if mark == ",":
        return "clause"
    return "timing"



def _enforce_max_words(
    pieces: list[tuple[int, int, str]],
    words: Sequence["_Word"],
    rules: Rules,
) -> list[tuple[int, int, str]]:
    """A single long sentence can exceed the word ceiling; split it at a clause.

    Sentence boundary beats width, but the hard word limit beats an unsplit
    sentence: a 12-word line cannot be read inside the cue duration.
    """
    out: list[tuple[int, int, str]] = []
    for start, end, kind in pieces:
        while end - start > rules.max_words:
            window_end = start + rules.max_words
            split_at = window_end
            for candidate in range(window_end, start + max(2, rules.min_words), -1):
                if candidate - 1 < len(words) and words[candidate - 1].text.endswith((",", ";", ":")):
                    split_at = candidate
                    break
            out.append((start, split_at, "clause" if split_at != window_end else "width"))
            start = split_at
        out.append((start, end, kind))
    return out


def _absorb_short(
    pieces: list[tuple[int, int, str]],
    words: Sequence[_Word],
    rules: Rules,
    scene_start_s: float,
    scene_end_s: float,
    fps: float = 30.0,
) -> list[tuple[int, int, str]]:
    """Merge a cue that would display for less than the hard minimum.

    The hold-to-the-next-cue path must clear the minimum *after frame
    quantisation*, so it aims one frame past it; otherwise a cue that measures
    0.900 s in float time is emitted at 0.887-0.890 s and the IR validator
    rejects the whole scene.
    """
    pieces = list(pieces)
    need = rules.min_duration_s + 1.0 / fps
    passes = 0
    index = 0
    while index < len(pieces) and passes < _MAX_REPAIR_PASSES:
        passes += 1
        start, end, _kind = pieces[index]
        first, last = _window(words, start, end, rules, scene_start_s, scene_end_s)
        if last - first >= need - 1e-9:
            index += 1
            continue
        # Holding the cue longer is always better than merging it away: it keeps
        # the semantic boundary and moves no words.
        if index + 1 < len(pieces):
            room_end = _window(
                words, pieces[index + 1][0], pieces[index + 1][1], rules,
                scene_start_s, scene_end_s,
            )[0]
        else:
            room_end = scene_end_s
        if room_end - first >= need - 1e-9:
            index += 1
            continue

        merged: tuple[int, int, str] | None = None
        if index + 1 < len(pieces):
            _, next_end, next_kind = pieces[index + 1]
            if _fits(words, start, next_end, rules, scene_start_s, scene_end_s):
                merged = (start, next_end, next_kind)
                pieces[index : index + 2] = [merged]
        if merged is None and index > 0:
            previous_start, _, _ = pieces[index - 1]
            if _fits(words, previous_start, end, rules, scene_start_s, scene_end_s):
                merged = (previous_start, end, _kind)
                pieces[index - 1 : index + 1] = [merged]
                index -= 1
        if merged is None:
            index += 1
    return pieces


def _sentence_spans(words: Sequence[_Word]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for index, word in enumerate(words):
        if _ends_sentence(word.text):
            spans.append((start, index + 1))
            start = index + 1
    if start < len(words):
        spans.append((start, len(words)))
    return spans


def _check_completeness(words: Sequence[_Word], script: str) -> None:
    spoken = normalized_tokens(" ".join(word.text for word in words))
    approved = normalized_tokens(script)
    if spoken == approved:
        return
    limit = min(len(spoken), len(approved))
    position = next(
        (index for index in range(limit) if spoken[index] != approved[index]), limit
    )
    got = spoken[position] if position < len(spoken) else "<end>"
    want = approved[position] if position < len(approved) else "<end>"
    raise PhraseError(
        "word cues do not reconstruct the approved script: "
        f"token {position} is {got!r} in the words but {want!r} in the script "
        f"({len(spoken)} words vs {len(approved)} script tokens)"
    )


# --- public entry point ---------------------------------------------------


def segment(
    word_cues: Sequence[Mapping],
    script: str,
    *,
    fps: float = 30.0,
    scene_start_s: float = 0.0,
    scene_end_s: float | None = None,
    rules: Rules | None = None,
    layout_profile: str = "landscape",
    cue_id_prefix: str = "cue",
    first_word_id: int = 0,
) -> list[CaptionCue]:
    """Turn word cues into semantic phrase cues (the canonical caption IR)."""
    if fps <= 0:
        raise PhraseError("fps must be positive")
    if layout_profile not in PROFILES:
        raise PhraseError(
            f"unknown layout profile {layout_profile!r}; known: {', '.join(PROFILES)}"
        )
    active = rules if rules is not None else rules_from_preset(layout_profile)
    words = _read_words(word_cues, first_word_id)
    if not words:
        raise PhraseError("no word cues to segment")
    _check_completeness(words, script)

    if scene_end_s is None:
        scene_end_s = words[-1].end_s + active.end_pad_s
    scene_start_s = float(scene_start_s)
    scene_end_s = float(scene_end_s)
    if scene_end_s <= scene_start_s:
        raise PhraseError("scene_end_s must be after scene_start_s")
    if words[-1].end_s > scene_end_s + 1e-6:
        raise PhraseError(
            f"last word ends at {words[-1].end_s:.3f}s, past the scene end {scene_end_s:.3f}s"
        )

    pieces: list[tuple[int, int, str]] = []
    for start, end in _sentence_spans(words):
        pieces.extend(_split_span(words, start, end, active, scene_start_s, scene_end_s))
    pieces = _enforce_max_words(pieces, words, active)
    pieces = _absorb_short(pieces, words, active, scene_start_s, scene_end_s, fps)

    cues = _build_cues(
        words, pieces, active, fps, scene_start_s, scene_end_s, cue_id_prefix, layout_profile
    )
    cues = _merge_undersized(cues, active, layout_profile)
    violations = [
        violation
        for violation in validate(cues, active)
        # the single-word *ratio* is a document-level QA gate (Q13), not a
        # per-scene build blocker: a one-cue scene is 100% by definition
        if violation.kind != "single_word_ratio"
    ]
    if violations:
        raise PhraseError(
            "segmentation produced an invalid caption IR: "
            + "; ".join(str(violation) for violation in violations[:4])
        )
    return cues



def _merge_undersized(
    cues: list["CaptionCue"],
    rules: Rules,
    layout_profile: str,
) -> list["CaptionCue"]:
    """Merge a cue that is still under the display minimum after quantisation.

    Holding cannot fix this case: the next cue starts closer than the minimum, and
    extending past it would overlap. Merging keeps every word and honours the
    no-simultaneous-cues rule; the merged text must still fit the 2-line/36-char
    layout and the maximum duration.
    """
    out = list(cues)
    merged_any = True
    passes = 0
    while merged_any and passes < _MAX_REPAIR_PASSES:
        merged_any = False
        passes += 1
        for index, cue in enumerate(out):
            needs_repair = (
                cue.duration_s < rules.min_duration_s - 1e-9
                or cue.chars_per_second > rules.max_chars_per_second + 1e-9
            )
            if not needs_repair:
                continue
            for partner in (index + 1, index - 1):
                if not 0 <= partner < len(out):
                    continue
                first, second = (cue, out[partner]) if partner > index else (out[partner], cue)
                text = f"{first.text} {second.text}".strip()
                lines = layout_lines(text, rules.max_chars_per_line, rules.max_lines)
                duration = round(second.end_s - first.start_s, 6)
                merged_cps = len(text) / duration if duration else float("inf")
                if (lines is None or duration > rules.max_duration_s
                        or len(text.split()) > rules.max_words
                        or merged_cps > rules.max_chars_per_second
                        or duration < rules.min_duration_s - 1e-9):
                    continue
                merged = replace(
                    first,
                    end_s=second.end_s,
                    end_frame=second.end_frame,
                    text=text,
                    lines=lines,
                    word_ids=first.word_ids + second.word_ids,
                    duration_s=duration,
                    chars_per_second=round(len(text) / duration, 2) if duration else 0.0,
                    semantic_boundary=first.semantic_boundary,
                    layout_profile=layout_profile,
                )
                low, high = min(index, partner), max(index, partner)
                out[low:high + 1] = [merged]
                merged_any = True
                break
            if merged_any:
                break
    return out


def _build_cues(
    words: Sequence[_Word],
    pieces: Sequence[tuple[int, int, str]],
    rules: Rules,
    fps: float,
    scene_start_s: float,
    scene_end_s: float,
    cue_id_prefix: str,
    layout_profile: str,
) -> list[CaptionCue]:
    rows: list[list] = []
    for start, end, kind in pieces:
        first, last = _window(words, start, end, rules, scene_start_s, scene_end_s)
        rows.append([first, last, kind, start, end])
    for index in range(len(rows) - 1):
        rows[index][1] = min(rows[index][1], rows[index + 1][0])
    # A fast phrase may be spoken in less than the display minimum. Hold it on
    # screen (never move its start) up to the next cue or the scene end; the
    # words are never dropped or rewritten to satisfy a duration.
    for index, row in enumerate(rows):
        if row[1] - row[0] >= rules.min_duration_s - 1e-9:
            continue
        limit = rows[index + 1][0] if index + 1 < len(rows) else scene_end_s
        row[1] = min(limit, max(row[1], row[0] + rules.min_duration_s))

    scene_start_frame = frame_at(scene_start_s, fps)
    scene_end_frame = frame_at(scene_end_s, fps)
    cues: list[CaptionCue] = []
    previous_end_frame = scene_start_frame
    for position, (first, last, kind, start, end) in enumerate(rows):
        start_frame = frame_at(first, fps)
        if start_frame < previous_end_frame:
            start_frame = previous_end_frame
        if start_frame < scene_start_frame:
            start_frame = scene_start_frame
        end_frame = frame_at(last, fps)
        if end_frame <= start_frame:
            end_frame = start_frame + 1
        if end_frame > scene_end_frame:
            end_frame = scene_end_frame
        if end_frame <= start_frame:
            raise PhraseError(
                f"cue {cue_id_prefix}-{position:03d} cannot hold a single frame at the scene end"
            )

        start_s = round(start_frame / fps, 6)
        end_s = round(min(last, end_frame / fps), 6)
        if end_s <= start_s:
            end_s = round(end_frame / fps, 6)
        duration = round(end_s - start_s, 6)
        if duration < rules.min_duration_s - 1e-9:
            # frame quantization can shave up to one frame off the hold; stretch
            # the end (never the start) into the remaining room
            room = rows[position + 1][0] if position + 1 < len(rows) else scene_end_s
            stretched = round(min(room, start_s + rules.min_duration_s), 6)
            if stretched > end_s:
                end_s = stretched
                end_frame = min(frame_at(end_s, fps), scene_end_frame)
                duration = round(end_s - start_s, 6)
        text = _text(words, start, end)
        lines = layout_lines(text, rules.max_chars_per_line, rules.max_lines)
        if lines is None:
            raise PhraseError(f"cue {cue_id_prefix}-{position:03d} cannot be laid out: {text!r}")

        words_in_cue = len(text.split())
        cues.append(
            CaptionCue(
                cue_id=f"{cue_id_prefix}-{position:03d}",
                start_s=start_s,
                end_s=end_s,
                start_frame=start_frame,
                end_frame=end_frame,
                text=text,
                lines=lines,
                word_ids=tuple(word.index for word in words[start:end]),
                semantic_boundary=kind,
                duration_s=duration,
                chars_per_second=round(len(text) / duration, 2) if duration > 0 else 0.0,
                layout_profile=layout_profile,
                note="standalone sentence" if words_in_cue == 1 else "",
            )
        )
        previous_end_frame = end_frame
    return cues


# --- validation -----------------------------------------------------------


def _as_cue(cue) -> dict:
    return cue.as_dict() if isinstance(cue, CaptionCue) else dict(cue)


def validate(
    cues: Iterable,
    rules: Rules | None = None,
) -> list[PhraseViolation]:
    """Every caption-IR rule violation; an empty list means the IR is valid."""
    active = rules if rules is not None else rules_from_preset()
    violations: list[PhraseViolation] = []
    previous_end: float | None = None
    previous_id: str | None = None
    total = 0
    single_word = 0

    for position, raw in enumerate(cues):
        try:
            cue = _as_cue(raw)
        except (TypeError, ValueError):
            violations.append(PhraseViolation("malformed", f"cue {position} is not a mapping"))
            continue
        cue_id = str(cue.get("cue_id") or f"cue-{position}")

        text = cue.get("text")
        lines = cue.get("lines")
        if not isinstance(text, str) or not text.strip():
            violations.append(PhraseViolation("text", "cue text is empty", cue_id))
            continue
        if not isinstance(lines, (list, tuple)) or not lines:
            violations.append(PhraseViolation("lines", "cue has no lines", cue_id))
            continue
        if len(lines) > active.max_lines:
            violations.append(
                PhraseViolation(
                    "lines",
                    f"{len(lines)} lines exceeds the {active.max_lines}-line limit",
                    cue_id,
                )
            )
        for line in lines:
            if not isinstance(line, str):
                violations.append(PhraseViolation("lines", "a line is not text", cue_id))
            elif len(line) > active.max_chars_per_line:
                violations.append(
                    PhraseViolation(
                        "line_width",
                        f"line is {len(line)} characters (limit {active.max_chars_per_line}): "
                        f"{line!r}",
                        cue_id,
                    )
                )
        if " ".join(str(line) for line in lines) != text:
            violations.append(
                PhraseViolation("text", "lines do not reconstruct the cue text", cue_id)
            )
        if len(text.split()) > active.max_words:
            violations.append(
                PhraseViolation(
                    "words",
                    f"{len(text.split())} words exceeds the {active.max_words}-word limit",
                    cue_id,
                )
            )

        try:
            start = float(cue["start_s"])
            end = float(cue["end_s"])
            duration = float(cue.get("duration_s", end - start))
        except (KeyError, TypeError, ValueError):
            violations.append(
                PhraseViolation("malformed", "cue lacks numeric start_s/end_s", cue_id)
            )
            continue
        if end <= start:
            violations.append(PhraseViolation("order", "cue ends before it starts", cue_id))
        if duration < active.min_duration_s - 1e-6:
            violations.append(
                PhraseViolation(
                    "duration",
                    f"cue lasts {duration:.3f}s, under the {active.min_duration_s:.1f}s minimum",
                    cue_id,
                )
            )
        if duration > active.max_duration_s + 1e-6:
            violations.append(
                PhraseViolation(
                    "duration",
                    f"cue lasts {duration:.3f}s, over the {active.max_duration_s:.1f}s maximum",
                    cue_id,
                )
            )
        if duration > 0:
            reading_speed = len(text) / duration
            if reading_speed > active.max_chars_per_second + 1e-6:
                violations.append(
                    PhraseViolation(
                        "reading_speed",
                        f"{reading_speed:.1f} chars/s exceeds {active.max_chars_per_second:.0f}",
                        cue_id,
                    )
                )

        boundary = cue.get("semantic_boundary")
        if boundary not in BOUNDARY_KINDS:
            violations.append(
                PhraseViolation("boundary", f"unknown semantic_boundary {boundary!r}", cue_id)
            )
        total += 1
        if len(text.split()) == 1:
            single_word += 1
            if boundary != "sentence":
                violations.append(
                    PhraseViolation(
                        "single_word",
                        f"a single-word cue must be a sentence boundary, got {boundary!r}",
                        cue_id,
                    )
                )
            elif not cue.get("note"):
                violations.append(
                    PhraseViolation(
                        "single_word",
                        "a single-word cue must carry a note explaining why it stands alone",
                        cue_id,
                    )
                )
        profile = cue.get("layout_profile", "landscape")
        if profile not in PROFILES:
            violations.append(
                PhraseViolation("layout", f"unknown layout_profile {profile!r}", cue_id)
            )

        if previous_end is not None and start < previous_end - 1e-6:
            violations.append(
                PhraseViolation(
                    "overlap",
                    f"starts {start:.3f}s before {previous_id} ends at {previous_end:.3f}s",
                    cue_id,
                )
            )
        previous_end = end
        previous_id = cue_id

    if total and single_word / total > active.max_single_word_ratio + 1e-9:
        violations.append(
            PhraseViolation(
                "single_word_ratio",
                f"{single_word}/{total} cues are single words, over the "
                f"{active.max_single_word_ratio:.0%} ceiling",
            )
        )
    return violations


def summary(cues: Sequence) -> dict:
    """The measured distribution the report and the gates quote."""
    rows = [_as_cue(cue) for cue in cues]
    if not rows:
        return {
            "cues": 0,
            "words": 0,
            "duration_min": 0.0,
            "duration_median": 0.0,
            "duration_max": 0.0,
            "chars_per_second_max": 0.0,
            "single_word": 0,
            "lines": {},
            "boundaries": {},
        }
    durations = sorted(float(row.get("duration_s") or 0.0) for row in rows)
    middle = len(durations) // 2
    median = (
        durations[middle]
        if len(durations) % 2
        else (durations[middle - 1] + durations[middle]) / 2
    )
    lines: dict[str, int] = {}
    boundaries: dict[str, int] = {}
    for row in rows:
        line_count = str(len(row.get("lines") or ()))
        lines[line_count] = lines.get(line_count, 0) + 1
        key = str(row.get("semantic_boundary"))
        boundaries[key] = boundaries.get(key, 0) + 1
    return {
        "cues": len(rows),
        "words": sum(len(str(row.get("text") or "").split()) for row in rows),
        "duration_min": round(durations[0], 3),
        "duration_median": round(median, 3),
        "duration_max": round(durations[-1], 3),
        "chars_per_second_max": round(
            max(float(row.get("chars_per_second") or 0.0) for row in rows), 2
        ),
        "single_word": sum(1 for row in rows if len(str(row.get("text") or "").split()) == 1),
        "single_word_ratio": round(
            sum(1 for row in rows if len(str(row.get("text") or "").split()) == 1) / len(rows), 4
        ),
        "lines": dict(sorted(lines.items())),
        "boundaries": dict(sorted(boundaries.items())),
    }


__all__ = [
    "BOUNDARY_KINDS",
    "CaptionCue",
    "PhraseError",
    "PhraseViolation",
    "Rules",
    "layout_lines",
    "normalized_tokens",
    "rules_from_preset",
    "segment",
    "summary",
    "validate",
]
