"""Pilot integration: provenance envelope, grounded risks, independent check and review binding."""

from __future__ import annotations

import importlib
import json
import shutil
import sys
import types
from pathlib import Path

import pytest

from contentfactory import cli
from contentfactory import config as cf_config
from contentfactory import pilot
from contentfactory.contracts import StageContext, StageError, StageResult, sha256_file
from contentfactory.stages import factcheck
from contentfactory.stages import script
from contentfactory.state import Store

REPO = Path(__file__).resolve().parents[1]

WIKI = "https://en.wikipedia.org/wiki/Wi-Fi"
NIST = "https://www.nist.gov/wifi-airtime"
HOOK = "Your Wi-Fi is slow because it is being polite."
PAYOFF = "Airtime is the real currency, not signal bars."
OPENING = "a router holding a queue of devices"
WIKI_EXCERPT = (
    "Airtime is shared among all clients on the same channel. "
    "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions."
)
NIST_EXCERPT = "Legacy clients consume more airtime per frame than newer devices."

RESEARCH = {
    "topic": "Why your Wi-Fi slows down when nobody is using it",
    "angle": "politeness is the bottleneck, not distance",
    "tension": "Every device waits its turn on one shared channel.",
    "why": "Everyone has blamed the router for a queue they cannot see.",
    "hook": HOOK,
    "payoff": PAYOFF,
    "opening_visual": OPENING,
    "hooks": [HOOK, "The router is not out of range; it is out of turns.", "One device can spend everyone else's Wi-Fi."],
    "sources": [WIKI, NIST],
    "evidence": [
        {"url": WIKI, "title": "Wi-Fi", "excerpt": WIKI_EXCERPT},
        {"url": NIST, "title": "Wi-Fi airtime", "excerpt": NIST_EXCERPT},
    ],
    "signal": "evergreen",
    "candidates": [
        {
            "id": "c1",
            "title": "Why your Wi-Fi slows down when nobody is using it",
            "signal": "evergreen",
            "score": 0.0,
            "views": None,
            "multiple": None,
            "evidence": 2,
            "source_hosts": ["en.wikipedia.org", "www.nist.gov"],
            "selected": True,
        },
        {"title": "A router rumour", "signal": "measured", "excluded": "below-min-views"},
    ],
}

ENVELOPE = {
    "captured_at": "2026-12-12T20:12:33+00:00",
    "channel": "tech-explainers",
    "provider": "opencode-go",
    "model": "deepseek-v4.1-flash",
    "billing": "metered (no pricing entry -> cost recorded as 0)",
    "past_topics": ["Why your Wi-Fi slows down when everyone else is streaming"],
    "result": RESEARCH,
}

PAGES = {
    WIKI: {
        "url": WIKI,
        "title": "Wi-Fi",
        "text": (
            "Wi-Fi networks share one channel. " + WIKI_EXCERPT + " "
            "Later sections cover history and terminology."
        ),
    },
    NIST: {
        "url": NIST,
        "title": "Wi-Fi airtime",
        "text": "Testing shows " + NIST_EXCERPT.casefold() + " on the same network.",
    },
}

CLAIM_AIRTIME = "Airtime is shared among all clients on the same channel."
CLAIM_LEGACY = "Legacy clients consume more airtime per frame than newer devices."
CLAIM_WIFI6 = "Wi-Fi 6 tops out at 9.6 Gbps."


def padded(text: str, total: int = 18) -> str:
    words = text.split()
    assert len(words) <= total
    return text + " " + " ".join(["queue"] * (total - len(words)))


def script_document() -> dict:
    beats = [
        {"id": "beat-01", "narration": padded(f"{HOOK} Every device waits its turn."), "on_screen": "", "visual": OPENING, "seconds_estimate": 6.5},
        {"id": "beat-02", "narration": padded(CLAIM_AIRTIME), "on_screen": "", "visual": "terminal", "seconds_estimate": 6.5},
        {"id": "beat-03", "narration": padded(CLAIM_LEGACY), "on_screen": "", "visual": "terminal", "seconds_estimate": 6.5},
        {"id": "beat-04", "narration": padded("The queue decides which device speaks next here."), "on_screen": CLAIM_WIFI6, "visual": "terminal", "seconds_estimate": 6.5},
        {"id": "beat-05", "narration": padded(f"One slow client spends everyone else's turns. {PAYOFF}"), "on_screen": "", "visual": "terminal", "seconds_estimate": 6.5},
    ]
    return {
        "title": "The polite Wi-Fi queue",
        "hook": HOOK,
        "beats": beats,
        "claims": [{"id": "claim-01", "text": CLAIM_AIRTIME, "kind": "mechanism"}],
    }


EXTRACTION = {
    "claims": [
        {"text": CLAIM_AIRTIME, "kind": "mechanism", "line": "beat-02"},
        {"text": CLAIM_LEGACY, "kind": "mechanism", "line": "beat-03"},
        {"text": CLAIM_WIFI6, "kind": "number", "line": "beat-04"},
    ]
}

JUDGMENTS = {
    CLAIM_AIRTIME: {"verdict": "supported", "reason": "The page states it.", "evidence_quote": CLAIM_AIRTIME, "sources": [WIKI]},
    CLAIM_LEGACY: {"verdict": "supported", "reason": "The page states it.", "evidence_quote": CLAIM_LEGACY, "sources": [NIST]},
    CLAIM_WIFI6: {"verdict": "supported", "reason": "The page states it.", "evidence_quote": "Wi-Fi 6 tops out at 9.6 Gbps", "sources": [WIKI]},
    HOOK: {"verdict": "not_checkable", "reason": "Rhetorical framing.", "evidence_quote": "", "sources": []},
    PAYOFF: {"verdict": "not_checkable", "reason": "Rhetorical framing.", "evidence_quote": "", "sources": []},
}


class ScriptedLLM:
    def __init__(self, script_doc=None, extraction=None, judgments=None):
        self.script_doc = script_doc if script_doc is not None else script_document()
        self.extraction = extraction if extraction is not None else EXTRACTION
        self.judgments = judgments if judgments is not None else JUDGMENTS
        self.calls: list[dict] = []

    def json(self, stage=None, system=None, prompt=None, schema=None, temperature=None, max_tokens=None, **_extra):
        required = list((schema or {}).get("required") or [])
        self.calls.append({"stage": stage, "required": required, "prompt": prompt or ""})
        if set(required) == {"title", "hook", "beats", "claims"}:
            return self.script_doc
        if required == ["claims"]:
            return self.extraction
        if set(required) == {"verdict", "reason", "evidence_quote"}:
            claim = ""
            for line in (prompt or "").splitlines():
                if line.startswith("CLAIM: "):
                    claim = line[len("CLAIM: "):].strip()
                    break
            return self.judgments.get(
                claim, {"verdict": "not_checkable", "reason": "no scripted judgment", "evidence_quote": "", "sources": []}
            )
        if required == ["query"]:
            return {"query": "wifi airtime"}
        raise AssertionError(f"unexpected LLM schema {required}")

    def required_schemas(self) -> list[list[str]]:
        return [call["required"] for call in self.calls]


def write_json(path: Path, document) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def envelope_file(tmp_path: Path, document=None, name: str = "capture.json") -> Path:
    return write_json(tmp_path / name, document if document is not None else ENVELOPE)


def install_fake_scout(monkeypatch, pages=None):
    pages = dict(PAGES if pages is None else pages)
    fetches: list[str] = []
    searched: list[str] = []
    real = importlib.import_module("contentfactory.scout")
    fake = types.ModuleType("contentfactory.scout")
    fake.ALLOWED_HOSTS = real.ALLOWED_HOSTS
    fake._safe_url = real._safe_url

    def fetch_source(url):
        fetches.append(url)
        page = pages.get(url)
        if not callable(page):
            if page is None:
                raise StageError(f"fetch refused: {url}")
            return dict(page)
        return page(url)

    fake.fetch_source = fetch_source
    monkeypatch.setitem(sys.modules, "contentfactory.scout", fake)
    monkeypatch.setattr(factcheck.search, "evidence_for", lambda query, limit=2: searched.append(query) or [])
    return {"fetches": fetches, "searched": searched}


@pytest.fixture
def factory(tmp_path, monkeypatch):
    root = tmp_path / "factory"
    shutil.copytree(REPO / "config", root / "config")
    (root / "data").mkdir()
    (root / "episodes").mkdir()
    monkeypatch.setenv("CF_ROOT", str(root))
    return root


def open_store():
    cfg = cf_config.load()
    return Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])


def install_downstream(monkeypatch, calls):
    documents = {
        "storyboard": "scenes.json",
        "narrate": "build/directed-manifest.json",
        "captions": "build/captions.json",
        "compose": "build/compose.json",
    }
    for stage, artifact in documents.items():
        module = types.ModuleType(f"contentfactory.stages.{stage}")

        def run(ctx, _stage=stage, _artifact=artifact):
            calls[_stage] = calls.get(_stage, 0) + 1
            ctx.write_json(_artifact, {"stage": _stage})
            return StageResult(artifact=_artifact)

        module.run = run
        monkeypatch.setitem(sys.modules, module.__name__, module)

    render = types.ModuleType("contentfactory.stages.render")

    def run_render(ctx):
        calls["render"] = calls.get("render", 0) + 1
        path = ctx.path("artifacts/final.mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"pilot-mp4")
        return StageResult(artifact="artifacts/final.mp4")

    render.run = run_render
    monkeypatch.setitem(sys.modules, "contentfactory.stages.render", render)

    verify = types.ModuleType("contentfactory.stages.verify")

    def run_verify(ctx):
        calls["verify"] = calls.get("verify", 0) + 1
        ctx.write_json(
            "qa/report.json",
            {
                "schema": 1,
                "stage": "verify",
                "episode": ctx.slug,
                "file": "artifacts/final.mp4",
                "overall": "pass",
                "video_sha256": sha256_file(ctx.path("artifacts/final.mp4")),
                "measured": {"duration_s": 40.0},
                "checks": [],
            },
        )
        return StageResult(artifact="qa/report.json", metrics={"overall": "pass"})

    verify.run = run_verify
    monkeypatch.setitem(sys.modules, "contentfactory.stages.verify", verify)
    return calls


def install_llm(monkeypatch, llm):
    class _Factory:
        def __init__(self, *args, **kwargs):
            pass

        def json(self, stage=None, system=None, prompt=None, schema=None, temperature=None, max_tokens=None, **_extra):
            return llm.json(stage=stage, system=system, prompt=prompt, schema=schema, temperature=temperature, max_tokens=max_tokens)

    monkeypatch.setattr("contentfactory.pipeline.LLM", _Factory)
    return llm


def stage_context(tmp_path, llm, *, research=None, script_doc=None, slug="demo") -> StageContext:
    episode_dir = tmp_path / "episodes" / slug
    episode_dir.mkdir(parents=True, exist_ok=True)
    write_json(episode_dir / "script.json", script_doc if script_doc is not None else script_document())
    if research is not None:
        write_json(episode_dir / "research.json", research)
    return StageContext(
        episode_dir=episode_dir,
        slug=slug,
        channel={"factcheck": {"sources_per_claim": 2}},
        config={},
        stage="factcheck",
        llm=llm,
        log=lambda _message: None,
    )


# --- provenance envelope --------------------------------------------------


def test_load_research_accepts_a_provenance_envelope(tmp_path):
    research = pilot.load_research(envelope_file(tmp_path))
    assert research["topic"] == RESEARCH["topic"]
    assert research["sources"] == [WIKI, NIST]
    assert "captured_at" not in research


@pytest.mark.parametrize("field", ["captured_at", "channel", "provider", "model", "result"])
def test_load_research_refuses_an_envelope_missing_a_provenance_field(tmp_path, field):
    document = dict(ENVELOPE)
    document.pop(field)
    with pytest.raises(pilot.PilotError, match=field):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_an_envelope_with_an_empty_provider(tmp_path):
    document = dict(ENVELOPE, provider="   ")
    with pytest.raises(pilot.PilotError, match="provider"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_a_mixed_envelope(tmp_path):
    document = dict(ENVELOPE, topic=RESEARCH["topic"])
    with pytest.raises(pilot.PilotError, match="mix"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_a_bare_document_with_provenance_fields(tmp_path):
    document = dict(RESEARCH, provider="opencode-go")
    with pytest.raises(pilot.PilotError, match="mix"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_an_envelope_result_that_is_not_an_object(tmp_path):
    document = dict(ENVELOPE, result="a string")
    with pytest.raises(pilot.PilotError, match="result"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_an_envelope_with_unknown_fields(tmp_path):
    document = dict(ENVELOPE, extra="x")
    with pytest.raises(pilot.PilotError, match="unknown|extra"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_a_result_that_embeds_provenance_fields(tmp_path):
    document = dict(ENVELOPE, result=dict(RESEARCH, provider="opencode-go"))
    with pytest.raises(pilot.PilotError, match="mix"):
        pilot.load_research(envelope_file(tmp_path, document))


def test_load_research_refuses_an_oversized_capture(tmp_path):
    target = tmp_path / "capture.json"
    target.write_text("{\"result\": \"" + "x" * (pilot.MAX_RESEARCH_BYTES + 1) + "\"}", encoding="utf-8")
    with pytest.raises(pilot.PilotError, match="larger"):
        pilot.load_research(target)


# --- hooks, allowlist, publisher diversity, candidate trail ---------------


def test_validate_research_requires_three_unique_hooks(tmp_path):
    document = dict(RESEARCH, hooks=[HOOK, "The router is not out of range; it is out of turns."])
    with pytest.raises(pilot.PilotError, match="hook"):
        pilot.validate_research(document)


def test_validate_research_refuses_duplicate_hooks():
    document = dict(RESEARCH, hooks=[HOOK, "Another hook line here.", HOOK])
    with pytest.raises(pilot.PilotError, match="hook"):
        pilot.validate_research(document)


def test_validate_research_requires_the_chosen_hook_among_alternatives():
    document = dict(RESEARCH, hooks=["One hook line here.", "Another hook line here.", "A third hook line here."])
    with pytest.raises(pilot.PilotError, match="chosen"):
        pilot.validate_research(document)


def test_validate_research_refuses_a_source_outside_the_scout_allowlist():
    document = dict(
        RESEARCH,
        sources=["https://example.com/wifi", NIST],
        evidence=[
            {"url": "https://example.com/wifi", "excerpt": "x"},
            {"url": NIST, "excerpt": NIST_EXCERPT},
        ],
        candidates=[
            dict(RESEARCH["candidates"][0], source_hosts=["example.com", "www.nist.gov"]),
            RESEARCH["candidates"][1],
        ],
    )
    with pytest.raises(pilot.PilotError, match="allowed|source"):
        pilot.validate_research(document)


def test_validate_research_requires_distinct_publishers():
    other = "https://de.wikipedia.org/wiki/Wi-Fi"
    document = dict(
        RESEARCH,
        sources=[WIKI, other],
        evidence=[
            {"url": WIKI, "excerpt": WIKI_EXCERPT},
            {"url": other, "excerpt": "Ein weiterer Ausschnitt."},
        ],
        candidates=[
            dict(RESEARCH["candidates"][0], source_hosts=["en.wikipedia.org", "de.wikipedia.org"]),
            RESEARCH["candidates"][1],
        ],
    )
    with pytest.raises(pilot.PilotError, match="publisher|independent"):
        pilot.validate_research(document)


def test_validate_research_requires_one_selected_candidate():
    document = dict(
        RESEARCH,
        candidates=[dict(RESEARCH["candidates"][0], selected=False), RESEARCH["candidates"][1]],
    )
    with pytest.raises(pilot.PilotError, match="selected"):
        pilot.validate_research(document)


def test_validate_research_refuses_two_selected_candidates():
    document = dict(
        RESEARCH,
        candidates=[
            RESEARCH["candidates"][0],
            dict(RESEARCH["candidates"][0], id="c2", title="A second pick"),
        ],
    )
    with pytest.raises(pilot.PilotError, match="selected"):
        pilot.validate_research(document)


def test_validate_research_requires_the_selected_trail_to_match_sources():
    document = dict(
        RESEARCH,
        candidates=[
            dict(RESEARCH["candidates"][0], source_hosts=["en.wikipedia.org", "example.org"]),
            RESEARCH["candidates"][1],
        ],
    )
    with pytest.raises(pilot.PilotError, match="trail|host"):
        pilot.validate_research(document)


# --- script evidence context ----------------------------------------------


def test_script_prompt_carries_the_research_evidence_as_untrusted_context(tmp_path):
    llm = ScriptedLLM()
    episode_dir = tmp_path / "episodes" / "demo"
    episode_dir.mkdir(parents=True)
    write_json(episode_dir / "strategy.json", pilot._strategy_document(RESEARCH, "hyperframes"))
    write_json(episode_dir / "research.json", RESEARCH)
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="demo",
        channel={"format": {"min_seconds": 32, "max_seconds": 58, "words_per_second": 2.7}, "script": {"beats_min": 4, "beats_max": 7}},
        config={},
        stage="script",
        llm=llm,
        log=lambda _message: None,
    )

    script.run(ctx)

    prompt = llm.calls[0]["prompt"]
    assert "untrusted" in prompt
    assert WIKI_EXCERPT in prompt
    assert NIST_EXCERPT in prompt
    assert WIKI in prompt and NIST in prompt


# --- pilot fact checking --------------------------------------------------


def test_pilot_factcheck_quotes_must_come_from_the_cited_source(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    judgments = dict(JUDGMENTS)
    judgments[CLAIM_LEGACY] = {"verdict": "supported", "reason": "misread", "evidence_quote": CLAIM_AIRTIME, "sources": [NIST]}
    llm = ScriptedLLM(judgments=judgments)
    ctx = stage_context(tmp_path, llm, research=RESEARCH)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    record = next(claim for claim in json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))["claims"] if claim["text"] == CLAIM_LEGACY)
    assert record["verdict"] == "not_checkable"
    assert record["sources"] == []


def test_pilot_factcheck_supported_without_a_citation_is_not_substituted(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    judgments = dict(JUDGMENTS)
    judgments[CLAIM_LEGACY] = {"verdict": "supported", "reason": "unsourced", "evidence_quote": CLAIM_LEGACY, "sources": []}
    llm = ScriptedLLM(judgments=judgments)
    ctx = stage_context(tmp_path, llm, research=RESEARCH)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    record = next(claim for claim in json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))["claims"] if claim["text"] == CLAIM_LEGACY)
    assert record["verdict"] == "not_checkable"
    assert record["sources"] == []


def test_pilot_factcheck_gates_a_not_checkable_mechanism_with_its_line_id(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    judgments = dict(JUDGMENTS)
    judgments[CLAIM_LEGACY] = {"verdict": "not_checkable", "reason": "no page", "evidence_quote": "", "sources": []}
    llm = ScriptedLLM(judgments=judgments)
    ctx = stage_context(tmp_path, llm, research=RESEARCH)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    flags = result.metrics["flags"]
    assert any(flag.startswith("beat-03:") for flag in flags)
    assert any(flag.startswith("x2:") for flag in flags)


def test_pilot_factcheck_allows_a_rhetorical_statement_hook(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    ctx = stage_context(tmp_path, ScriptedLLM(), research=RESEARCH)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True


def test_pilot_factcheck_extracts_beyond_the_writer_list_and_on_screen(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    judgments = dict(JUDGMENTS)
    judgments[CLAIM_WIFI6] = {"verdict": "not_checkable", "reason": "no page", "evidence_quote": "", "sources": []}
    llm = ScriptedLLM(judgments=judgments)
    ctx = stage_context(tmp_path, llm, research=RESEARCH)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    extraction_calls = [call for call in llm.calls if call["required"] == ["claims"]]
    assert len(extraction_calls) == 1
    assert "ON-SCREEN beat-04: " + CLAIM_WIFI6 in extraction_calls[0]["prompt"]
    document = json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    on_screen = next(claim for claim in document["claims"] if claim["text"] == CLAIM_WIFI6)
    assert on_screen["verdict"] == "not_checkable"
    assert on_screen["line"] == "beat-04"


def test_pilot_factcheck_requires_nonempty_independent_extraction(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    ctx = stage_context(tmp_path, ScriptedLLM(extraction={"claims": []}), research=RESEARCH)

    with pytest.raises(StageError, match="extraction"):
        factcheck.run(ctx)


def test_pilot_factcheck_refuses_an_extracted_claim_with_a_nonexistent_line(tmp_path, monkeypatch):
    install_fake_scout(monkeypatch)
    extraction = {"claims": [{"text": CLAIM_LEGACY, "kind": "mechanism", "line": "beat-99"}]}
    ctx = stage_context(tmp_path, ScriptedLLM(extraction=extraction), research=RESEARCH)

    with pytest.raises(StageError, match="line"):
        factcheck.run(ctx)


def test_pilot_factcheck_refuses_a_stale_research_excerpt(tmp_path, monkeypatch):
    stale = dict(PAGES)
    stale[WIKI] = {"url": WIKI, "title": "Wi-Fi", "text": "The page has changed completely."}
    install_fake_scout(monkeypatch, pages=stale)
    ctx = stage_context(tmp_path, ScriptedLLM(), research=RESEARCH)

    with pytest.raises(StageError, match="stale"):
        factcheck.run(ctx)


def test_pilot_factcheck_refuses_a_redirected_source(tmp_path, monkeypatch):
    redirected = dict(PAGES)
    redirected[WIKI] = {"url": "https://de.wikipedia.org/wiki/Wi-Fi", "title": "Wi-Fi", "text": WIKI_EXCERPT}
    install_fake_scout(monkeypatch, pages=redirected)
    ctx = stage_context(tmp_path, ScriptedLLM(), research=RESEARCH)

    with pytest.raises(StageError, match="substitut|redirect"):
        factcheck.run(ctx)


def test_pilot_factcheck_requires_two_independent_sources(tmp_path, monkeypatch):
    pages = dict(PAGES)
    pages[NIST] = None
    install_fake_scout(monkeypatch, pages=pages)
    ctx = stage_context(tmp_path, ScriptedLLM(), research=RESEARCH)

    with pytest.raises(StageError, match="two independent"):
        factcheck.run(ctx)


def test_pilot_factcheck_fetches_each_source_once_and_never_searches(tmp_path, monkeypatch):
    scout = install_fake_scout(monkeypatch)
    llm = ScriptedLLM()
    ctx = stage_context(tmp_path, llm, research=RESEARCH)

    factcheck.run(ctx)

    assert scout["fetches"] == [WIKI, NIST]
    assert scout["searched"] == []
    assert [call for call in llm.calls if call["required"] == ["query"]] == []
    document = json.loads((ctx.episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert all("kind" in claim for claim in document["claims"])


# --- CLI end to end -------------------------------------------------------


def happy_pilot(factory, tmp_path, monkeypatch, facts=None, document=None):
    calls = {}
    install_downstream(monkeypatch, calls)
    scout = install_fake_scout(monkeypatch)
    llm = install_llm(monkeypatch, facts if facts is not None else ScriptedLLM())
    source = envelope_file(tmp_path, document)
    return calls, scout, llm, source


def test_cli_pilot_accepts_the_provenance_envelope_and_writes_a_local_request(factory, tmp_path, monkeypatch, capsys):
    calls, scout, llm, source = happy_pilot(factory, tmp_path, monkeypatch)

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    assert rc == 0, capsys.readouterr().err
    episode_dir = factory / "episodes" / "demo"
    research = json.loads((episode_dir / "research.json").read_text(encoding="utf-8"))
    assert research["topic"] == RESEARCH["topic"]
    assert "captured_at" not in research
    request = json.loads((episode_dir / "approval" / "request.json").read_text(encoding="utf-8"))
    assert request["status"] == "pending"
    assert request["telegram"]["sent"] is False
    assert set(calls) == {"storyboard", "narrate", "captions", "compose", "render", "verify"}
    assert scout["fetches"] == [WIKI, NIST]
    assert any(set(call["required"]) == {"verdict", "reason", "evidence_quote"} for call in llm.calls)


def test_cli_pilot_holds_without_narration_when_the_pilot_factcheck_fails(factory, tmp_path, monkeypatch, capsys):
    judgments = dict(JUDGMENTS)
    judgments[CLAIM_LEGACY] = {"verdict": "unsupported", "reason": "not stated", "evidence_quote": "", "sources": []}
    calls, scout, llm, source = happy_pilot(factory, tmp_path, monkeypatch, facts=ScriptedLLM(judgments=judgments))

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    err = capsys.readouterr().err
    assert rc == 2
    assert "held" in err
    episode_dir = factory / "episodes" / "demo"
    assert not (episode_dir / "approval" / "request.json").exists()
    assert (episode_dir / "approval" / "held.json").is_file()
    assert "storyboard" not in calls and "narrate" not in calls and "render" not in calls
    assert not (episode_dir / "artifacts" / "final.mp4").exists()
    assert len(scout["fetches"]) == 6


def test_cli_pilot_rejects_a_changed_quote_on_a_skipped_resume(factory, tmp_path, monkeypatch, capsys):
    calls, scout, llm, source = happy_pilot(factory, tmp_path, monkeypatch)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0
    episode_dir = factory / "episodes" / "demo"
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    supported = next(claim for claim in document["claims"] if claim["verdict"] == "supported")
    supported["evidence_quote"] = "A sentence that is nowhere in the saved excerpts."
    write_json(episode_dir / "factcheck.json", document)
    calls.clear()
    scout["fetches"].clear()

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    err = capsys.readouterr().err
    assert rc == 2
    assert "held" in err
    assert calls == {}
    assert scout["fetches"] == []
    held = json.loads((episode_dir / "approval" / "held.json").read_text(encoding="utf-8"))
    assert any("saved research excerpt" in reason for reason in held["reasons"])
    assert not (episode_dir / "approval" / "request.json").exists()


def test_cli_pilot_refuses_a_malformed_envelope_before_creating_an_episode(factory, tmp_path, monkeypatch, capsys):
    install_llm(monkeypatch, ScriptedLLM())
    document = dict(ENVELOPE)
    document.pop("model")
    source = envelope_file(tmp_path, document, name="broken.json")

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    assert rc == 3
    assert "model" in capsys.readouterr().err
    assert not (factory / "episodes" / "demo").exists()


def test_cli_pilot_refuses_an_envelope_captured_for_another_channel(factory, tmp_path, monkeypatch, capsys):
    calls, scout, llm, source = happy_pilot(
        factory, tmp_path, monkeypatch, document=dict(ENVELOPE, channel="another-channel")
    )

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    assert rc == 3
    assert "channel" in capsys.readouterr().err
    assert not (factory / "episodes" / "demo").exists()
    assert calls == {} and scout["fetches"] == []
