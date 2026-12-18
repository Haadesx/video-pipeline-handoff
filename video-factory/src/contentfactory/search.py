"""Web search and page text extraction for the content factory.

DuckDuckGo's HTML endpoint is the primary engine; Bing's HTML endpoint is the
fallback when DDG blocks or returns nothing. Both are ordinary HTTP requests
with a browser user agent — no browser automation, no API keys, no login.
"""

from __future__ import annotations

import base64
import re
from typing import Any, Iterable, Mapping
from urllib.parse import parse_qs, parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

DDG_URL = "https://html.duckduckgo.com/html/"
BING_URL = "https://www.bing.com/search"
FIRECRAWL_URL = "https://api.firecrawl.dev/v2/search"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
TIMEOUT_S = 20
TEXT_CONTENT_TYPES = {"application/xhtml+xml", "application/xml", "application/json"}


class SearchError(RuntimeError):
    """A search or page fetch failed; the caller decides whether that is fatal."""


def _http_get(url: str, params: Mapping[str, Any] | None = None, timeout: int = TIMEOUT_S):
    return requests.get(
        url,
        params=dict(params) if params else None,
        timeout=timeout,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
        allow_redirects=True,
    )


def _clean_ddg_url(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    elif href.startswith("/l/"):
        href = "https://duckduckgo.com" + href
    parsed = urlsplit(href)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return target.strip()
    return href if parsed.scheme in {"http", "https"} else ""


def _dedupe_key(url: str) -> str:
    """Canonical key that ignores common tracking parameters."""
    parsed = urlsplit(url)
    kept = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in {"ref", "rut", "fbclid", "gclid", "mc_cid", "mc_eid"}
    ]
    return urlunsplit(
        (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path, urlencode(kept), "")
    )


def _dedupe(results: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    output: list[dict[str, str]] = []
    seen: set[str] = set()
    for result in results:
        url = result.get("url") or ""
        if not url:
            continue
        key = _dedupe_key(url)
        if key in seen:
            continue
        seen.add(key)
        output.append(result)
    return output


def _parse_ddg(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    results: list[dict[str, str]] = []
    for anchor in soup.select("a.result__a"):
        url = _clean_ddg_url(str(anchor.get("href") or ""))
        if not url:
            continue
        title = anchor.get_text(" ", strip=True)
        snippet = ""
        container = anchor.find_parent(
            lambda tag: tag.name == "div" and "result" in (tag.get("class") or [])
        )
        if container is not None:
            candidate = container.select_one(".result__snippet")
            if candidate is not None:
                snippet = candidate.get_text(" ", strip=True)
        results.append({"title": title, "url": url, "snippet": snippet})
    return _dedupe(results)


def _clean_bing_url(href: str) -> str:
    """Unwrap Bing's /ck/a click tracker (``u=a1<base64url target>``)."""
    href = (href or "").strip()
    if not href:
        return ""
    absolute = urljoin(BING_URL, href)
    parsed = urlsplit(absolute)
    if parsed.netloc.endswith("bing.com") and parsed.path.startswith("/ck/a"):
        encoded = parse_qs(parsed.query).get("u", [""])[0]
        if encoded.startswith("a1"):
            payload = encoded[2:]
            padding = "=" * (-len(payload) % 4)
            try:
                decoded = base64.urlsafe_b64decode(payload + padding).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                decoded = ""
            if decoded.startswith("http"):
                return decoded
    return absolute


def _parse_bing(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    results: list[dict[str, str]] = []
    for item in soup.select("li.b_algo"):
        anchor = item.select_one("h2 a") or item.select_one("a")
        if anchor is None:
            continue
        url = _clean_bing_url(str(anchor.get("href") or ""))
        if not url.startswith("http"):
            continue
        title = anchor.get_text(" ", strip=True)
        node = (
            item.select_one(".b_caption p")
            or item.select_one(".b_snippet")
            or item.select_one("p")
        )
        snippet = node.get_text(" ", strip=True) if node is not None else ""
        results.append({"title": title, "url": url, "snippet": snippet})
    return _dedupe(results)


def firecrawl(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Keyless Firecrawl search. Returns [] on any failure so callers can fall back."""
    if limit <= 0:
        return []
    try:
        response = requests.post(
            FIRECRAWL_URL,
            json={"query": query, "limit": limit},
            timeout=30,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        if response.status_code != 200:
            return []
        document = response.json()
        web = ((document.get("data") or {}).get("web") or []) if isinstance(document, dict) else []
        results: list[dict[str, str]] = []
        for item in web:
            if not isinstance(item, Mapping):
                continue
            url = str(item.get("url") or "").strip()
            if not url.startswith("http"):
                continue
            results.append(
                {
                    "title": str(item.get("title") or "").strip(),
                    "url": url,
                    "snippet": str(item.get("description") or item.get("snippet") or "").strip(),
                }
            )
        return _dedupe(results)[:limit]
    except (requests.RequestException, ValueError, AttributeError):
        return []


def ddg(query: str, limit: int = 5) -> list[dict[str, str]]:
    """Search the public web. Returns at most ``limit`` unique results.

    Firecrawl's keyless search is the primary engine: on this host the HTML
    endpoints return timeouts or unrelated promoted results. DuckDuckGo and
    Bing remain as fallbacks.
    """
    if limit <= 0:
        return []
    results: list[dict[str, str]] = firecrawl(query, limit=limit)
    if results:
        return results[:limit]

    try:
        response = _http_get(DDG_URL, params={"q": query})
        if response.status_code == 200:
            results = _parse_ddg(response.text or "")
    except requests.RequestException:
        results = []

    if not results:
        try:
            response = _http_get(BING_URL, params={"q": query})
            if response.status_code == 200:
                results = _parse_bing(response.text or "")
        except requests.RequestException:
            results = []

    return results[:limit]


def fetch_text(url: str, max_chars: int = 20000) -> dict[str, str]:
    """Fetch a URL and return its readable text, with boilerplate removed."""
    try:
        response = _http_get(url)
    except requests.RequestException as exc:
        raise SearchError(f"fetch failed for {url}: {exc}") from exc

    if response.status_code >= 400:
        raise SearchError(f"fetch failed for {url}: HTTP {response.status_code}")

    content_type = (response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if content_type and not (
        content_type.startswith("text/") or content_type in TEXT_CONTENT_TYPES
    ):
        raise SearchError(f"non-text content ({content_type}) at {url}")

    soup = BeautifulSoup(response.text or "", "lxml")
    title = ""
    if soup.title is not None:
        title = soup.title.get_text(" ", strip=True)
    if not title:
        meta = soup.find("meta", attrs={"property": "og:title"})
        if meta and meta.get("content"):
            title = str(meta["content"]).strip()

    for tag in soup(
        ["script", "style", "nav", "header", "footer", "aside", "form", "noscript", "svg", "iframe"]
    ):
        tag.decompose()

    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    if max_chars and max_chars > 0:
        text = text[:max_chars]
    return {
        "url": getattr(response, "url", None) or url,
        "title": title,
        "text": text,
    }


def evidence_for(claim: str, limit: int = 2) -> list[dict[str, str]]:
    """Search for a claim and fetch the top results as evidence passages."""
    evidence: list[dict[str, str]] = []
    seen: set[str] = set()
    for hit in ddg(claim, limit=limit)[:limit]:
        try:
            page = fetch_text(hit["url"])
        except SearchError:
            continue
        final_url = page["url"]
        if final_url in seen:
            continue
        seen.add(final_url)
        evidence.append(
            {
                "url": final_url,
                "title": page["title"] or hit.get("title", ""),
                "snippet": hit.get("snippet", ""),
                "text": page["text"],
            }
        )
    return evidence
