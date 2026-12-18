"""Minimal Hindsight HTTP client for per-episode learning.

Reads public REST only (``/v1/default/banks/{bank}/...``). Retries once on a
5xx or timeout; any 4xx raises ``HindsightError`` with the response body so a
caller can decide whether to degrade gracefully. Memory content is never logged.
"""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Sequence


class HindsightError(Exception):
    """A Hindsight request failed; the message carries status and a short body."""


class Hindsight:
    def __init__(
        self,
        base_url: str,
        bank: str,
        timeout: float = 20,
        api_key: str | None = None,
        retry_delay: float = 0.25,
    ) -> None:
        self.base_url = str(base_url).rstrip("/")
        self.bank = str(bank)
        self.timeout = float(timeout)
        self.api_key = api_key if api_key is not None else os.environ.get("HINDSIGHT_API_KEY")
        self.retry_delay = float(retry_delay)

    # -- public API ---------------------------------------------------------

    def retain(self, content: str, context: str | None = None, tags: Sequence[str] | None = None) -> dict[str, Any]:
        """Retain one memory item; tags scope it for per-channel recall."""
        item: dict[str, Any] = {"content": str(content)}
        if context:
            item["context"] = str(context)
        if tags:
            item["tags"] = [str(tag) for tag in tags]
        return self._request("POST", f"/memories", {"items": [item]})

    def recall(self, query: str, tags: Sequence[str] | None = None, limit: int = 5) -> list[dict[str, Any]]:
        """Recall up to ``limit`` results. The API has no limit field; it is applied locally."""
        payload: dict[str, Any] = {"query": str(query)}
        if tags:
            payload["tags"] = [str(tag) for tag in tags]
        response = self._request("POST", "/memories/recall", payload)
        results = response.get("results")
        if not isinstance(results, list):
            return []
        return results[: max(0, int(limit))]

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health", bank=False)

    def stats(self) -> dict[str, Any]:
        return self._request("GET", "/stats")

    # -- transport ----------------------------------------------------------

    def _path(self, suffix: str, bank: bool = True) -> str:
        if not bank:
            return suffix
        return f"/v1/default/banks/{self.bank}{suffix}"

    def _request(self, method: str, suffix: str, payload: dict[str, Any] | None = None, bank: bool = True) -> dict[str, Any]:
        url = self.base_url + self._path(suffix, bank=bank)
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_error: Exception | None = None
        for attempt in (1, 2):
            http_request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(http_request, timeout=self.timeout) as response:
                    body = response.read().decode("utf-8", "replace")
                return json.loads(body) if body.strip() else {}
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")[:500]
                if 500 <= exc.code < 600 and attempt == 1:
                    last_error = HindsightError(f"Hindsight {method} {suffix}: HTTP {exc.code}: {body}")
                    time.sleep(self.retry_delay)
                    continue
                raise HindsightError(f"Hindsight {method} {suffix} failed: HTTP {exc.code}: {body}") from exc
            except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
                last_error = HindsightError(f"Hindsight {method} {suffix} unreachable: {exc}")
                if attempt == 1:
                    time.sleep(self.retry_delay)
                    continue
                raise last_error from exc

        raise last_error or HindsightError(f"Hindsight {method} {suffix} failed")
