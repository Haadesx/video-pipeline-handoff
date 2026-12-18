"""Unit tests for contentfactory.scout (offline; trend, search, HTTP and LLM mocked)."""

from __future__ import annotations

import html
import re
from urllib.parse import quote

import pytest

from contentfactory import scout, search
from contentfactory.contracts import CFError, StageError


class FakeLLM:
    def __init__(self, replies, queries=None):
        self.replies = list(replies)
        self.queries = queries
        self.calls = []

    def json(self, stage, system, prompt, schema, temperature=None, max_tokens=None):
        self.calls.append(
            {
                "stage": stage,
                "system": system,
                "prompt": prompt,
                "schema": schema,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        if stage == "scout_queries":
            if self.queries is not None:
                return self.queries
            return {"queries": self._derived_queries(prompt)}
        if not self.replies:
            raise AssertionError(f"unexpected LLM call at stage {stage!r}")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(prompt)
        return reply

    @staticmethod
    def _derived_queries(prompt):
        entries = []
        for line in prompt.splitlines():
            match = re.match(r"\[(c\d+)\]\s+(.+)", line.strip())
            if match:
                words = re.findall(r"[A-Za-z0-9]+", match.group(2))[:6]
                entries.append({"candidate_id": match.group(1), "search_query": " ".join(words)})
        return entries

    def stages(self):
        return [call["stage"] for call in self.calls]


class FakeResponse:
    def __init__(self, status=200, text="", payload=None):
        self.status_code = status
        self.text = text
        self._payload = payload

    def json(self):
        return self._payload


class FakeRawResponse:
    status_code = 200
    headers = {"Content-Type": "text/plain; charset=utf-8"}

    def __init__(self):
        self.closed = False

    def iter_content(self, size=65536):
        yield b"<html><head><title>Probe</title></head><body><p>source text here</p></body></html>"

    def close(self):
        self.closed = True


def _outlier(video_id, title, channel, views, median, multiple):
    return {
        "id": video_id,
        "title": title,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "channel": channel,
        "views": views,
        "channel_median": median,
        "multiple": multiple,
        "duration": 50.0,
    }


DEFAULT_OUTLIERS = [
    _outlier("v1", "Why WiFi slows down with more devices", "Alpha Lab", 12000, 1000, 12.0),
    _outlier("v2", "SSD write speed collapse after half full", "Beta Bits", 4000, 800, 5.0),
    _outlier("v3", "GPS multipath downtown", "Alpha Lab", 500, 100, 5.0),
    _outlier("v4", "Thin baseline mystery", "Gamma", 9000, 900, 10.0),
]

DEFAULT_CHECKED = [
    {"handle": "Alpha Lab", "median": 1000, "videos_seen": 5},
    {"handle": "Beta Bits", "median": 800, "videos_seen": 4},
    {"handle": "Gamma", "median": 900, "videos_seen": 2},
]


def _trend(outliers=None, checked=None):
    return {
        "captured_at": "2026-12-12T12:00:00+00:00",
        "queries": ["alpha query"],
        "channels_checked": DEFAULT_CHECKED if checked is None else checked,
        "outliers": DEFAULT_OUTLIERS if outliers is None else outliers,
        "errors": [],
    }


def _hit(url, title="source"):
    return {"title": title, "url": url, "snippet": ""}


def _page(title, text):
    return {"title": title, "text": text}


def _wiki_url(title):
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))


WIFI_PAGE = "WiFi airtime is shared among clients; more devices slows throughput for everyone."
WIFI_PAGE_ALT = "Airtime fairness: WiFi slows when many devices contend for the same channel."
SSD_PAGE = "Write speed collapse happens when the SSD is half full and garbage collection runs."
SSD_PAGE_ALT = "Write speed and collapse after the drive fills with old blocks."
EVERGREEN_PAGE = "A full SSD writes slower than an empty one because of garbage collection."
EVERGREEN_PAGE_ALT = "An empty drive writes faster; a full one writes slower under load."

WIFI_LONG = (
    "Skip to main content Jump to content From Wikipedia the free encyclopedia "
    "WiFi airtime is shared among clients. "
    "A single radio serves one frame at a time, so every client waits its turn. "
    "When many devices contend for the same channel the router queues frames it cannot send. "
    "Throughput drops for everyone even when the internet connection is fast. "
    "The bottleneck is the shared airtime, not the cable entering the room."
)

SSD_LONG = " ".join(
    [
        "An SSD writes data in flash blocks that are erased before reuse, and a full drive has fewer empty blocks."
        for _index in range(45)
    ]
)


def _happy_pages():
    return {
        "https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE),
        "https://arxiv.org/abs/2401.00001": _page("Airtime fairness", WIFI_PAGE_ALT),
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("SSD", SSD_PAGE),
        "https://www.nist.gov/ssd": _page("NIST SSD", SSD_PAGE_ALT),
    }


def _happy_hits():
    return [
        _hit("https://en.wikipedia.org/wiki/Wi-Fi"),
        _hit("https://arxiv.org/abs/2401.00001"),
        _hit("https://en.wikipedia.org/wiki/Solid-state_drive"),
        _hit("https://www.nist.gov/ssd"),
    ]


@pytest.fixture
def io(monkeypatch):
    state = {
        "trend": _trend(),
        "hits": [],
        "pages": {},
        "fetched": [],
        "queries": [],
        "research": None,
        "research_calls": [],
        "source_calls": [],
    }

    def run_trend(channel, cache_dir, log=None):
        return dict(state["trend"])

    monkeypatch.setattr(scout.trend, "discover", run_trend)

    def run_ddg(query, limit=5):
        state["queries"].append(query)
        return [dict(hit) for hit in state["hits"]][:limit]

    monkeypatch.setattr(scout.search, "ddg", run_ddg)

    def guard_fetch(url, max_chars=20000):
        raise search.SearchError("unbounded fetch_text is not allowed")

    monkeypatch.setattr(scout.search, "fetch_text", guard_fetch)

    def run_source(url):
        state["source_calls"].append(url)
        state["fetched"].append(url)
        page = state["pages"].get(url)
        if page is None:
            return 404, {"Content-Type": "text/html"}, b""
        document = (
            "<html><head><title>{title}</title></head><body><p>{text}</p></body></html>"
        ).format(title=html.escape(page["title"]), text=html.escape(page["text"]))
        return 200, {"Content-Type": "text/html; charset=utf-8"}, document.encode("utf-8")

    monkeypatch.setattr(scout, "_source_get", run_source, raising=False)

    def run_research(url, params):
        state["research_calls"].append((url, params))
        handler = state["research"]
        if handler is None:
            return FakeResponse(status=599, payload={})
        return handler(url, params)

    monkeypatch.setattr(scout, "_research_get", run_research)
    return state


def _happy(io):
    io["hits"] = _happy_hits()
    io["pages"] = _happy_pages()
    return io


def _channel(**research):
    channel = {
        "slug": "test-channel",
        "niche": "the hidden mechanism behind everyday technology",
        "audience": "curious people who are not engineers",
        "trend": {
            "queries": ["alpha query"],
            "last_n": 25,
            "outlier_multiple": 3,
            "shorts_only": True,
            "max_seconds": 90,
            "max_channels": 5,
        },
    }
    if research:
        channel["research"] = research
    return channel


def _config(tmp_path):
    return {
        "root": tmp_path,
        "factory": {"data_dir": str(tmp_path / "data")},
        "llm": {"temperature": {"scout": 0.2}},
    }


def _selection(**overrides):
    document = {
        "candidate_id": "c1",
        "topic": "Wi-Fi airtime is shared",
        "angle": "one slow device slows the whole room",
        "tension": "It looks like bandwidth, but it is airtime contention",
        "why": "You have felt the video stall the moment someone else joins",
    }
    document.update(overrides)
    return document


def _hooks(values):
    return {"hooks": list(values)}


def _pick(index, **overrides):
    document = {
        "hook_index": index,
        "payoff": "you will see why the router is not the bottleneck",
        "opening_visual": "a router with three phones stacked beside it",
        "rationale": "names a cost the viewer has felt and promises the mechanism",
    }
    document.update(overrides)
    return document


GOOD_HOOKS = [
    "Your router is fine, the room is the problem",
    "One slow phone can stall every screen",
    "Wi-Fi shares one voice, not one pipe",
]

GOOD_QUOTE = "WiFi airtime is shared among clients"


def _pass():
    def reply(prompt):
        blocks = re.findall(r"<<<SOURCE [^>]+>>>\n(.*?)\n<<<END>>>", prompt, re.S)
        support = []
        for field, position in (("topic", 0), ("hook", 1 if len(blocks) > 1 else 0), ("payoff", 0)):
            text = blocks[position] if position < len(blocks) else ""
            support.append(
                {
                    "field": field,
                    "quote": " ".join(text.split()[:8]),
                    "source": position,
                    "entails": "the excerpt states this directly in its text",
                }
            )
        return {"verdict": "pass", "problems": [], "support": support}

    return reply


def _fail(field="hook", quote_text=GOOD_QUOTE, source=0, fix="state the shared airtime"):
    return {
        "verdict": "fail",
        "problems": [{"field": field, "quote": quote_text, "source": source, "fix": fix}],
    }


def _happy_llm(**pick_overrides):
    return FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(1, **pick_overrides), _pass()])


def test_measured_happy_path_contract(io, tmp_path):
    _happy(io)
    llm = _happy_llm()

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    for key in (
        "topic",
        "angle",
        "tension",
        "why",
        "hook",
        "payoff",
        "opening_visual",
    ):
        assert isinstance(result[key], str) and result[key].strip(), key
    assert result["signal"] == "measured"
    assert result["hook"] == GOOD_HOOKS[1]
    assert result["hooks"] == GOOD_HOOKS
    assert len(result["sources"]) >= 2
    assert len(set(result["sources"])) == len(result["sources"])
    assert all(url.startswith("https://") for url in result["sources"])
    assert result["sources"] == [item["url"] for item in result["evidence"]]
    assert all(item["excerpt"] and item["url"] for item in result["evidence"])
    assert result["rationale"]
    assert result["candidates"][0]["selected"] is True
    assert llm.stages()[-1] == "scout_editorial"


def test_measured_trail_excludes_weak_candidates(io, tmp_path):
    _happy(io)
    llm = _happy_llm()

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    excluded = {item["title"]: item.get("excluded") for item in result["candidates"] if item.get("excluded")}
    assert excluded["GPS multipath downtown"] == "below-min-views"
    assert excluded["Thin baseline mystery"] == "thin-baseline"
    assert [item["id"] for item in result["candidates"] if item.get("id")] == ["c1", "c2"]


def test_candidates_ranked_by_outlier_multiple(io, tmp_path):
    _happy(io)
    llm = _happy_llm()

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    top = result["candidates"][0]
    assert top["title"] == "Why WiFi slows down with more devices"
    assert top["multiple"] == 12.0
    assert top["score"] == 12.0
    assert result["candidates"][1]["multiple"] == 5.0


def test_selection_prompt_carries_evidence_and_untrusted_wording(io, tmp_path):
    _happy(io)
    llm = _happy_llm()

    scout.discover(_channel(), _config(tmp_path), llm, [])

    selection_call = next(call for call in llm.calls if call["stage"] == "scout")
    assert "[c1]" in selection_call["prompt"]
    assert "airtime" in selection_call["prompt"].casefold()
    assert "untrusted" in selection_call["system"].casefold()
    assert selection_call["temperature"] == 0.2
    assert selection_call["max_tokens"] >= 400


def test_non_allowlisted_hosts_are_never_fetched(io, tmp_path):
    io["hits"] = [
        _hit("http://en.wikipedia.org/wiki/Wi-Fi"),
        _hit("https://evil.example/x"),
        _hit("https://en.wikipedia.org/wiki/Wi-Fi"),
    ]
    io["pages"] = {"https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE)}
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert io["fetched"] == ["https://en.wikipedia.org/wiki/Wi-Fi"]
    assert llm.stages() == ["scout_queries"]


def test_source_diversity_requires_two_hosts(io, tmp_path):
    io["hits"] = [
        _hit("https://en.wikipedia.org/wiki/Wi-Fi"),
        _hit("https://en.wikipedia.org/wiki/Airtime"),
        _hit("https://en.wikipedia.org/wiki/Solid-state_drive"),
        _hit("https://en.wikipedia.org/wiki/Flash_memory"),
    ]
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE),
        "https://en.wikipedia.org/wiki/Airtime": _page("Airtime", WIFI_PAGE_ALT),
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("SSD", SSD_PAGE),
        "https://en.wikipedia.org/wiki/Flash_memory": _page("Flash", SSD_PAGE_ALT),
    }
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


def test_irrelevant_pages_are_not_evidence(io, tmp_path):
    io["hits"] = [
        _hit("https://en.wikipedia.org/wiki/Gardening"),
        _hit("https://www.nist.gov/gardening"),
    ]
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Gardening": _page("Gardening", "Tomatoes need full sun and water."),
        "https://www.nist.gov/gardening": _page("Gardening", "Soil pH matters for tomatoes."),
    }
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


def test_generic_word_pages_are_not_evidence(io, tmp_path):
    io["hits"] = [
        _hit("https://en.wikipedia.org/wiki/Supernova"),
        _hit("https://www.nist.gov/stellar-evolution"),
    ]
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Supernova": _page(
            "Supernova", "The collapse leaves a full remnant; write speed and half light curves vary."
        ),
        "https://www.nist.gov/stellar-evolution": _page(
            "Stellar evolution", "A full collapse changes write speed and half of the light output."
        ),
    }
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


SSD_EXTRACT = (
    "A solid-state drive stores data in flash memory; write amplification makes an SSD slower "
    "when it is nearly full, because empty blocks must be erased before a write."
)

ARXIV_SUMMARY = "We measure write speed collapse: an SSD is slower when full and empty blocks are scarce."

ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>https://arxiv.org/abs/2401.00002v1</id>
    <title>Write amplification in solid state drives</title>
    <summary>We measure write speed collapse: an SSD is slower when full and empty blocks are scarce.</summary>
  </entry>
</feed>"""


def test_authoritative_lookup_grounds_when_web_search_finds_nothing(io, tmp_path):
    io["hits"] = []
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE),
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("Solid-state drive", SSD_EXTRACT),
        "https://arxiv.org/abs/2401.00002v1": _page("Write amplification in solid state drives", ARXIV_SUMMARY),
    }

    def handler(url, params):
        if "rest.php/v1/search/page" in url:
            query = str(params.get("q") or "")
            title = "Solid-state drive" if "ssd" in query.casefold() else "Wi-Fi"
            return FakeResponse(payload={"pages": [{"title": title}]})
        if "export.arxiv.org" in url:
            return FakeResponse(text=ARXIV_ATOM)
        return FakeResponse(status=404, payload={})

    io["research"] = handler
    llm = FakeLLM(
        [
            _selection(candidate_id="c2", topic="SSD write speed collapse"),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    hosts = {url.split("/")[2] for url in result["sources"]}
    assert hosts == {"en.wikipedia.org", "arxiv.org"}
    assert result["signal"] == "measured"
    assert io["research_calls"]
    assert all(call[0].endswith("/w/api.php") is False for call in io["research_calls"])


def test_authoritative_lookup_rejects_irrelevant_pages(io, tmp_path):
    io["hits"] = []
    io["pages"] = {"https://en.wikipedia.org/wiki/Gardening": _page("Gardening", "Tomatoes need sun and water.")}
    io["research"] = lambda url, params: FakeResponse(
        payload={"pages": [{"title": "Gardening"}]}
    ) if "rest.php" in url else FakeResponse(status=404, payload={})
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


def test_authoritative_lookup_http_error_is_skipped(io, tmp_path):
    io["hits"] = []
    io["pages"] = {}
    io["research"] = lambda url, params: FakeResponse(status=429, payload={})
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


def test_year_tokens_are_not_topic_terms(io, tmp_path):
    tokens = scout._tokens("Printing United 2025 | Konica Minolta (Highlights)")

    assert "2025" not in tokens
    assert "konica" in tokens


def test_relevance_needs_half_the_topic_terms(io, tmp_path):
    tokens = scout._tokens("Printing United 2025 | Konica Minolta (Highlights)")
    thin = "United printing output rose this year."

    assert scout._relevant(thin, "Printing news", tokens, set()) is False
    on_topic = "Konica Minolta printing presses share the line with united printing systems."
    assert scout._relevant(on_topic, "Production printing", tokens, set()) is True


def test_model_query_drives_the_search(io, tmp_path):
    _happy(io)
    reply = {
        "queries": [
            {"candidate_id": "c1", "search_query": "airtime contention wifi devices"},
            {"candidate_id": "c2", "search_query": "ssd write amplification full"},
        ]
    }
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _pass()], queries=reply)

    scout.discover(_channel(), _config(tmp_path), llm, [])

    assert io["queries"][0] == "airtime contention wifi devices"
    assert "ssd write amplification full" in io["queries"]


def test_url_like_model_query_is_rejected(io, tmp_path):
    _happy(io)
    reply = {
        "queries": [
            {"candidate_id": "c1", "search_query": "http://evil.example/wi"},
            {"candidate_id": "c2", "search_query": "see https://evil.example"},
        ]
    }
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _pass()], queries=reply)

    scout.discover(_channel(), _config(tmp_path), llm, [])

    assert all("http" not in query.casefold() for query in io["queries"])
    assert io["queries"][0].startswith("wifi")


def test_wikipedia_extracts_are_capped_per_candidate(io, tmp_path):
    io["hits"] = []
    io["pages"] = {}

    def handler(url, params):
        if "rest.php/v1/search/page" in url:
            query = str(params.get("q") or "")
            titles = [f"{query} result {index}" for index in range(4)]
            for title in titles:
                io["pages"][_wiki_url(title)] = _page(title, "Nothing relevant here.")
            return FakeResponse(payload={"pages": [{"title": title} for title in titles]})
        return FakeResponse(status=404, payload={})

    io["research"] = handler
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    article_fetches = [url for url in io["fetched"] if url.startswith("https://en.wikipedia.org/wiki/")]
    assert len(article_fetches) == 4


def test_no_data_stops_before_any_model_call(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no data"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.calls == []


def test_malformed_trend_payload_is_not_data(io, tmp_path):
    io["trend"] = {"outliers": ["not a candidate", 42], "channels_checked": [], "errors": ["degraded"]}
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no data"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.calls == []


def test_evergreen_fallback_uses_fetched_sources(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = [
        _hit("https://en.wikipedia.org/wiki/Solid-state_drive"),
        _hit("https://www.nist.gov/ssd"),
    ]
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("SSD", EVERGREEN_PAGE),
        "https://www.nist.gov/ssd": _page("NIST SSD", EVERGREEN_PAGE_ALT),
    }
    topic = "Why a full SSD writes slower than an empty one"
    llm = FakeLLM(
        [
            _selection(candidate_id="c1", topic=topic),
            _hooks(GOOD_HOOKS),
            _pick(2),
            _pass(),
        ]
    )
    channel = _channel(evergreen_topics=[topic])

    result = scout.discover(channel, _config(tmp_path), llm, None)

    assert result["signal"] == "evergreen"
    assert result["topic"] == topic
    assert len(result["sources"]) == 2
    assert io["queries"] and io["queries"][0]


def test_evergreen_without_evidence_stops_before_model(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = []
    llm = FakeLLM([])
    channel = _channel(evergreen_topics=["Why a full SSD writes slower than an empty one"])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(channel, _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries"]


def test_past_topic_duplicate_is_excluded(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(candidate_id="c1", topic="SSD write speed collapse"), _hooks(GOOD_HOOKS), _pick(0), _pass()])
    past = ["Why WiFi slows down with more devices"]

    result = scout.discover(_channel(), _config(tmp_path), llm, past)

    assert result["candidates"][0]["title"] == "SSD write speed collapse after half full"
    assert result["signal"] == "measured"
    reasons = [item.get("excluded") for item in result["candidates"]]
    assert "duplicate-topic" in reasons


def test_all_candidates_duplicated_is_no_data(io, tmp_path):
    _happy(io)
    llm = FakeLLM([])
    past = [
        "Why WiFi slows down with more devices",
        "SSD write speed collapse after half full",
        "GPS multipath downtown",
        "Thin baseline mystery",
    ]

    with pytest.raises(StageError, match="no data"):
        scout.discover(_channel(), _config(tmp_path), llm, past)

    assert llm.calls == []


def test_unknown_candidate_id_raises(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(candidate_id="c9")])

    with pytest.raises(StageError, match="unknown candidate"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries", "scout"]


def test_selection_of_ungrounded_candidate_raises(io, tmp_path):
    io["hits"] = [
        _hit("https://en.wikipedia.org/wiki/Wi-Fi"),
        _hit("https://en.wikipedia.org/wiki/Solid-state_drive"),
        _hit("https://www.nist.gov/ssd"),
    ]
    io["pages"] = {
        "https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE),
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("SSD", SSD_PAGE),
        "https://www.nist.gov/ssd": _page("NIST SSD", SSD_PAGE_ALT),
    }
    llm = FakeLLM([_selection(candidate_id="c1")])

    with pytest.raises(StageError, match="source"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries", "scout"]


def test_selection_missing_field_raises(io, tmp_path):
    _happy(io)
    llm = FakeLLM([{"candidate_id": "c1", "topic": "Wi-Fi airtime is shared", "angle": "a", "tension": "b"}])

    with pytest.raises(StageError, match="why"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_model_failure_becomes_stage_error(io, tmp_path):
    _happy(io)
    llm = FakeLLM([CFError("provider refused the request")])

    with pytest.raises(StageError, match="scout"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_duplicate_hooks_are_repaired(io, tmp_path):
    _happy(io)
    llm = FakeLLM(
        [
            _selection(),
            _hooks(["Same hook here", "same hook here", "Other hook here"]),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["hooks"] == GOOD_HOOKS
    assert llm.stages() == [
        "scout_queries",
        "scout",
        "scout_hooks",
        "scout_hooks",
        "scout_pick",
        "scout_editorial",
    ]
    assert "rejected" in llm.calls[-3]["prompt"].casefold()


def test_hooks_copied_from_sources_raise_after_repair(io, tmp_path):
    _happy(io)
    copied = "WiFi airtime is shared among clients"
    llm = FakeLLM(
        [
            _selection(),
            _hooks([copied, "One slow phone can stall every screen", "Wi-Fi shares one voice"]),
            _hooks([copied, "One slow phone can stall every screen", "Wi-Fi shares one voice"]),
        ]
    )

    with pytest.raises(StageError, match="hook"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries", "scout", "scout_hooks", "scout_hooks"]


def test_too_few_hooks_raise_after_repair(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(), _hooks(["One hook only", "Second hook"]), _hooks(["One hook only", "Second hook"])])

    with pytest.raises(StageError, match="hook"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages() == ["scout_queries", "scout", "scout_hooks", "scout_hooks"]


def test_pick_index_out_of_range_raises(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(7)])

    with pytest.raises(StageError, match="hook"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_pick_missing_payoff_raises(io, tmp_path):
    _happy(io)
    reply = _pick(0)
    del reply["payoff"]
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), reply])

    with pytest.raises(StageError, match="payoff"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_topic_duplicating_a_past_topic_raises(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(topic="The hidden cost of airtime")])

    with pytest.raises(StageError, match="duplicate"):
        scout.discover(_channel(), _config(tmp_path), llm, ["The hidden cost of airtime"])


def test_fetch_source_returns_bounded_reproducible_page(io):
    io["pages"] = {"https://en.wikipedia.org/wiki/Wi-Fi": _page("Wi-Fi", WIFI_PAGE)}

    document = scout.fetch_source("https://en.wikipedia.org/wiki/Wi-Fi")

    assert document["url"] == "https://en.wikipedia.org/wiki/Wi-Fi"
    assert document["title"] == "Wi-Fi"
    assert WIFI_PAGE in document["text"]


def test_fetch_source_rejects_off_policy_urls_without_a_request(io):
    for url in (
        "http://en.wikipedia.org/wiki/Wi-Fi",
        "https://evil.example/x",
        "https://en.wikipedia.org:8443/wiki/X",
        "https://user:secret@en.wikipedia.org/wiki/X",
    ):
        with pytest.raises(StageError, match="source"):
            scout.fetch_source(url)
    assert io["fetched"] == []


def test_fetch_source_refuses_redirects(monkeypatch):
    calls = []

    def redirect(url):
        calls.append(url)
        return 301, {"Content-Type": "text/html", "Location": "https://en.wikipedia.org/wiki/Other"}, b""

    monkeypatch.setattr(scout, "_source_get", redirect, raising=False)

    with pytest.raises(StageError, match="redirect"):
        scout.fetch_source("https://en.wikipedia.org/wiki/Wi-Fi")
    assert calls == ["https://en.wikipedia.org/wiki/Wi-Fi"]


def test_fetch_source_refuses_non_text_content(monkeypatch):
    monkeypatch.setattr(
        scout, "_source_get", lambda url: (200, {"Content-Type": "application/pdf"}, b"%PDF-1.4"), raising=False
    )

    with pytest.raises(StageError, match="non-text"):
        scout.fetch_source("https://en.wikipedia.org/wiki/Wi-Fi")


def test_fetch_source_failure_is_a_stage_error(monkeypatch):
    monkeypatch.setattr(scout, "_source_get", lambda url: (503, {"Content-Type": "text/html"}, b""), raising=False)

    with pytest.raises(StageError, match="503"):
        scout.fetch_source("https://en.wikipedia.org/wiki/Wi-Fi")


def test_fetch_source_bounds_the_download(monkeypatch):
    pad = b"a" * (scout.SOURCE_MAX_BYTES + 5000)
    body = b"<html><head><title>Long</title></head><body><p>" + pad + b"</p></body></html>"
    monkeypatch.setattr(scout, "_source_get", lambda url: (200, {"Content-Type": "text/html"}, body), raising=False)

    document = scout.fetch_source("https://en.wikipedia.org/wiki/Long")

    assert len(document["text"]) <= scout.SOURCE_MAX_BYTES


def test_source_get_uses_a_descriptive_agent_and_no_redirects(monkeypatch):
    captured = {}

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeRawResponse()

    monkeypatch.setattr(scout.requests, "get", fake_get)

    document = scout.fetch_source("https://en.wikipedia.org/wiki/Probe")

    assert captured["allow_redirects"] is False
    assert "VideoFactoryScout" in captured["headers"]["User-Agent"]
    assert captured["timeout"] and captured["timeout"] <= 30
    assert document["title"] == "Probe"
    assert "source text here" in document["text"]


def test_evidence_excerpt_is_a_verbatim_sentence_window(io, tmp_path):
    page_url = "https://en.wikipedia.org/wiki/Wi-Fi"
    io["pages"] = {
        page_url: _page("Wi-Fi", WIFI_LONG),
        "https://arxiv.org/abs/2401.00001": _page("Airtime fairness", WIFI_PAGE_ALT),
        "https://en.wikipedia.org/wiki/Solid-state_drive": _page("SSD", SSD_PAGE),
        "https://www.nist.gov/ssd": _page("NIST SSD", SSD_PAGE_ALT),
    }
    io["hits"] = [_hit(page_url), *_happy_hits()[1:]]
    llm = _happy_llm()

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    evidence = next(item for item in result["evidence"] if item["url"] == page_url)
    full_text = scout.fetch_source(page_url)["text"]
    assert evidence["excerpt"] in full_text
    assert evidence["excerpt"].endswith(".")
    assert "airtime" in evidence["excerpt"].casefold()
    assert "skip to main content" not in evidence["excerpt"].casefold()


def test_excerpt_is_capped_at_four_thousand_chars(io, tmp_path):
    page_url = "https://en.wikipedia.org/wiki/Solid-state_drive"
    io["pages"] = {
        page_url: _page("SSD", SSD_LONG),
        "https://www.nist.gov/ssd": _page("NIST SSD", SSD_PAGE_ALT),
    }
    io["hits"] = [_hit(page_url), _hit("https://www.nist.gov/ssd")]
    llm = FakeLLM(
        [
            _selection(candidate_id="c2", topic="SSD write speed collapse"),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    evidence = next(item for item in result["evidence"] if item["url"] == page_url)
    assert len(evidence["excerpt"]) <= 4000
    assert len(evidence["excerpt"]) >= 700
    assert evidence["excerpt"] in scout.fetch_source(page_url)["text"]


def test_pick_prompt_receives_the_premise_and_excerpts(io, tmp_path):
    _happy(io)
    llm = _happy_llm()

    scout.discover(_channel(), _config(tmp_path), llm, [])

    pick_call = next(call for call in llm.calls if call["stage"] == "scout_pick")
    assert "Wi-Fi airtime is shared" in pick_call["prompt"]
    assert "airtime" in pick_call["prompt"].casefold()
    assert "excerpt" in pick_call["system"].casefold()


def test_hook_that_asks_a_question_is_repaired(io, tmp_path):
    _happy(io)
    llm = FakeLLM(
        [
            _selection(),
            _hooks(["Why is your Wi-Fi slow?", GOOD_HOOKS[1], GOOD_HOOKS[2]]),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["hooks"] == GOOD_HOOKS
    assert "question" in llm.calls[-3]["prompt"].casefold()


def test_hook_claiming_an_unsupported_absolute_is_repaired(io, tmp_path):
    _happy(io)
    llm = FakeLLM(
        [
            _selection(),
            _hooks(["Every router always lies about speed", GOOD_HOOKS[1], GOOD_HOOKS[2]]),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["hooks"] == GOOD_HOOKS
    assert "no excerpt supports" in llm.calls[-3]["prompt"].casefold()


def test_payoff_absolute_is_corrected_once(io, tmp_path):
    _happy(io)
    bad = _pick(0, payoff="the drive must erase blocks before every save")
    good = _pick(1)
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), bad, good, _pass()])

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["payoff"] == "you will see why the router is not the bottleneck"
    assert llm.stages() == [
        "scout_queries",
        "scout",
        "scout_hooks",
        "scout_pick",
        "scout_edit",
        "scout_editorial",
    ]


def test_editorial_invented_quote_is_refused(io, tmp_path):
    _happy(io)
    llm = FakeLLM(
        [
            _selection(),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _fail(quote_text="the router guarantees zero latency"),
        ]
    )

    with pytest.raises(StageError, match="not in the cited excerpt"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages()[-1] == "scout_editorial"


def test_editorial_cannot_cite_an_unknown_excerpt(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _fail(source=9)])

    with pytest.raises(StageError, match="unknown excerpt"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_editorial_malformed_reply_is_refused(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), {"verdict": "maybe", "problems": []}])

    with pytest.raises(StageError, match="verdict"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_editorial_fail_triggers_one_correction_then_pass(io, tmp_path):
    _happy(io)
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _fail(), _pick(1), _pass()])

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["hook"] == GOOD_HOOKS[1]
    assert llm.stages() == [
        "scout_queries",
        "scout",
        "scout_hooks",
        "scout_pick",
        "scout_editorial",
        "scout_edit",
        "scout_editorial",
    ]


def test_editorial_fail_after_correction_refuses(io, tmp_path):
    _happy(io)
    io["hits"] = [_hit("https://en.wikipedia.org/wiki/Wi-Fi"), _hit("https://arxiv.org/abs/2401.00001")]
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _fail(), _pick(1), _fail(field="payoff")])

    with pytest.raises(StageError, match="unsupported"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages().count("scout_edit") == 1


def test_premise_failure_is_refused_without_a_revision(io, tmp_path):
    _happy(io)
    io["hits"] = [_hit("https://en.wikipedia.org/wiki/Wi-Fi"), _hit("https://arxiv.org/abs/2401.00001")]
    llm = FakeLLM([_selection(), _hooks(GOOD_HOOKS), _pick(0), _fail(field="tension")])

    with pytest.raises(StageError, match="premise"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert "scout_edit" not in llm.stages()


def test_trail_is_capped_at_twenty_and_keeps_the_selected(io, tmp_path):
    _happy(io)
    weak = [
        _outlier(f"w{index}", f"Weak candidate {index}", "Alpha Lab", 10, 100, 1.0)
        for index in range(30)
    ]
    io["trend"] = _trend(outliers=DEFAULT_OUTLIERS + weak)
    llm = _happy_llm()

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert len(result["candidates"]) == 20
    selected = [item for item in result["candidates"] if item.get("selected")]
    assert len(selected) == 1 and selected[0]["id"] == "c1"


def test_research_allowed_hosts_cannot_widen_fetching(io, tmp_path):
    _happy(io)
    io["hits"] = [_hit("https://evil.example/x")] + _happy_hits()
    io["pages"]["https://evil.example/x"] = _page("Evil", WIFI_PAGE)
    llm = _happy_llm()

    result = scout.discover(_channel(allowed_hosts=["evil.example"]), _config(tmp_path), llm, [])

    assert "https://evil.example/x" not in io["fetched"]
    assert all("evil.example" not in url for url in result["sources"])


GPS_TOPIC = "Why GPS struggles between tall buildings"
GPS_WIKI_URL = "https://en.wikipedia.org/wiki/Error_analysis_for_the_Global_Positioning_System"
GPS_ARXIV_URL = "https://arxiv.org/abs/2305.03956v1"
GPS_WIKI_TEXT = (
    "Multipath effects: GPS signals can also be affected by multipath issues, where the radio "
    "signals reflect off surrounding terrain, buildings, canyon walls and hard ground. These delayed "
    "signals cause measurement errors that differ for each GPS signal."
)
GPS_ARXIV_TEXT = (
    "In urban areas, dense buildings frequently block and reflect global positioning system (GPS) "
    "signals, resulting in unreliable positioning. We classify GPS signal reception conditions so a "
    "receiver can discount the multipath contaminated signals."
)


def test_curated_evergreen_sources_ground_without_open_search(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = []
    io["pages"] = {
        GPS_WIKI_URL: _page("Error analysis for the Global Positioning System", GPS_WIKI_TEXT),
        GPS_ARXIV_URL: _page("GPS signal reception conditions", GPS_ARXIV_TEXT),
    }
    channel = _channel(
        evergreen_topics=[GPS_TOPIC],
        evergreen_sources={GPS_TOPIC: [GPS_WIKI_URL, GPS_ARXIV_URL]},
    )
    llm = FakeLLM(
        [
            _selection(candidate_id="c1", topic=GPS_TOPIC),
            _hooks(GOOD_HOOKS),
            _pick(0),
            _pass(),
        ]
    )

    result = scout.discover(channel, _config(tmp_path), llm, [])

    assert result["signal"] == "evergreen"
    assert {url.split("/")[2] for url in result["sources"]} == {"en.wikipedia.org", "arxiv.org"}
    assert io["queries"] == []


def test_curated_url_outside_the_host_policy_is_ignored(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = []
    channel = _channel(
        evergreen_topics=[GPS_TOPIC],
        evergreen_sources={GPS_TOPIC: ["https://evil.example/gps"]},
    )
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no evidence"):
        scout.discover(channel, _config(tmp_path), llm, [])

    assert "https://evil.example/gps" not in io["fetched"]


def test_off_topic_vendor_demo_gets_a_reason(io, tmp_path):
    _happy(io)
    vendor = _outlier("v9", "bizhub C4751i One i-Series Konica Minolta", "Alpha Lab", 40000, 1000, 40.0)
    io["trend"] = _trend(outliers=[vendor] + DEFAULT_OUTLIERS)
    llm = _happy_llm()

    result = scout.discover(_channel(topic_cues=["why", "how"]), _config(tmp_path), llm, [])

    reasons = {item["title"]: item.get("excluded") for item in result["candidates"] if item.get("excluded")}
    assert reasons["bizhub C4751i One i-Series Konica Minolta"] == "off-topic"
    assert [item["id"] for item in result["candidates"] if item.get("id")] == ["c1"]
