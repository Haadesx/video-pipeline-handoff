"""Storyboard token budgets — DeepSeek Flash spends tokens on reasoning first."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.contracts import StageContext  # noqa: E402
from contentfactory.stages import storyboard  # noqa: E402


class FakeLLM:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["schema"]["required"] == ["component"]:
            return {"component": "KineticText"}
        return {"lines": ["Retries are not progress."]}


def test_every_storyboard_call_leaves_room_for_reasoning(tmp_path: Path) -> None:
    (tmp_path / "strategy.json").write_text(
        json.dumps({"topic": "t", "renderer": "hyperframes"}), encoding="utf-8"
    )
    (tmp_path / "script.json").write_text(
        json.dumps(
            {
                "title": "t",
                "hook": "h",
                "beats": [
                    {
                        "id": "beat-01",
                        "narration": "Retries are not progress.",
                        "on_screen": "not progress",
                        "visual": "keyword card",
                    }
                ],
                "claims": [],
            }
        ),
        encoding="utf-8",
    )
    llm = FakeLLM()
    ctx = StageContext(
        episode_dir=tmp_path,
        slug="token-budget-test",
        channel={
            "renderers": {"capabilities": {"hyperframes": ["KineticText"]}},
            "format": {"aspect": "9:16", "fps": 30},
        },
        config={},
        stage="storyboard",
        llm=llm,
    )
    storyboard.run(ctx)
    assert llm.calls, "storyboard made no LLM calls"
    lowest = min(int(call["max_tokens"]) for call in llm.calls)
    assert lowest >= 300, (
        f"storyboard asked for max_tokens={lowest}; DeepSeek Flash can spend that on "
        "reasoning and return empty content (observed with 80)"
    )
