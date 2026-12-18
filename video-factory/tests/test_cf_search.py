"""Unit tests for contentfactory.search (HTTP mocked, HTML fixtures on disk)."""

from __future__ import annotations

from pathlib import Path

import pytest

from contentfactory import search

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cf"


@pytest.fixture(autouse=True)
def _no_live_firecrawl(monkeypatch):
    """These tests exercise the HTML fallbacks; keep the network out of them."""
    monkeypatch.setattr(search, "firecrawl", lambda query, limit=5: [])


def _html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeResponse:
    def __init__(self, text="", status_code=200, url="https://example.test/", headers=None):
        self.text = text
        self.status_code = status_code
        self.url = url
        self.headers = headers if headers is not None else {"Content-Type": "text/html; charset=utf-8"}


def test_ddg_parses_results_and_decodes_redirects(monkeypatch):
    response = FakeResponse(_html("ddg.html"), url=search.DDG_URL)
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    results = search.ddg("wifi airtime", limit=5)

    assert len(results) == 2  # the duplicate target is dropped
    assert results[0]["url"] == "https://example.com/wifi-airtime?ref=ddg"
    assert results[0]["title"] == "Wi-Fi airtime is the real bottleneck"
    assert "shared medium" in results[0]["snippet"]
    assert results[1]["url"] == "https://example.org/airtime-explained"
    assert "contention windows" in results[1]["snippet"]


def test_ddg_respects_limit(monkeypatch):
    response = FakeResponse(_html("ddg.html"), url=search.DDG_URL)
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    assert len(search.ddg("wifi airtime", limit=1)) == 1
    assert len(search.ddg("wifi airtime", limit=0)) == 0


def test_ddg_falls_back_to_bing_on_403(monkeypatch):
    def fake_get(url, params=None, timeout=20):
        if url == search.DDG_URL:
            return FakeResponse("blocked", status_code=403)
        assert url == search.BING_URL
        return FakeResponse(_html("bing.html"), url=search.BING_URL)

    monkeypatch.setattr(search, "_http_get", fake_get)

    results = search.ddg("wifi airtime", limit=5)

    assert len(results) == 2
    assert results[0]["url"] == "https://example.net/bing-wifi-airtime"
    assert results[0]["title"] == "Wi-Fi airtime, measured properly"
    assert "latency" in results[0]["snippet"]


def test_ddg_falls_back_to_bing_on_zero_results(monkeypatch):
    calls: list[str] = []

    def fake_get(url, params=None, timeout=20):
        calls.append(url)
        if url == search.DDG_URL:
            return FakeResponse("<html><body>No results found.</body></html>", url=search.DDG_URL)
        return FakeResponse(_html("bing.html"), url=search.BING_URL)

    monkeypatch.setattr(search, "_http_get", fake_get)

    results = search.ddg("wifi airtime", limit=5)

    assert calls == [search.DDG_URL, search.BING_URL]
    assert len(results) == 2


def test_bing_redirect_urls_are_decoded(monkeypatch):
    def fake_get(url, params=None, timeout=20):
        if url == search.DDG_URL:
            return FakeResponse("<html><body>No results found.</body></html>", url=search.DDG_URL)
        return FakeResponse(_html("bing_redirect.html"), url=search.BING_URL)

    monkeypatch.setattr(search, "_http_get", fake_get)

    results = search.ddg("wifi airtime", limit=5)

    assert len(results) == 1
    assert results[0]["url"] == "https://example.net/bing-wifi-airtime"


def test_ddg_returns_empty_when_both_engines_fail(monkeypatch):
    def fake_get(url, params=None, timeout=20):
        if url == search.DDG_URL:
            return FakeResponse("blocked", status_code=403)
        return FakeResponse("unavailable", status_code=503)

    monkeypatch.setattr(search, "_http_get", fake_get)

    assert search.ddg("wifi airtime", limit=5) == []


def test_ddg_returns_empty_on_network_errors(monkeypatch):
    def fake_get(url, params=None, timeout=20):
        raise search.requests.RequestException("offline")

    monkeypatch.setattr(search, "_http_get", fake_get)

    assert search.ddg("wifi airtime", limit=5) == []


def test_fetch_text_strips_boilerplate_and_collapses_whitespace(monkeypatch):
    response = FakeResponse(_html("article.html"), url="https://example.com/article")
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    page = search.fetch_text("https://example.com/article")

    assert page["url"] == "https://example.com/article"
    assert page["title"] == "Wi-Fi airtime explained"
    assert "shared medium" in page["text"]
    assert "Contention window" in page["text"]
    assert "should-not-appear" not in page["text"]
    assert "Site header" not in page["text"]
    assert "Home | About" not in page["text"]
    assert "Related posts" not in page["text"]
    assert "Footer" not in page["text"]
    assert "\n" not in page["text"]
    assert "  " not in page["text"]


def test_fetch_text_truncates_to_max_chars(monkeypatch):
    response = FakeResponse(_html("article.html"), url="https://example.com/article")
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    page = search.fetch_text("https://example.com/article", max_chars=40)

    assert len(page["text"]) == 40
    assert page["text"].startswith("Wi-Fi airtime explained")


def test_fetch_text_rejects_non_text_content(monkeypatch):
    response = FakeResponse(
        "%PDF-1.7", url="https://example.com/paper.pdf", headers={"Content-Type": "application/pdf"}
    )
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    with pytest.raises(search.SearchError, match="non-text"):
        search.fetch_text("https://example.com/paper.pdf")


def test_fetch_text_rejects_http_errors(monkeypatch):
    response = FakeResponse("gone", status_code=404, url="https://example.com/missing")
    monkeypatch.setattr(search, "_http_get", lambda *args, **kwargs: response)

    with pytest.raises(search.SearchError, match="404"):
        search.fetch_text("https://example.com/missing")


def test_evidence_for_fetches_top_results(monkeypatch):
    seen: dict[str, object] = {}

    def fake_ddg(query, limit=5):
        seen["query"] = query
        seen["limit"] = limit
        return [
            {"title": "One", "url": "https://example.com/one", "snippet": "s1"},
            {"title": "Two", "url": "https://example.com/two", "snippet": "s2"},
            {"title": "Three", "url": "https://example.com/three", "snippet": "s3"},
        ]

    def fake_fetch(url, max_chars=20000):
        return {"url": url, "title": f"Page {url[-3:]}", "text": f"Body for {url}"}

    monkeypatch.setattr(search, "ddg", fake_ddg)
    monkeypatch.setattr(search, "fetch_text", fake_fetch)

    evidence = search.evidence_for("a claim", limit=2)

    assert seen == {"query": "a claim", "limit": 2}
    assert [item["url"] for item in evidence] == ["https://example.com/one", "https://example.com/two"]
    assert evidence[0]["text"] == "Body for https://example.com/one"
    assert evidence[0]["snippet"] == "s1"


def test_evidence_for_skips_unfetchable_results(monkeypatch):
    monkeypatch.setattr(
        search,
        "ddg",
        lambda query, limit=5: [
            {"title": "Bad", "url": "https://example.com/bad", "snippet": ""},
            {"title": "Good", "url": "https://example.com/good", "snippet": ""},
        ],
    )

    def fake_fetch(url, max_chars=20000):
        if url.endswith("/bad"):
            raise search.SearchError("timeout")
        return {"url": url, "title": "Good page", "text": "usable evidence"}

    monkeypatch.setattr(search, "fetch_text", fake_fetch)

    evidence = search.evidence_for("a claim", limit=2)

    assert len(evidence) == 1
    assert evidence[0]["url"] == "https://example.com/good"
    assert evidence[0]["text"] == "usable evidence"


def test_evidence_for_dedupes_redirect_targets(monkeypatch):
    monkeypatch.setattr(
        search,
        "ddg",
        lambda query, limit=5: [
            {"title": "One", "url": "https://example.com/a", "snippet": ""},
            {"title": "Two", "url": "https://example.com/b", "snippet": ""},
        ],
    )
    monkeypatch.setattr(
        search,
        "fetch_text",
        lambda url, max_chars=20000: {"url": "https://example.com/final", "title": "F", "text": "same"},
    )

    evidence = search.evidence_for("a claim", limit=2)

    assert len(evidence) == 1
    assert evidence[0]["url"] == "https://example.com/final"
