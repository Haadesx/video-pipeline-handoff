"""Renderer registry.

Renderers are optional engines: importing this module must not import a renderer
(Remotion needs node, FFmpeg needs ffmpeg). ``get`` resolves one by name and
returns its module-level ``renderer`` object when it declares one, else the
module itself — both satisfy ``contracts.Renderer``.
"""

from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any

RENDERERS: tuple[str, ...] = ("hyperframes", "remotion", "ffmpeg")


def get(name: str) -> Any:
    """Lazy-import ``contentfactory.renderers.<name>`` and return its renderer."""
    key = str(name or "").strip().lower()
    if key not in RENDERERS:
        raise ValueError(f"unknown renderer {name!r}; known renderers: {', '.join(RENDERERS)}")
    module: ModuleType = importlib.import_module(f"{__package__}.{key}")
    return getattr(module, "renderer", module)


__all__ = ["RENDERERS", "get"]
