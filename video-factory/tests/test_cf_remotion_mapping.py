"""Remotion component mapping — the scene spec uses MetricLineChart."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_episode_renders_the_metric_line_chart_component() -> None:
    source = (ROOT / "remotion" / "src" / "Episode.tsx").read_text(encoding="utf-8")
    assert 'case "MetricLineChart"' in source, (
        "the storyboard emits MetricLineChart; Remotion must map it instead of "
        "printing 'unsupported component'"
    )
