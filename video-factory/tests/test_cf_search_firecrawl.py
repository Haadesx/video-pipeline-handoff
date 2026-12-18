"""Search backend — Firecrawl keyless search is the only backend that works here."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory import search  # noqa: E402


class _Response:
    status_code = 200

    def json(self):
        return {
            "success": True,
            "data": {
                "web": [
                    {
                        "url": "https://www.cisco.com/atf",
                        "title": "Air Time Fairness",
                        "description": "Slower clients must not monopolize airtime.",
                    }
                ]
            },
        }


def test_firecrawl_parses_web_results(monkeypatch) -> None:
    monkeypatch.setattr(search.requests, "post", lambda *args, **kwargs: _Response())
    results = search.firecrawl("airtime fairness", limit=3)
    assert results == [
        {
            "title": "Air Time Fairness",
            "url": "https://www.cisco.com/atf",
            "snippet": "Slower clients must not monopolize airtime.",
        }
    ]


def test_ddg_prefers_firecrawl_and_does_not_fall_back(monkeypatch) -> None:
    monkeypatch.setattr(
        search,
        "firecrawl",
        lambda query, limit=5: [{"title": "x", "url": "https://x.example", "snippet": "s"}],
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("HTML search must not run when Firecrawl returned results")

    monkeypatch.setattr(search, "_http_get", forbidden)
    assert search.ddg("q", limit=1)[0]["url"] == "https://x.example"
