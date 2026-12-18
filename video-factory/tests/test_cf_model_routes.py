"""Model-neutral LLM routes: plan validation, four protocols, budget and cache identity.

Every provider response is a mocked HTTP transport (monkeypatched urlopen):
deterministic, offline, no credentials and no sockets.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest
import yaml

from contentfactory import model_routes
from contentfactory.config import load
from contentfactory.contracts import CredentialError, StageContext
from contentfactory.llm import BudgetExceeded, LLM, LLMError
from contentfactory.pipeline import stage_input_hash
from contentfactory.stages import script as script_stage
from contentfactory.stages import strategy as strategy_stage
from contentfactory.state import Store

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"

BASE = "http://fake.test/v1"
CHANNEL = yaml.safe_load((REPO / "config" / "channels" / "tech-explainers.yaml").read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")
        self.status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *_args):
        return self._raw


class Transport:
    def __init__(self, monkeypatch, responses):
        self.responses = list(responses)
        self.requests = []
        monkeypatch.setattr(model_routes.urllib.request, "urlopen", self._urlopen)

    def _urlopen(self, request, timeout=None):
        body = json.loads(request.data.decode("utf-8"))
        self.requests.append(
            {
                "url": request.full_url,
                "path": "/" + request.full_url.split("://", 1)[1].split("/", 1)[1],
                "headers": {key.lower(): value for key, value in request.header_items()},
                "body": body,
            }
        )
        status, payload = self.responses.pop(0) if self.responses else (500, {"error": "no response queued"})
        if status >= 400:
            raw = json.dumps(payload).encode("utf-8")
            raise urllib.error.HTTPError(request.full_url, status, "provider error", {}, io.BytesIO(raw))
        return FakeResponse(payload)


def transport(monkeypatch, *responses):
    return Transport(monkeypatch, responses)


@pytest.fixture(autouse=True)
def route_credentials(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")


def provider(model="alpha-model", billing="subscription", base=BASE, **extra):
    entry = {"base_url": base, "key_env": "", "model": model}
    if billing is not None:
        entry["billing"] = billing
    entry.update(extra)
    return entry


def config(routes=None, providers=None, budget=None):
    table = {
        "default": "legacy",
        "legacy": provider("legacy-model"),
        "alpha": provider("alpha-model", key_env="CF_ALPHA_KEY"),
        "beta": provider(
            "beta-model",
            billing="metered",
            pricing={"input_per_m": 1.0, "output_per_m": 2.0},
        ),
        "local": provider("local-model", billing="local"),
    }
    table.update(providers or {})
    document = {
        "providers": table,
        "llm": {"timeout_s": 5, "temperature": {"strategy": 0.3}},
    }
    if routes is not None:
        document["llm"]["routes"] = routes
    if budget is not None:
        document["budget"] = budget
    return document


def chat_ok(text="hello", finish="stop", prompt=10, completion=5, cached=0, reasoning=0):
    return (
        200,
        {
            "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": finish}],
            "usage": {
                "prompt_tokens": prompt,
                "completion_tokens": completion,
                "prompt_tokens_details": {"cached_tokens": cached},
                "completion_tokens_details": {"reasoning_tokens": reasoning},
            },
        },
    )


def responses_ok(text="hello from responses"):
    return (
        200,
        {
            "status": "completed",
            "output": [
                {"type": "reasoning", "summary": [{"type": "summary_text", "text": "hidden chain"}]},
                {"type": "message", "content": [{"type": "output_text", "text": text}]},
            ],
            "usage": {
                "input_tokens": 12,
                "output_tokens": 4,
                "input_tokens_details": {"cached_tokens": 3},
                "output_tokens_details": {"reasoning_tokens": 2},
            },
        },
    )


def anthropic_ok(text="hello from anthropic"):
    return (
        200,
        {
            "content": [
                {"type": "thinking", "thinking": "hidden chain"},
                {"type": "text", "text": text},
            ],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 11, "output_tokens": 5, "cache_read_input_tokens": 7},
        },
    )


def gemini_ok(text="hello from gemini"):
    return (
        200,
        {
            "candidates": [
                {
                    "content": {"parts": [{"text": "hidden chain", "thought": True}, {"text": text}]},
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 9,
                "candidatesTokenCount": 6,
                "cachedContentTokenCount": 2,
                "thoughtsTokenCount": 5,
            },
        },
    )


@pytest.fixture
def store(tmp_path):
    instance = Store(tmp_path / "data" / "factory.db", episodes_dir=tmp_path / "episodes")
    instance.create_episode("demo", "tech-explainers", "a demo topic", "hyperframes", {})
    yield instance
    instance.close()


# --- plan command: validation, no network, no auth ------------------------


def test_plan_lists_effective_routes_without_network_or_auth(monkeypatch):
    cfg = config(
        routes={
            "strategy": {"provider": "alpha"},
            "script": {"provider": "beta", "model": "beta-model", "protocol": "responses"},
        }
    )
    monkeypatch.setattr(
        model_routes, "resolve_key", lambda entry: (_ for _ in ()).throw(AssertionError("credential resolver called"))
    )
    monkeypatch.setattr(
        model_routes.urllib.request,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network called")),
    )

    document = model_routes.plan(cfg)

    routes = {item["stage"]: item for item in document.get("routes") or []}
    strategy = routes.get("strategy") or {}
    script = routes.get("script") or {}
    assert strategy.get("provider") == "alpha"
    assert strategy.get("model") == "alpha-model"
    assert strategy.get("protocol") == "chat"
    assert script.get("protocol") == "responses"
    assert document.get("fallback", {}).get("provider") == "legacy"


def test_plan_command_runs_without_credentials(tmp_path):
    root = tmp_path / "factory"
    (root / "config").mkdir(parents=True)
    cfg_path = root / "config" / "content_factory.yaml"
    cfg_path.write_text((REPO / "config" / "content_factory.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    document = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    document["providers"]["opencode-go"]["key_cmd"] = "/nonexistent/credential-tool --json"
    document["llm"]["routes"] = {"strategy": {"provider": "opencode-go"}}
    cfg_path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    env = {
        "CF_ROOT": str(root),
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PATH": "/usr/bin:/bin",
    }
    completed = subprocess.run(
        [sys.executable, "-m", "contentfactory.model_routes"],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    assert "strategy" in completed.stdout
    assert "provider=opencode-go" in completed.stdout
    assert "protocol=chat" in completed.stdout


def test_plan_reports_provider_default_when_no_routes():
    document = model_routes.plan(config())
    assert document["routes"] == []
    assert document["fallback"]["provider"] == "legacy"
    assert "providers.default" in model_routes.render_plan(document)


def test_plan_rejects_unknown_stage_key():
    with pytest.raises(model_routes.RouteError, match="unknown stage"):
        model_routes.plan(config(routes={"stratgy": {"provider": "alpha"}}))


def test_plan_rejects_unknown_provider():
    with pytest.raises(model_routes.RouteError, match="unknown provider"):
        model_routes.plan(config(routes={"strategy": {"provider": "alhpa"}}))


def test_plan_rejects_unknown_protocol():
    with pytest.raises(model_routes.RouteError, match="protocol"):
        model_routes.plan(config(routes={"strategy": {"provider": "alpha", "protocol": "grpc"}}))


def test_plan_rejects_missing_model():
    with pytest.raises(model_routes.RouteError, match="model"):
        model_routes.plan(config(providers={"alpha": provider(None)}, routes={"strategy": {"provider": "alpha"}}))


def test_plan_rejects_unsupported_route_override():
    with pytest.raises(model_routes.RouteError, match="override"):
        model_routes.plan(config(routes={"strategy": {"provider": "alpha", "temperature": 0.2}}))


def test_plan_rejects_metered_route_without_price():
    cfg = config(
        providers={"alpha": provider("alpha-model", billing="metered")},
        routes={"strategy": {"provider": "alpha"}},
    )
    with pytest.raises(model_routes.RouteError, match="price"):
        model_routes.plan(cfg)


def test_plan_rejects_provider_without_explicit_billing():
    with pytest.raises(model_routes.RouteError, match="billing"):
        model_routes.plan(config(providers={"alpha": provider(billing=None)}, routes={"strategy": {"provider": "alpha"}}))


def test_plan_rejects_conflicting_route_and_provider_protocol():
    cfg = config(
        providers={"alpha": provider(protocol="anthropic")},
        routes={"strategy": {"provider": "alpha", "protocol": "responses"}},
    )
    with pytest.raises(model_routes.RouteError, match="conflict"):
        model_routes.plan(cfg)


def test_plan_rejects_routes_that_are_not_a_mapping():
    cfg = config(routes=["strategy"])
    with pytest.raises(model_routes.RouteError, match="mapping"):
        model_routes.plan(cfg)


def test_plan_rejects_non_string_stage_keys():
    cfg = config(routes={7: {"provider": "alpha"}})
    with pytest.raises(model_routes.RouteError, match="unknown stage"):
        model_routes.plan(cfg)


def test_plan_rejects_non_string_route_keys():
    cfg = config(routes={"strategy": {1: "extra", "provider": "alpha"}})
    with pytest.raises(model_routes.RouteError, match="override"):
        model_routes.plan(cfg)


# --- route resolution -----------------------------------------------------


def test_exact_stage_beats_default_and_scout_covers_prefixed_stages():
    cfg = config(
        routes={
            "scout": {"provider": "alpha"},
            "strategy": {"provider": "local"},
            "default": {"provider": "beta"},
        }
    )
    assert model_routes.effective_route(cfg, "scout_hooks").provider == "alpha"
    assert model_routes.effective_route(cfg, "strategy").provider == "local"
    assert model_routes.effective_route(cfg, "script").provider == "beta"


def test_no_routes_leaves_effective_route_none(monkeypatch):
    assert model_routes.effective_route(config(), "strategy") is None


def test_no_routes_keeps_legacy_chat_request(monkeypatch):
    proxy = transport(monkeypatch, chat_ok("legacy"))
    monkeypatch.setattr("contentfactory.llm.urllib.request.urlopen", proxy._urlopen)

    reply = LLM(config()).text("strategy", "s", "p")

    assert reply == "legacy"
    assert proxy.requests[0]["path"] == "/v1/chat/completions"
    assert proxy.requests[0]["body"]["model"] == "legacy-model"


def test_unknown_route_key_refuses_before_transport(monkeypatch):
    proxy = transport(monkeypatch, chat_ok())
    llm = LLM(config(routes={"stratgy": {"provider": "alpha"}}))

    with pytest.raises(LLMError, match="unknown stage"):
        llm.text("strategy", "s", "p")

    assert proxy.requests == []


# --- protocol transports --------------------------------------------------


def test_chat_route_posts_route_model_with_bearer_and_extra_headers(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")
    proxy = transport(monkeypatch, chat_ok("routed hello"))
    cfg = config(
        providers={"alpha": provider(key_env="CF_ALPHA_KEY", extra_headers={"x-opencode-session": "content-factory"})},
        routes={"strategy": {"provider": "alpha"}},
    )

    reply = LLM(cfg).text("strategy", "you are terse", "say hello", max_tokens=64)

    assert reply == "routed hello"
    request = proxy.requests[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["headers"]["authorization"] == "Bearer alpha-secret"
    assert request["headers"]["x-opencode-session"] == "content-factory"
    assert request["body"]["model"] == "alpha-model"
    assert request["body"]["messages"] == [
        {"role": "system", "content": "you are terse"},
        {"role": "user", "content": "say hello"},
    ]
    assert request["body"]["temperature"] == 0.3
    assert request["body"]["max_tokens"] == 64


def test_chat_route_preserves_key_cmd_credentials(monkeypatch, tmp_path):
    script = tmp_path / "token.py"
    script.write_text('import json\nprint(json.dumps({"token": "cmd-token"}))\n', encoding="utf-8")
    proxy = transport(monkeypatch, chat_ok("ok"))
    cfg = config(
        providers={"alpha": provider(key_cmd=f"{sys.executable} {script}")},
        routes={"strategy": {"provider": "alpha"}},
    )

    LLM(cfg).text("strategy", "s", "p")

    assert proxy.requests[0]["headers"]["authorization"] == "Bearer cmd-token"


def test_chat_route_joins_multipart_text_and_never_returns_thoughts(monkeypatch):
    payload = (
        200,
        {
            "choices": [
                {
                    "message": {
                        "content": [
                            {"type": "text", "text": "part one "},
                            {"type": "thinking", "thinking": "hidden chain"},
                            {"type": "output_text", "text": "part two"},
                        ]
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        },
    )
    transport(monkeypatch, payload)

    reply = LLM(config(routes={"strategy": {"provider": "alpha"}})).text("strategy", "s", "p")

    assert reply == "part one part two"
    assert "hidden chain" not in reply


def test_responses_route_posts_store_false_and_parses_output_text(monkeypatch):
    proxy = transport(monkeypatch, responses_ok())
    llm = LLM(config(routes={"script": {"provider": "alpha", "protocol": "responses"}}))

    reply = llm.text("script", "system text", "user text", max_tokens=99)

    assert reply == "hello from responses"
    request = proxy.requests[0]
    assert request["path"] == "/v1/responses"
    assert request["body"]["model"] == "alpha-model"
    assert request["body"]["store"] is False
    assert request["body"]["instructions"] == "system text"
    assert request["body"]["input"] == "user text"
    assert request["body"]["max_output_tokens"] == 99
    assert llm.last_usage == {
        "prompt_tokens": 12,
        "completion_tokens": 4,
        "cached_tokens": 3,
        "reasoning_tokens": 2,
    }


def test_responses_route_rejects_an_incomplete_run(monkeypatch):
    transport(
        monkeypatch,
        (200, {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": []}),
    )
    llm = LLM(config(routes={"script": {"provider": "alpha", "protocol": "responses"}}))

    with pytest.raises(LLMError, match="incomplete"):
        llm.text("script", "s", "p")


def test_anthropic_route_uses_messages_endpoint_and_key_header(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")
    proxy = transport(monkeypatch, anthropic_ok())
    llm = LLM(config(routes={"critique": {"provider": "alpha", "protocol": "anthropic"}}))

    reply = llm.text("critique", "be strict", "review this", max_tokens=77)

    assert reply == "hello from anthropic"
    request = proxy.requests[0]
    assert request["path"] == "/v1/messages"
    assert request["headers"]["x-api-key"] == "alpha-secret"
    assert request["headers"]["anthropic-version"] == "2023-06-01"
    assert request["body"]["system"] == "be strict"
    assert request["body"]["messages"] == [{"role": "user", "content": "review this"}]
    assert request["body"]["max_tokens"] == 77
    assert llm.last_usage == {
        "prompt_tokens": 11,
        "completion_tokens": 5,
        "cached_tokens": 7,
        "reasoning_tokens": 0,
    }


def test_anthropic_truncation_is_rejected(monkeypatch):
    transport(monkeypatch, (200, {"content": [{"type": "text", "text": "cut"}], "stop_reason": "max_tokens"}))
    llm = LLM(config(routes={"critique": {"provider": "alpha", "protocol": "anthropic"}}))

    with pytest.raises(LLMError, match="incomplete"):
        llm.text("critique", "s", "p")


def test_gemini_route_uses_generate_content_and_skips_thought_parts(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")
    proxy = transport(monkeypatch, gemini_ok())
    llm = LLM(config(routes={"direction": {"provider": "alpha", "model": "gemini-2.5-flash", "protocol": "gemini"}}))

    reply = llm.text("direction", "system text", "user text", max_tokens=55)

    assert reply == "hello from gemini"
    request = proxy.requests[0]
    assert request["path"] == "/v1/models/gemini-2.5-flash:generateContent"
    assert request["headers"]["x-goog-api-key"] == "alpha-secret"
    assert request["body"]["systemInstruction"] == {"parts": [{"text": "system text"}]}
    assert request["body"]["contents"] == [{"role": "user", "parts": [{"text": "user text"}]}]
    assert request["body"]["generationConfig"] == {"temperature": 0.7, "maxOutputTokens": 55}
    assert llm.last_usage == {
        "prompt_tokens": 9,
        "completion_tokens": 6,
        "cached_tokens": 2,
        "reasoning_tokens": 5,
    }


def test_gemini_block_reason_is_rejected(monkeypatch):
    transport(monkeypatch, (200, {"promptFeedback": {"blockReason": "SAFETY"}, "candidates": []}))
    llm = LLM(config(routes={"direction": {"provider": "alpha", "protocol": "gemini"}}))

    with pytest.raises(LLMError, match="blocked"):
        llm.text("direction", "s", "p")


def test_unselected_provider_credentials_are_never_resolved(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")
    proxy = transport(monkeypatch, chat_ok("ok"))
    cfg = config(
        providers={"beta": provider("beta-model", billing="metered", key_env="CF_NEVER_SET_ROUTE_KEY")},
        routes={"strategy": {"provider": "alpha"}},
        budget={"per_video_usd": 5.0, "hard_stop": True},
    )

    assert LLM(cfg).text("strategy", "s", "p") == "ok"
    assert proxy.requests[0]["headers"]["authorization"] == "Bearer alpha-secret"


def test_selected_provider_missing_credential_fails_before_transport(monkeypatch):
    proxy = transport(monkeypatch, chat_ok())
    cfg = config(
        providers={"alpha": provider(key_env="CF_ALPHA_MISSING_KEY")},
        routes={"strategy": {"provider": "alpha"}},
    )
    monkeypatch.delenv("CF_ALPHA_MISSING_KEY", raising=False)

    with pytest.raises(CredentialError):
        LLM(cfg).text("strategy", "s", "p")
    assert proxy.requests == []


# --- rejected outputs and provider errors ---------------------------------


def test_empty_output_is_rejected(monkeypatch):
    transport(monkeypatch, chat_ok(""))
    with pytest.raises(LLMError, match="empty"):
        LLM(config(routes={"strategy": {"provider": "alpha"}})).text("strategy", "s", "p")


def test_blocked_output_is_rejected(monkeypatch):
    transport(monkeypatch, chat_ok("blocked", finish="content_filter"))
    with pytest.raises(LLMError, match="blocked"):
        LLM(config(routes={"strategy": {"provider": "alpha"}})).text("strategy", "s", "p")


def test_malformed_response_is_rejected(monkeypatch):
    transport(monkeypatch, (200, {"unexpected": True}))
    with pytest.raises(LLMError, match="invalid"):
        LLM(config(routes={"strategy": {"provider": "alpha"}})).text("strategy", "s", "p")


def test_provider_error_is_redacted_and_not_retried(monkeypatch):
    monkeypatch.setenv("CF_ALPHA_KEY", "alpha-secret")
    proxy = transport(monkeypatch, (500, {"error": "boom alpha-secret"}))
    llm = LLM(config(routes={"strategy": {"provider": "alpha"}}))

    with pytest.raises(LLMError) as caught:
        llm.text("strategy", "s", "p")

    message = str(caught.value)
    assert "HTTP 500" in message
    assert "alpha-secret" not in message
    assert len(proxy.requests) == 1


# --- metered routes: price, accounting, budget ----------------------------


def test_metered_route_without_price_is_denied_at_runtime(monkeypatch):
    proxy = transport(monkeypatch, chat_ok())
    cfg = config(
        providers={"alpha": provider("alpha-model", billing="metered")},
        routes={"strategy": {"provider": "alpha"}},
        budget={"per_video_usd": 5.0, "hard_stop": True},
    )
    with pytest.raises(LLMError, match="price"):
        LLM(cfg).text("strategy", "s", "p")
    assert proxy.requests == []


def test_metered_route_requires_episode_accounting(monkeypatch):
    proxy = transport(monkeypatch, chat_ok())
    cfg = config(
        routes={"strategy": {"provider": "beta"}},
        budget={"per_video_usd": 5.0, "hard_stop": True},
    )
    with pytest.raises(LLMError, match="ledger"):
        LLM(cfg).text("strategy", "s", "p")
    assert proxy.requests == []


@pytest.mark.parametrize(
    "budget",
    [
        {"per_video_usd": 0, "hard_stop": True},
        {"per_video_usd": float("inf"), "hard_stop": True},
        {"per_video_usd": 5.0, "hard_stop": False},
    ],
)
def test_metered_route_requires_positive_finite_hard_budget(monkeypatch, store, budget):
    proxy = transport(monkeypatch, chat_ok())
    cfg = config(routes={"strategy": {"provider": "beta"}}, budget=budget)
    with pytest.raises(LLMError, match="budget|hard_stop"):
        LLM(cfg, store=store, episode_slug="demo").text("strategy", "s", "p")
    assert proxy.requests == []


def test_metered_route_reserves_the_upper_bound_before_transport(monkeypatch, store):
    proxy = transport(monkeypatch, chat_ok())
    cfg = config(routes={"strategy": {"provider": "beta"}}, budget={"per_video_usd": 1.0, "hard_stop": True})
    route = model_routes.effective_route(cfg, "strategy")
    bound = model_routes.upper_bound_usd(route, "system", "prompt", 1200)
    store.record_llm("demo", "seed", "x", "m", cost_usd=1.0 - bound / 2)

    with pytest.raises(BudgetExceeded, match="budget"):
        LLM(cfg, store=store, episode_slug="demo").text("strategy", "system", "prompt", max_tokens=1200)
    assert proxy.requests == []


def test_metered_route_records_actual_usage_and_cost(monkeypatch, store):
    transport(monkeypatch, chat_ok("ok", prompt=1_000_000, completion=500_000, cached=250_000))
    cfg = config(routes={"strategy": {"provider": "beta"}}, budget={"per_video_usd": 10.0, "hard_stop": True})
    llm = LLM(cfg, store=store, episode_slug="demo")

    assert llm.text("strategy", "s", "p") == "ok"

    row = store._conn.execute("SELECT * FROM llm_calls").fetchone()
    assert row["stage"] == "strategy"
    assert row["provider"] == "beta"
    assert row["model"] == "beta-model"
    assert row["prompt_tokens"] == 1_000_000
    assert row["cached_tokens"] == 250_000
    assert row["completion_tokens"] == 500_000
    assert row["cost_usd"] == pytest.approx(2.0)
    assert store.budget_spent("demo") == pytest.approx(2.0)
    assert llm.last_cost_estimated is False


def test_json_repair_retry_is_preflighted_and_blocked_before_second_call(monkeypatch, store):
    proxy = transport(monkeypatch, chat_ok("not json", prompt=0, completion=600), chat_ok('{"ok": true}'))
    cfg = config(routes={"script": {"provider": "beta"}}, budget={"per_video_usd": 1.0, "hard_stop": True})
    route = model_routes.effective_route(cfg, "script")
    bound = model_routes.upper_bound_usd(route, "s", "p", 1200)
    cfg["budget"]["per_video_usd"] = bound + 0.0005
    llm = LLM(cfg, store=store, episode_slug="demo")

    with pytest.raises(BudgetExceeded, match="budget"):
        llm.json("script", "s", "p", {"required": ["ok"], "types": {"ok": "bool"}}, max_tokens=1200)

    assert len(proxy.requests) == 1
    assert store.budget_spent("demo") == pytest.approx(0.0012)


def test_subscription_route_costs_zero_without_a_budget(monkeypatch, store):
    transport(monkeypatch, chat_ok("ok", prompt=999_999, completion=999_999))
    cfg = config(routes={"strategy": {"provider": "alpha"}})
    llm = LLM(cfg, store=store, episode_slug="demo")

    assert llm.text("strategy", "s", "p") == "ok"
    assert store.budget_spent("demo") == 0.0
    assert llm.last_cost_estimated is False


def test_local_route_sends_no_authorization_and_costs_zero(monkeypatch, store):
    proxy = transport(monkeypatch, chat_ok("ok"))
    cfg = config(routes={"strategy": {"provider": "local"}})

    assert LLM(cfg, store=store, episode_slug="demo").text("strategy", "s", "p") == "ok"
    assert "authorization" not in proxy.requests[0]["headers"]
    assert store.budget_spent("demo") == 0.0


# --- real stages and the real pipeline create new work --------------------


def strategy_document():
    return {
        "topic": "Why your phone battery lies about 1%",
        "angle": "the last percent is a reserve, not a measurement",
        "tension": "That 1% looks like a warning, but it is the phone protecting its own hardware.",
        "why": "Everyone has watched a phone die at 3% and blamed themselves.",
        "renderer": "hyperframes",
    }


def script_document():
    beats = [
        "Your phone does not actually measure the charge left in the lithium cell, it estimates it from voltage under load.",
        "When the battery is cold, old, or working hard, that voltage sags, so the estimate drops faster than the real stored energy.",
        "The final percent is a hidden reserve the firmware keeps so the storage chips can save their state safely at any moment.",
        "That is why the phone can sit at one percent for ten minutes, then die the moment you open the camera app.",
    ]
    return {
        "title": "The 1% lie",
        "hook": "Your phone's last percent is not a measurement.",
        "beats": [
            {"id": f"beat-{index:02d}", "narration": text, "on_screen": "1%", "visual": "terminal"}
            for index, text in enumerate(beats, start=1)
        ],
        "claims": [],
    }


def test_real_strategy_stage_creates_new_work_through_chat_route(monkeypatch, tmp_path):
    proxy = transport(monkeypatch, chat_ok(json.dumps(strategy_document()), prompt=120, completion=60))
    cfg = config(routes={"strategy": {"provider": "alpha"}})
    llm = LLM(cfg)
    episode_dir = tmp_path / "episodes" / "fresh-strategy"
    episode_dir.mkdir(parents=True)

    result = strategy_stage.run(
        StageContext(
            episode_dir=episode_dir,
            slug="fresh-strategy",
            channel=CHANNEL,
            config=cfg,
            stage="strategy",
            llm=llm,
        )
    )

    written = json.loads((episode_dir / "strategy.json").read_text(encoding="utf-8"))
    assert written["topic"] == strategy_document()["topic"]
    assert result.artifact == "strategy.json"
    assert proxy.requests[0]["path"] == "/v1/chat/completions"
    assert proxy.requests[0]["body"]["model"] == "alpha-model"


def test_real_script_stage_creates_new_work_through_responses_route(monkeypatch, tmp_path):
    proxy = transport(monkeypatch, responses_ok(json.dumps(script_document())))
    cfg = config(routes={"script": {"provider": "alpha", "protocol": "responses"}})
    llm = LLM(cfg)
    episode_dir = tmp_path / "episodes" / "fresh-script"
    episode_dir.mkdir(parents=True)
    strategy = dict(strategy_document(), schema=1, topic_key="why your phone battery lies about 1")
    (episode_dir / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")

    result = script_stage.run(
        StageContext(
            episode_dir=episode_dir,
            slug="fresh-script",
            channel=CHANNEL,
            config=cfg,
            stage="script",
            llm=llm,
        )
    )

    written = json.loads((episode_dir / "script.json").read_text(encoding="utf-8"))
    assert written["title"] == "The 1% lie"
    assert 86 <= written["total_words"] <= 157
    assert result.artifact == "script.json"
    assert proxy.requests[0]["path"] == "/v1/responses"
    assert proxy.requests[0]["body"]["model"] == "alpha-model"


def test_real_pipeline_executes_a_routed_strategy_stage(monkeypatch, tmp_path):
    root = tmp_path / "factory"
    (root / "config").mkdir(parents=True)
    for source in (REPO / "config").glob("*.yaml"):
        (root / "config" / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    channels = root / "config" / "channels"
    channels.mkdir()
    (channels / "tech-explainers.yaml").write_text(
        (REPO / "config" / "channels" / "tech-explainers.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (root / "episodes").mkdir()
    (root / "data").mkdir()
    cfg = load(root=root)
    cfg["providers"]["alpha"] = provider("alpha-model")
    cfg["llm"]["routes"] = {"strategy": {"provider": "alpha"}}
    transport(monkeypatch, chat_ok(json.dumps(strategy_document()), prompt=120, completion=60))
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    store.create_episode("demo", "tech-explainers", "Why your phone battery lies about 1%", "hyperframes", {})

    from contentfactory.pipeline import run_episode

    try:
        report = run_episode("demo", from_stage="strategy", to_stage="strategy", config=cfg, store=store)
    finally:
        store.close()

    assert report["executed"] == ["strategy"]
    assert report["failed"] == []
    assert (cfg["factory"]["episodes_dir"] / "demo" / "strategy.json").is_file()


# --- cache identity -------------------------------------------------------


def episode_files(tmp_path, stage):
    episode_dir = tmp_path / "episodes" / "identity"
    episode_dir.mkdir(parents=True)
    for name in ("trend.json", "strategy.json", "factcheck.feedback.json", "script.json", "scenes.json"):
        (episode_dir / name).write_text(json.dumps({"stage": name}), encoding="utf-8")
    return episode_dir


def test_route_identity_changes_only_the_routed_stage_hash(tmp_path):
    episode_dir = episode_files(tmp_path, "strategy")
    plain = config()
    routed = config(routes={"strategy": {"provider": "alpha"}})

    assert stage_input_hash(episode_dir, "strategy", CHANNEL, routed) != stage_input_hash(
        episode_dir, "strategy", CHANNEL, plain
    )
    assert stage_input_hash(episode_dir, "script", CHANNEL, routed) == stage_input_hash(
        episode_dir, "script", CHANNEL, plain
    )
    assert stage_input_hash(episode_dir, "narrate", CHANNEL, routed) == stage_input_hash(
        episode_dir, "narrate", CHANNEL, plain
    )


def test_route_protocol_and_model_participate_in_the_hash(tmp_path):
    episode_dir = episode_files(tmp_path, "strategy")
    chat = config(routes={"strategy": {"provider": "alpha"}})
    responses = config(routes={"strategy": {"provider": "alpha", "protocol": "responses"}})
    other_model = config(routes={"strategy": {"provider": "alpha", "model": "other-model"}})

    hashes = {
        stage_input_hash(episode_dir, "strategy", CHANNEL, cfg) for cfg in (chat, responses, other_model)
    }
    assert len(hashes) == 3


def test_route_secret_never_participates_in_the_hash(tmp_path):
    episode_dir = episode_files(tmp_path, "strategy")
    first = config(routes={"strategy": {"provider": "alpha"}})
    second = config(
        routes={"strategy": {"provider": "alpha"}},
        providers={"alpha": provider("alpha-model", key_env="CF_OTHER_ROUTE_KEY")},
    )

    assert stage_input_hash(episode_dir, "strategy", CHANNEL, first) == stage_input_hash(
        episode_dir, "strategy", CHANNEL, second
    )


def test_default_route_changes_generative_hashes_but_not_others(tmp_path):
    episode_dir = episode_files(tmp_path, "strategy")
    plain = config()
    routed = config(routes={"default": {"provider": "alpha"}})

    assert stage_input_hash(episode_dir, "strategy", CHANNEL, routed) != stage_input_hash(
        episode_dir, "strategy", CHANNEL, plain
    )
    assert stage_input_hash(episode_dir, "storyboard", CHANNEL, routed) != stage_input_hash(
        episode_dir, "storyboard", CHANNEL, plain
    )
    assert stage_input_hash(episode_dir, "narrate", CHANNEL, routed) == stage_input_hash(
        episode_dir, "narrate", CHANNEL, plain
    )
