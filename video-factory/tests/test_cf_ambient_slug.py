"""Ambient layer — the decorative slug must be optional and the glow clipped."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from videofactory.render import motion  # noqa: E402
from videofactory.render.components import RenderContext  # noqa: E402
from videofactory.render.tokens import Frame  # noqa: E402


def _ctx(width: int = 1080, height: int = 1920):
    return RenderContext(scene_id="scene-01", start_s=0.0, duration_s=5.0, frame=Frame(width=width, height=height))


def test_empty_slug_renders_no_watermark() -> None:
    rendered = motion.ambient_field(_ctx(), total_s=10.0, slug="", scene_number=1, scene_count=2)
    assert "vf-ambient-slug" not in rendered.html


def test_non_empty_slug_still_renders() -> None:
    rendered = motion.ambient_field(_ctx(), total_s=10.0, slug="VIDEO FACTORY", scene_number=1, scene_count=2)
    assert "vf-ambient-slug" in rendered.html


def test_ambient_glow_is_clipped_to_the_frame() -> None:
    rendered = motion.ambient_field(_ctx(), total_s=10.0, slug="", scene_number=1, scene_count=2)
    assert "max-width: 100%" in rendered.css or "max-width:100%" in rendered.css
