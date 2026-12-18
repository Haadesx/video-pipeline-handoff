"""Sidecar subtitle export — SRT is required, WebVTT is the cheap extra.

The exporter is a pure function of the caption IR: sequential numbering,
``HH:MM:SS,mmm`` timestamps, at most two lines per body, CRLF line endings,
UTF-8 without a BOM and exactly one trailing newline. The golden file pins the
byte layout so a refactor cannot quietly change the delivered format.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from videofactory.audio import srt

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "caption_golden.srt"

CUES = [
    {
        "start_s": 0.0,
        "end_s": 1.5,
        "text": "An agent starts a job at nine.",
        "lines": ["An agent starts a job", "at nine."],
    },
    {
        "start_s": 1.5,
        "end_s": 3.25,
        "text": "The first call fails, so it retries.",
        "lines": ["The first call fails,", "so it retries."],
    },
]


def test_srt_matches_the_golden_file():
    assert srt.to_srt(CUES) == GOLDEN.read_bytes().decode("utf-8")


def test_srt_bytes_are_crlf_utf8_without_a_bom_and_end_with_a_newline():
    text = srt.to_srt(CUES)
    raw = text.encode("utf-8")
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    assert re.search(rb"(?<!\r)\n", raw) is None, "every newline must be CRLF"
    assert raw.endswith(b"\r\n")


def test_srt_blocks_are_numbered_sequentially_and_bodies_are_two_lines():
    text = srt.to_srt(CUES)
    assert text.startswith("1\r\n00:00:00,000 --> 00:00:01,500\r\n")
    assert "\r\n2\r\n00:00:01,500 --> 00:00:03,250\r\n" in text
    blocks = text.split("\r\n\r\n")
    assert [block.split("\r\n", 1)[0] for block in blocks if block] == ["1", "2"]


def test_srt_timestamps_cross_the_hour_mark():
    cues = [{"start_s": 3661.5, "end_s": 3663.004, "text": "Late line.", "lines": ["Late line."]}]
    assert "01:01:01,500 --> 01:01:03,004" in srt.to_srt(cues)


def test_srt_accepts_a_captions_document_and_splits_missing_lines():
    document = {
        "schema": 1,
        "scenes": [
            {
                "scene_id": "scene-01",
                "cues": [
                    {
                        "start_s": 0.0,
                        "end_s": 2.0,
                        "text": "Nothing in the loop checks whether retrying can succeed.",
                    }
                ],
            }
        ],
    }
    text = srt.to_srt(document)
    body = text.split("\r\n")[2:4]
    assert body == ["Nothing in the loop checks", "whether retrying can succeed."]


def test_srt_rejects_a_three_line_cue():
    bad = [{"start_s": 0.0, "end_s": 1.0, "text": "a b c d e f", "lines": ["a b", "c d", "e f"]}]
    with pytest.raises(srt.SubtitleError):
        srt.to_srt(bad)


def test_srt_rejects_a_nonpositive_duration():
    bad = [{"start_s": 1.0, "end_s": 1.0, "text": "a b", "lines": ["a b"]}]
    with pytest.raises(srt.SubtitleError):
        srt.to_srt(bad)


def test_write_srt_creates_the_file(tmp_path):
    path = srt.write_srt(CUES, tmp_path / "captions.srt")
    assert path.read_bytes() == GOLDEN.read_bytes()


def test_vtt_has_a_header_and_dot_timestamps():
    text = srt.to_vtt(CUES)
    assert text.startswith("WEBVTT\n\n")
    assert "00:00:00.000 --> 00:00:01.500" in text
    assert "\r\n" not in text
    assert text.endswith("\n")
