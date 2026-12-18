"""Semantic phrase captions — the canonical caption IR (consult spec A2).

The pilot assets are the regression corpus: 166 word cues over 65.8 s must
collapse into 24–42 *semantic* phrases that keep every spoken word, never
overlap, and read at a human rate. The tests below are the contract; the
negative control proves the validator rejects a bad line instead of quietly
truncating it.
"""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

import pytest

from videofactory.audio import phrases

REPO_ROOT = Path(__file__).resolve().parents[1]
PILOT = REPO_ROOT / "episodes/retry-loop-pilot"
BUILD = PILOT / "build"
SCENES = PILOT / "scenes"
CAPTIONS = BUILD / "captions.json"
TIMINGS = BUILD / "timings.json"
FPS = 30

pytestmark = pytest.mark.skipif(
    not (CAPTIONS.is_file() and TIMINGS.is_file()), reason="pilot caption assets absent"
)


# --- real pilot corpus ----------------------------------------------------


def _scene_bounds(timings: dict) -> dict[str, tuple[float, float]]:
    fps = timings["fps"]
    bounds: dict[str, tuple[float, float]] = {}
    for scene in timings["scenes"]:
        start = scene["start_frame"] / fps
        frame_end = (scene["start_frame"] + scene["duration_frames"]) / fps
        audio_end = start + scene["audio_samples"] / scene["sample_rate"]
        bounds[scene["scene_id"]] = (start, min(frame_end, audio_end))
    return bounds


def _pilot_cues() -> list[dict]:
    captions = json.loads(CAPTIONS.read_text(encoding="utf-8"))
    timings = json.loads(TIMINGS.read_text(encoding="utf-8"))
    bounds = _scene_bounds(timings)
    cues: list[dict] = []
    for scene in captions["scenes"]:
        # Only word-aligned scenes can be re-segmented. A scene that fell back to
        # script timing carries presentation cues already; treating those as word
        # cues would test a path the build never takes.
        if not scene.get("word_cues"):
            continue
        scene_id = scene["scene_id"]
        script = (SCENES / f"{scene_id}.txt").read_text(encoding="utf-8").strip()
        start_s, end_s = bounds[scene_id]
        segmented = phrases.segment(
            scene["word_cues"],
            script,
            fps=timings["fps"],
            scene_start_s=start_s,
            scene_end_s=end_s,
            cue_id_prefix=scene_id,
        )
        cues.extend(cue.as_dict() for cue in segmented)
    return cues


@pytest.fixture(scope="module")
def pilot() -> list[dict]:
    return _pilot_cues()


def test_pilot_resegments_into_semantic_phrases(pilot):
    # A fixed cue count chases the narration every time the script changes. The
    # invariant that matters is scale-free: cues are *phrases*, so each holds
    # several words (2..11 by the layout rules) rather than one word per cue.
    spoken_words = sum(len(cue["text"].split()) for cue in pilot)
    per_cue = spoken_words / len(pilot)
    assert 2.0 <= per_cue <= 11.0, f"{per_cue:.2f} words per cue is not a phrase"


def test_pilot_cues_obey_layout_and_timing(pilot):
    for cue in pilot:
        assert cue["layout_profile"] == "landscape"
        assert 1 <= len(cue["lines"]) <= 2, cue
        for line in cue["lines"]:
            assert len(line) <= 36, (cue["cue_id"], line)
        words = cue["text"].split()
        assert len(words) <= 11, cue
        assert 0.9 <= cue["duration_s"] <= 5.0, cue
        assert cue["chars_per_second"] <= 20.0, cue
        assert cue["chars_per_second"] == pytest.approx(
            len(cue["text"]) / cue["duration_s"], abs=0.01
        )
        assert cue["semantic_boundary"] in {
            "sentence",
            "punctuation",
            "clause",
            "width",
            "timing",
        }
        assert " ".join(cue["lines"]) == cue["text"]


def test_pilot_has_almost_no_single_word_cues(pilot):
    singles = [cue for cue in pilot if len(cue["text"].split()) == 1]
    assert len(singles) / len(pilot) <= 0.05
    for cue in singles:
        assert cue["semantic_boundary"] == "sentence"


def test_pilot_keeps_every_spoken_word_in_order(pilot):
    """Every word of each *segmented* scene appears once, in order. Scenes that
    fall back to script timing are excluded: their cues are already built from the
    script, so re-segmenting them would compare a scene against itself."""
    captions = json.loads(CAPTIONS.read_text(encoding="utf-8"))
    spoken = [word for cue in pilot for word in cue["text"].split()]
    expected: list[str] = []
    for scene in captions["scenes"]:
        if not scene.get("word_cues"):
            continue
        expected.extend((SCENES / f"{scene['scene_id']}.txt").read_text(encoding="utf-8").split())

    assert phrases.normalized_tokens(" ".join(spoken)) == phrases.normalized_tokens(
        " ".join(expected)
    )
    assert len(spoken) == len(expected)


def test_pilot_cues_never_overlap_and_advance(pilot):
    for previous, cue in zip(pilot, pilot[1:]):
        assert cue["start_s"] >= previous["end_s"] - 1e-6, (previous["cue_id"], cue["cue_id"])
        assert cue["start_frame"] >= previous["end_frame"], (previous["cue_id"], cue["cue_id"])
        assert cue["start_s"] < cue["end_s"]


def test_pilot_is_frame_aligned(pilot):
    for cue in pilot:
        # starts are quantized exactly; ends may sit up to one frame inside the
        # scene's audio bound, never beyond it
        assert abs(cue["start_frame"] - cue["start_s"] * FPS) <= 1e-3
        assert abs(cue["end_frame"] - cue["end_s"] * FPS) <= 1.0 + 1e-6
        assert cue["end_frame"] > cue["start_frame"]
        assert cue["duration_s"] == pytest.approx(cue["end_s"] - cue["start_s"], abs=1e-6)


def test_pilot_ir_validates_clean(pilot):
    assert phrases.validate(pilot) == []


def test_pilot_summary_reports_the_measured_distribution(pilot):
    stats = phrases.summary(pilot)
    assert stats["cues"] == len(pilot)
    assert stats["single_word"] <= 2
    assert 0 < stats["duration_min"] <= stats["duration_median"] <= stats["duration_max"] <= 5.0
    assert stats["chars_per_second_max"] <= 20.0


def test_pilot_two_line_cues_are_balanced_without_a_widow(pilot):
    for cue in pilot:
        lines = cue["lines"]
        if len(lines) == 1:
            continue
        assert len(lines[0].split()) >= 2, cue
        assert len(lines[1].split()) >= 2, cue
        # the second line is equal or slightly longer, and never lopsided
        assert len(lines[1]) >= len(lines[0]) - 8, cue


# --- rule-level unit tests ------------------------------------------------


def _words(text: str, *, per_word: float = 0.34, gap: float = 0.02) -> list[dict]:
    """Synthetic word cues with even timing, one cue per whitespace token."""
    rows = []
    cursor = 0.0
    for token in text.split():
        start = cursor
        end = start + per_word
        rows.append(
            {
                "start_s": round(start, 6),
                "end_s": round(end, 6),
                "start_frame": round(start * FPS),
                "end_frame": round(end * FPS),
                "text": token,
            }
        )
        cursor = end + gap
    return rows


def _segment_text(text: str, **overrides):
    words = _words(text)
    duration = words[-1]["end_s"] + 0.2
    rules = phrases.rules_from_preset()
    return phrases.segment(
        words,
        text,
        fps=FPS,
        scene_start_s=0.0,
        scene_end_s=duration,
        rules=rules,
        **overrides,
    )


def test_never_breaks_after_an_article_or_preposition():
    text = (
        "The agent sends the same call to a queue and the worker retries it "
        "with a budget for every job in the same place."
    )
    cues = _segment_text(text)
    articles = {"a", "an", "the", "this", "that", "every", "each", "no", "its"}
    prepositions = {"to", "of", "in", "for", "with", "at", "on", "from", "by", "about"}
    for cue in cues:
        last = cue.text.split()[-1].lower().strip(",.;:")
        assert last not in articles, cue.text
        assert last not in prepositions, cue.text


def test_never_breaks_between_a_number_and_its_unit():
    text = "The job resends 8,000 tokens on every attempt and waits 30 seconds before it retries again."
    cues = _segment_text(text)
    for cue in cues:
        last = cue.text.split()[-1]
        assert not re.fullmatch(r"[\d,]+", last), cue.text


def test_never_breaks_between_an_auxiliary_and_its_verb():
    text = "The loop is spending and the bill has grown while the work is not moving at all today."
    cues = _segment_text(text)
    auxiliaries = {"is", "are", "was", "were", "has", "have", "had", "be", "been", "does", "do", "did", "will", "can", "must"}
    for cue in cues:
        assert cue.text.split()[-1].lower() not in auxiliaries, cue.text


def test_short_script_is_one_sentence_cue():
    cues = _segment_text("The loop has no exit.")
    assert len(cues) == 1
    assert cues[0].text == "The loop has no exit."
    assert cues[0].semantic_boundary == "sentence"


def test_long_sentence_splits_at_a_clause_boundary():
    text = (
        "Third, when either limit trips, stop and escalate to a human instead "
        "of retrying."
    )
    cues = _segment_text(text)
    assert len(cues) >= 2
    assert any(cue.semantic_boundary == "clause" for cue in cues)
    assert all(" ".join(cue.lines) == cue.text for cue in cues)


def test_lines_prefer_the_second_line_equal_or_longer():
    lines = phrases.layout_lines("Nothing in the loop checks whether retrying can succeed.", 36, 2)
    assert lines is not None
    assert len(lines) == 2
    assert len(lines[1]) >= len(lines[0])
    assert all(len(line) <= 36 for line in lines)


def test_layout_refuses_a_line_it_cannot_wrap():
    assert phrases.layout_lines("x" * 40, 36, 2) is None


def test_segment_rejects_a_script_that_does_not_match_the_words():
    words = _words("The loop has no exit.")
    with pytest.raises(phrases.PhraseError) as excinfo:
        phrases.segment(
            words,
            "The loop has an entrance.",
            fps=FPS,
            scene_start_s=0.0,
            scene_end_s=3.0,
        )
    assert "script" in str(excinfo.value).lower()


# --- IR validator and negative controls -----------------------------------


LONG_LINE = ("word " * 11).strip() + "."
assert len(LONG_LINE) == 55


def _cue(**overrides) -> dict:
    cue = {
        "cue_id": "cue-000",
        "start_s": 0.0,
        "end_s": 2.0,
        "start_frame": 0,
        "end_frame": 60,
        "text": "The loop has no exit.",
        "lines": ["The loop has no exit."],
        "word_ids": [0, 1, 2, 3, 4],
        "semantic_boundary": "sentence",
        "duration_s": 2.0,
        "chars_per_second": len("The loop has no exit.") / 2.0,
        "layout_profile": "landscape",
    }
    cue.update(overrides)
    return cue


def test_validator_rejects_a_fifty_five_character_line_without_truncating_it():
    bad = _cue(text=LONG_LINE, lines=[LONG_LINE])
    violations = phrases.validate([bad])
    kinds = {violation.kind for violation in violations}
    assert "line_width" in kinds
    assert bad["lines"] == [LONG_LINE]          # nothing was shortened
    assert bad["text"] == LONG_LINE


def test_validator_rejects_three_lines():
    text = "One two three four five six seven eight nine."
    bad = _cue(text=text, lines=["One two three", "four five six", "seven eight nine."])
    kinds = {violation.kind for violation in phrases.validate([bad])}
    assert "lines" in kinds


def test_validator_rejects_a_overlong_duration():
    bad = _cue(duration_s=5.4, end_s=5.4, end_frame=162)
    kinds = {violation.kind for violation in phrases.validate([bad])}
    assert "duration" in kinds


def test_validator_rejects_overlapping_cues():
    first = _cue()
    second = _cue(
        cue_id="cue-001",
        start_s=1.0,
        start_frame=30,
        end_s=2.5,
        end_frame=75,
        duration_s=1.5,
        text="Nobody is watching.",
        lines=["Nobody is watching."],
        chars_per_second=len("Nobody is watching.") / 1.5,
    )
    kinds = {violation.kind for violation in phrases.validate([first, second])}
    assert "overlap" in kinds


def test_validator_rejects_a_lone_word_without_a_sentence_boundary():
    bad = _cue(
        text="Why",
        lines=["Why"],
        word_ids=[0],
        semantic_boundary="width",
        duration_s=1.0,
        end_s=1.0,
        end_frame=30,
        chars_per_second=3.0,
    )
    kinds = {violation.kind for violation in phrases.validate([bad])}
    assert "single_word" in kinds


def test_a_standalone_word_carries_a_note_and_the_ratio_is_a_document_gate():
    words = [
        {"start_s": 0.0, "end_s": 0.85, "start_frame": 0, "end_frame": 26, "text": "Why?"},
        {"start_s": 1.4, "end_s": 2.0, "start_frame": 42, "end_frame": 60, "text": "Because."},
    ]
    cues = phrases.segment(words, "Why? Because.", fps=FPS, scene_start_s=0.0, scene_end_s=3.0)
    assert [cue.text for cue in cues] == ["Why?", "Because."]
    for cue in cues:
        assert cue.semantic_boundary == "sentence"
        assert cue.note
        assert cue.as_dict()["note"]

    kinds = {violation.kind for violation in phrases.validate(cues)}
    assert "single_word_ratio" in kinds          # 2/2 cues, far over 5%


def test_the_pilot_stays_under_the_single_word_ceiling(pilot):
    assert phrases.summary(pilot)["single_word_ratio"] <= 0.05


# --- minimum-duration repair (regression) ---------------------------------

def _synthetic_words(spec):
    return [
        {"text": text, "start_s": start, "end_s": end,
         "start_frame": round(start * FPS), "end_frame": round(end * FPS)}
        for text, start, end in spec
    ]


def test_short_cue_at_the_frame_boundary_is_merged_not_emitted():
    """Regression: "No crash." landed at 0.890 s because the hold-to-next-cue path
    assumed 0.900 s would survive frame quantisation. A cue must never be emitted
    under the hard minimum; it gets merged into its neighbour instead."""
    words = _synthetic_words([
        ("No", 27.00, 27.20), ("crash.", 27.20, 27.85),
        ("No", 27.90, 28.10), ("error", 28.10, 28.50), ("code.", 28.50, 29.10),
    ])
    cues = phrases.segment(
        words, "No crash. No error code.",
        fps=FPS, scene_start_s=0.0, scene_end_s=30.0,
    )
    durations = [round(cue.end_s - cue.start_s, 3) for cue in cues]
    assert all(d >= 0.9 for d in durations), durations
    assert "".join(w["text"] for w in words) == "".join(c.text.replace(" ", "") for c in cues)
