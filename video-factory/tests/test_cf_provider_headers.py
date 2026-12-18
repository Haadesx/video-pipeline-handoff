"""Provider header contract — OpenCode's edge rejects urllib's default UA."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.config import load  # noqa: E402


def test_opencode_provider_sends_cloudflare_safe_headers() -> None:
    config = load()
    entry = config["providers"]["opencode-go"]
    headers = {str(key).lower(): str(value) for key, value in (entry.get("extra_headers") or {}).items()}
    assert headers.get("user-agent", "").startswith("HermesAgent/"), (
        "opencode-go must send an explicit Hermes User-Agent; urllib's default is blocked with HTTP 403/1010"
    )
    assert headers.get("x-opencode-plugin"), "opencode-go requires the opencode plugin header"
    assert headers.get("x-opencode-session"), "opencode-go requires a session header"
