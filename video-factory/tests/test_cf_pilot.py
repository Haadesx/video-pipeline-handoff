"""Pilot CLI: validated research, local-only run through verification and local review."""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

import pytest

from contentfactory import cli
from contentfactory import config as cf_config
from contentfactory import pilot
from contentfactory.contracts import STAGES, StageResult, sha256_file
from contentfactory.state import Store

REPO = Path(__file__).resolve().parents[1]

RESEARCH = {
    "topic": "Why your Wi-Fi slows down when nobody is using it",
    "angle": "politeness is the bottleneck, not distance",
    "tension": "Every device waits its turn on one shared channel.",
    "why": "Everyone has blamed the router for a queue they cannot see.",
    "hook": "Your Wi-Fi is slow because it is being polite.",
    "payoff": "Airtime is the real currency, not signal bars.",
    "opening_visual": "a router holding a queue of devices",
    "hooks": [
        "Your Wi-Fi is slow because it is being polite.",
        "The router is not out of range; it is out of turns.",
        "One device can spend everyone else's Wi-Fi.",
    ],
    "sources": [
        "https://en.wikipedia.org/wiki/Wi-Fi",
        "https://www.nist.gov/wifi-airtime",
    ],
    "evidence": [
        {
            "url": "https://en.wikipedia.org/wiki/Wi-Fi",
            "excerpt": "Airtime is shared among all clients on the same channel. "
            "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions.",
        },
        {
            "url": "https://www.nist.gov/wifi-airtime",
            "excerpt": "Legacy clients consume more airtime per frame than newer devices.",
        },
    ],
    "signal": "evergreen",
    "candidates": [
        {
            "id": "c1",
            "title": "Wi-Fi airtime",
            "signal": "evergreen",
            "score": 0.0,
            "views": None,
            "multiple": None,
            "evidence": 2,
            "source_hosts": ["en.wikipedia.org", "www.nist.gov"],
            "selected": True,
        },
        {"title": "Router politeness", "signal": "measured", "excluded": "below-min-views"},
    ],
}

ARTIFACTS = {
    "trend": "trend.json",
    "strategy": "strategy.json",
    "script": "script.json",
    "factcheck": "factcheck.json",
    "storyboard": "scenes.json",
    "narrate": "build/directed-manifest.json",
    "captions": "build/captions.json",
    "compose": "build/compose.json",
    "render": "artifacts/final.mp4",
    "verify": "qa/report.json",
    "approval": "approval/request.json",
    "publish": "publish/plan.json",
    "analytics": "analytics/report.json",
    "learn": "learn/insight.json",
}


@pytest.fixture
def factory(tmp_path, monkeypatch):
    root = tmp_path / "factory"
    shutil.copytree(REPO / "config", root / "config")
    (root / "data").mkdir()
    (root / "episodes").mkdir()
    monkeypatch.setenv("CF_ROOT", str(root))
    return root


def research_file(tmp_path, document=None, name="research.json"):
    path = tmp_path / name
    path.write_text(json.dumps(document or RESEARCH), encoding="utf-8")
    return path


def open_store():
    cfg = cf_config.load()
    return Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])


def install_fake_stages(monkeypatch, calls=None):
    calls = calls if calls is not None else {}
    package = types.ModuleType("contentfactory.stages")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "contentfactory.stages", package)

    def script(ctx):
        calls["script"] = calls.get("script", 0) + 1
        research = json.loads((ctx.episode_dir / "research.json").read_text(encoding="utf-8"))
        hook = research["hook"]
        payoff = research["payoff"]
        narrations = [
            f"{hook} Every device on the channel waits its turn.",
            "The router divides airtime, not distance, so a polite queue forms.",
            "Legacy devices consume more airtime for the same frame on the channel.",
            "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions.",
            f"One slow client can spend everyone else's turns. {payoff}",
        ]
        beats = [
            {
                "id": f"beat-{index:02d}",
                "narration": text,
                "on_screen": "",
                "visual": research["opening_visual"] if index == 1 else "terminal",
                "seconds_estimate": 7.0,
            }
            for index, text in enumerate(narrations, start=1)
        ]
        document = {
            "schema": 1,
            "title": "The polite Wi-Fi queue",
            "hook": hook,
            "beats": beats,
            "claims": [
                {
                    "id": "claim-01",
                    "text": "Wi-Fi 6 tops out at 9.6 Gbps in ideal lab conditions.",
                    "kind": "number",
                }
            ],
            "total_words": sum(len(beat["narration"].split()) for beat in beats),
            "payoff": payoff,
            "opening_visual": research["opening_visual"],
        }
        ctx.write_json("script.json", document)
        return StageResult(artifact="script.json")

    def factcheck(ctx):
        calls["factcheck"] = calls.get("factcheck", 0) + 1
        script_doc = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
        sources = json.loads((ctx.episode_dir / "sources.json").read_text(encoding="utf-8"))["urls"]
        quote = "Airtime is shared among all clients on the same channel."
        claims = [
            {
                "id": claim["id"],
                "text": claim["text"],
                "kind": claim.get("kind") or "statement",
                "line": "beat-04",
                "verdict": "supported",
                "severity": "high",
                "reason": "Source agrees.",
                "evidence_quote": quote,
                "sources": [sources[0]],
            }
            for claim in script_doc["claims"]
        ]
        for key in ("hook", "payoff"):
            claims.append(
                {
                    "id": key,
                    "text": script_doc[key],
                    "kind": "statement",
                    "line": key,
                    "verdict": "not_checkable",
                    "severity": "medium",
                    "reason": "Rhetorical framing.",
                    "evidence_quote": "",
                    "sources": [],
                }
            )
        document = {
            "schema": 2,
            "quote_checked": True,
            "pass": True,
            "claims": claims,
            "sources": sorted(sources),
        }
        ctx.write_json("factcheck.json", document)
        return StageResult(artifact="factcheck.json", metrics={"pass": True, "flags": []})

    def render(ctx):
        calls["render"] = calls.get("render", 0) + 1
        path = ctx.path("artifacts/final.mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"pilot-mp4")
        return StageResult(artifact="artifacts/final.mp4")

    def verify(ctx):
        calls["verify"] = calls.get("verify", 0) + 1
        final = ctx.path("artifacts/final.mp4")
        document = {
            "schema": 1,
            "stage": "verify",
            "episode": ctx.slug,
            "file": "artifacts/final.mp4",
            "overall": "pass",
            "video_sha256": sha256_file(final),
            "measured": {"duration_s": 40.0},
            "checks": [],
        }
        ctx.write_json("qa/report.json", document)
        return StageResult(artifact="qa/report.json", metrics={"overall": "pass"})

    overrides = {"script": script, "factcheck": factcheck, "render": render, "verify": verify}

    for stage in STAGES:
        module = types.ModuleType(f"contentfactory.stages.{stage}")
        if stage in overrides:
            module.run = overrides[stage]
        else:
            def run(ctx, _stage=stage):
                calls[_stage] = calls.get(_stage, 0) + 1
                artifact = ARTIFACTS[_stage]
                ctx.write_json(artifact, {"stage": _stage})
                return StageResult(artifact=artifact)

            module.run = run
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return calls


# --- research validation --------------------------------------------------


def test_validate_research_accepts_a_complete_document():
    assert pilot.validate_research(dict(RESEARCH))["topic"] == RESEARCH["topic"]


@pytest.mark.parametrize("field", ["topic", "angle", "tension", "why", "hook", "payoff", "opening_visual"])
def test_validate_research_refuses_a_missing_required_field(field):
    document = dict(RESEARCH)
    document.pop(field)
    with pytest.raises(pilot.PilotError, match=field):
        pilot.validate_research(document)


def test_validate_research_refuses_an_empty_required_field():
    document = dict(RESEARCH, payoff="   ")
    with pytest.raises(pilot.PilotError, match="payoff"):
        pilot.validate_research(document)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/wifi",
        "https://localhost/wifi",
        "https://127.0.0.1/wifi",
        "https://user:pass@example.com/wifi",
        "https://example.local/wifi",
        "https://example.com:8443/wifi",
        "file:///etc/passwd",
    ],
)
def test_validate_research_refuses_a_source_that_is_not_public_https(url):
    document = dict(RESEARCH, sources=[url, "https://example.org/ok"], evidence=[
        {"url": url, "excerpt": "x"},
        {"url": "https://example.org/ok", "excerpt": "y"},
    ])
    with pytest.raises(pilot.PilotError, match="source|https"):
        pilot.validate_research(document)


def test_validate_research_requires_at_least_two_distinct_sources():
    document = dict(RESEARCH, sources=["https://example.com/a"], evidence=[
        {"url": "https://example.com/a", "excerpt": "x"},
    ])
    with pytest.raises(pilot.PilotError, match="source"):
        pilot.validate_research(document)


def test_validate_research_refuses_evidence_outside_the_source_pack():
    document = dict(RESEARCH, evidence=[
        {"url": "https://example.com/wifi-airtime", "excerpt": "x"},
        {"url": "https://invented.example/fake", "excerpt": "y"},
    ])
    with pytest.raises(pilot.PilotError, match="evidence"):
        pilot.validate_research(document)


def test_validate_research_refuses_an_empty_evidence_excerpt():
    document = dict(RESEARCH, evidence=[
        {"url": RESEARCH["sources"][0], "excerpt": " "},
        {"url": RESEARCH["sources"][1], "excerpt": "y"},
    ])
    with pytest.raises(pilot.PilotError, match="evidence"):
        pilot.validate_research(document)


def test_validate_research_refuses_empty_hook_alternatives():
    document = dict(RESEARCH, hooks=["a hook", "  "])
    with pytest.raises(pilot.PilotError, match="hook"):
        pilot.validate_research(document)


def test_validate_research_requires_a_candidate_trail():
    document = dict(RESEARCH, candidates=[])
    with pytest.raises(pilot.PilotError, match="candidate"):
        pilot.validate_research(document)


def test_load_research_never_fetches_a_url(tmp_path, monkeypatch):
    import urllib.request

    def boom(*args, **kwargs):
        raise AssertionError("the pilot must not fetch a URL for --research")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(pilot.PilotError, match="local file"):
        pilot.load_research("https://example.com/research.json")


def test_load_research_refuses_missing_and_malformed_files(tmp_path):
    with pytest.raises(pilot.PilotError, match="not a file|missing"):
        pilot.load_research(tmp_path / "absent.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(pilot.PilotError, match="JSON"):
        pilot.load_research(broken)


def test_discover_refuses_when_scout_is_not_installed(tmp_path, monkeypatch):
    def boom(name):
        raise ModuleNotFoundError(f"No module named {name!r}", name=name)

    monkeypatch.setattr(pilot.importlib, "import_module", boom)
    state = types.SimpleNamespace(list_episodes=lambda channel: [])
    with pytest.raises(pilot.PilotError, match="research"):
        pilot._discover({}, {"slug": "tech-explainers"}, state, "tech-explainers", None)


def test_discover_validates_what_scout_returns(tmp_path, monkeypatch):
    module = types.SimpleNamespace(discover=lambda channel, config, llm, past: {"topic": "only a topic"})
    monkeypatch.setattr(pilot.importlib, "import_module", lambda name: module)
    state = types.SimpleNamespace(list_episodes=lambda channel: [])
    with pytest.raises(pilot.PilotError, match="angle"):
        pilot._discover({}, {"slug": "tech-explainers"}, state, "tech-explainers", None)


# --- review gate ----------------------------------------------------------


def write_review_fixture(root, research=None, **overrides):
    import hashlib

    research = research or RESEARCH
    episode = root / "episodes" / "demo"
    (episode / "artifacts").mkdir(parents=True)
    (episode / "qa").mkdir()
    (episode / "artifacts" / "final.mp4").write_bytes(b"pilot-mp4")
    digest = hashlib.sha256(b"pilot-mp4").hexdigest()
    script = {
        "title": "The polite Wi-Fi queue",
        "hook": research["hook"],
        "payoff": research["payoff"],
        "beats": [
            {"id": "beat-01", "narration": f"{research['hook']} Every device waits.", "visual": research["opening_visual"]},
            {"id": "beat-02", "narration": f"One slow client spends the turns. {research['payoff']}", "visual": "terminal"},
        ],
        "claims": [{"id": "claim-01", "text": "Wi-Fi 6 tops out at 9.6 Gbps.", "kind": "number"}],
    }
    factcheck = {
        "schema": 2,
        "quote_checked": True,
        "pass": True,
        "claims": [
            {
                "id": "claim-01",
                "text": "Wi-Fi 6 tops out at 9.6 Gbps.",
                "kind": "number",
                "line": "beat-02",
                "verdict": "supported",
                "severity": "high",
                "reason": "Source agrees.",
                "evidence_quote": "Wi-Fi 6 tops out at 9.6 Gbps.",
                "sources": [research["sources"][0]],
            },
            {
                "id": "hook",
                "text": research["hook"],
                "kind": "statement",
                "line": "hook",
                "verdict": "not_checkable",
                "severity": "medium",
                "reason": "Rhetorical framing.",
                "evidence_quote": "",
                "sources": [],
            },
            {
                "id": "payoff",
                "text": research["payoff"],
                "kind": "statement",
                "line": "payoff",
                "verdict": "not_checkable",
                "severity": "medium",
                "reason": "Rhetorical framing.",
                "evidence_quote": "",
                "sources": [],
            },
        ],
        "sources": list(research["sources"]),
    }
    qa = {
        "schema": 1,
        "file": "artifacts/final.mp4",
        "overall": "pass",
        "video_sha256": digest,
        "measured": {"duration_s": 40.0},
    }
    documents = {"script.json": script, "factcheck.json": factcheck, "qa/report.json": qa}
    documents.update(overrides)
    for name, document in documents.items():
        (episode / name).write_text(json.dumps(document), encoding="utf-8")
    (episode / "sources.json").write_text(json.dumps({"schema": 1, "urls": research["sources"]}), encoding="utf-8")
    return episode


def test_review_accepts_a_complete_pilot_episode(tmp_path):
    episode = write_review_fixture(tmp_path)
    assert pilot.review_episode(episode, RESEARCH) == []


def test_review_holds_a_qa_report_without_a_video_hash(tmp_path):
    episode = write_review_fixture(tmp_path)
    qa = json.loads((episode / "qa/report.json").read_text(encoding="utf-8"))
    qa.pop("video_sha256")
    (episode / "qa/report.json").write_text(json.dumps(qa), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("video_sha256" in problem for problem in problems)


def test_review_holds_a_stale_qa_report(tmp_path):
    episode = write_review_fixture(tmp_path)
    qa = json.loads((episode / "qa/report.json").read_text(encoding="utf-8"))
    qa["video_sha256"] = "0" * 64
    (episode / "qa/report.json").write_text(json.dumps(qa), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("stale" in problem for problem in problems)


def test_review_holds_a_verify_that_only_passed_with_skips(tmp_path):
    episode = write_review_fixture(tmp_path)
    qa = json.loads((episode / "qa/report.json").read_text(encoding="utf-8"))
    qa["overall"] = "pass_with_skips"
    (episode / "qa/report.json").write_text(json.dumps(qa), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("overall" in problem for problem in problems)


def test_review_holds_a_hook_that_is_not_spoken_first(tmp_path):
    episode = write_review_fixture(tmp_path)
    script = json.loads((episode / "script.json").read_text(encoding="utf-8"))
    script["beats"][0]["narration"] = "Something else entirely."
    (episode / "script.json").write_text(json.dumps(script), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("spoken first" in problem for problem in problems)


def test_review_holds_a_dropped_payoff(tmp_path):
    episode = write_review_fixture(tmp_path)
    script = json.loads((episode / "script.json").read_text(encoding="utf-8"))
    script.pop("payoff")
    (episode / "script.json").write_text(json.dumps(script), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("payoff" in problem for problem in problems)


def test_review_holds_a_contradicted_claim(tmp_path):
    episode = write_review_fixture(tmp_path)
    factcheck = json.loads((episode / "factcheck.json").read_text(encoding="utf-8"))
    factcheck["claims"][0]["verdict"] = "contradicted"
    (episode / "factcheck.json").write_text(json.dumps(factcheck), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("contradicted" in problem for problem in problems)


def test_review_holds_an_unsupported_number(tmp_path):
    episode = write_review_fixture(tmp_path)
    factcheck = json.loads((episode / "factcheck.json").read_text(encoding="utf-8"))
    factcheck["claims"][0]["verdict"] = "unsupported"
    (episode / "factcheck.json").write_text(json.dumps(factcheck), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("high" in problem for problem in problems)


def test_review_holds_a_supported_claim_without_a_quote_or_pack_citation(tmp_path):
    episode = write_review_fixture(tmp_path)
    factcheck = json.loads((episode / "factcheck.json").read_text(encoding="utf-8"))
    factcheck["claims"][0]["evidence_quote"] = ""
    factcheck["claims"][0]["sources"] = []
    (episode / "factcheck.json").write_text(json.dumps(factcheck), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("quoted evidence" in problem for problem in problems)
    assert any("fetched source" in problem for problem in problems)


def test_review_holds_a_ledger_without_quote_verification(tmp_path):
    episode = write_review_fixture(tmp_path)
    factcheck = json.loads((episode / "factcheck.json").read_text(encoding="utf-8"))
    factcheck.pop("quote_checked")
    (episode / "factcheck.json").write_text(json.dumps(factcheck), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("quote" in problem for problem in problems)


def test_review_holds_a_hook_missing_from_the_ledger(tmp_path):
    episode = write_review_fixture(tmp_path)
    factcheck = json.loads((episode / "factcheck.json").read_text(encoding="utf-8"))
    factcheck["claims"] = [claim for claim in factcheck["claims"] if claim["id"] != "hook"]
    (episode / "factcheck.json").write_text(json.dumps(factcheck), encoding="utf-8")
    problems = pilot.review_episode(episode, RESEARCH)
    assert any("hook" in problem and "fact-checked" in problem for problem in problems)


# --- end to end -----------------------------------------------------------


def test_cli_pilot_writes_validated_inputs_and_a_local_request(factory, tmp_path, monkeypatch, capsys):
    calls = install_fake_stages(monkeypatch)

    def no_network(*args, **kwargs):
        raise AssertionError("the pilot must not send a telegram request")

    monkeypatch.setattr("contentfactory.approval.urllib.request.urlopen", no_network)
    rc = cli.main(["pilot", "demo", "--research", str(research_file(tmp_path))])

    assert rc == 0, capsys.readouterr().err
    episode_dir = factory / "episodes" / "demo"
    research = json.loads((episode_dir / "research.json").read_text(encoding="utf-8"))
    assert research["hook"] == RESEARCH["hook"]
    sources = json.loads((episode_dir / "sources.json").read_text(encoding="utf-8"))
    assert sources["urls"] == RESEARCH["sources"]
    strategy = json.loads((episode_dir / "strategy.json").read_text(encoding="utf-8"))
    assert strategy["topic"] == RESEARCH["topic"]
    assert strategy["hook"] == RESEARCH["hook"]
    assert strategy["payoff"] == RESEARCH["payoff"]
    assert strategy["renderer"] == "hyperframes"

    store = open_store()
    try:
        executed = [row["stage"] for row in store.history("demo") if row["status"] == "done"]
        assert executed == ["script", "factcheck", "storyboard", "narrate", "captions", "compose", "render", "verify"]
        assert "approval" not in executed and "publish" not in executed and "learn" not in executed
    finally:
        store.close()

    request = json.loads((episode_dir / "approval" / "request.json").read_text(encoding="utf-8"))
    assert request["status"] == "pending"
    assert request["video_sha256"] == sha256_file(episode_dir / "artifacts" / "final.mp4")
    assert request["telegram"]["sent"] is False
    assert not (episode_dir / "approval" / "decision.json").exists()
    assert calls["verify"] == 1


def test_cli_pilot_reuses_a_completed_episode_and_rechecks_it(factory, tmp_path, monkeypatch, capsys):
    calls = install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0

    store = open_store()
    try:
        before = len(store.history("demo"))
    finally:
        store.close()
    calls.clear()

    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0

    store = open_store()
    try:
        assert len(store.history("demo")) == before
    finally:
        store.close()
    assert calls == {}
    assert (factory / "episodes" / "demo" / "approval" / "request.json").is_file()


def test_cli_pilot_regenerates_a_missing_sources_file_without_rerunning(factory, tmp_path, monkeypatch, capsys):
    calls = install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0
    (factory / "episodes" / "demo" / "sources.json").unlink()
    calls.clear()

    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0

    assert calls == {}
    sources = json.loads((factory / "episodes" / "demo" / "sources.json").read_text(encoding="utf-8"))
    assert sources["urls"] == RESEARCH["sources"]


def test_cli_pilot_refuses_changed_research_without_touching_the_episode(factory, tmp_path, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0
    stored = (factory / "episodes" / "demo" / "research.json").read_bytes()

    changed = dict(RESEARCH, payoff="A different payoff entirely.")
    other = research_file(tmp_path, changed, name="changed.json")
    rc = cli.main(["pilot", "demo", "--research", str(other)])

    assert rc == 2
    assert "differs" in capsys.readouterr().err
    assert (factory / "episodes" / "demo" / "research.json").read_bytes() == stored


def test_cli_pilot_refuses_a_nonpilot_episode(factory, tmp_path, monkeypatch, capsys):
    store = open_store()
    try:
        store.create_episode("demo", "tech-explainers", "An existing episode", "hyperframes", {})
    finally:
        store.close()

    rc = cli.main(["pilot", "demo", "--research", str(research_file(tmp_path))])

    assert rc == 2
    assert "not a pilot episode" in capsys.readouterr().err
    assert not (factory / "episodes" / "demo" / "research.json").exists()


def test_cli_pilot_refuses_a_duplicate_topic(factory, tmp_path, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "alpha", "--research", str(source)]) == 0

    rc = cli.main(["pilot", "beta", "--research", str(source)])

    assert rc == 3
    assert "already covered" in capsys.readouterr().err
    assert not (factory / "episodes" / "beta" / "research.json").exists()


def test_cli_pilot_refuses_missing_research_data_before_creating_an_episode(factory, tmp_path, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    incomplete = dict(RESEARCH)
    incomplete.pop("payoff")
    source = research_file(tmp_path, incomplete)

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    assert rc == 3
    assert "payoff" in capsys.readouterr().err
    assert not (factory / "episodes" / "demo").exists()
    store = open_store()
    try:
        assert store.list_episodes() == []
    finally:
        store.close()


def test_cli_pilot_refuses_corrupt_stored_research_on_resume(factory, tmp_path, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0
    (factory / "episodes" / "demo" / "research.json").write_text("{}", encoding="utf-8")

    rc = cli.main(["pilot", "demo"])

    assert rc == 3
    assert "topic" in capsys.readouterr().err


def test_cli_pilot_holds_when_a_cached_verify_pass_is_stale(factory, tmp_path, monkeypatch, capsys):
    calls = install_fake_stages(monkeypatch)
    source = research_file(tmp_path)
    assert cli.main(["pilot", "demo", "--research", str(source)]) == 0
    episode_dir = factory / "episodes" / "demo"
    qa = json.loads((episode_dir / "qa/report.json").read_text(encoding="utf-8"))
    qa.pop("video_sha256")
    (episode_dir / "qa/report.json").write_text(json.dumps(qa), encoding="utf-8")
    calls.clear()

    rc = cli.main(["pilot", "demo", "--research", str(source)])

    assert rc == 2
    assert "video_sha256" in capsys.readouterr().err
    assert calls == {}, "a cached pass must be rechecked without rerunning stages"
    assert not (episode_dir / "approval" / "request.json").exists()
    held = json.loads((episode_dir / "approval" / "held.json").read_text(encoding="utf-8"))
    assert any("video_sha256" in problem for problem in held["reasons"])
    store = open_store()
    try:
        assert store.get("demo")["status"] == "held"
    finally:
        store.close()
