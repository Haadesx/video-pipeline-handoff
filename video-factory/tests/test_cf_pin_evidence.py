"""Discovery pin evidence: positive support for the locked choices, paraphrased history, one fallback."""

from __future__ import annotations

import html
import json
import re
import types

import pytest

from contentfactory import pilot, scout
from contentfactory.contracts import StageError

WIFI = "https://en.wikipedia.org/wiki/Wi-Fi"
AIRTIME = "https://arxiv.org/abs/2401.00001"
SSD = "https://en.wikipedia.org/wiki/Solid-state_drive"
NIST_SSD = "https://www.nist.gov/ssd"
NIST = "https://www.nist.gov/wifi-airtime"

WIFI_TEXT = "WiFi airtime is shared among clients; more devices slows throughput for everyone."
WIFI_ALT_TEXT = "Airtime fairness: WiFi slows when many devices contend for the same channel."
SSD_TEXT = "Write speed collapse happens when the SSD is half full and garbage collection runs."
SSD_ALT_TEXT = "Write speed and collapse after the drive fills with old blocks."
FULL_SSD_TEXT = "A full SSD writes slower than an empty one because garbage collection moves valid data first."
FULL_SSD_ALT_TEXT = "A full SSD writes slower once empty blocks run out and cleanup moves valid data."
GPS_TEXT = "GPS position fixes bounce off tall buildings so a city canyon delays every fix."
GPS_ALT_TEXT = "GPS errors grow when tall buildings reflect signals before they reach the receiver."

WIFI_QUOTE = "WiFi airtime is shared among clients"
WIFI_ALT_QUOTE = "WiFi slows when many devices contend"
SSD_QUOTE = "Write speed collapse happens when the SSD is half full"
SSD_ALT_QUOTE = "Write speed and collapse after the drive fills"

WIFI_HOOKS = [
    "One shared resource decides who waits",
    "The queue you cannot see sets the pace",
    "A hidden hand moves your data first",
]

SELECTION_TOPIC = "Wi-Fi airtime is shared"


def _selection(candidate_id="c1", topic=SELECTION_TOPIC):
    return {
        "candidate_id": candidate_id,
        "topic": topic,
        "angle": "one slow device slows the whole room",
        "tension": "It looks like bandwidth, but it is airtime contention",
        "why": "You have felt the video stall the moment someone else joins",
    }


def _pick(index=1, **overrides):
    document = {
        "hook_index": index,
        "payoff": "the hidden queue decides the real speed",
        "opening_visual": "a router with three phones stacked beside it",
        "rationale": "names a cost the viewer has felt and promises the mechanism",
    }
    document.update(overrides)
    return document


def _support_entry(field, quote_text, source, entails="the excerpt states this directly in the text"):
    return {"field": field, "quote": quote_text, "source": source, "entails": entails}


def _support(items):
    return {"verdict": "pass", "problems": [], "support": list(items)}


def _fail(field="hook", quote_text=WIFI_QUOTE, source=0, fix="state the shared airtime"):
    return {
        "verdict": "fail",
        "problems": [{"field": field, "quote": quote_text, "source": source, "fix": fix}],
    }


WIFI_SUPPORT = [
    _support_entry("topic", WIFI_QUOTE, 0, "the excerpt says airtime is shared among clients"),
    _support_entry("hook", WIFI_ALT_QUOTE, 1, "the excerpt says contention slows the shared channel"),
    _support_entry("payoff", "more devices slows throughput for everyone", 0, "the excerpt names the shared limit"),
]

SSD_SUPPORT = [
    _support_entry("topic", SSD_QUOTE, 0, "the excerpt says a half full drive collapses"),
    _support_entry("hook", SSD_ALT_QUOTE, 1, "the excerpt says a filled drive collapses"),
    _support_entry("payoff", SSD_QUOTE, 0, "the excerpt answers with the half full mechanism"),
]


def _prompt_pass(prompt):
    blocks = re.findall(r"<<<SOURCE [^>]+>>>\n(.*?)\n<<<END>>>", prompt, re.S)
    entries = []
    for field, position in (("topic", 0), ("hook", 1 if len(blocks) > 1 else 0), ("payoff", 0)):
        text = blocks[position] if position < len(blocks) else ""
        entries.append(
            _support_entry(field, " ".join(text.split()[:8]), position, "the excerpt states this directly in the text")
        )
    return {"verdict": "pass", "problems": [], "support": entries}


class FakeLLM:
    def __init__(self, replies, queries=None):
        self.replies = list(replies)
        self.queries = queries
        self.calls = []

    def json(self, stage, system, prompt, schema, temperature=None, max_tokens=None):
        self.calls.append({"stage": stage, "system": system, "prompt": prompt, "schema": schema})
        if stage == "scout_queries":
            if self.queries is not None:
                return self.queries
            return {"queries": self._derived(prompt)}
        if not self.replies:
            raise AssertionError(f"unexpected LLM call at stage {stage!r}")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(prompt)
        return reply

    @staticmethod
    def _derived(prompt):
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


OUTLIERS = [
    {
        "id": "v1",
        "title": "Why WiFi slows down with more devices",
        "url": "https://www.youtube.com/watch?v=v1",
        "channel": "Alpha Lab",
        "views": 12000,
        "channel_median": 1000,
        "multiple": 12.0,
        "duration": 50.0,
    },
    {
        "id": "v2",
        "title": "SSD write speed collapse after half full",
        "url": "https://www.youtube.com/watch?v=v2",
        "channel": "Beta Bits",
        "views": 4000,
        "channel_median": 800,
        "multiple": 5.0,
        "duration": 50.0,
    },
]

CHECKED = [
    {"handle": "Alpha Lab", "median": 1000, "videos_seen": 5},
    {"handle": "Beta Bits", "median": 800, "videos_seen": 4},
]


def _trend(outliers=None, checked=None):
    return {
        "captured_at": "2026-12-12T12:00:00+00:00",
        "queries": [],
        "channels_checked": CHECKED if checked is None else checked,
        "outliers": OUTLIERS if outliers is None else outliers,
        "errors": [],
    }


def _hit(url, title="source"):
    return {"title": title, "url": url, "snippet": ""}


def _page(title, text):
    return {"title": title, "text": text}


@pytest.fixture
def io(monkeypatch):
    state = {
        "trend": _trend(),
        "hits": [_hit(WIFI), _hit(AIRTIME), _hit(SSD), _hit(NIST_SSD)],
        "pages": {
            WIFI: _page("Wi-Fi", WIFI_TEXT),
            AIRTIME: _page("Airtime fairness", WIFI_ALT_TEXT),
            SSD: _page("SSD", SSD_TEXT),
            NIST_SSD: _page("NIST SSD", SSD_ALT_TEXT),
        },
        "fetched": [],
        "research_calls": [],
    }

    monkeypatch.setattr(scout.trend, "discover", lambda channel, cache_dir, log=None: dict(state["trend"]))
    monkeypatch.setattr(scout.search, "ddg", lambda query, limit=5: [dict(hit) for hit in state["hits"]][:limit])

    def run_source(url):
        state["fetched"].append(url)
        page = state["pages"].get(url)
        if page is None:
            return 404, {"Content-Type": "text/html"}, b""
        document = (
            "<html><head><title>{title}</title></head><body><p>{text}</p></body></html>"
        ).format(title=html.escape(page["title"]), text=html.escape(page["text"]))
        return 200, {"Content-Type": "text/html; charset=utf-8"}, document.encode("utf-8")

    monkeypatch.setattr(scout, "_source_get", run_source, raising=False)
    monkeypatch.setattr(scout, "_research_get", lambda url, params: FakeResponse(status=599, payload={}))
    return state


def _channel(**research):
    channel = {
        "slug": "test-channel",
        "niche": "the hidden mechanism behind everyday technology",
        "audience": "curious people who are not engineers",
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


def _single_grounded_wifi(io):
    io["hits"] = [_hit(WIFI), _hit(AIRTIME)]


def test_pass_without_support_is_refused(io, tmp_path):
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), {"verdict": "pass", "problems": []}])

    with pytest.raises(StageError, match="support|quoted source"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_pass_missing_the_payoff_support_is_refused(io, tmp_path):
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support(WIFI_SUPPORT[:2])])

    with pytest.raises(StageError, match="payoff"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_support_quote_that_is_not_in_the_cited_excerpt_is_refused(io, tmp_path):
    invented = _support_entry(
        "topic",
        "the router guarantees zero latency for every single device",
        0,
        "the excerpt promises a guarantee",
    )
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support([invented] + WIFI_SUPPORT[1:])])

    with pytest.raises(StageError, match="not in the cited excerpt"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_support_quote_cited_under_the_wrong_source_is_refused(io, tmp_path):
    swapped = _support_entry(
        "hook",
        WIFI_ALT_QUOTE,
        0,
        "the excerpt says contention slows the shared channel",
    )
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support([WIFI_SUPPORT[0], swapped, WIFI_SUPPORT[2]])])

    with pytest.raises(StageError, match="not in the cited excerpt"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_support_entry_without_an_entailment_statement_is_refused(io, tmp_path):
    bare = {"field": "topic", "quote": WIFI_QUOTE, "source": 0}
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support([bare] + WIFI_SUPPORT[1:])])

    with pytest.raises(StageError, match="state what the quote establishes"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_support_quote_must_be_nontrivial(io, tmp_path):
    thin = _support_entry("topic", "WiFi airtime", 0, "the excerpt says airtime is shared among clients")
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support([thin] + WIFI_SUPPORT[1:])])

    with pytest.raises(StageError, match="too short"):
        scout.discover(_channel(), _config(tmp_path), llm, [])


def test_valid_support_for_every_pinned_choice_passes(io, tmp_path):
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _support(WIFI_SUPPORT)])

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["hook"] == WIFI_HOOKS[0]
    assert result["payoff"] == "the hidden queue decides the real speed"
    assert llm.stages()[-1] == "scout_editorial"


def test_unsupported_premise_falls_back_to_one_grounded_alternate(io, tmp_path):
    llm = FakeLLM(
        [
            _selection(candidate_id="c1", topic="Wi-Fi airtime is shared"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _fail(field="tension"),
            _selection(candidate_id="c2", topic="SSD write speed collapse"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _support(SSD_SUPPORT),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])

    assert result["topic"] == "SSD write speed collapse"
    assert result["sources"] == [SSD, NIST_SSD]
    failed = next(item for item in result["candidates"] if item["title"] == "Why WiFi slows down with more devices")
    assert failed["excluded"] == "editorial-unsupported"
    assert "premise" in failed["reason"]
    chosen = [item for item in result["candidates"] if item.get("selected")]
    assert len(chosen) == 1 and chosen[0]["title"] == "SSD write speed collapse after half full"
    selection_calls = [call for call in llm.calls if call["stage"] == "scout"]
    assert len(selection_calls) == 2
    assert "[c1]" in selection_calls[0]["prompt"]
    assert "[c2]" in selection_calls[1]["prompt"] and "[c1]" not in selection_calls[1]["prompt"]


def test_fallback_that_also_fails_is_refused(io, tmp_path):
    llm = FakeLLM(
        [
            _selection(candidate_id="c1", topic="Wi-Fi airtime is shared"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _fail(field="tension"),
            _selection(candidate_id="c2", topic="SSD write speed collapse"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _fail(field="tension", quote_text=SSD_QUOTE),
        ]
    )

    with pytest.raises(StageError, match="premise") as excinfo:
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert "fallback candidate 'SSD write speed collapse after half full' also failed" in str(excinfo.value)
    assert llm.stages().count("scout_editorial") == 2
    assert llm.replies == []


def test_fallback_needs_a_second_grounded_candidate(io, tmp_path):
    _single_grounded_wifi(io)
    llm = FakeLLM([_selection(), {"hooks": WIFI_HOOKS}, _pick(0), _fail(field="tension")])

    with pytest.raises(StageError, match="premise"):
        scout.discover(_channel(), _config(tmp_path), llm, [])

    assert llm.stages().count("scout") == 1


def test_history_topic_blocks_the_original_title(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = [_hit(SSD), _hit(NIST_SSD)]
    io["pages"] = {SSD: _page("Solid-state drive", FULL_SSD_TEXT), NIST_SSD: _page("NIST SSD", FULL_SSD_ALT_TEXT)}
    channel = _channel(evergreen_topics=["Why a full SSD writes slower than an empty one"])
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no data"):
        scout.discover(channel, _config(tmp_path), llm, ["Why SSDs slow down as they fill up"])

    assert llm.calls == []


def test_history_selected_title_blocks_a_new_paraphrase(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = [_hit(SSD), _hit(NIST_SSD)]
    io["pages"] = {SSD: _page("Solid-state drive", FULL_SSD_TEXT), NIST_SSD: _page("NIST SSD", FULL_SSD_ALT_TEXT)}
    channel = _channel(evergreen_topics=["Why an SSD slows down once it is full"])
    llm = FakeLLM([])

    with pytest.raises(StageError, match="no data"):
        scout.discover(channel, _config(tmp_path), llm, ["Why a full SSD writes slower than an empty one"])

    assert llm.calls == []


def test_history_does_not_block_a_different_story(io, tmp_path):
    io["trend"] = _trend(outliers=[], checked=[])
    io["hits"] = [_hit(SSD), _hit(NIST_SSD)]
    io["pages"] = {SSD: _page("Error analysis", GPS_TEXT), NIST_SSD: _page("GPS reception", GPS_ALT_TEXT)}
    topic = "Why GPS struggles between tall buildings"
    channel = _channel(evergreen_topics=[topic])
    llm = FakeLLM([_selection(candidate_id="c1", topic=topic), {"hooks": WIFI_HOOKS}, _pick(0), _prompt_pass])

    result = scout.discover(channel, _config(tmp_path), llm, ["Why SSDs slow down as they fill up"])

    assert result["topic"] == topic


def test_fallback_result_is_accepted_by_the_pilot_validator(io, tmp_path):
    llm = FakeLLM(
        [
            _selection(candidate_id="c1", topic="Wi-Fi airtime is shared"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _fail(field="tension"),
            _selection(candidate_id="c2", topic="SSD write speed collapse"),
            {"hooks": WIFI_HOOKS},
            _pick(0),
            _support(SSD_SUPPORT),
        ]
    )

    result = scout.discover(_channel(), _config(tmp_path), llm, [])
    validated = pilot.validate_research(result)

    assert validated["topic"] == "SSD write speed collapse"
    assert validated["sources"] == [SSD, NIST_SSD]
    assert [item["title"] for item in validated["candidates"] if item.get("selected")] == [
        "SSD write speed collapse after half full"
    ]


def _research_document(topic):
    return {
        "topic": topic,
        "angle": "one shared queue sets the pace",
        "tension": "It looks like capacity, but it is a hidden queue",
        "why": "Everyone has felt this slowdown without seeing the queue",
        "hook": "One shared resource decides who waits",
        "payoff": "the hidden queue decides the real speed",
        "opening_visual": "a router with three phones stacked beside it",
        "hooks": list(WIFI_HOOKS),
        "sources": [WIFI, NIST],
        "evidence": [
            {"url": WIFI, "title": "Wi-Fi", "excerpt": WIFI_TEXT},
            {"url": NIST, "title": "Wi-Fi airtime", "excerpt": WIFI_ALT_TEXT},
        ],
        "signal": "evergreen",
        "candidates": [
            {
                "id": "c1",
                "title": topic,
                "signal": "evergreen",
                "score": 0.0,
                "views": None,
                "multiple": None,
                "evidence": 2,
                "source_hosts": ["en.wikipedia.org", "www.nist.gov"],
                "selected": True,
            }
        ],
    }


def _pilot_discover(tmp_path, episode, monkeypatch):
    seen = {}

    def capture(channel, config, llm, past):
        seen["past"] = list(past)
        return _research_document("A fresh Wi-Fi story")

    module = types.SimpleNamespace(discover=capture, _safe_url=scout._safe_url, ALLOWED_HOSTS=scout.ALLOWED_HOSTS)
    monkeypatch.setattr(pilot.importlib, "import_module", lambda name: module)
    state = types.SimpleNamespace(list_episodes=lambda channel: [episode])
    pilot._discover({}, {"slug": "tech-explainers"}, state, "tech-explainers", None)
    return seen["past"]


def test_pilot_history_uses_the_selected_title_and_not_alternatives(tmp_path, monkeypatch):
    directory = tmp_path / "episodes" / "old"
    directory.mkdir(parents=True)
    record = _research_document("Why a full SSD writes slower than an empty one")
    record["candidates"].insert(
        0,
        {
            "id": "c0",
            "title": "Why GPS struggles between tall buildings",
            "signal": "evergreen",
            "score": 0.0,
            "views": None,
            "multiple": None,
            "evidence": 2,
            "source_hosts": ["en.wikipedia.org", "www.nist.gov"],
            "selected": False,
        },
    )
    (directory / "research.json").write_text(json.dumps(record), encoding="utf-8")
    episode = {"slug": "old", "topic": "Why SSDs slow down as they fill up", "episode_dir": str(directory)}

    past = _pilot_discover(tmp_path, episode, monkeypatch)

    assert "Why SSDs slow down as they fill up" in past
    assert "Why a full SSD writes slower than an empty one" in past
    assert "Why GPS struggles between tall buildings" not in past


def test_pilot_history_skips_an_ambiguous_selection_record(tmp_path, monkeypatch):
    directory = tmp_path / "episodes" / "old"
    directory.mkdir(parents=True)
    record = _research_document("Why a full SSD writes slower than an empty one")
    record["candidates"][0]["selected"] = True
    record["candidates"].append(dict(record["candidates"][0], id="c2", title="Why GPS struggles between tall buildings"))
    (directory / "research.json").write_text(json.dumps(record), encoding="utf-8")
    episode = {"slug": "old", "topic": "Why SSDs slow down as they fill up", "episode_dir": str(directory)}

    past = _pilot_discover(tmp_path, episode, monkeypatch)

    assert past == ["Why SSDs slow down as they fill up"]
