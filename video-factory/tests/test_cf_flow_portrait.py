"""Portrait flow diagrams — node labels wrap, edge labels do not collide."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from videofactory.render.components import RenderContext, flow_diagram  # noqa: E402
from videofactory.render.tokens import Frame  # noqa: E402


def _ctx():
    return RenderContext(scene_id="scene-01", start_s=0.0, duration_s=5.0, frame=Frame(width=1080, height=1920))


def test_portrait_flow_labels_shrink_and_wrap() -> None:
    props = {
        "nodes": [
            {"id": "neighbours", "label": "A dozen neighbours"},
            {"id": "router", "label": "Your router"},
            {"id": "channel", "label": "One shared channel"},
        ],
        "edges": [
            {"from": "neighbours", "to": "router", "label": "wait"},
            {"from": "router", "to": "channel", "label": "send"},
        ],
    }
    rendered = flow_diagram(props, _ctx())
    assert "font-size: 28px" in rendered.html
    assert "height: 190.00px" in rendered.html
    assert "overflow-wrap" in rendered.css


def test_long_edge_labels_clear_near_edge_labels() -> None:
    props = {
        "nodes": [{"id": "a", "label": "One"}, {"id": "b", "label": "Two"}, {"id": "c", "label": "Three"}],
        "edges": [
            {"from": "a", "to": "b", "label": "adds frames"},
            {"from": "a", "to": "c", "label": "buys position"},
        ],
    }
    rendered = flow_diagram(props, _ctx())
    ys = [float(value) for value in re.findall(r'vf-flow-edge-label[^>]*? y="([0-9.]+)"', rendered.html)]
    assert len(ys) == 2
    assert abs(ys[0] - ys[1]) >= 40, f"edge labels collide: y={ys}"
