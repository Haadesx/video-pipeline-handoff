"""Caption layout profile — a vertical Short must not use the landscape safe box."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from videofactory.audio import captions  # noqa: E402
from contentfactory.stages import captions as caption_stage  # noqa: E402

PILOT = ROOT / "episodes" / "retry-loop-pilot"


def _pilot_inputs():
    timings = json.loads((PILOT / "build" / "timings.json").read_text(encoding="utf-8"))
    asr = {
        scene["scene_id"]: json.loads(
            (PILOT / "artifacts" / "asr" / f"{scene['scene_id']}.json").read_text(encoding="utf-8")
        )
        for scene in timings["scenes"]
    }
    return timings, asr


def test_stage_selects_portrait_for_a_vertical_scene_spec() -> None:
    assert caption_stage._caption_profile({"aspect": "9:16"}) == "portrait"
    assert caption_stage._caption_profile({"aspect": "16:9"}) == "landscape"
    assert caption_stage._caption_profile({}) == "landscape"


def test_portrait_profile_uses_portrait_rules() -> None:
    timings, asr = _pilot_inputs()
    document = captions.build_captions(timings, asr, profile="portrait")
    assert document["layout_profile"] == "portrait"
    for scene in document["scenes"]:
        for cue in scene["cues"]:
            assert cue["layout_profile"] == "portrait"
            assert all(len(line) <= 23 for line in cue["lines"]), cue["lines"]


def test_phrase_failure_falls_back_instead_of_aborting(monkeypatch) -> None:
    timings, asr = _pilot_inputs()

    def fail(*args, **kwargs):
        raise captions.phrases.PhraseError("portrait rules produced a 0.167s cue")

    monkeypatch.setattr(captions.phrases, "segment", fail)
    document = captions.build_captions(timings, asr, profile="portrait")
    assert document["layout_profile"] == "portrait"
    assert all(scene["segmentation"] == "fallback" for scene in document["scenes"])
