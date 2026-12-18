"""Fact-check source packs — known authoritative pages must reach the judge."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.contracts import StageContext  # noqa: E402
from contentfactory.stages import factcheck  # noqa: E402


class FakeLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def json(self, prompt, schema=None, system=None, temperature=None, **kwargs):
        self.prompts.append(prompt)
        if schema and schema.get("required") == ["query"]:
            return {"query": "deepseek cache pricing"}
        return {"verdict": "supported", "reason": "the page states it", "evidence_quote": "cache hit", "sources": ["https://api-docs.deepseek.com/pricing"]}


def test_source_pack_pages_reach_the_judge(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "script.json").write_text(
        json.dumps({"claims": [{"id": "c1", "text": "Cached input is cheaper", "kind": "number"}]}),
        encoding="utf-8",
    )
    (tmp_path / "sources.json").write_text(
        json.dumps({"urls": ["https://api-docs.deepseek.com/pricing"]}), encoding="utf-8"
    )
    monkeypatch.setattr(
        factcheck.search,
        "fetch_text",
        lambda url, max_chars=20000: {
            "url": url,
            "title": "DeepSeek pricing",
            "text": "Cache hit input is $0.006 per million tokens.",
        },
    )
    monkeypatch.setattr(factcheck.search, "evidence_for", lambda query, limit=2: [])
    llm = FakeLLM()
    ctx = StageContext(
        episode_dir=tmp_path, slug="source-pack-test", channel={}, config={}, stage="factcheck", llm=llm
    )
    result = factcheck.run(ctx)
    assert result.metrics["pass"] is True
    judge_prompts = [prompt for prompt in llm.prompts if "Allowed verdicts:" in prompt]
    assert judge_prompts and "https://api-docs.deepseek.com/pricing" in judge_prompts[0]
