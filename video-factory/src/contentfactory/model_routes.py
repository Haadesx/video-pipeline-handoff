from __future__ import annotations

import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping

from .config import load, resolve_key
from .contracts import CFError

PROTOCOLS = ("chat", "responses", "anthropic", "gemini")
BILLINGS = ("subscription", "metered", "local")
GENERATIVE_STAGES = ("strategy", "script", "factcheck", "storyboard", "direction", "animation", "critique")
ROUTE_STAGES = ("scout",) + GENERATIVE_STAGES + ("default",)
ROUTE_FIELDS = ("provider", "model", "protocol")
BLOCKED_CHAT_FINISH = ("content_filter", "refusal", "safety")
INCOMPLETE_CHAT_FINISH = ("length", "max_tokens")
BLOCKED_GEMINI_FINISH = ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY")
INCOMPLETE_ANTHROPIC = ("max_tokens", "tool_use", "pause_turn")
ANTHROPIC_VERSION = "2023-06-01"


class RouteError(CFError):
    pass


class RouteBudgetExceeded(RouteError):
    pass


@dataclass(frozen=True)
class Route:
    stage: str
    provider: str
    model: str
    protocol: str
    billing: str
    entry: Mapping[str, Any]
    price: Mapping[str, float] | None

    def identity(self) -> dict[str, Any]:
        return {"provider": self.provider, "model": self.model, "protocol": self.protocol}


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())[:300]


def _scrub(text: str, secret: str | None) -> str:
    if secret:
        return text.replace(secret, "[redacted]")
    return text


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc or url


def _routes(config: Mapping[str, Any]) -> Mapping[str, Any]:
    llm_config = config.get("llm") if isinstance(config, Mapping) else None
    table = llm_config.get("routes") if isinstance(llm_config, Mapping) else None
    if table is None:
        return {}
    if not isinstance(table, Mapping):
        raise RouteError("llm.routes must be a mapping keyed by stage")
    return table


def _check_entry(key: str, value: Any) -> None:
    if not isinstance(value, Mapping):
        raise RouteError(f"llm.routes.{key} must be a mapping with provider, model and protocol")
    unsupported = sorted(str(name) for name in value if name not in ROUTE_FIELDS)
    if unsupported:
        raise RouteError(
            f"llm.routes.{key}: unsupported override(s) {', '.join(unsupported)}; "
            f"only {', '.join(ROUTE_FIELDS)} are allowed"
        )
    provider = value.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        raise RouteError(f"llm.routes.{key}: provider must name a providers.<name> entry")
    if "model" in value:
        model = value["model"]
        if not isinstance(model, str) or not model.strip():
            raise RouteError(f"llm.routes.{key}: model must be a non-empty model id")
    if "protocol" in value:
        protocol = value["protocol"]
        if protocol not in PROTOCOLS:
            raise RouteError(
                f"llm.routes.{key}: unknown protocol {protocol!r}; supported protocols: {', '.join(PROTOCOLS)}"
            )


def _check_table(table: Mapping[str, Any]) -> None:
    unknown = sorted(str(key) for key in table if str(key) not in ROUTE_STAGES)
    if unknown:
        raise RouteError(
            f"llm.routes: unknown stage key(s) {', '.join(unknown)}; "
            f"allowed stage keys: {', '.join(ROUTE_STAGES)}"
        )
    for key, value in table.items():
        _check_entry(str(key), value)


def _rate_pair(value: Any, label: str) -> tuple[float, float] | None:
    if not isinstance(value, Mapping):
        return None
    has_input = "input_per_m" in value or "input_per_1m" in value
    has_output = "output_per_m" in value or "output_per_1m" in value
    if not has_input and not has_output:
        return None
    rates: list[float] = []
    for names in (("input_per_m", "input_per_1m"), ("output_per_m", "output_per_1m")):
        raw = None
        for name in names:
            if name in value:
                raw = value[name]
                break
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(float(raw)) or float(raw) < 0:
            raise RouteError(f"{label}: invalid per-million rate {raw!r}")
        rates.append(float(raw))
    return rates[0], rates[1]


def _pricing(config: Mapping[str, Any], entry: Mapping[str, Any], model: str) -> Mapping[str, float] | None:
    pair = _rate_pair(entry.get("pricing"), f"providers pricing for {model!r}")
    if pair is None:
        pair = _rate_pair(entry, f"providers entry pricing for {model!r}")
    if pair is None:
        top = config.get("pricing")
        if isinstance(top, Mapping):
            pair = _rate_pair(top, f"pricing for {model!r}")
            if pair is None:
                models = top.get("models")
                if isinstance(models, Mapping):
                    pair = _rate_pair(models.get(model), f"pricing for {model!r}")
    if pair is None:
        return None
    return {"input_per_m": pair[0], "output_per_m": pair[1]}


def _build(config: Mapping[str, Any], key: str, value: Any) -> Route:
    _check_entry(key, value)
    providers = config.get("providers") if isinstance(config, Mapping) else None
    if not isinstance(providers, Mapping) or not providers:
        raise RouteError(f"llm.routes.{key}: providers mapping is not configured")
    provider_name = str(value["provider"]).strip()
    if provider_name not in providers:
        raise RouteError(
            f"llm.routes.{key}: unknown provider {provider_name!r}; "
            f"configured providers: {', '.join(sorted(str(name) for name in providers))}"
        )
    entry = providers[provider_name]
    if not isinstance(entry, Mapping):
        raise RouteError(f"providers.{provider_name} must be a mapping")
    route_protocol = value.get("protocol")
    entry_protocol = entry.get("protocol")
    if entry_protocol is not None and entry_protocol not in PROTOCOLS:
        raise RouteError(
            f"providers.{provider_name}: unknown protocol {entry_protocol!r}; "
            f"supported protocols: {', '.join(PROTOCOLS)}"
        )
    if route_protocol and entry_protocol and route_protocol != entry_protocol:
        raise RouteError(
            f"llm.routes.{key}: protocol {route_protocol!r} conflicts with "
            f"providers.{provider_name}.protocol {entry_protocol!r}"
        )
    protocol = route_protocol or entry_protocol or "chat"
    candidate = value.get("model") or entry.get("model")
    if not isinstance(candidate, str) or not candidate.strip():
        raise RouteError(
            f"llm.routes.{key}: no model for provider {provider_name!r}; "
            f"set llm.routes.{key}.model or providers.{provider_name}.model"
        )
    base_url = str(entry.get("base_url") or "").strip()
    if not base_url:
        raise RouteError(f"providers.{provider_name}: base_url is required for a routed call")
    billing = entry.get("billing")
    billing = billing.strip().lower() if isinstance(billing, str) else ""
    if billing not in BILLINGS:
        raise RouteError(
            f"llm.routes.{key}: providers.{provider_name} needs an explicit billing of "
            f"{', '.join(BILLINGS)}"
        )
    model = candidate.strip()
    price = _pricing(config, entry, model)
    if billing == "metered" and price is None:
        raise RouteError(
            f"llm.routes.{key}: metered provider {provider_name!r} has no price for model {model!r}; "
            f"add providers.{provider_name}.pricing, pricing.models or config/prices.yaml"
        )
    return Route(
        stage=key,
        provider=provider_name,
        model=model,
        protocol=protocol,
        billing=billing,
        entry=entry,
        price=price,
    )


def _match_key(stage: str, table: Mapping[str, Any]) -> str | None:
    name = str(stage)
    if name == "scout" or name.startswith("scout_"):
        key = "scout"
    else:
        key = name
    if key in table:
        return key
    if "default" in table:
        return "default"
    return None


def effective_route(config: Mapping[str, Any], stage: str) -> Route | None:
    table = _routes(config)
    if not table:
        return None
    _check_table(table)
    key = _match_key(stage, table)
    if key is None:
        return None
    return _build(config, key, table[key])


def hash_identity(config: Mapping[str, Any], stage: str) -> dict[str, Any] | None:
    name = str(stage)
    if not (name in GENERATIVE_STAGES or name == "scout" or name.startswith("scout_")):
        return None
    route = effective_route(config, stage)
    return route.identity() if route is not None else None


def plan(config: Mapping[str, Any]) -> dict[str, Any]:
    table = _routes(config)
    _check_table(table)
    routes = []
    for key in ROUTE_STAGES:
        if key in table:
            route = _build(config, key, table[key])
            routes.append(
                {
                    "stage": route.stage,
                    "provider": route.provider,
                    "model": route.model,
                    "protocol": route.protocol,
                    "billing": route.billing,
                }
            )
    providers = config.get("providers") if isinstance(config, Mapping) else None
    providers = providers if isinstance(providers, Mapping) else {}
    fallback_name = providers.get("default")
    fallback_entry = providers.get(fallback_name) if isinstance(fallback_name, str) else None
    if not isinstance(fallback_entry, Mapping):
        raise RouteError(f"providers.default {fallback_name!r} is not configured")
    fallback = {
        "provider": str(fallback_name),
        "model": str(fallback_entry.get("model") or ""),
        "protocol": str(fallback_entry.get("protocol") or "chat"),
    }
    return {"routes": routes, "fallback": fallback}


def render_plan(document: Mapping[str, Any]) -> str:
    routes = document.get("routes") or []
    lines = [f"routes: {len(routes)}"]
    for item in routes:
        lines.append(
            f"  {item['stage']}: provider={item['provider']} model={item['model']} "
            f"protocol={item['protocol']} billing={item['billing']}"
        )
    fallback = document.get("fallback") or {}
    lines.append(
        f"fallback providers.default: provider={fallback.get('provider', '')} "
        f"model={fallback.get('model', '')} protocol={fallback.get('protocol', '')}"
    )
    return "\n".join(lines)


def upper_bound_usd(route: Route, system: str, prompt: str, max_tokens: int) -> float:
    if route.price is None:
        return 0.0
    characters = len(system or "") + len(prompt or "")
    prompt_tokens = (characters + 1) // 2 + 64
    return (
        prompt_tokens / 1_000_000.0 * float(route.price["input_per_m"])
        + int(max_tokens) / 1_000_000.0 * float(route.price["output_per_m"])
    )


def _check_request(system: Any, prompt: Any, max_tokens: Any, temperature: Any) -> None:
    if not isinstance(system, str):
        raise RouteError("system must be a string")
    if not isinstance(prompt, str) or not prompt.strip():
        raise RouteError("prompt must be a non-empty string")
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise RouteError("max_tokens must be a positive integer output limit")
    if temperature is not None:
        if (
            isinstance(temperature, bool)
            or not isinstance(temperature, (int, float))
            or not math.isfinite(float(temperature))
        ):
            raise RouteError("temperature must be a finite number")


def _preflight(llm: Any, route: Route, system: str, prompt: str, max_tokens: int) -> None:
    if route.billing != "metered":
        return
    store = getattr(llm, "store", None)
    slug = getattr(llm, "episode_slug", None)
    if store is None or not slug:
        raise RouteError(
            f"{route.stage}: metered provider {route.provider!r} requires an episode ledger "
            "(a Store and an episode slug)"
        )
    budget = llm.config.get("budget") if isinstance(llm.config, Mapping) else None
    budget = budget if isinstance(budget, Mapping) else {}
    limit = budget.get("per_video_usd")
    if (
        isinstance(limit, bool)
        or not isinstance(limit, (int, float))
        or not math.isfinite(float(limit))
        or float(limit) <= 0
    ):
        raise RouteError(
            f"{route.stage}: metered provider {route.provider!r} requires a positive finite "
            "budget.per_video_usd"
        )
    if budget.get("hard_stop") is not True:
        raise RouteError(
            f"{route.stage}: metered provider {route.provider!r} requires budget.hard_stop: true"
        )
    spent = float(store.budget_spent(slug))
    bound = upper_bound_usd(route, system, prompt, max_tokens)
    if spent + bound > float(limit):
        raise RouteBudgetExceeded(
            f"{route.stage}: routed {route.provider}/{route.model} would exceed the budget: "
            f"spent ${spent:.6f} + reserve ${bound:.6f} > limit ${float(limit):.6f}"
        )


def _error_line(value: Any) -> str:
    if isinstance(value, Mapping):
        bits = []
        for key in ("code", "type", "message"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                bits.append(_one_line(item))
        return " / ".join(bits)
    return _one_line(value)


def _post(route: Route, url: str, headers: Mapping[str, str], payload: Mapping[str, Any], timeout: float, key: str | None) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=dict(headers),
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = _scrub(_one_line(exc.read(500).decode("utf-8", "replace")), key)
        raise RouteError(
            f"{route.provider}: HTTP {exc.code} from {_host(url)}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise RouteError(f"{route.provider}: cannot reach {_host(url)}: {exc.reason}") from exc
    except OSError as exc:
        raise RouteError(f"{route.provider}: request to {_host(url)} failed: {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RouteError(f"{route.provider}: response was not JSON") from exc


def _headers(route: Route, key: str | None) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    extra = route.entry.get("extra_headers")
    if isinstance(extra, Mapping):
        headers.update({str(name): str(value) for name, value in extra.items()})
    if route.protocol in ("chat", "responses"):
        if key:
            headers["Authorization"] = f"Bearer {key}"
    elif route.protocol == "anthropic":
        if key:
            headers["x-api-key"] = key
        headers["anthropic-version"] = str(route.entry.get("anthropic_version") or ANTHROPIC_VERSION)
    elif route.protocol == "gemini":
        if key:
            headers["x-goog-api-key"] = key
    return headers


def _messages(system: str, prompt: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return messages


def _usage(prompt: Any, completion: Any, cached: Any, reasoning: Any) -> dict[str, int]:
    return {
        "prompt_tokens": int(prompt or 0),
        "completion_tokens": int(completion or 0),
        "cached_tokens": int(cached or 0),
        "reasoning_tokens": int(reasoning or 0),
    }


def _chat_text(route: Route, content: Any) -> str:
    if isinstance(content, str):
        return content
    if content is None:
        return ""
    if isinstance(content, list):
        parts = []
        for part in content:
            if not isinstance(part, Mapping):
                continue
            if part.get("type") in (None, "text", "output_text"):
                value = part.get("text")
                if isinstance(value, str):
                    parts.append(value)
        return "".join(parts)
    raise RouteError(f"{route.provider}: invalid response: content is not text")


def _chat(route: Route, base_url: str, key: str | None, system: str, prompt: str, temperature: Any, max_tokens: int, timeout: float) -> tuple[str, dict[str, int]]:
    url = f"{base_url}/chat/completions"
    payload = {
        "model": route.model,
        "messages": _messages(system, prompt),
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
    }
    document = _post(route, url, _headers(route, key), payload, timeout, key)
    if not isinstance(document, Mapping):
        raise RouteError(f"{route.provider}: invalid response: not a JSON object")
    choices = document.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], Mapping):
        raise RouteError(f"{route.provider}: invalid response: missing choices[0]")
    choice = choices[0]
    message = choice.get("message") if isinstance(choice.get("message"), Mapping) else {}
    finish = choice.get("finish_reason")
    text = _chat_text(route, message.get("content"))
    refusal = message.get("refusal")
    if isinstance(refusal, str) and refusal.strip():
        raise RouteError(f"{route.provider}: blocked: model refusal")
    if finish in BLOCKED_CHAT_FINISH:
        raise RouteError(f"{route.provider}: blocked: finish_reason {finish}")
    if finish in INCOMPLETE_CHAT_FINISH:
        raise RouteError(f"{route.provider}: incomplete: finish_reason {finish}")
    if not text.strip():
        raise RouteError(f"{route.provider}: empty output")
    usage = document.get("usage") if isinstance(document.get("usage"), Mapping) else {}
    prompt_details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), Mapping) else {}
    completion_details = usage.get("completion_tokens_details") if isinstance(usage.get("completion_tokens_details"), Mapping) else {}
    return text, _usage(
        usage.get("prompt_tokens", usage.get("input_tokens")),
        usage.get("completion_tokens", usage.get("output_tokens")),
        prompt_details.get("cached_tokens", usage.get("cached_tokens")),
        completion_details.get("reasoning_tokens"),
    )


def _responses(route: Route, base_url: str, key: str | None, system: str, prompt: str, temperature: Any, max_tokens: int, timeout: float) -> tuple[str, dict[str, int]]:
    url = f"{base_url}/responses"
    payload: dict[str, Any] = {
        "model": route.model,
        "input": prompt,
        "max_output_tokens": int(max_tokens),
        "store": False,
    }
    if system:
        payload["instructions"] = system
    if temperature is not None:
        payload["temperature"] = float(temperature)
    document = _post(route, url, _headers(route, key), payload, timeout, key)
    if not isinstance(document, Mapping):
        raise RouteError(f"{route.provider}: invalid response: not a JSON object")
    if document.get("error"):
        raise RouteError(f"{route.provider}: provider error: {_error_line(document.get('error'))}")
    status = document.get("status")
    if status == "incomplete":
        details = document.get("incomplete_details") if isinstance(document.get("incomplete_details"), Mapping) else {}
        reason = details.get("reason") or "unknown"
        raise RouteError(f"{route.provider}: incomplete: {reason}")
    if status == "failed":
        raise RouteError(f"{route.provider}: provider error: failed")
    if status is not None and status != "completed":
        raise RouteError(f"{route.provider}: invalid response: status {status!r}")
    texts: list[str] = []
    output = document.get("output")
    for item in output if isinstance(output, list) else []:
        if not isinstance(item, Mapping) or item.get("type") != "message":
            continue
        content = item.get("content")
        for part in content if isinstance(content, list) else []:
            if not isinstance(part, Mapping):
                continue
            kind = part.get("type")
            if kind == "output_text" and isinstance(part.get("text"), str):
                texts.append(part["text"])
            elif kind == "refusal":
                raise RouteError(f"{route.provider}: blocked: model refusal")
    if not texts:
        raise RouteError(f"{route.provider}: empty output")
    usage = document.get("usage") if isinstance(document.get("usage"), Mapping) else {}
    input_details = usage.get("input_tokens_details") if isinstance(usage.get("input_tokens_details"), Mapping) else {}
    output_details = usage.get("output_tokens_details") if isinstance(usage.get("output_tokens_details"), Mapping) else {}
    return "\n".join(texts), _usage(
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        input_details.get("cached_tokens"),
        output_details.get("reasoning_tokens"),
    )


def _anthropic(route: Route, base_url: str, key: str | None, system: str, prompt: str, temperature: Any, max_tokens: int, timeout: float) -> tuple[str, dict[str, int]]:
    url = f"{base_url}/messages"
    payload: dict[str, Any] = {
        "model": route.model,
        "max_tokens": int(max_tokens),
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        payload["system"] = system
    if temperature is not None:
        payload["temperature"] = float(temperature)
    document = _post(route, url, _headers(route, key), payload, timeout, key)
    if not isinstance(document, Mapping):
        raise RouteError(f"{route.provider}: invalid response: not a JSON object")
    if document.get("type") == "error":
        raise RouteError(f"{route.provider}: provider error: {_error_line(document.get('error'))}")
    texts: list[str] = []
    content = document.get("content")
    for block in content if isinstance(content, list) else []:
        if not isinstance(block, Mapping):
            continue
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            texts.append(block["text"])
    stop = document.get("stop_reason")
    if stop == "refusal":
        raise RouteError(f"{route.provider}: blocked: stop_reason refusal")
    if stop in INCOMPLETE_ANTHROPIC:
        raise RouteError(f"{route.provider}: incomplete: stop_reason {stop}")
    if not texts:
        raise RouteError(f"{route.provider}: empty output")
    usage = document.get("usage") if isinstance(document.get("usage"), Mapping) else {}
    cached = int(usage.get("cache_read_input_tokens") or 0) + int(usage.get("cache_creation_input_tokens") or 0)
    return "\n".join(texts), _usage(
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        cached,
        0,
    )


def _gemini(route: Route, base_url: str, key: str | None, system: str, prompt: str, temperature: Any, max_tokens: int, timeout: float) -> tuple[str, dict[str, int]]:
    model_id = route.model[len("models/"):] if route.model.startswith("models/") else route.model
    url = f"{base_url}/models/{urllib.parse.quote(model_id, safe='')}:generateContent"
    generation: dict[str, Any] = {"maxOutputTokens": int(max_tokens)}
    if temperature is not None:
        generation["temperature"] = float(temperature)
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation,
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    document = _post(route, url, _headers(route, key), payload, timeout, key)
    if not isinstance(document, Mapping):
        raise RouteError(f"{route.provider}: invalid response: not a JSON object")
    if document.get("error"):
        raise RouteError(f"{route.provider}: provider error: {_error_line(document.get('error'))}")
    feedback = document.get("promptFeedback")
    if isinstance(feedback, Mapping) and feedback.get("blockReason"):
        raise RouteError(f"{route.provider}: blocked: {feedback.get('blockReason')}")
    candidates = document.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], Mapping):
        raise RouteError(f"{route.provider}: invalid response: no candidates")
    candidate = candidates[0]
    finish = candidate.get("finishReason")
    if finish in BLOCKED_GEMINI_FINISH:
        raise RouteError(f"{route.provider}: blocked: finishReason {finish}")
    if finish == "MAX_TOKENS":
        raise RouteError(f"{route.provider}: incomplete: finishReason MAX_TOKENS")
    if finish in ("MALFORMED_FUNCTION_CALL", "UNEXPECTED_TOOL_CALL"):
        raise RouteError(f"{route.provider}: invalid response: finishReason {finish}")
    content = candidate.get("content") if isinstance(candidate.get("content"), Mapping) else {}
    parts = content.get("parts") if isinstance(content.get("parts"), list) else []
    texts: list[str] = []
    for part in parts:
        if not isinstance(part, Mapping):
            continue
        if part.get("thought") is True:
            continue
        value = part.get("text")
        if isinstance(value, str):
            texts.append(value)
    if not texts:
        raise RouteError(f"{route.provider}: empty output")
    usage = document.get("usageMetadata") if isinstance(document.get("usageMetadata"), Mapping) else {}
    return "".join(texts), _usage(
        usage.get("promptTokenCount"),
        usage.get("candidatesTokenCount"),
        usage.get("cachedContentTokenCount"),
        usage.get("thoughtsTokenCount"),
    )


def _record(llm: Any, route: Route, stage: str, usage: Mapping[str, int], cost: float, estimated: bool, duration_ms: int) -> None:
    llm.last_usage = dict(usage)
    llm.last_route = route.identity()
    llm.last_cost_estimated = estimated
    store = getattr(llm, "store", None)
    if store is not None:
        store.record_llm(
            getattr(llm, "episode_slug", None),
            stage,
            route.provider,
            route.model,
            prompt_tokens=usage["prompt_tokens"],
            cached_tokens=usage["cached_tokens"],
            completion_tokens=usage["completion_tokens"],
            cost_usd=cost,
            duration_ms=duration_ms,
        )


def _cost(route: Route, usage: Mapping[str, int], system: str, prompt: str, max_tokens: int) -> tuple[float, bool]:
    if route.billing != "metered" or route.price is None:
        return 0.0, False
    if usage["prompt_tokens"] == 0 and usage["completion_tokens"] == 0:
        return upper_bound_usd(route, system, prompt, max_tokens), True
    return (
        round(
            usage["prompt_tokens"] / 1_000_000.0 * float(route.price["input_per_m"])
            + usage["completion_tokens"] / 1_000_000.0 * float(route.price["output_per_m"]),
            6,
        ),
        False,
    )


def complete(llm: Any, route: Route, *, stage: str, system: str, prompt: str, temperature: Any, max_tokens: int) -> str:
    _check_request(system, prompt, max_tokens, temperature)
    _preflight(llm, route, system, prompt, max_tokens)
    base_url = str(route.entry.get("base_url") or "").rstrip("/")
    key = resolve_key(route.entry)
    timeout = 180.0
    llm_config = llm.config.get("llm") if isinstance(llm.config, Mapping) else None
    if isinstance(llm_config, Mapping):
        raw_timeout = llm_config.get("timeout_s")
        if isinstance(raw_timeout, (int, float)) and not isinstance(raw_timeout, bool) and math.isfinite(float(raw_timeout)) and float(raw_timeout) > 0:
            timeout = float(raw_timeout)
    started = time.perf_counter()
    handlers = {
        "chat": _chat,
        "responses": _responses,
        "anthropic": _anthropic,
        "gemini": _gemini,
    }
    text, usage = handlers[route.protocol](route, base_url, key, system, prompt, temperature, max_tokens, timeout)
    duration_ms = int(round((time.perf_counter() - started) * 1000))
    cost, estimated = _cost(route, usage, system, prompt, max_tokens)
    _record(llm, route, stage, usage, cost, estimated, duration_ms)
    return text


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in ("-h", "--help"):
        print("usage: python -m contentfactory.model_routes [--json]")
        return 0
    unsupported = [argument for argument in arguments if argument != "--json"]
    if unsupported:
        print(
            f"error: unknown argument {unsupported[0]!r}; usage: python -m contentfactory.model_routes [--json]",
            file=sys.stderr,
        )
        return 2
    try:
        config = load()
    except CFError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        document = plan(config)
    except RouteError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if "--json" in arguments:
        print(json.dumps(document, indent=2, sort_keys=True))
    else:
        print(render_plan(document))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
