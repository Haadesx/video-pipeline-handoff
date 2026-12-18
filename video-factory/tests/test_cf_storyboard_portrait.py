"""Portrait storyboards — a five-node flow diagram cannot fit 1080 px."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.stages.storyboard import _portrait_error  # noqa: E402


def test_five_node_flow_is_rejected_for_portrait() -> None:
    props = {"nodes": [{"id": str(i), "label": "x"} for i in range(5)], "edges": []}
    error = _portrait_error(props, "9:16", "FlowDiagram")
    assert error and "3 nodes" in error


def test_three_node_flow_is_allowed_for_portrait() -> None:
    props = {"nodes": [{"id": str(i), "label": "x"} for i in range(3)], "edges": []}
    assert _portrait_error(props, "9:16", "FlowDiagram") is None


def test_landscape_is_not_constrained() -> None:
    props = {"nodes": [{"id": str(i), "label": "x"} for i in range(5)], "edges": []}
    assert _portrait_error(props, "16:9", "FlowDiagram") is None
