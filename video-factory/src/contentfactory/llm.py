"""Provider-independent LLM adapter over the OpenAI-compatible chat API.

Only the standard library is used (urllib). `text()` returns a string;
`json()` extracts and validates one JSON object, retrying once with the
validation error appended. Every successful call is written to the SQLite
ledger and a per-episode budget is checked before any request is sent.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from time import perf_counter
from typing import Any, Mapping

from . import model_routes
from .config import resolve_key
from .contracts import CFError

DEFAULT_MAX_TOKENS = 1200
DEFAULT_TEMPERATURE = 0.7


class LLMError(CFError):
    """A provider call failed or returned unusable output."""


class JSONError(LLMError):
    """The reply did not contain the required JSON object."""


class BudgetExceeded(LLMError):
    """The per-episode budget would be exceeded and hard_stop is on."""


_TYPE_CHECKS = {
    "str": lambda value: isinstance(value, str),
    "string": lambda value: isinstance(value, str),
    "int": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "float": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "bool": lambda value: isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "list": lambda value: isinstance(value, list),
    "array": lambda value: isinstance(value, list),
    "dict": lambda value: isinstance(value, dict),
    "object": lambda value: isinstance(value, dict),
}


def _type_ok(value: Any, expected: str) -> bool:
    check = _TYPE_CHECKS.get(expected)
    if check is None:
        raise JSONError(f"unsupported schema type {expected!r}")
    return check(value)


def extract_json_object(text: str) -> str:
    """Return the first balanced JSON object in a reply, fenced or not."""
    if not isinstance(text, str) or not text.strip():
        raise JSONError("LLM reply was empty")
    candidate = text
    blocks = re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    for block in blocks:
        if "{" in block:
            candidate = block
            break

    start = candidate.find("{")
    if start < 0:
        raise JSONError("LLM reply contained no JSON object")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(candidate)):
        char = candidate[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return candidate[start : index + 1]
    raise JSONError("LLM reply contained an incomplete JSON object")


def validate_json(document: Any, schema: Mapping[str, Any] | None) -> None:
    """Validate the documented schedule subset: required, types and items."""
    if not isinstance(document, dict):
        raise JSONError(f"expected a JSON object, got {type(document).__name__}")
    schema = schema or {}
    required = schema.get("required") or []
    types = schema.get("types") or {}
    for key in required:
        if key not in document:
            raise JSONError(f"missing required key {key!r}")

    for key, expected in types.items():
        if key not in document:
            continue
        if not _type_ok(document[key], expected):
            got = type(document[key]).__name__
            raise JSONError(f"{key}: expected {expected}, got {got}")

    items = schema.get("items") or {}
    if isinstance(items, dict):
        for field, element_schema in items.items():
            if field not in document:
                continue
            values = document[field]
            if not isinstance(values, list):
                continue
            for position, element in enumerate(values):
                if isinstance(element_schema, str):
                    if not _type_ok(element, element_schema):
                        raise JSONError(
                            f"{field}[{position}]: expected {element_schema}, got {type(element).__name__}"
                        )
                elif isinstance(element_schema, dict):
                    if not isinstance(element, dict):
                        raise JSONError(f"{field}[{position}]: expected object")
                    for sub, sub_type in element_schema.items():
                        if sub not in element:
                            raise JSONError(f"{field}[{position}]: missing key {sub!r}")
                        if not _type_ok(element[sub], sub_type):
                            raise JSONError(
                                f"{field}[{position}].{sub}: expected {sub_type}, got {type(element[sub]).__name__}"
                            )
    elif isinstance(items, str):
        # A bare type applies to every list-valued field.
        for key, value in document.items():
            if isinstance(value, list):
                for position, element in enumerate(value):
                    if not _type_ok(element, items):
                        raise JSONError(
                            f"{key}[{position}]: expected {items}, got {type(element).__name__}"
                        )


class LLM:
    """One configured provider, optionally bound to an episode for budgeting."""

    def __init__(self, config: Mapping[str, Any], store: Any = None, episode_slug: str | None = None) -> None:
        self.config = config
        self.store = store
        self.episode_slug = episode_slug
        self.last_cost_estimated = False
        self.last_usage = None

    # --- public API ---------------------------------------------------

    def text(
        self,
        stage: str,
        system: str,
        prompt: str,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> str:
        try:
            route = model_routes.effective_route(self.config, stage)
        except model_routes.RouteError as exc:
            raise LLMError(str(exc)) from exc
        if route is not None:
            if model is not None and str(model) != route.model:
                raise LLMError(
                    f"llm.routes.{route.stage}: explicit model {model!r} conflicts with "
                    f"routed model {route.model!r}"
                )
            try:
                return model_routes.complete(
                    self,
                    route,
                    stage=stage,
                    system=system,
                    prompt=prompt,
                    temperature=self._temperature(stage, temperature),
                    max_tokens=max_tokens,
                )
            except model_routes.RouteBudgetExceeded as exc:
                raise BudgetExceeded(str(exc)) from exc
            except model_routes.RouteError as exc:
                raise LLMError(str(exc)) from exc
        provider_name, entry = self._provider()
        model_name = model or entry.get("model")
        if not model_name:
            raise LLMError(f"provider {provider_name!r} has no model configured")
        self._check_budget()
        return self._complete(
            stage=stage,
            provider_name=provider_name,
            entry=entry,
            model=str(model_name),
            messages=self._messages(system, prompt),
            temperature=self._temperature(stage, temperature),
            max_tokens=max_tokens,
        )

    def json(
        self,
        stage: str,
        system: str,
        prompt: str,
        schema: Mapping[str, Any],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> dict[str, Any]:
        working = prompt
        last_error: JSONError | None = None
        for _attempt in range(2):
            reply = self.text(
                stage,
                system,
                working,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                payload = extract_json_object(reply)
                try:
                    document = json.loads(payload)
                except json.JSONDecodeError as exc:
                    raise JSONError(f"reply was not valid JSON: {exc.msg}") from exc
                validate_json(document, schema)
                return document
            except JSONError as exc:
                last_error = exc
                working = (
                    f"{prompt}\n\nYour previous reply was invalid: {exc}. "
                    "Return only one JSON object matching the schema."
                )
        raise LLMError(f"{stage}: invalid JSON after 2 attempts: {last_error}")

    # --- internals ----------------------------------------------------

    def _provider(self) -> tuple[str, Mapping[str, Any]]:
        providers = self.config.get("providers") or {}
        name = providers.get("default")
        entry = providers.get(name) if name else None
        if not isinstance(entry, Mapping):
            raise LLMError(f"providers.default {name!r} is not configured")
        return str(name), entry

    def _temperature(self, stage: str, override: float | None) -> float:
        if override is not None:
            return float(override)
        configured = ((self.config.get("llm") or {}).get("temperature") or {}).get(stage)
        return float(configured) if configured is not None else DEFAULT_TEMPERATURE

    def _check_budget(self) -> None:
        if self.store is None or not self.episode_slug:
            return
        budget = self.config.get("budget") or {}
        limit = float(budget.get("per_video_usd", 0.0))
        hard_stop = bool(budget.get("hard_stop", True))
        spent = float(self.store.budget_spent(self.episode_slug))
        if hard_stop and spent >= limit:
            raise BudgetExceeded(
                f"episode {self.episode_slug!r} has spent ${spent:.4f} of its ${limit:.2f} budget; "
                "raise budget.per_video_usd or disable hard_stop"
            )

    def _messages(self, system: str, prompt: str) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return messages

    def _complete(
        self,
        *,
        stage: str,
        provider_name: str,
        entry: Mapping[str, Any],
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> str:
        base_url = str(entry.get("base_url") or "").rstrip("/")
        if not base_url:
            raise LLMError(f"provider {provider_name!r} has no base_url")
        url = f"{base_url}/chat/completions"

        headers = {"Content-Type": "application/json"}
        extra = entry.get("extra_headers")
        if isinstance(extra, Mapping):
            headers.update({str(key): str(value) for key, value in extra.items()})
        key = resolve_key(entry)
        if key:
            headers["Authorization"] = f"Bearer {key}"

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": int(max_tokens),
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        timeout = float((self.config.get("llm") or {}).get("timeout_s", 180))
        started = perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = _one_line(exc.read(500).decode("utf-8", "replace"))
            raise LLMError(
                f"{provider_name}: HTTP {exc.code} from {base_url}"
                + (f": {detail}" if detail else "")
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"{provider_name}: cannot reach {base_url}: {exc.reason}") from exc
        except OSError as exc:
            raise LLMError(f"{provider_name}: request to {base_url} failed: {exc}") from exc
        duration_ms = int(round((perf_counter() - started) * 1000))

        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LLMError(f"{provider_name}: response was not JSON") from exc
        try:
            content = document["choices"][0]["message"]["content"]
            finish_reason = document["choices"][0].get("finish_reason")
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{provider_name}: response is missing choices[0].message.content") from exc
        if not isinstance(content, str):
            raise LLMError(f"{provider_name}: response content is not a string")
        if finish_reason == "length" and max_tokens < 8000:
            # A reasoning model can spend the whole completion budget before it
            # writes an answer, or stop mid-JSON. Escalate instead of returning
            # an empty or truncated string the stage will misread as a schema failure.
            return self._complete(
                stage=stage,
                provider_name=provider_name,
                entry=entry,
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=min(max_tokens * 2, 8000),
            )

        usage = document.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        details = usage.get("prompt_tokens_details") or {}
        cached_tokens = int(details.get("cached_tokens") or usage.get("cached_tokens") or 0)
        cost, estimated = self._price(entry, model, prompt_tokens, completion_tokens)
        self.last_cost_estimated = estimated

        if self.store is not None:
            self.store.record_llm(
                self.episode_slug,
                stage,
                provider_name,
                model,
                prompt_tokens=prompt_tokens,
                cached_tokens=cached_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost,
                duration_ms=duration_ms,
            )
        return content

    def _price(
        self, entry: Mapping[str, Any], model: str, prompt_tokens: int, completion_tokens: int
    ) -> tuple[float, bool]:
        billing = str(entry.get("billing") or "metered").lower()
        if billing == "subscription":
            return 0.0, False
        pricing = entry.get("pricing")
        if not isinstance(pricing, Mapping) and any(
            key in entry for key in ("input_per_m", "output_per_m", "input_per_1m", "output_per_1m")
        ):
            pricing = entry
        if not isinstance(pricing, Mapping):
            top_level = self.config.get("pricing")
            if isinstance(top_level, Mapping):
                if any(key in top_level for key in ("input_per_m", "output_per_m", "input_per_1m", "output_per_1m")):
                    pricing = top_level
                else:
                    models = top_level.get("models")
                    if isinstance(models, Mapping) and isinstance(models.get(model), Mapping):
                        pricing = models[model]
                    elif isinstance(top_level.get(model), Mapping):
                        pricing = top_level[model]
        if not isinstance(pricing, Mapping):
            return 0.0, True
        input_rate = pricing.get("input_per_m", pricing.get("input_per_1m"))
        output_rate = pricing.get("output_per_m", pricing.get("output_per_1m"))
        if input_rate is None and output_rate is None:
            return 0.0, True
        cost = (
            prompt_tokens / 1_000_000 * float(input_rate or 0.0)
            + completion_tokens / 1_000_000 * float(output_rate or 0.0)
        )
        return round(cost, 6), False


def _one_line(text: str) -> str:
    return " ".join(text.split())[:300]
