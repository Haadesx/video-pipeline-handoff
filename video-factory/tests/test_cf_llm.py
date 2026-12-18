"""LLM adapter tests: OpenAI-compatible HTTP, JSON extraction, budget and logging.

A localhost http.server stands in for the provider; no external network is used.
"""

from __future__ import annotations

import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from contentfactory.llm import BudgetExceeded, LLM, LLMError, extract_json_object
from contentfactory.state import Store


def usage(prompt=10, completion=5, cached=0):
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "prompt_tokens_details": {"cached_tokens": cached},
    }


def completion(text, **kw):
    return {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": usage(**kw)}


@contextlib.contextmanager
def fake_provider(responses):
    """Serve canned (status, payload) responses and record request bodies."""
    state = {"responses": list(responses), "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 - http.server API
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            state["requests"].append(
                {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
            )
            status, payload = state["responses"].pop(0) if state["responses"] else (500, {"error": "no response queued"})
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):  # silence test output
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def config_for(base_url, **provider):
    entry = {"base_url": base_url, "key_env": "", "model": "test-model", "billing": "subscription"}
    entry.update(provider)
    return {
        "providers": {"default": "test", "test": entry},
        "llm": {"timeout_s": 10, "max_attempts": 2, "temperature": {"strategy": 0.7, "factcheck": 0.2}},
        "budget": {"per_video_usd": 10.0, "hard_stop": True},
    }


@pytest.fixture
def store(tmp_path):
    instance = Store(tmp_path / "data" / "factory.db", episodes_dir=tmp_path / "episodes")
    instance.create_episode("demo", "tech-explainers", "test topic", "hyperframes", {})
    yield instance
    instance.close()


def test_text_posts_an_openai_compatible_payload_and_returns_content():
    with fake_provider([(200, completion("hello world"))]) as (base, state):
        llm = LLM(config_for(base))
        reply = llm.text("strategy", "you are terse", "say hello")

    assert reply == "hello world"
    request = state["requests"][0]
    assert request["path"] == "/v1/chat/completions"
    body = request["body"]
    assert body["model"] == "test-model"
    assert body["messages"][0] == {"role": "system", "content": "you are terse"}
    assert body["messages"][1] == {"role": "user", "content": "say hello"}
    assert body["temperature"] == 0.7
    assert body["max_tokens"] == 1200
    assert "authorization" not in request["headers"]


def test_key_env_is_sent_as_bearer_without_leaking(monkeypatch):
    monkeypatch.setenv("CF_TEST_KEY", "super-secret-token")
    with fake_provider([(200, completion("ok"))]) as (base, state):
        llm = LLM(config_for(base, key_env="CF_TEST_KEY"))
        llm.text("script", "s", "p")

    assert state["requests"][0]["headers"]["authorization"] == "Bearer super-secret-token"


def test_http_error_raises_one_line_error_without_secrets(monkeypatch):
    monkeypatch.setenv("CF_TEST_KEY", "super-secret-token")
    with fake_provider([(500, {"error": "boom"})]) as (base, _state):
        llm = LLM(config_for(base, key_env="CF_TEST_KEY"))
        with pytest.raises(LLMError) as caught:
            llm.text("script", "s", "p")

    message = str(caught.value)
    assert "test" in message
    assert "HTTP 500" in message
    assert "super-secret-token" not in message


def test_successful_call_is_logged_with_tokens_and_metered_cost(store):
    with fake_provider([(200, completion("ok", prompt=1_000_000, completion=500_000, cached=250_000))]) as (base, _):
        llm = LLM(
            config_for(
                base,
                billing="metered",
                pricing={"input_per_m": 1.0, "output_per_m": 2.0},
            ),
            store=store,
            episode_slug="demo",
        )
        llm.text("script", "s", "p")

    row = store._conn.execute("SELECT * FROM llm_calls").fetchone()
    assert row["episode_id"] is not None
    assert row["stage"] == "script"
    assert row["provider"] == "test"
    assert row["model"] == "test-model"
    assert row["prompt_tokens"] == 1_000_000
    assert row["cached_tokens"] == 250_000
    assert row["completion_tokens"] == 500_000
    assert row["cost_usd"] == pytest.approx(2.0)
    assert row["duration_ms"] >= 0
    assert store.budget_spent("demo") == pytest.approx(2.0)


def test_subscription_provider_costs_zero(store):
    with fake_provider([(200, completion("ok", prompt=999_999, completion=999_999))]) as (base, _):
        llm = LLM(config_for(base, billing="subscription"), store=store, episode_slug="demo")
        llm.text("script", "s", "p")
    assert store.budget_spent("demo") == 0.0
    assert llm.last_cost_estimated is False


def test_metered_provider_without_pricing_costs_zero_and_is_marked_estimated(store):
    with fake_provider([(200, completion("ok", prompt=1000, completion=1000))]) as (base, _):
        llm = LLM(config_for(base, billing="metered"), store=store, episode_slug="demo")
        llm.text("script", "s", "p")
    assert store.budget_spent("demo") == 0.0
    assert llm.last_cost_estimated is True


def test_json_parses_a_fenced_object():
    reply = 'Sure.\n```json\n{"topic": "dns", "count": 2}\n```\nDone.'
    with fake_provider([(200, completion(reply))]) as (base, _):
        result = LLM(config_for(base)).json(
            "strategy",
            "s",
            "p",
            {"required": ["topic", "count"], "types": {"topic": "str", "count": "int"}},
        )
    assert result == {"topic": "dns", "count": 2}


def test_json_retries_once_with_the_error_appended():
    with fake_provider([(200, completion("no json here")), (200, completion('{"ok": true}'))]) as (base, state):
        result = LLM(config_for(base)).json("factcheck", "s", "p", {"required": ["ok"], "types": {"ok": "bool"}})

    assert result == {"ok": True}
    assert len(state["requests"]) == 2
    second = state["requests"][1]["body"]["messages"][-1]["content"]
    assert second.startswith("p")
    assert "invalid" in second.lower()


def test_json_raises_after_two_invalid_replies():
    with fake_provider([(200, completion("nope")), (200, completion("still nope"))]) as (base, state):
        with pytest.raises(LLMError, match="2 attempts"):
            LLM(config_for(base)).json("script", "s", "p", {"required": ["x"], "types": {"x": "str"}})
    assert len(state["requests"]) == 2


def test_json_rejects_a_wrong_type_then_recovers():
    with fake_provider([(200, completion('{"count": "three"}')), (200, completion('{"count": 3}'))]) as (base, state):
        result = LLM(config_for(base)).json("script", "s", "p", {"required": ["count"], "types": {"count": "int"}})
    assert result == {"count": 3}
    assert "int" in state["requests"][1]["body"]["messages"][-1]["content"]


def test_budget_is_checked_before_the_http_call(store):
    store.record_llm("demo", "script", "p", "m", cost_usd=0.75)
    cfg = config_for("http://127.0.0.1:1/v1")
    cfg["budget"] = {"per_video_usd": 0.5, "hard_stop": True}
    with fake_provider([(200, completion("never"))]) as (base, state):
        cfg["providers"]["test"]["base_url"] = base
        with pytest.raises(BudgetExceeded, match="budget"):
            LLM(cfg, store=store, episode_slug="demo").text("script", "s", "p")
        assert state["requests"] == []


def test_non_hard_stop_budget_proceeds(store):
    store.record_llm("demo", "script", "p", "m", cost_usd=0.75)
    with fake_provider([(200, completion("ok"))]) as (base, _):
        cfg = config_for(base)
        cfg["budget"] = {"per_video_usd": 0.5, "hard_stop": False}
        assert LLM(cfg, store=store, episode_slug="demo").text("script", "s", "p") == "ok"


def test_extract_json_object_finds_the_first_object():
    assert extract_json_object('prefix ```json\n{"a": {"b": 1}}\n``` suffix') == '{"a": {"b": 1}}'
    assert extract_json_object('noise {"x": "}"} noise') == '{"x": "}"}'
    with pytest.raises(LLMError, match="JSON"):
        extract_json_object("no object at all")
