"""G3 module B — ASR/script reconciliation, captions and the negative controls.

The ASR fixtures use the *measured* whisper-cli `-oj -ml 1` shape: a flat
`transcription` list of subword tokens with integer-millisecond offsets
(`{"text": " ret", "offsets": {"from": 3660, "to": 4320}}`). A compact
`{"words": [...]}` form is also supported for hand-written fixtures.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from videofactory.audio import captions as cap

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_SCENE = REPO_ROOT / "verification/g3/scenes/scene-01.json"
REAL_SCRIPT = REPO_ROOT / "verification/g3/scenes/scene-01.txt"
FPS = 30
SPF = 1600


def timing_scene(scene_id: str, script: str, duration_frames: int, audio_samples: int | None = None):
    samples = duration_frames * SPF if audio_samples is None else audio_samples
    return {
        "scene_id": scene_id,
        "script": script,
        "duration_frames": duration_frames,
        "audio_samples": samples,
    }


def make_timings(*scenes: dict) -> dict:
    entries = []
    cursor = 0
    for scene in scenes:
        samples = scene["audio_samples"]
        entries.append(
            {
                "scene_id": scene["scene_id"],
                "script": scene["script"],
                "script_hash": "0" * 64,
                "audio_hash": "1" * 64,
                "audio_samples": samples,
                "sample_rate": 48000,
                "start_frame": cursor,
                "duration_frames": scene["duration_frames"],
                "residual_samples": samples - scene["duration_frames"] * SPF,
            }
        )
        cursor += scene["duration_frames"]
    return {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": SPF,
        "fps": FPS,
        "total_frames": cursor,
        "scenes": entries,
    }


def asr(*triples: tuple[str, float, float]) -> dict:
    return {"words": [{"word": word, "start": start, "end": end} for word, start, end in triples]}


def token(text: str, start_ms: int, end_ms: int) -> dict:
    return {
        "timestamps": {"from": f"{start_ms}ms", "to": f"{end_ms}ms"},
        "offsets": {"from": start_ms, "to": end_ms},
        "text": text,
    }


S1_SCRIPT = "The agent retries the same call."
S1_WORDS = asr(
    ("The", 0.10, 0.20),
    ("agent", 0.24, 0.50),
    ("retries", 0.55, 0.86),
    ("the", 0.90, 1.00),
    ("same", 1.04, 1.30),
    ("call", 1.34, 1.60),
)

# Twenty units, so a single insertion/deletion/substitution leaves both
# coverage and precision at 0.95 — above the old 0.90 thresholds. The exact
# gate must still reject it.
WORDS_20 = [
    "alpha", "bravo", "charlie", "delta", "echo",
    "foxtrot", "golf", "hotel", "india", "juliet",
    "kilo", "lima", "mike", "november", "oscar",
    "papa", "quebec", "romeo", "sierra", "tango",
]
SCRIPT_20 = " ".join(WORDS_20) + "."


def spaced_asr(words: list[str]) -> dict:
    """ASR triplets for ``words``, 0.20 s apart and 0.10 s long."""
    return asr(*[
        (word, round(0.10 + index * 0.20, 3), round(0.20 + index * 0.20, 3))
        for index, word in enumerate(words)
    ])


# --- word-level path ------------------------------------------------------


def test_matching_asr_produces_word_cues():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS}, mode="word")
    scene = doc["scenes"][0]

    assert doc["precision"] == "word"
    assert scene["precision"] == "word"
    assert scene["coverage"] == 1.0
    assert [c["text"] for c in scene["cues"]] == ["The", "agent", "retries", "the", "same", "call."]
    assert scene["cues"][0]["start_s"] == pytest.approx(0.10)
    assert scene["cues"][0]["start_frame"] == 3
    assert scene["cues"][-1]["end_frame"] == 48
    assert cap.validate_cues(doc, timings) == []


def test_cue_text_is_the_script_wording_not_the_asr_wording():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    lowercase = asr(*[(w.lower(), s, e) for w, s, e in (
        ("The", 0.10, 0.20), ("agent", 0.24, 0.50), ("retries", 0.55, 0.86),
        ("the", 0.90, 1.00), ("same", 1.04, 1.30), ("call", 1.34, 1.60),
    )])
    doc = cap.build_captions(timings, {"scene-01": lowercase}, mode="word")
    assert [c["text"] for c in doc["scenes"][0]["cues"]][0] == "The"
    assert doc["scenes"][0]["cues"][-1]["text"] == "call."


def test_omitted_word_falls_back_to_phrase_with_recorded_reason():
    timings = make_timings(timing_scene("s1", "one two three four five.", 60))
    payload = asr(("one", 0.1, 0.3), ("two", 0.35, 0.6), ("four", 0.9, 1.2), ("five", 1.3, 1.6))
    doc = cap.build_captions(timings, {"s1": payload})
    scene = doc["scenes"][0]

    assert scene["precision"] == "phrase"
    assert scene["coverage"] == pytest.approx(0.80)
    assert scene["reason"] == "coverage_below_threshold"
    assert doc["precision"] == "phrase"
    assert scene["cues"]
    assert cap.validate_cues(doc, timings) == []


def test_duplicated_asr_word_falls_back_to_phrase():
    timings = make_timings(timing_scene("s1", "alpha beta gamma delta.", 60))
    payload = asr(
        ("alpha", 0.1, 0.3),
        ("beta", 0.35, 0.55),
        ("beta", 0.6, 0.8),
        ("gamma", 0.9, 1.1),
        ("delta", 1.2, 1.4),
    )
    doc = cap.build_captions(timings, {"s1": payload})
    scene = doc["scenes"][0]

    assert scene["coverage"] == 1.0                    # every script word matched
    assert scene["diagnostics"]["asr_precision"] == pytest.approx(0.80)
    assert scene["precision"] == "phrase"
    assert scene["reason"] in {"asr_precision_below_threshold", "duplicate_asr_unit",
                                   "coverage_below_threshold"}


# --- exact one-to-one gate ------------------------------------------------


def test_single_duplicated_asr_word_forces_phrase_fallback():
    """One inserted word leaves precision 0.9524 — above 0.90, so it must still fail."""
    timings = make_timings(timing_scene("s1", SCRIPT_20, 150))
    words = list(WORDS_20)
    words.insert(5, "echo")
    doc = cap.build_captions(timings, {"s1": spaced_asr(words)})
    scene = doc["scenes"][0]
    diagnostics = scene["diagnostics"]

    assert diagnostics["script_units"] == 20
    assert diagnostics["asr_units"] == 21
    assert diagnostics["matched_units"] == 20
    assert diagnostics["asr_precision"] == pytest.approx(20 / 21, abs=1e-4)
    assert diagnostics["asr_precision"] > 0.90          # the old gate accepted this
    assert diagnostics["unmatched_asr"] == 1
    assert diagnostics["unmatched_script"] == 0
    assert diagnostics["coverage"] == 1.0
    assert diagnostics["fallback_reason"] in {"asr_precision_below_threshold",
                                              "duplicate_asr_unit",
                                              "coverage_below_threshold"}
    assert scene["precision"] == "phrase"
    assert doc["precision"] == "phrase"
    # phrase cues come from the script, so the duplicate is not absorbed
    assert sum(cue["text"].count("echo") for cue in scene["cues"]) == 1
    assert cap.validate_cues(doc, timings) == []


def test_single_omitted_asr_word_forces_phrase_fallback():
    """One deleted word leaves coverage 0.95 — above 0.90, so it must still fail."""
    timings = make_timings(timing_scene("s1", SCRIPT_20, 150))
    words = [word for word in WORDS_20 if word != "echo"]
    doc = cap.build_captions(timings, {"s1": spaced_asr(words)})
    scene = doc["scenes"][0]
    diagnostics = scene["diagnostics"]

    assert diagnostics["script_units"] == 20
    assert diagnostics["asr_units"] == 19
    assert diagnostics["matched_units"] == 19
    assert diagnostics["coverage"] == pytest.approx(0.95)
    assert diagnostics["coverage"] > 0.90
    assert diagnostics["unmatched_script"] == 1
    assert diagnostics["unmatched_asr"] == 0
    assert diagnostics["fallback_reason"] == "coverage_below_threshold"
    assert scene["precision"] == "phrase"
    assert cap.validate_cues(doc, timings) == []


def test_single_substituted_word_forces_phrase_fallback():
    timings = make_timings(timing_scene("s1", SCRIPT_20, 150))
    words = list(WORDS_20)
    words[4] = "zulu"
    doc = cap.build_captions(timings, {"s1": spaced_asr(words)})
    scene = doc["scenes"][0]
    diagnostics = scene["diagnostics"]

    assert diagnostics["coverage"] == pytest.approx(0.95)
    assert diagnostics["asr_precision"] == pytest.approx(0.95)
    assert diagnostics["unmatched_script"] == 1
    assert diagnostics["unmatched_asr"] == 1
    assert diagnostics["fallback_reason"]
    assert scene["precision"] == "phrase"
    assert cap.validate_cues(doc, timings) == []


def test_exact_one_to_one_fixture_stays_word_precision():
    timings = make_timings(timing_scene("s1", SCRIPT_20, 150))
    doc = cap.build_captions(timings, {"s1": spaced_asr(WORDS_20)}, mode="word")
    scene = doc["scenes"][0]
    diagnostics = scene["diagnostics"]

    assert scene["precision"] == "word"
    assert diagnostics["coverage"] == 1.0
    assert diagnostics["asr_precision"] == 1.0
    assert diagnostics["unmatched_script"] == 0
    assert diagnostics["unmatched_asr"] == 0
    assert diagnostics["fallback_reason"] is None
    assert len(scene["cues"]) == len(WORDS_20)
    assert cap.validate_cues(doc, timings) == []


def test_number_canonicalisation_does_not_force_fallback():
    """One thousand and 1 000 are the same unit; that is not a mismatch."""
    timings = make_timings(timing_scene("s1", "one thousand retries failed today.", 90))
    payload = asr(
        ("1", 0.10, 0.30),
        ("000", 0.30, 0.50),
        ("retries", 0.55, 0.85),
        ("failed", 0.90, 1.20),
        ("today.", 1.25, 1.55),
    )
    doc = cap.build_captions(timings, {"s1": payload}, mode="word")
    scene = doc["scenes"][0]
    diagnostics = scene["diagnostics"]

    assert scene["precision"] == "word"
    assert diagnostics["coverage"] == 1.0
    assert diagnostics["asr_precision"] == 1.0
    assert diagnostics["unmatched_script"] == 0
    assert diagnostics["unmatched_asr"] == 0
    assert diagnostics["fallback_reason"] is None
    assert [cue["text"] for cue in scene["cues"]] == ["one thousand", "retries", "failed", "today."]


def test_decreasing_timestamps_fall_back_to_phrase():
    timings = make_timings(timing_scene("s1", "alpha beta gamma.", 60))
    payload = asr(("alpha", 0.10, 0.30), ("beta", 0.80, 1.00), ("gamma", 0.50, 0.70))
    doc = cap.build_captions(timings, {"s1": payload})
    scene = doc["scenes"][0]
    assert scene["precision"] == "phrase"
    assert scene["reason"] == "timestamps_not_monotonic"


def test_asr_overrun_is_clamped_and_counted():
    timings = make_timings(timing_scene("s1", "zero one two.", 60))
    payload = asr(("zero", 0.10, 0.40), ("one", 0.50, 0.90), ("two", 1.70, 2.20))
    doc = cap.build_captions(timings, {"s1": payload}, mode="word")
    scene = doc["scenes"][0]

    assert scene["precision"] == "word"
    assert scene["diagnostics"]["clamped_cues"] == 1
    assert scene["cues"][-1]["end_s"] == pytest.approx(2.0)
    assert scene["cues"][-1]["end_frame"] == 60
    assert cap.validate_cues(doc, timings) == []


def test_far_overrun_still_falls_back():
    timings = make_timings(timing_scene("s1", "zero one two.", 60))
    payload = asr(("zero", 0.1, 0.4), ("one", 0.5, 0.9), ("two", 1.7, 5.0))
    doc = cap.build_captions(timings, {"s1": payload})
    assert doc["scenes"][0]["precision"] == "phrase"
    assert doc["scenes"][0]["reason"] == "timestamps_out_of_bounds"


def test_scene_without_asr_falls_back_to_phrase():
    timings = make_timings(timing_scene("s1", "One sentence here.", 60))
    doc = cap.build_captions(timings, {"s1": None})
    assert doc["scenes"][0]["reason"] == "asr_missing"
    assert doc["scenes"][0]["precision"] == "phrase"


def test_asr_without_word_timestamps_falls_back():
    timings = make_timings(timing_scene("s1", "Hello world.", 60))
    payload = {"segments": [{"start": 0.0, "end": 1.0, "text": "Hello world."}]}
    doc = cap.build_captions(timings, {"s1": payload})
    assert doc["scenes"][0]["reason"] == "no_word_timestamps"


def test_word_cues_for_later_scenes_use_absolute_video_time():
    timings = make_timings(
        timing_scene("s1", S1_SCRIPT, 90),
        timing_scene("s2", S1_SCRIPT, 90),
    )
    doc = cap.build_captions(timings, {"s1": S1_WORDS, "s2": S1_WORDS}, mode="word")
    second = doc["scenes"][1]

    assert doc["precision"] == "word"
    assert second["precision"] == "word"
    assert second["cues"][0]["start_s"] == pytest.approx(3.10)   # 90 frames = 3.0 s + 0.1 s
    assert second["cues"][0]["start_frame"] == 93
    assert second["cues"][-1]["end_frame"] == 138
    assert cap.validate_cues(doc, timings) == []


def test_top_level_precision_is_phrase_when_any_scene_falls_back():
    timings = make_timings(
        timing_scene("s1", S1_SCRIPT, 90),
        timing_scene("s2", "one two three four five.", 60),
    )
    payloads = {
        "s1": S1_WORDS,
        "s2": asr(("one", 0.1, 0.3), ("two", 0.35, 0.6), ("four", 0.9, 1.2), ("five", 1.3, 1.6)),
    }
    doc = cap.build_captions(timings, payloads)
    assert doc["scenes"][0]["precision"] == "word"
    assert doc["scenes"][1]["precision"] == "phrase"
    assert doc["precision"] == "phrase"


# --- ASR token merging (measured whisper-cli shape) ----------------------


def test_tokens_merge_subwords_punctuation_and_empty_text():
    payload = {
        "transcription": [
            token(" we", 0, 100),
            token(" ret", 100, 300),
            token("ries", 300, 340),
            token(".", 340, 600),
            token(" 8", 600, 700),
            token(",", 700, 800),
            token("000", 800, 1100),
            token("", 1100, 1100),
        ]
    }
    words = cap.parse_asr(payload)
    assert [w.text for w in words] == ["we", "retries.", "8,000"]
    assert words[1].start_s == pytest.approx(0.1)
    assert words[1].end_s == pytest.approx(0.6)      # punctuation extends the word
    assert words[2].start_s == pytest.approx(0.6)
    assert words[2].end_s == pytest.approx(1.1)


def test_punctuation_with_leading_space_is_not_its_own_word():
    payload = {
        "transcription": [
            token(" hello", 0, 200),
            token(" .", 200, 200),
            token(" world", 200, 400),
        ]
    }
    assert [w.text for w in cap.parse_asr(payload)] == ["hello.", "world"]


def test_zero_duration_last_token_does_not_extend_word():
    payload = {"transcription": [token(" end", 0, 500), token(".", 500, 500)]}
    words = cap.parse_asr(payload)
    assert words[0].end_s == pytest.approx(0.5)


# --- number and currency normalisation -----------------------------------


def test_number_words_match_a_digit_run():
    timings = make_timings(timing_scene("s1", "one thousand retries.", 60))
    payload = asr(("1,000", 0.1, 0.6), ("retries", 0.7, 1.2))
    doc = cap.build_captions(timings, {"s1": payload}, mode="word")
    scene = doc["scenes"][0]

    assert scene["precision"] == "word"
    assert scene["coverage"] == 1.0
    assert [c["text"] for c in scene["cues"]] == ["one thousand", "retries."]


def test_currency_symbol_matches_a_currency_word():
    timings = make_timings(timing_scene("s1", "It costs $16.00.", 90))
    payload = asr(("it", 0.1, 0.2), ("costs", 0.3, 0.5), ("16.00", 0.6, 0.9), ("dollars", 0.9, 1.2))
    doc = cap.build_captions(timings, {"s1": payload}, mode="word")
    scene = doc["scenes"][0]

    assert scene["precision"] == "word"
    assert scene["coverage"] == 1.0
    assert scene["cues"][-1]["text"] == "$16.00."


def test_split_digit_words_merge_into_one_number():
    timings = make_timings(timing_scene("s1", "one thousand.", 60))
    payload = asr(("1", 0.1, 0.3), ("000", 0.3, 0.6))
    doc = cap.build_captions(timings, {"s1": payload})
    assert doc["scenes"][0]["precision"] == "word"
    assert doc["scenes"][0]["coverage"] == 1.0


@pytest.mark.skipif(not (REAL_SCENE.is_file() and REAL_SCRIPT.is_file()), reason="real G3 ASR capture absent")
def test_real_whisper_capture_reconciles_at_word_level():
    payload = json.loads(REAL_SCENE.read_text(encoding="utf-8"))
    script = REAL_SCRIPT.read_text(encoding="utf-8").strip()
    # 21.056 s of 48 kHz audio -> 632 frames (residual -512 samples).
    timings = make_timings(timing_scene("scene-01", script, 632, audio_samples=1_010_688))
    doc = cap.build_captions(timings, {"scene-01": payload}, mode="word")
    scene = doc["scenes"][0]

    assert doc["precision"] == "word"
    assert scene["coverage"] == 1.0
    assert len(scene["cues"]) == 56
    assert scene["diagnostics"]["clamped_cues"] == 1
    assert scene["cues"][-1]["end_s"] == pytest.approx(21.056)
    assert cap.validate_cues(doc, timings) == []


# --- phrase-level fallback ------------------------------------------------


def test_sub_frame_word_gets_one_frame_and_is_counted():
    timings = make_timings(timing_scene("s1", "It is a test.", 60))
    payload = asr(
        ("It", 0.10, 0.30), ("is", 0.40, 0.50), ("a", 0.55, 0.56), ("test", 0.60, 0.90)
    )
    doc = cap.build_captions(timings, {"s1": payload}, mode="word")
    scene = doc["scenes"][0]

    assert scene["precision"] == "word"
    assert scene["diagnostics"]["snapped_cues"] == 1
    short = scene["cues"][2]
    assert short["text"] == "a"
    assert short["end_frame"] == short["start_frame"] + 1
    assert cap.validate_cues(doc, timings) == []


def test_phrase_cues_tile_the_scene_and_respect_the_12s_cap():
    script = "word " * 40
    timings = make_timings(timing_scene("s1", script.strip(), 600))  # 20 s
    doc = cap.build_captions(timings, None)
    cues = doc["scenes"][0]["cues"]

    assert len(cues) >= 2
    assert cues[0]["start_s"] == 0.0
    assert cues[-1]["end_s"] == pytest.approx(20.0)
    assert all(cue["end_s"] - cue["start_s"] <= 12.0 for cue in cues)
    for previous, cue in zip(cues, cues[1:]):
        assert cue["start_s"] == pytest.approx(previous["end_s"])
    assert cap.validate_cues(doc, timings) == []


def test_phrase_cue_clamped_to_audio_end_is_counted():
    timings = make_timings(timing_scene("s1", "One two three.", 60, audio_samples=95999))
    doc = cap.build_captions(timings, None)
    scene = doc["scenes"][0]

    assert scene["precision"] == "phrase"
    assert scene["diagnostics"]["clamped_cues"] == 1
    assert scene["cues"][-1]["end_s"] == pytest.approx(95999 / 48000)
    assert cap.validate_cues(doc, timings) == []


def test_phrase_cues_follow_sentence_boundaries():
    script = "First sentence here. Second sentence here. Third sentence here."
    timings = make_timings(timing_scene("s1", script, 390))  # 13 s
    doc = cap.build_captions(timings, None)
    cues = doc["scenes"][0]["cues"]
    assert [c["text"] for c in cues] == [
        "First sentence here.",
        "Second sentence here.",
        "Third sentence here.",
    ]


def test_middle_scene_duration_change_shifts_only_later_scenes():
    base = make_timings(
        timing_scene("s1", "One two.", 37),
        timing_scene("s2", "Three four.", 60),
        timing_scene("s3", "Five six.", 15),
    )
    changed = make_timings(
        timing_scene("s1", "One two.", 37),
        timing_scene("s2", "Three four.", 45),
        timing_scene("s3", "Five six.", 15),
    )
    before = cap.build_captions(base, None)["scenes"]
    after = cap.build_captions(changed, None)["scenes"]

    assert before[0]["cues"] == after[0]["cues"]          # earlier scene untouched
    assert before[1]["cues"][0]["start_s"] == after[1]["cues"][0]["start_s"]  # s2 start unchanged
    assert before[2]["cues"][0]["start_s"] == pytest.approx(97 / FPS)
    assert after[2]["cues"][0]["start_s"] == pytest.approx(82 / FPS)
    assert after[2]["cues"][0]["start_s"] < before[2]["cues"][0]["start_s"]


# --- validate_cues --------------------------------------------------------


def _single_scene(cues, precision="word") -> dict:
    return {
        "schema": 1,
        "precision": precision,
        "fps": FPS,
        "scenes": [{"scene_id": "s1", "precision": precision, "coverage": 1.0, "cues": cues}],
    }


def _cue(start_s, end_s, text="text", start_frame=None, end_frame=None):
    return {
        "start_s": start_s,
        "end_s": end_s,
        "start_frame": round(start_s * FPS) if start_frame is None else start_frame,
        "end_frame": round(end_s * FPS) if end_frame is None else end_frame,
        "text": text,
    }


def test_validate_cues_flags_decreasing_timestamps():
    doc = _single_scene([_cue(0.5, 0.8), _cue(0.2, 0.4), _cue(0.9, 1.0)])
    kinds = {v.kind for v in cap.validate_cues(doc, make_timings(timing_scene("s1", "a b c.", 60)))}
    assert "monotonic" in kinds


def test_validate_cues_flags_a_cue_crossing_the_scene_end():
    timings = make_timings(timing_scene("s1", "a b.", 60))  # 2.0 s
    doc = _single_scene([_cue(0.0, 1.0), _cue(1.0, 2.2)])
    kinds = {v.kind for v in cap.validate_cues(doc, timings)}
    assert "bounds" in kinds


def test_validate_cues_flags_a_cue_crossing_the_scene_start():
    timings = make_timings(timing_scene("s2", "a b.", 60), timing_scene("s1", "c d.", 30))
    # second scene starts at frame 60 = 2.0 s; this cue begins before it
    doc = {
        "schema": 1,
        "precision": "word",
        "fps": FPS,
        "scenes": [{"scene_id": "s1", "precision": "word", "coverage": 1.0,
                    "cues": [_cue(1.9, 2.3)]}],
    }
    kinds = {v.kind for v in cap.validate_cues(doc, timings)}
    assert "bounds" in kinds


@pytest.mark.parametrize(
    "cue, expected",
    [
        (_cue(0.0, 13.0), "duration"),
        (_cue(0.0, 1.0, text="   "), "empty"),
        (_cue(1.0, 1.0), "nonpositive"),
    ],
)
def test_validate_cues_rejects_overlong_empty_and_zero_length(cue, expected):
    timings = make_timings(timing_scene("s1", "a b.", 30))
    kinds = {v.kind for v in cap.validate_cues(_single_scene([cue]), timings)}
    assert expected in kinds


def test_validate_cues_accepts_a_clean_document():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS})
    assert cap.validate_cues(doc, timings) == []


# --- 150 ms negative control ---------------------------------------------


def test_shift_of_150ms_is_detected_against_the_scene_span():
    timings = make_timings(timing_scene("s1", "One two three.", 60))  # 2.0 s
    doc = cap.build_captions(timings, None)
    cues = doc["scenes"][0]["cues"]
    assert cues[0]["start_s"] == 0.0
    assert cues[-1]["end_s"] == pytest.approx(2.0)
    assert cap.validate_cues(doc, timings) == []

    shifted = cap.shift_audio(cues, 0.150)
    bad = {
        "schema": 1,
        "precision": "phrase",
        "fps": FPS,
        "scenes": [
            {
                "scene_id": "s1",
                "precision": "phrase",
                "coverage": 0.0,
                "tiled": True,
                "cues": shifted,
            }
        ],
    }
    violations = cap.validate_cues(bad, timings)
    kinds = {v.kind for v in violations}
    assert "offset" in kinds       # first cue no longer starts at the scene start
    assert "bounds" in kinds       # last cue ends past the scene end
    assert shifted[0]["start_s"] == pytest.approx(0.150)


def test_shift_audio_returns_copies_and_leaves_input_alone():
    cues = [_cue(0.0, 0.5), _cue(0.5, 1.0)]
    shifted = cap.shift_audio(cues, 0.150)
    assert cues[0]["start_s"] == 0.0
    assert shifted[0]["start_s"] == pytest.approx(0.150)
    assert shifted[0]["start_frame"] == 5
    assert shifted is not cues


# --- coverage report ------------------------------------------------------


def test_coverage_report_explains_a_phrase_fallback():
    timings = make_timings(timing_scene("s1", "one two three four five.", 60))
    payload = asr(("one", 0.1, 0.3), ("two", 0.35, 0.6), ("four", 0.9, 1.2), ("five", 1.3, 1.6))
    doc = cap.build_captions(timings, {"s1": payload})
    report = cap.coverage_report(doc, timings)

    # recorded coverage is the ASR-vs-script confidence that caused the fallback
    assert report["scenes"][0]["coverage"] == pytest.approx(0.8)
    # phrase cues are built from the script, so no printed text is missing
    assert report["scenes"][0]["missing"] == []
    assert report["scenes"][0]["text_coverage"] == 1.0
    assert report["overall"]["coverage"] == pytest.approx(0.8)
    assert report["overall"]["precision"] == "phrase"
    assert "coverage" in report["summary"]


def test_partial_asr_coverage_falls_back_to_phrase():
    script = "alpha bravo charlie delta echo foxtrot golf hotel india juliet."
    timings = make_timings(timing_scene("s1", script, 90))
    payload = asr(
        ("alpha", 0.1, 0.2), ("bravo", 0.3, 0.4), ("charlie", 0.5, 0.6),
        ("delta", 0.7, 0.8), ("foxtrot", 0.9, 1.0), ("golf", 1.1, 1.2),
        ("hotel", 1.3, 1.4), ("india", 1.5, 1.6), ("juliet", 1.7, 1.8),
    )
    doc = cap.build_captions(timings, {"s1": payload})
    scene = doc["scenes"][0]
    assert scene["precision"] == "phrase"
    assert scene["coverage"] == pytest.approx(0.9)
    assert scene["diagnostics"]["unmatched_script"] == 1

    report = cap.coverage_report(doc, timings)
    # phrase cues are built from the script, so no printed text is missing
    assert report["scenes"][0]["missing"] == []
    assert report["overall"]["text_coverage"] == 1.0


def test_coverage_report_lists_words_missing_from_printed_cues():
    """The report still diffs script against printed text for hand-built documents."""
    script = "alpha bravo charlie delta echo foxtrot golf hotel india juliet."
    timings = make_timings(timing_scene("s1", script, 90))
    doc = {
        "schema": 1,
        "precision": "phrase",
        "fps": FPS,
        "scenes": [{
            "scene_id": "s1",
            "precision": "phrase",
            "coverage": 0.9,
            "cues": [_cue(0.0, 1.0, "alpha bravo charlie delta foxtrot golf hotel india juliet.")],
        }],
    }
    report = cap.coverage_report(doc, timings)
    assert report["scenes"][0]["missing"] == ["echo"]
    assert report["overall"]["text_coverage"] == pytest.approx(0.9)


def test_coverage_report_is_complete_for_word_mode():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS})
    report = cap.coverage_report(doc, timings)
    assert report["scenes"][0]["missing"] == []
    assert report["scenes"][0]["extra"] == []
    assert report["overall"]["coverage"] == 1.0


# --- IO and contract errors ----------------------------------------------


def test_write_captions_roundtrips(tmp_path):
    timings = make_timings(timing_scene("s1", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"s1": S1_WORDS})
    path = cap.write_captions(doc, tmp_path / "captions.json")
    assert json.loads(path.read_text(encoding="utf-8")) == doc
    assert cap.load_captions(path) == doc


def test_asr_directory_is_loaded_by_scene_id(tmp_path):
    payload = asr(("Hello", 0.1, 0.4))
    (tmp_path / "s1.json").write_text(json.dumps(payload), encoding="utf-8")
    timings = make_timings(timing_scene("s1", "Hello.", 60))
    doc = cap.build_captions(timings, tmp_path)
    assert doc["precision"] == "word"


def test_build_captions_accepts_a_timings_path(tmp_path):
    timings = make_timings(timing_scene("s1", "Hello.", 60))
    path = tmp_path / "timings.json"
    path.write_text(json.dumps(timings), encoding="utf-8")
    doc = cap.build_captions(path, {"s1": asr(("Hello", 0.1, 0.4))})
    assert doc["precision"] == "word"
    assert doc["total_frames"] == 60


def test_unknown_asr_scene_is_rejected():
    timings = make_timings(timing_scene("s1", "hello.", 30))
    with pytest.raises(cap.CaptionError):
        cap.build_captions(timings, {"not-a-scene": asr(("hello", 0.1, 0.2))})


def test_empty_script_is_rejected():
    timings = make_timings(timing_scene("s1", "   ", 30))
    with pytest.raises(cap.CaptionError):
        cap.build_captions(timings, None)


def test_every_cue_is_frame_aligned():
    def frame_at(seconds):
        # video convention is half-up; Python round() is banker's rounding
        return int(math.floor(seconds * FPS + 0.5))

    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    word_doc = cap.build_captions(timings, {"scene-01": S1_WORDS})
    phrase_doc = cap.build_captions(timings, None)
    for doc in (word_doc, phrase_doc):
        for scene in doc["scenes"]:
            for cue in scene["cues"]:
                assert cue["start_frame"] == frame_at(cue["start_s"])
                assert cue["end_frame"] == frame_at(cue["end_s"])
                assert cue["end_frame"] > cue["start_frame"]


# --- phrase presentation (consult spec A2) --------------------------------


def test_build_captions_emits_phrase_cues_by_default():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS})
    scene = doc["scenes"][0]

    assert doc["caption_mode"] == "phrase"
    assert scene["caption_mode"] == "phrase"
    # word alignment quality is still recorded: timing data is metadata
    assert scene["precision"] == "word"
    assert len(scene["cues"]) == 1
    assert len(scene["word_cues"]) == 6

    cue = scene["cues"][0]
    assert cue["text"] == S1_SCRIPT
    assert cue["lines"] == [S1_SCRIPT]
    assert cue["word_ids"] == list(range(6))
    assert cue["semantic_boundary"] == "sentence"
    assert cue["layout_profile"] == "landscape"
    assert cue["duration_s"] > 1.0
    assert cap.validate_cues(doc, timings) == []


def test_default_phrase_cues_rebuild_every_spoken_word():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS})
    scene = doc["scenes"][0]

    printed = " ".join(cue["text"] for cue in scene["cues"]).split()
    spoken = " ".join(word["text"] for word in scene["word_cues"]).split()
    assert printed == spoken


def test_explicit_word_mode_keeps_the_legacy_presentation():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    doc = cap.build_captions(timings, {"scene-01": S1_WORDS}, mode="word")
    scene = doc["scenes"][0]

    assert doc["caption_mode"] == "word"
    assert [cue["text"] for cue in scene["cues"]] == [
        "The", "agent", "retries", "the", "same", "call.",
    ]
    assert len(scene["word_cues"]) == 6


def test_unknown_caption_mode_is_rejected():
    timings = make_timings(timing_scene("scene-01", S1_SCRIPT, 90))
    with pytest.raises(cap.CaptionError):
        cap.build_captions(timings, {"scene-01": S1_WORDS}, mode="karaoke")


def test_phrase_fallback_without_asr_also_carries_the_ir():
    timings = make_timings(timing_scene("s1", "One sentence here. Two here.", 90))
    doc = cap.build_captions(timings, None)
    scene = doc["scenes"][0]

    assert scene["caption_mode"] == "phrase"
    assert scene["precision"] == "phrase"
    for cue in scene["cues"]:
        assert cue["lines"]
        assert " ".join(cue["lines"]) == cue["text"]
        assert cue["semantic_boundary"] in {"sentence", "timing"}
    assert cap.validate_cues(doc, timings) == []
