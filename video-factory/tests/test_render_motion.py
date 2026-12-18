"""Beat planning — the boundaries the motion layer resets on."""

from __future__ import annotations

import pytest

from videofactory.render import motion


class Cue:
    def __init__(self, start_s: float, end_s: float) -> None:
        self.start_s = start_s
        self.end_s = end_s


def test_beats_fill_the_scene_exactly():
    cues = [Cue(0, 1.2), Cue(1.2, 2.6), Cue(2.6, 4.0), Cue(4.0, 5.1), Cue(5.1, 7.4)]
    beats = motion.beat_seconds(cues, 0.0, 7.4)
    assert beats[0].start_s == 0.0
    assert beats[-1].end_s == pytest.approx(7.4)
    for previous, current in zip(beats, beats[1:]):
        assert current.start_s == pytest.approx(previous.end_s)


def test_no_boundary_lands_inside_a_cue():
    cues = [Cue(0, 1.0), Cue(1.0, 3.5), Cue(3.5, 4.2), Cue(4.2, 6.0)]
    beats = motion.beat_seconds(cues, 0.0, 6.0)
    starts = {round(b.start_s, 4) for b in beats[1:]}
    assert starts <= {1.0, 3.5, 4.2}, starts


def test_a_short_tail_merges_into_its_predecessor():
    cues = [Cue(0, 2.6), Cue(2.6, 3.0)]
    beats = motion.beat_seconds(cues, 0.0, 3.0)
    assert len(beats) == 1, [b.duration_s for b in beats]
    assert beats[0].duration_s == pytest.approx(3.0)


def test_a_long_hold_is_split():
    cues = [Cue(0, 9.0)]
    beats = motion.beat_seconds(cues, 0.0, 9.0)
    assert len(beats) >= 2
    assert all(b.duration_s <= motion.BEAT_MAX_S + 1e-6 for b in beats)


def test_empty_cues_still_cover_the_scene():
    beats = motion.beat_seconds([], 3.0, 6.5)
    assert len(beats) == 1
    assert (beats[0].start_s, beats[0].end_s) == (3.0, 6.5)
