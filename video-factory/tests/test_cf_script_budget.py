"""Script revision token budget — a rewrite plus reasoning must fit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.contracts import StageContext  # noqa: E402
from contentfactory.stages import script  # noqa: E402

BEATS = [
    {
        "id": f"beat-{index:02d}",
        "narration": "This is a deliberately plain sentence with enough words to fill the beat and keep the arithmetic honest for the test.",
        "on_screen": "plain sentence",
        "visual": "keyword card",
        "seconds_estimate": 8,
    }
    for index in range(1, 6)
]


class FakeLLM:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "title": "A title",
            "hook": "A contradiction.",
            "beats": BEATS,
            "claims": [{"id": "claim-01", "text": "A checkable claim.", "kind": "mechanism"}],
        }


def test_script_revision_leaves_room_for_reasoning_and_json(tmp_path: Path) -> None:
    (tmp_path / "strategy.json").write_text(
        json.dumps({"topic": "t", "renderer": "hyperframes"}), encoding="utf-8"
    )
    (tmp_path / "script.json").write_text(
        json.dumps(
            {
                "title": "A title",
                "hook": "A contradiction.",
                "beats": BEATS,
                "claims": [{"id": "claim-01", "text": "A checkable claim.", "kind": "mechanism"}],
                "revision": 1,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "factcheck.feedback.json").write_text(
        json.dumps({"round": 1, "flags": ["claim-01:contradicted"]}), encoding="utf-8"
    )
    llm = FakeLLM()
    ctx = StageContext(
        episode_dir=tmp_path,
        slug="script-budget-test",
        channel={
            "format": {"min_seconds": 32, "max_seconds": 58, "words_per_second": 2.7},
            "script": {"beats_min": 4, "beats_max": 7},
        },
        config={},
        stage="script",
        llm=llm,
    )
    script.run(ctx)
    assert llm.calls, "script made no LLM call"
    assert "exactly 5 beats" in llm.calls[0]["prompt"], (
        "a revision prompt must pin the beat count; the model added a seventh beat"
    )
    lowest = min(int(call["max_tokens"]) for call in llm.calls)
    assert lowest >= 2500, (
        f"script asked for max_tokens={lowest}; a revision plus DeepSeek reasoning "
        "truncated the JSON at 1600"
    )
