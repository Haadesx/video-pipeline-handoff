"""Script sentence counting — an abbreviation is not a sentence boundary."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.stages.script import _sentence_count  # noqa: E402


def test_abbreviations_do_not_split_a_sentence() -> None:
    assert _sentence_count("At eight p.m. your video call freezes.") == 1
    assert _sentence_count("At 8 a.m. the router wakes up. The queue is already full.") == 2


def test_real_sentence_boundaries_still_count() -> None:
    assert _sentence_count("One. Two! Three?") == 3
