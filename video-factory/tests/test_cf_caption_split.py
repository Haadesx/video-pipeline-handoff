"""Fallback captions must split sentences that do not fit the portrait plate."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from videofactory.audio import captions, phrases  # noqa: E402


def test_long_fallback_sentence_is_split_into_fitting_cues() -> None:
    preset = captions.load_preset()
    rules = phrases.rules_from_preset("portrait", preset)
    cues, _ = captions._phrase_cues(
        "separate networks announce that one address, then wait for the next query.",
        0,
        120,
        4.0,
        30.0,
        5.0,
        max_chars_per_cue=rules.max_chars_per_cue,
    )
    split = captions._split_long_cues(cues, rules, 30.0)
    assert len(split) >= len(cues)
    for cue in split:
        assert phrases.layout_lines(cue["text"], rules.max_chars_per_line, rules.max_lines) is not None, cue["text"]
