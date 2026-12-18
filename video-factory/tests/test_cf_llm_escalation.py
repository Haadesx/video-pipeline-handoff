"""LLM adapter — a length-capped reply is escalated, not returned truncated."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.llm import LLM  # noqa: E402


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *_args):
        return self._raw


def _reply(content: str, finish_reason: str) -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 100},
    }


def _run(monkeypatch, first: dict) -> list[dict]:
    calls: list[dict] = []

    def fake_urlopen(request, timeout=None):
        body = json.loads(request.data.decode("utf-8"))
        calls.append(body)
        if len(calls) == 1:
            return FakeResponse(first)
        return FakeResponse(_reply("OK", "stop"))

    monkeypatch.setattr("contentfactory.llm.urllib.request.urlopen", fake_urlopen)
    config = {
        "providers": {"default": "fake", "fake": {"base_url": "http://fake.test", "model": "m"}},
        "llm": {"timeout_s": 5},
    }
    assert LLM(config).text("probe", "system", "hi", max_tokens=100) == "OK"
    assert len(calls) == 2
    assert calls[1]["max_tokens"] > calls[0]["max_tokens"]
    return calls


def test_empty_length_reply_retries_with_a_bigger_budget(monkeypatch) -> None:
    _run(monkeypatch, _reply("", "length"))


def test_truncated_length_reply_is_also_escalated(monkeypatch) -> None:
    _run(monkeypatch, _reply('{"partial":', "length"))
