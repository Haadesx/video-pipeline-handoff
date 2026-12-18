"""Pinned-hook script rewrites and spoken-claim fact checking for the pilot."""

from __future__ import annotations

import json
import sys
import types

import pytest

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import factcheck
from contentfactory.stages import script

HOOK = "Your Wi-Fi is slow because it is being polite."
PAYOFF = "Airtime is the real currency, not signal bars."
OPENING = "a router holding a queue of devices"
EVIDENCE = [
    {
        "url": "https://example.com/wifi",
        "title": "Wi-Fi airtime",
        "text": "Airtime is shared among all clients on the same channel.",
        "snippet": "Airtime is shared among all clients.",
    }
]
PILOT_SOURCES = ["https://en.wikipedia.org/wiki/Wi-Fi", "https://www.nist.gov/wifi-airtime"]
PILOT_RESEARCH = {
    "topic": "Why your Wi-Fi slows down when nobody is using it",
    "sources": PILOT_SOURCES,
    "evidence": [
        {"url": PILOT_SOURCES[0], "excerpt": "Airtime is shared among all clients on the same channel."},
        {"url": PILOT_SOURCES[1], "excerpt": "Legacy clients consume more airtime per frame than newer devices."},
    ],
}
PILOT_PAGES = {
    PILOT_SOURCES[0]: {
        "url": PILOT_SOURCES[0],
        "title": "Wi-Fi",
        "text": "Airtime is shared among all clients on the same channel. Later sections cover history.",
    },
    PILOT_SOURCES[1]: {
        "url": PILOT_SOURCES[1],
        "title": "Wi-Fi airtime",
        "text": "Legacy clients consume more airtime per frame than newer devices on any network.",
    },
}


def install_pilot_fetch(monkeypatch):
    module = types.ModuleType("contentfactory.scout")
    module.ALLOWED_HOSTS = ()
    module._safe_url = lambda url, hosts: url

    def fetch_source(url):
        page = PILOT_PAGES.get(url)
        if page is None:
            raise StageError(f"fetch refused: {url}")
        return dict(page)

    module.fetch_source = fetch_source
    monkeypatch.setitem(sys.modules, "contentfactory.scout", module)
    return module


def padded(text: str, total: int = 20) -> str:
    words = text.split()
    assert len(words) <= total
    return text + " " + " ".join(["queue"] * (total - len(words)))


def beat(narration: str, index: int, visual: str = "terminal") -> dict:
    return {
        "id": f"beat-{index:02d}",
        "narration": narration,
        "on_screen": "",
        "visual": visual,
        "seconds_estimate": 7.0,
    }


def pinned_beats(hook: str = HOOK, payoff: str = PAYOFF, opening: str = OPENING) -> list[dict]:
    return [
        beat(padded(hook), 1, opening),
        beat(padded("The router divides airtime rather than distance."), 2),
        beat(padded("Legacy devices consume more airtime for the same frame."), 3),
        beat(padded("Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions."), 4),
        beat(padded(f"One slow client can spend everyone else's turns. {payoff}"), 5),
    ]


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("FakeLLM ran out of responses")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def script_context(tmp_path, llm, strategy, slug="pilot-episode") -> StageContext:
    episode_dir = tmp_path / "episodes" / slug
    episode_dir.mkdir(parents=True, exist_ok=True)
    (episode_dir / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")
    return StageContext(
        episode_dir=episode_dir,
        slug=slug,
        channel={
            "format": {"min_seconds": 32, "max_seconds": 58, "words_per_second": 2.7},
            "script": {"beats_min": 4, "beats_max": 7},
        },
        config={},
        stage="script",
        llm=llm,
        log=lambda _message: None,
    )


def pinned_strategy(**overrides) -> dict:
    strategy = {
        "topic": "Why your Wi-Fi slows down when nobody is using it",
        "angle": "politeness is the bottleneck",
        "tension": "Every device waits its turn on one shared channel.",
        "why": "Everyone has blamed the router for a queue they cannot see.",
        "renderer": "hyperframes",
        "hook": HOOK,
        "payoff": PAYOFF,
        "opening_visual": OPENING,
    }
    strategy.update(overrides)
    return strategy


def script_document(beats, hook="A different hook the model invented.", claims=None) -> dict:
    return {
        "title": "The polite Wi-Fi queue",
        "hook": hook,
        "beats": beats,
        "claims": claims or [],
    }


# --- script pins ----------------------------------------------------------


def test_script_pins_the_selected_hook_payoff_and_opening_visual(tmp_path):
    llm = FakeLLM([script_document(pinned_beats())])
    ctx = script_context(tmp_path, llm, pinned_strategy())

    script.run(ctx)

    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert document["hook"] == HOOK
    assert document["payoff"] == PAYOFF
    assert document["beats"][0]["narration"].startswith(HOOK)
    assert document["beats"][0]["visual"] == OPENING
    prompt = llm.calls[0]["prompt"]
    assert HOOK in prompt and PAYOFF in prompt and OPENING in prompt


def test_script_refuses_a_first_beat_that_does_not_speak_the_pinned_hook(tmp_path):
    beats = pinned_beats()
    beats[0]["narration"] = padded("A different opening line entirely.")
    llm = FakeLLM([script_document(beats)])
    ctx = script_context(tmp_path, llm, pinned_strategy())

    with pytest.raises(StageError, match="hook"):
        script.run(ctx)

    assert not (ctx.episode_dir / "script.json").exists()


def test_script_refuses_a_closing_beat_without_the_pinned_payoff(tmp_path):
    beats = pinned_beats()
    beats[-1]["narration"] = padded("The video simply stops without a promise.")
    llm = FakeLLM([script_document(beats)])
    ctx = script_context(tmp_path, llm, pinned_strategy())

    with pytest.raises(StageError, match="payoff"):
        script.run(ctx)

    assert not (ctx.episode_dir / "script.json").exists()


def test_script_revision_keeps_the_pins_and_reports_a_new_revision(tmp_path):
    ctx = script_context(tmp_path, FakeLLM([]), pinned_strategy())
    previous = script_document(pinned_beats(), hook=HOOK, claims=[
        {"id": "claim-01", "text": "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions.", "kind": "number"}
    ])
    previous["revision"] = 1
    ctx.write_json("script.json", previous)
    ctx.write_json("factcheck.feedback.json", {"round": 1, "claims": [
        {"id": "claim-01", "verdict": "contradicted", "note": "wrong number"}
    ]})
    revised = pinned_beats()
    revised[0]["narration"] = padded(f"{HOOK} The queue starts with one slow device.")
    llm = FakeLLM([script_document(revised, hook="Another invented hook", claims=[
        {"id": "claim-01", "text": "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions.", "kind": "number"}
    ])])
    ctx.llm = llm

    script.run(ctx)

    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert document["revision"] == 2
    assert document["hook"] == HOOK
    assert document["payoff"] == PAYOFF
    assert document["beats"][0]["narration"].startswith(HOOK)
    assert document["beats"][0]["visual"] == OPENING


def test_script_revision_cannot_drop_the_pinned_hook(tmp_path):
    ctx = script_context(tmp_path, FakeLLM([]), pinned_strategy())
    previous = script_document(pinned_beats(), hook=HOOK)
    previous["revision"] = 1
    ctx.write_json("script.json", previous)
    ctx.write_json("factcheck.feedback.json", {"round": 1, "lines": [
        {"id": "beat-01", "note": "rewrite the opening"}
    ]})
    revised = pinned_beats()
    revised[0]["narration"] = padded("A fresh opening that replaced the hook.")
    ctx.llm = FakeLLM([script_document(revised, hook=HOOK)])

    with pytest.raises(StageError, match="hook"):
        script.run(ctx)


def test_nonpilot_strategy_keeps_the_existing_script_contract(tmp_path):
    llm = FakeLLM([script_document(pinned_beats(), hook="A contradiction.")])
    strategy = pinned_strategy()
    for key in ("hook", "payoff", "opening_visual"):
        strategy.pop(key)
    ctx = script_context(tmp_path, llm, strategy)

    script.run(ctx)

    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert document["hook"] == "A contradiction."
    assert "payoff" not in document
    assert "opening_visual" not in document
    assert document["beats"][0]["narration"].startswith(HOOK)


# --- factcheck spoken claims ---------------------------------------------


class JudgeLLM:
    def __init__(self, responses, extraction=None):
        self.responses = list(responses)
        self.extraction = extraction if extraction is not None else {"claims": []}
        self.calls: list[dict] = []

    def json(self, prompt, schema=None, system=None, temperature=None, **kwargs):
        self.calls.append({"prompt": prompt, "schema": schema, "system": system})
        if isinstance(schema, dict) and schema.get("required") == ["query"]:
            return {"query": "wifi airtime"}
        if isinstance(schema, dict) and schema.get("required") == ["claims"]:
            return self.extraction
        if not self.responses:
            raise AssertionError("JudgeLLM ran out of responses")
        return self.responses.pop(0)


def judge(verdict="supported", quote="Airtime is shared among all clients on the same channel.", sources=None):
    payload = {"verdict": verdict, "reason": "Source agrees.", "evidence_quote": quote}
    if sources is not None:
        payload["sources"] = sources
    return payload


def fact_context(tmp_path, llm, *, pilot_episode: bool, script_doc=None, monkeypatch=None):
    episode_dir = tmp_path / "episodes" / "demo"
    episode_dir.mkdir(parents=True, exist_ok=True)
    if pilot_episode:
        (episode_dir / "research.json").write_text(json.dumps(PILOT_RESEARCH), encoding="utf-8")
    script_doc = script_doc or {
        "title": "The polite Wi-Fi queue",
        "hook": HOOK,
        "payoff": PAYOFF,
        "beats": [{"id": "beat-01", "narration": "Airtime is shared among all clients on the same channel."}],
        "claims": [
            {"id": "claim-01", "text": "Airtime is shared among all clients on the same channel.", "kind": "mechanism"}
        ],
    }
    (episode_dir / "script.json").write_text(json.dumps(script_doc), encoding="utf-8")
    if monkeypatch is not None:
        monkeypatch.setattr(factcheck.search, "evidence_for", lambda query, limit=2: [dict(item) for item in EVIDENCE])
    return StageContext(
        episode_dir=episode_dir,
        slug="demo",
        channel={"factcheck": {"sources_per_claim": 2}},
        config={},
        stage="factcheck",
        llm=llm,
        log=lambda _message: None,
    )


def test_pilot_factcheck_judges_the_declared_claims_and_the_spoken_hook_and_payoff(tmp_path, monkeypatch):
    install_pilot_fetch(monkeypatch)
    extraction = {"claims": [
        {"text": "Airtime is shared among all clients on the same channel.", "kind": "mechanism", "line": "beat-01"},
    ]}
    llm = JudgeLLM([judge(sources=[PILOT_SOURCES[0]]) for _ in range(3)], extraction=extraction)
    ctx = fact_context(tmp_path, llm, pilot_episode=True, monkeypatch=monkeypatch)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    judge_calls = [call for call in llm.calls if call["schema"].get("required") == ["verdict", "reason", "evidence_quote"]]
    assert len(judge_calls) == 3
    document = json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    texts = [claim["text"] for claim in document["claims"]]
    assert HOOK in texts and PAYOFF in texts
    assert document["schema"] == 2
    assert document["quote_checked"] is True


def test_nonpilot_factcheck_does_not_add_the_hook_or_payoff(tmp_path, monkeypatch):
    llm = JudgeLLM([judge(sources=["https://example.com/wifi"])])
    ctx = fact_context(tmp_path, llm, pilot_episode=False, monkeypatch=monkeypatch)

    factcheck.run(ctx)

    judge_calls = [call for call in llm.calls if call["schema"].get("required") == ["verdict", "reason", "evidence_quote"]]
    assert len(judge_calls) == 1
    document = json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    texts = [claim["text"] for claim in document["claims"]]
    assert HOOK not in texts and PAYOFF not in texts


def test_supported_verdict_with_a_quote_missing_from_the_pages_is_downgraded(tmp_path, monkeypatch):
    llm = JudgeLLM([judge(sources=["https://example.com/wifi"], quote="An invented sentence nobody wrote.")])
    ctx = fact_context(tmp_path, llm, pilot_episode=False, monkeypatch=monkeypatch)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    recorded = json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))["claims"][0]
    assert recorded["verdict"] == "not_checkable"
    assert recorded["evidence_quote"] == ""
    assert recorded["sources"] == []


def test_a_number_in_the_hook_is_gated_even_when_the_script_lists_no_claim(tmp_path, monkeypatch):
    install_pilot_fetch(monkeypatch)
    script_doc = {
        "title": "Fast Wi-Fi",
        "hook": "Wi-Fi 6 tops out at 96 Gbps.",
        "payoff": PAYOFF,
        "beats": [{"id": "beat-01", "narration": "The queue decides who speaks next."}],
        "claims": [],
    }
    extraction = {"claims": [
        {"text": "The queue decides who speaks next.", "kind": "statement", "line": "beat-01"},
    ]}
    llm = JudgeLLM([
        judge(verdict="unsupported", quote=""),
        judge(verdict="not_checkable", quote=""),
        judge(verdict="not_checkable", quote=""),
    ], extraction=extraction)
    ctx = fact_context(tmp_path, llm, pilot_episode=True, script_doc=script_doc, monkeypatch=monkeypatch)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    assert "hook:unsupported" in result.metrics["flags"]
