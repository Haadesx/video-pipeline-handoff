"""Checks for the shot plan (editorial layer).

Locks the properties that make a plan usable by the renderer: it tiles the scene exactly,
cuts only on cue edges, never emits a shot too short to read, and cannot express a camera
move big enough to push content out of frame.
"""
import pytest

from videofactory import shotplan
from videofactory.shotplan import Framing, build_plan, coverage_errors


def cue(start, end):
    return {"start_s": start, "end_s": end}


def test_plan_tiles_the_scene_with_no_gap_or_overlap():
    cues = [cue(18.0, 20.0), cue(20.0, 22.5), cue(22.5, 25.0), cue(25.0, 27.5)]
    shots = build_plan(cues, 17.9, 28.0)
    assert coverage_errors(shots, 17.9, 28.0) == []
    assert shots[0].start_s == 17.9
    assert shots[-1].end_s == 28.0


def test_cuts_land_only_on_cue_edges():
    cues = [cue(18.0, 20.0), cue(20.0, 22.5), cue(22.5, 25.0)]
    shots = build_plan(cues, 17.9, 26.0)
    edges = {s.start_s for s in shots} | {s.end_s for s in shots}
    for edge in edges:
        assert edge in {17.9, 18.0, 20.0, 22.5, 25.0, 26.0}, f"{edge} is not a cue edge"


def test_a_short_tail_merges_instead_of_flashing():
    # 27.9 -> 28.0 is a 0.1 s tail; it must not become its own shot
    cues = [cue(18.0, 20.0), cue(20.0, 22.5), cue(22.5, 25.0), cue(25.0, 27.9)]
    shots = build_plan(cues, 17.9, 28.0)
    assert all(shot.duration_s >= shotplan.MIN_SHOT_S for shot in shots)
    assert coverage_errors(shots, 17.9, 28.0) == []


def test_negative_control_a_short_shot_is_reported():
    bad = [shotplan.Shot(0, 0.0, 1.0, "too short", Framing(), Framing())]
    errors = coverage_errors(bad, 0.0, 1.0)
    assert any("too short" in e or "<" in e for e in errors)


def test_camera_moves_are_bounded():
    Framing(scale=1.04, x_pct=2.0, y_pct=-2.0).validate()
    with pytest.raises(ValueError):
        Framing(scale=1.5).validate()          # would crop the frame
    with pytest.raises(ValueError):
        Framing(x_pct=12.0).validate()         # would push text off the safe box


def test_plan_is_json_serialisable_and_purposes_survive():
    cues = [cue(0.0, 2.0), cue(2.0, 4.0)]
    shots = build_plan(cues, 0.0, 4.5, purposes=["name the cost", "show the loop"])
    payload = shotplan.to_json(shots)
    assert '"purpose": "name the cost"' in payload
    assert '"end_s": 4.5' in payload
