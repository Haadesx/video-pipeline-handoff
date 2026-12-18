"""Unit tests for the factcheck stage (fake LLM + fake search, no network)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import factcheck

EVIDENCE = [
    {
        "url": "https://example.com/wifi",
        "title": "Wi-Fi airtime",
        "text": "Wi-Fi 6 tops out at 9.6 Gbps under ideal lab conditions.",
        "snippet": "Wi-Fi 6 tops out at 9.6 Gbps.",
    }
]


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def json(self, prompt, schema=None, system=None, temperature=None, **kwargs):
        self.calls.append(
            {"prompt": prompt, "schema": schema, "system": system, "temperature": temperature}
        )
        if isinstance(schema, dict) and schema.get("required") == ["query"]:
            return {"query": "wifi airtime"}
        if not self.responses:
            raise AssertionError("FakeLLM ran out of responses")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class StageSignatureLLM:
    """Matches the production adapter: json(stage, system, prompt, schema, ...)."""

    def __init__(self, response):
        self.response = response
        self.calls: list[dict] = []

    def json(self, stage, system, prompt, schema, model=None, temperature=None):
        self.calls.append(
            {
                "stage": stage,
                "system": system,
                "prompt": prompt,
                "schema": schema,
                "temperature": temperature,
            }
        )
        if isinstance(schema, dict) and schema.get("required") == ["query"]:
            return {"query": "wifi airtime"}
        return self.response


def _judge_calls(llm) -> list[dict]:
    return [
        call for call in llm.calls
        if isinstance(call.get("schema"), dict)
        and call["schema"].get("required") == ["verdict", "reason", "evidence_quote"]
    ]


def _context(tmp_path: Path, script=None, llm=None, channel=None) -> tuple[StageContext, Path]:
    episode_dir = tmp_path / "episodes" / "demo"
    episode_dir.mkdir(parents=True, exist_ok=True)
    if script is not None:
        (episode_dir / "script.json").write_text(json.dumps(script), encoding="utf-8")
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="demo",
        channel=channel or {"factcheck": {"sources_per_claim": 2}},
        config={},
        stage="factcheck",
        log=lambda _message: None,
        llm=llm,
    )
    return ctx, episode_dir


def _script(claims) -> dict:
    return {
        "title": "Why Wi-Fi airtime matters",
        "beats": [
            {
                "id": "b1",
                "narration": "Wi-Fi 6 tops out at 9.6 Gbps on paper.",
                "claims": claims,
            }
        ],
    }


def _judge(verdict="supported", sources=None, quote="Wi-Fi 6 tops out at 9.6 Gbps", reason="Source agrees."):
    payload = {"verdict": verdict, "reason": reason, "evidence_quote": quote}
    if sources is not None:
        payload["sources"] = sources
    return payload


@pytest.fixture
def fake_evidence(monkeypatch):
    monkeypatch.setattr(
        factcheck.search, "evidence_for", lambda query, limit=2: [dict(item) for item in EVIDENCE]
    )
    return EVIDENCE


def test_supported_claim_passes_and_records_sources(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://example.com/wifi"])])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.skipped is None
    assert result.artifact == "factcheck.json"
    assert result.metrics["pass"] is True
    assert result.metrics["flags"] == []

    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert document["pass"] is True
    assert document["checked_at"]
    assert document["sources"] == ["https://example.com/wifi"]
    assert len(document["claims"]) == 1
    recorded = document["claims"][0]
    assert recorded["id"] == "c1"
    assert recorded["text"] == "Wi-Fi 6 tops out at 9.6 Gbps"
    assert recorded["verdict"] == "supported"
    assert recorded["severity"] == "high"
    assert recorded["evidence_quote"] == "Wi-Fi 6 tops out at 9.6 Gbps"
    assert recorded["sources"] == ["https://example.com/wifi"]


def test_contradicted_claim_fails_the_gate(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 96 Gbps", "kind": "mechanism"}
    llm = FakeLLM([_judge(verdict="contradicted", sources=["https://example.com/wifi"])])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    assert result.metrics["flags"] == ["c1:contradicted"]
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert document["pass"] is False


def test_unsupported_number_claim_fails_the_gate(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 7 ships at 46 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(verdict="unsupported", quote="")])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False
    assert result.metrics["flags"] == ["c1:unsupported"]


def test_unsupported_statement_passes_the_gate(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi feels slow when many devices are active", "kind": "statement"}
    llm = FakeLLM([_judge(verdict="unsupported", quote="")])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert document["claims"][0]["severity"] == "medium"


def test_not_checkable_claim_passes_without_sources(tmp_path, fake_evidence):
    claim = {"text": "Airtime is the real currency", "kind": "statement"}
    llm = FakeLLM([_judge(verdict="not_checkable", quote="", reason="No measurable assertion.")])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    document = json.loads((ctx.path("factcheck.json")).read_text(encoding="utf-8"))
    assert document["claims"][0]["verdict"] == "not_checkable"
    assert document["claims"][0]["sources"] == []


def test_invented_source_url_is_dropped(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://invented.example/fake-article"])])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    factcheck.run(ctx)

    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    recorded = document["claims"][0]
    assert "https://invented.example/fake-article" not in recorded["sources"]
    assert set(recorded["sources"]) <= {item["url"] for item in EVIDENCE}
    assert document["sources"] == ["https://example.com/wifi"]


def test_mixed_real_and_invented_sources_keeps_only_fetched(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM(
        [
            _judge(
                sources=[
                    "https://invented.example/fake-article",
                    "https://example.com/wifi",
                ]
            )
        ]
    )
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    factcheck.run(ctx)

    recorded = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))["claims"][0]
    assert recorded["sources"] == ["https://example.com/wifi"]


def test_claims_are_extracted_when_script_has_none(tmp_path, fake_evidence):
    script = {
        "title": "Wi-Fi airtime",
        "beats": [
            {"id": "b1", "narration": "Wi-Fi 6 tops out at 9.6 Gbps and launched in 2019."}
        ],
    }
    llm = FakeLLM(
        [
            {
                "claims": [
                    {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"},
                    {"text": "Wi-Fi 6 launched in 2019", "kind": "date"},
                ]
            },
            _judge(sources=["https://example.com/wifi"]),
            _judge(sources=["https://example.com/wifi"]),
        ]
    )
    ctx, episode_dir = _context(tmp_path, script, llm)

    result = factcheck.run(ctx)

    assert len(_judge_calls(llm)) == 2
    extraction = llm.calls[0]
    assert extraction["schema"]["required"] == ["claims"]
    assert extraction["schema"]["types"]["claims"] == "list"
    assert "Wi-Fi 6 tops out at 9.6 Gbps and launched in 2019." in extraction["prompt"]

    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert [item["text"] for item in document["claims"]] == [
        "Wi-Fi 6 tops out at 9.6 Gbps",
        "Wi-Fi 6 launched in 2019",
    ]
    assert [item["id"] for item in document["claims"]] == ["c1", "c2"]
    assert result.metrics["pass"] is True


def test_existing_claims_skip_extraction(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://example.com/wifi"])])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    factcheck.run(ctx)

    judges = _judge_calls(llm)
    assert len(judges) == 1
    assert judges[0]["schema"]["types"]["verdict"] == "str"


def test_judge_prompt_contains_claim_and_evidence(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://example.com/wifi"])])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    factcheck.run(ctx)

    prompt = _judge_calls(llm)[0]["prompt"]
    assert "Wi-Fi 6 tops out at 9.6 Gbps" in prompt
    assert "https://example.com/wifi" in prompt
    assert "supported|contradicted|unsupported|not_checkable" in prompt


def test_search_query_uses_claim_text(tmp_path, fake_evidence, monkeypatch):
    queries: list[str] = []

    def record(query, limit=2):
        queries.append(query)
        return [dict(item) for item in EVIDENCE]

    monkeypatch.setattr(factcheck.search, "evidence_for", record)
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://example.com/wifi"])])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    factcheck.run(ctx)

    assert queries == ["wifi airtime"], "the stage must send a short query, not the claim sentence"


def test_search_failure_becomes_not_checkable_without_invented_sources(tmp_path, monkeypatch):
    def boom(query, limit=2):
        raise factcheck.search.SearchError("search backend offline")

    monkeypatch.setattr(factcheck.search, "evidence_for", boom)
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(verdict="not_checkable", quote="", reason="No evidence could be retrieved.")])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    recorded = document["claims"][0]
    assert recorded["verdict"] == "not_checkable"
    assert recorded["sources"] == []
    assert "no evidence" in _judge_calls(llm)[0]["prompt"].lower()


def test_multiple_claims_all_judged_and_sources_deduped(tmp_path, fake_evidence):
    claims = [
        {"id": "n1", "text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"},
        {"text": "Wi-Fi 6 launched in 2019", "kind": "date"},
    ]
    llm = FakeLLM(
        [
            _judge(sources=["https://example.com/wifi"]),
            _judge(verdict="unsupported", quote="", sources=[]),
        ]
    )
    ctx, episode_dir = _context(tmp_path, _script(claims), llm)

    result = factcheck.run(ctx)

    assert len(_judge_calls(llm)) == 2
    assert result.metrics["pass"] is False
    assert result.metrics["flags"] == ["c2:unsupported"]
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in document["claims"]] == ["n1", "c2"]
    assert document["sources"] == ["https://example.com/wifi"]


def test_no_claims_anywhere_passes_trivially(tmp_path):
    script = {"title": "Opinion piece", "beats": [{"id": "b1", "narration": "I like Wi-Fi."}]}
    llm = FakeLLM([{"claims": []}])
    ctx, episode_dir = _context(tmp_path, script, llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    document = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))
    assert document["claims"] == []
    assert document["sources"] == []


def test_unsupported_mechanism_is_a_warning_not_a_block(tmp_path, fake_evidence):
    claim = {"text": "Routers use CSMA/CA before transmitting", "kind": "mechanism"}
    llm = FakeLLM([_judge(verdict="unsupported", quote="")])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True, "a mechanism without direct evidence is a warning, not a falsehood"


def test_contradicted_mechanism_still_fails_the_gate(tmp_path, fake_evidence):
    claim = {"text": "Routers transmit without listening", "kind": "mechanism"}
    llm = FakeLLM([_judge(verdict="contradicted", sources=["https://example.com/wifi"])])
    ctx, _episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is False


def test_supported_verdict_with_no_fetched_evidence_is_downgraded(tmp_path, monkeypatch):
    monkeypatch.setattr(factcheck.search, "evidence_for", lambda query, limit=2: [])
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = FakeLLM([_judge(sources=["https://invented.example/fake"], quote="invented quote")])
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    recorded = json.loads((episode_dir / "factcheck.json").read_text(encoding="utf-8"))["claims"][0]
    assert recorded["verdict"] == "not_checkable"
    assert recorded["sources"] == []
    assert recorded["evidence_quote"] == ""


def test_llm_adapter_matches_production_json_signature(tmp_path, fake_evidence):
    claim = {"text": "Wi-Fi 6 tops out at 9.6 Gbps", "kind": "number"}
    llm = StageSignatureLLM(_judge(sources=["https://example.com/wifi"]))
    ctx, episode_dir = _context(tmp_path, _script([claim]), llm)

    result = factcheck.run(ctx)

    assert result.metrics["pass"] is True
    assert len(llm.calls) == 2
    judge_calls = [call for call in llm.calls if call["schema"].get("required") == ["verdict", "reason", "evidence_quote"]]
    assert len(judge_calls) == 1
    assert judge_calls[0]["stage"] == "factcheck"
    assert "Wi-Fi 6 tops out at 9.6 Gbps" in judge_calls[0]["prompt"]
    assert (episode_dir / "factcheck.json").is_file()


def test_missing_script_raises_stage_error(tmp_path):
    ctx, _episode_dir = _context(tmp_path, None, FakeLLM([]))

    with pytest.raises(StageError, match="script.json"):
        factcheck.run(ctx)


def test_missing_llm_raises_stage_error(tmp_path):
    ctx, _episode_dir = _context(
        tmp_path, _script([{"text": "a claim", "kind": "statement"}]), None
    )

    with pytest.raises(StageError, match="llm"):
        factcheck.run(ctx)
