"""Direct-route configuration and pricing — DeepSeek Flash beside the Go plan.

The subscription route stays OpenCode Go / deepseek-v4.1-flash and costs $0.
The separately selected DeepSeek API route must name the live catalog model
(deepseek-flash) and price estimates from config/prices.yaml at the published
maximum, never a measured bill. Nothing here calls a real provider.
"""

from __future__ import annotations

import contextlib
import copy
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory import config as cf_config  # noqa: E402
from contentfactory.contracts import CredentialError  # noqa: E402
from contentfactory.llm import LLM, LLMError  # noqa: E402
from contentfactory.state import Store  # noqa: E402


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
    state = {"responses": list(responses), "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 - http.server API
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length) or b"{}")
            state["requests"].append({"path": self.path, "body": body})
            status, payload = (
                state["responses"].pop(0) if state["responses"] else (500, {"error": "no response queued"})
            )
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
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


@pytest.fixture
def store(tmp_path):
    instance = Store(tmp_path / "data" / "factory.db", episodes_dir=tmp_path / "episodes")
    instance.create_episode("demo", "tech-explainers", "pricing probe", "hyperframes", {})
    yield instance
    instance.close()


@pytest.fixture
def live_config():
    return copy.deepcopy(cf_config.load())


def route(config, provider, base_url, monkeypatch):
    entry = config["providers"][provider]
    entry["base_url"] = base_url
    entry["key_env"] = "CF_TEST_KEY"
    entry.pop("key_cmd", None)
    monkeypatch.setenv("CF_TEST_KEY", "test-token-not-real")
    config["providers"]["default"] = provider
    return entry


# --- the real configuration ----------------------------------------------


def test_go_remains_the_default_subscription_route(live_config):
    providers = live_config["providers"]
    assert providers["default"] == "opencode-go"
    go = providers["opencode-go"]
    assert go["model"] == "deepseek-v4.1-flash"
    assert go.get("billing") == "subscription"
    assert "pricing" not in go


def test_direct_deepseek_route_uses_the_live_catalog_model(live_config):
    deepseek = live_config["providers"]["deepseek"]
    assert deepseek["model"] == "deepseek-flash"
    assert deepseek.get("billing") == "metered"
    assert "deepseek-v4.1-flash" not in deepseek["model"]


def test_no_automatic_fallback_route_is_configured(live_config):
    assert "fallback" not in live_config
    assert "fallback_providers" not in live_config
    for entry in live_config["providers"].values():
        if isinstance(entry, dict):
            assert "fallback" not in entry
            assert "fallback_provider" not in entry


def test_prices_yaml_pins_the_published_flash_maximum():
    prices = yaml.safe_load((ROOT / "config" / "prices.yaml").read_text(encoding="utf-8"))
    rates = prices["models"]["deepseek:deepseek-flash"]
    assert rates["input_per_1m"] == pytest.approx(0.30)
    assert rates["output_per_1m"] == pytest.approx(1.20)
    assert prices["reasoning_provider"] == "deepseek:deepseek-flash"


def test_config_loader_attaches_prices_to_the_direct_route(live_config):
    deepseek = live_config["providers"]["deepseek"]
    assert deepseek["pricing"] == {
        "input_per_m": pytest.approx(0.30),
        "output_per_m": pytest.approx(1.20),
    }


def test_direct_route_estimate_is_positive_and_not_marked_unpriced(live_config):
    deepseek = live_config["providers"]["deepseek"]
    cost, estimated = LLM(live_config)._price(
        deepseek, "deepseek-flash", 1_000_000, 1_000_000
    )
    assert cost == pytest.approx(1.50)
    assert estimated is False


# --- adapter behaviour ----------------------------------------------------


def test_subscription_call_records_zero_cost(live_config, store, monkeypatch):
    with fake_provider([(200, completion("ok", prompt=1_000_000, completion=1_000_000))]) as (base, _state):
        entry = route(live_config, "opencode-go", base, monkeypatch)
        llm = LLM(live_config, store=store, episode_slug="demo")
        assert llm.text("script", "s", "p") == "ok"

    assert store.budget_spent("demo") == 0.0
    assert llm.last_cost_estimated is False
    assert entry.get("billing") == "subscription"


def test_direct_call_records_the_estimated_positive_cost(live_config, store, monkeypatch):
    with fake_provider([(200, completion("ok", prompt=1_000_000, completion=1_000_000))]) as (base, _state):
        route(live_config, "deepseek", base, monkeypatch)
        llm = LLM(live_config, store=store, episode_slug="demo")
        assert llm.text("script", "s", "p") == "ok"

    row = store._conn.execute("SELECT * FROM llm_calls").fetchone()
    assert row["provider"] == "deepseek"
    assert row["model"] == "deepseek-flash"
    assert row["cost_usd"] == pytest.approx(1.50)
    assert store.budget_spent("demo") == pytest.approx(1.50)
    assert llm.last_cost_estimated is False


def test_go_provider_error_is_not_retried(live_config, store, monkeypatch):
    with fake_provider([(500, {"error": "boom"}), (200, completion("never"))]) as (base, state):
        route(live_config, "opencode-go", base, monkeypatch)
        llm = LLM(live_config, store=store, episode_slug="demo")
        with pytest.raises(LLMError, match="HTTP 500"):
            llm.text("script", "s", "p")

    assert len(state["requests"]) == 1, "a provider error must not buy a second request"
    assert store.budget_spent("demo") == 0.0


def test_missing_credentials_raise_before_any_request(monkeypatch):
    monkeypatch.delenv("CF_TEST_ABSENT_KEY", raising=False)
    with pytest.raises(CredentialError, match="CF_TEST_ABSENT_KEY"):
        cf_config.resolve_key({"key_env": "CF_TEST_ABSENT_KEY"})


def test_provider_without_a_model_is_rejected():
    config = {
        "providers": {
            "default": "broken",
            "broken": {"base_url": "http://127.0.0.1:1/v1", "key_env": ""},
        },
        "llm": {"timeout_s": 5},
    }
    with pytest.raises(LLMError, match="no model configured"):
        LLM(config).text("script", "s", "p")
