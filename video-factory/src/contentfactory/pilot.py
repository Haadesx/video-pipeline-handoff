"""Local-only pilot: validated research, script/factcheck pipeline, verification, local review."""

from __future__ import annotations

import importlib
import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

from . import approval
from .config import load, load_channel
from .contracts import CFError, PolicyError, StageError, sha256_file, sha256_json, topic_key
from .llm import LLM
from .pipeline import run_episode
from .state import NotFound, Store, utcnow

MAX_RESEARCH_BYTES = 2 * 1024 * 1024
MAX_URL_CHARS = 2048
MAX_SOURCES = 25
MAX_EVIDENCE = 50
MAX_HOOKS = 12
MAX_CANDIDATES = 20
MAX_EXCLUDED = 200
MAX_EXCERPT_CHARS = 4000
MIN_HOOKS = 3
MIN_QUOTE_CHARS = 12
TEXT_LIMITS = {
    "topic": 200,
    "angle": 600,
    "tension": 600,
    "why": 600,
    "hook": 300,
    "payoff": 500,
    "opening_visual": 500,
}
RESEARCH_KEYS = set(TEXT_LIMITS) | {"hooks", "sources", "evidence", "signal", "candidates", "rationale"}
ENVELOPE_KEYS = {"captured_at", "channel", "provider", "model", "billing", "past_topics", "result"}
PROVENANCE_ONLY = {"captured_at", "provider", "model", "billing", "past_topics"}
LEDGER_KINDS = {"number", "date", "mechanism", "name", "statement"}
BLOCKING_KINDS = {"number", "date", "mechanism", "name"}
VERDICTS = {"supported", "contradicted", "unsupported", "not_checkable"}
NO_TELEGRAM = {
    "token": "",
    "chat_id": "",
    "token_env": "CF_PILOT_TELEGRAM_DISABLED",
    "chat_env": "CF_PILOT_TELEGRAM_DISABLED",
}


class PilotError(CFError):
    """The pilot cannot start or cannot trust its inputs."""


class PilotHeld(PolicyError):
    """The pilot ran but its evidence does not permit a review request."""


def _write_json(path: Path, document: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(document, indent=2, ensure_ascii=False, default=str) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return path


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PilotError(f"pilot: {path} is not valid JSON: {exc}") from exc


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _quote_key(value: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold()).split())


def _public_https(url: Any) -> bool:
    if not isinstance(url, str):
        return False
    value = url.strip()
    if not value or len(value) > MAX_URL_CHARS or any(char.isspace() for char in value):
        return False
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or not parts.hostname:
        return False
    if parts.username or parts.password:
        return False
    if port not in (None, 443):
        return False
    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    if "." not in host:
        return False
    labels = host.split(".")
    if any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels):
        return False
    return bool(re.fullmatch(r"[a-z]{2,63}", labels[-1]))


def _required_text(document: Mapping[str, Any], field: str) -> str:
    value = document.get(field)
    if not isinstance(value, str) or not value.strip():
        raise PilotError(f"pilot: research field {field!r} must be a non-empty string")
    value = value.strip()
    limit = TEXT_LIMITS[field]
    if len(value) > limit:
        raise PilotError(f"pilot: research field {field!r} is longer than {limit} characters")
    return value


def _scout_module() -> Any:
    try:
        module = importlib.import_module("contentfactory.scout")
    except ModuleNotFoundError as exc:
        name = exc.name or ""
        if name == "contentfactory.scout" or name.startswith("contentfactory"):
            raise PilotError(
                "pilot: contentfactory.scout is not installed; it owns the research source allowlist"
            ) from exc
        raise
    if not hasattr(module, "_safe_url") or not hasattr(module, "ALLOWED_HOSTS"):
        raise PilotError("pilot: contentfactory.scout does not expose its source allowlist")
    return module


def _source_ok(url: Any) -> bool:
    if not _public_https(url):
        return False
    module = _scout_module()
    return bool(module._safe_url(str(url).strip(), module.ALLOWED_HOSTS))


def _publisher(url: str) -> str:
    host = (urlsplit(url).hostname or "").casefold()
    labels = host.split(".")
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def _unwrap(document: Mapping[str, Any], channel: str | None = None) -> Mapping[str, Any]:
    if "result" not in document:
        mixed = sorted(set(document) & PROVENANCE_ONLY)
        if mixed:
            raise PilotError(
                "pilot: research document mixes provenance field(s) "
                f"{', '.join(mixed)} without a 'result' object"
            )
        return document
    unknown = sorted(set(document) - ENVELOPE_KEYS)
    mixed = sorted(set(document) & RESEARCH_KEYS)
    if mixed:
        raise PilotError(
            f"pilot: provenance envelope mixes research field(s) at the top level: {', '.join(mixed)}"
        )
    if unknown:
        raise PilotError(f"pilot: provenance envelope has unknown field(s): {', '.join(unknown)}")
    for field in ("captured_at", "channel", "provider", "model"):
        value = document.get(field)
        if not isinstance(value, str) or not value.strip():
            raise PilotError(f"pilot: provenance envelope field {field!r} must be a non-empty string")
    if channel is not None and document["channel"].strip() != channel:
        raise PilotError(
            f"pilot: research was captured for channel {document['channel']!r}, "
            f"not the requested channel {channel!r}"
        )
    billing = document.get("billing")
    if billing is not None and (not isinstance(billing, str) or not billing.strip()):
        raise PilotError("pilot: provenance envelope field 'billing' must be a non-empty string")
    past = document.get("past_topics")
    if past is not None and (
        not isinstance(past, list) or any(not isinstance(item, str) for item in past)
    ):
        raise PilotError("pilot: provenance envelope field 'past_topics' must be a list of strings")
    nested = document.get("result")
    if not isinstance(nested, Mapping):
        raise PilotError("pilot: provenance envelope 'result' must be a JSON object")
    mixed = sorted(set(nested) & ENVELOPE_KEYS)
    if mixed:
        raise PilotError(
            f"pilot: provenance envelope mixes provenance field(s) inside result: {', '.join(mixed)}"
        )
    return nested


def validate_research(document: Any) -> dict[str, Any]:
    if not isinstance(document, Mapping):
        raise PilotError("pilot: research must be a JSON object")
    unknown = sorted(set(document) - RESEARCH_KEYS)
    if unknown:
        raise PilotError(f"pilot: research has unknown field(s): {', '.join(unknown)}")
    normalized: dict[str, Any] = dict(document)
    for field in TEXT_LIMITS:
        normalized[field] = _required_text(document, field)

    hooks = document.get("hooks")
    if not isinstance(hooks, list) or not hooks:
        raise PilotError("pilot: research 'hooks' must be a non-empty list")
    if len(hooks) > MAX_HOOKS:
        raise PilotError(f"pilot: research 'hooks' has more than {MAX_HOOKS} entries")
    normalized_hooks: list[str] = []
    seen_hooks: set[str] = set()
    for position, item in enumerate(hooks, start=1):
        if not isinstance(item, str) or not item.strip():
            raise PilotError(f"pilot: hook alternative {position} must be a non-empty string")
        value = item.strip()
        if len(value) > TEXT_LIMITS["hook"]:
            raise PilotError(f"pilot: hook alternative {position} is too long")
        key = _norm(value)
        if key in seen_hooks:
            raise PilotError(f"pilot: hook alternative {position} duplicates another hook")
        seen_hooks.add(key)
        normalized_hooks.append(value)
    if len(normalized_hooks) < MIN_HOOKS:
        raise PilotError(f"pilot: research needs at least {MIN_HOOKS} distinct hooks")
    if _norm(normalized["hook"]) not in seen_hooks:
        raise PilotError("pilot: the chosen hook must be one of the hook alternatives")
    normalized["hooks"] = normalized_hooks

    sources = document.get("sources")
    if not isinstance(sources, list):
        raise PilotError("pilot: research 'sources' must be a list of URLs")
    unique_sources: list[str] = []
    for position, url in enumerate(sources, start=1):
        if not _source_ok(url):
            raise PilotError(
                f"pilot: source {position} is not a public HTTPS URL on the allowed research "
                f"domains: {url!r}"
            )
        value = url.strip()
        if value not in unique_sources:
            unique_sources.append(value)
    if len(unique_sources) < 2:
        raise PilotError("pilot: at least two distinct public HTTPS sources are required")
    if len(unique_sources) > MAX_SOURCES:
        raise PilotError(f"pilot: research 'sources' has more than {MAX_SOURCES} entries")
    if len({_publisher(url) for url in unique_sources}) < 2:
        raise PilotError("pilot: sources must come from at least two independent publishers")
    normalized["sources"] = unique_sources
    source_set = set(unique_sources)
    source_hosts = {(urlsplit(url).hostname or "").casefold() for url in unique_sources}

    evidence = document.get("evidence")
    if not isinstance(evidence, list) or len(evidence) < 2:
        raise PilotError("pilot: research 'evidence' must be a list with at least two entries")
    if len(evidence) > MAX_EVIDENCE:
        raise PilotError(f"pilot: research 'evidence' has more than {MAX_EVIDENCE} entries")
    normalized_evidence: list[dict[str, Any]] = []
    evidence_urls: set[str] = set()
    for position, item in enumerate(evidence, start=1):
        if not isinstance(item, Mapping):
            raise PilotError(f"pilot: evidence {position} must be an object")
        url = item.get("url")
        if not isinstance(url, str) or url.strip() not in source_set:
            raise PilotError(f"pilot: evidence {position} url is not in the validated source list")
        excerpt = item.get("excerpt")
        if not isinstance(excerpt, str) or not excerpt.strip():
            excerpt = item.get("text")
        if not isinstance(excerpt, str) or not excerpt.strip():
            raise PilotError(f"pilot: evidence {position} has no non-empty excerpt")
        if len(excerpt.strip()) > MAX_EXCERPT_CHARS:
            raise PilotError(f"pilot: evidence {position} excerpt is too long")
        record = dict(item)
        record["url"] = url.strip()
        record["excerpt"] = excerpt.strip()
        normalized_evidence.append(record)
        evidence_urls.add(record["url"])
    if len(evidence_urls) < 2:
        raise PilotError("pilot: evidence must cover at least two distinct sources")
    normalized["evidence"] = normalized_evidence

    signal = document.get("signal")
    if isinstance(signal, str):
        if not signal.strip():
            raise PilotError("pilot: research 'signal' must not be empty")
        if len(signal.strip()) > 2000:
            raise PilotError("pilot: research 'signal' is too long")
        normalized["signal"] = signal.strip()
    elif isinstance(signal, Mapping):
        if not signal:
            raise PilotError("pilot: research 'signal' must not be empty")
    else:
        raise PilotError("pilot: research 'signal' must be a non-empty string or object")

    candidates = document.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise PilotError("pilot: research 'candidates' must be a non-empty list")
    if len(candidates) > MAX_CANDIDATES + MAX_EXCLUDED:
        raise PilotError("pilot: research 'candidates' trail is too long")
    trail_ids: set[str] = set()
    trail_count = 0
    excluded_count = 0
    selected_entries: list[tuple[int, int, list[str]]] = []
    for position, item in enumerate(candidates, start=1):
        if not isinstance(item, Mapping):
            raise PilotError(f"pilot: candidate {position} must be an object")
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            raise PilotError(f"pilot: candidate {position} must name a title")
        excluded = item.get("excluded")
        if excluded is not None:
            if not isinstance(excluded, str) or not excluded.strip():
                raise PilotError(f"pilot: candidate {position} has an empty exclusion reason")
            if item.get("selected"):
                raise PilotError(f"pilot: candidate {position} cannot be both selected and excluded")
            excluded_count += 1
            if excluded_count > MAX_EXCLUDED:
                raise PilotError(f"pilot: more than {MAX_EXCLUDED} excluded candidates")
            continue
        trail_count += 1
        if trail_count > MAX_CANDIDATES:
            raise PilotError(f"pilot: more than {MAX_CANDIDATES} candidates in the trail")
        candidate_id = item.get("id")
        if not isinstance(candidate_id, str) or not candidate_id.strip():
            raise PilotError(f"pilot: candidate {position} has no id")
        if candidate_id.strip() in trail_ids:
            raise PilotError(f"pilot: candidate {position} duplicates id {candidate_id!r}")
        trail_ids.add(candidate_id.strip())
        selected = item.get("selected")
        if not isinstance(selected, bool):
            raise PilotError(f"pilot: candidate {position} must state selected true or false")
        evidence_count = item.get("evidence")
        if isinstance(evidence_count, bool) or not isinstance(evidence_count, int) or evidence_count < 0:
            raise PilotError(f"pilot: candidate {position} has no valid evidence count")
        hosts = item.get("source_hosts")
        if not isinstance(hosts, list) or any(not isinstance(host, str) for host in hosts):
            raise PilotError(f"pilot: candidate {position} has no source_hosts list")
        if selected:
            selected_entries.append((position, evidence_count, hosts))
    if len(selected_entries) != 1:
        raise PilotError("pilot: research must mark exactly one selected candidate")
    _position, selected_evidence, selected_hosts = selected_entries[0]
    if selected_evidence != len(unique_sources):
        raise PilotError(
            "pilot: the selected candidate's evidence count does not match the validated source pack"
        )
    if {host.strip().casefold() for host in selected_hosts} != source_hosts:
        raise PilotError(
            "pilot: the selected candidate's source trail does not match the validated sources"
        )
    return normalized


def load_research(path: Any, channel: str | None = None) -> dict[str, Any]:
    value = str(path)
    if "://" in value:
        raise PilotError("pilot: --research expects a local file path, not a URL")
    target = Path(value).expanduser()
    if not target.is_file():
        raise PilotError(f"pilot: research file is not a file: {target}")
    if target.stat().st_size > MAX_RESEARCH_BYTES:
        raise PilotError(f"pilot: research file is larger than {MAX_RESEARCH_BYTES} bytes")
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PilotError(f"pilot: research file is not valid JSON: {exc}") from exc
    if not isinstance(document, Mapping):
        raise PilotError("pilot: research file must contain a JSON object")
    return validate_research(_unwrap(document, channel))


def _sources_document(research: Mapping[str, Any]) -> dict[str, Any]:
    return {"schema": 1, "urls": list(research["sources"])}


def _strategy_document(research: Mapping[str, Any], renderer: str) -> dict[str, Any]:
    key = topic_key(str(research["topic"]))
    if not key:
        raise PilotError("pilot: research topic has no usable topic_key")
    return {
        "schema": 1,
        "topic": research["topic"],
        "angle": research["angle"],
        "tension": research["tension"],
        "why": research["why"],
        "renderer": renderer,
        "topic_key": key,
        "pinned": True,
        "hook": research["hook"],
        "payoff": research["payoff"],
        "opening_visual": research["opening_visual"],
    }


def _install_inputs(episode_dir: Path, research: Mapping[str, Any], renderer: str) -> None:
    _write_json(episode_dir / "research.json", research)
    _write_json(episode_dir / "sources.json", _sources_document(research))
    _write_json(episode_dir / "strategy.json", _strategy_document(research, renderer))


def _resume_inputs(episode_dir: Path, renderer: str, research_path: Any, channel_slug: str) -> dict[str, Any]:
    stored = _read_json(episode_dir / "research.json")
    if not isinstance(stored, Mapping):
        raise PilotHeld(
            f"episode {episode_dir.name!r} is not a pilot episode (no research.json); refusing to touch it"
        )
    try:
        research = validate_research(stored)
    except PilotError as exc:
        raise PilotError(f"pilot: stored research.json is unusable: {exc}") from exc
    if research_path is not None:
        candidate = load_research(research_path, channel_slug)
        if sha256_json(candidate) != sha256_json(research):
            raise PilotHeld(
                "research evidence for this episode differs from the stored copy; "
                "refusing to overwrite it (use a new slug)"
            )
    expected = {
        "sources.json": _sources_document(research),
        "strategy.json": _strategy_document(research, renderer),
    }
    for name, document in expected.items():
        path = episode_dir / name
        current = _read_json(path)
        if current is None:
            _write_json(path, document)
        elif sha256_json(current) != sha256_json(document):
            raise PilotHeld(f"{name} differs from the validated research/renderer; refusing to overwrite it")
    return research


def _check_renderer(channel: Mapping[str, Any], renderer: str) -> None:
    allowed = ((channel.get("renderers") or {}).get("order") or [])
    if allowed and renderer not in allowed:
        raise PilotError(
            f"pilot: renderer {renderer!r} is not supported by channel "
            f"{channel.get('slug')!r}; choose one of: {', '.join(allowed)}"
        )


def _spec(channel: Mapping[str, Any]) -> dict[str, Any]:
    fmt = channel.get("format") or {}
    return {
        key: fmt[key]
        for key in ("aspect", "fps", "width", "height", "min_seconds", "max_seconds")
        if key in fmt
    }


def _selected_title(episode):
    if not isinstance(episode, Mapping):
        return ""
    directory = episode.get("episode_dir")
    if not directory:
        return ""
    path = Path(str(directory)) / "research.json"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(document, Mapping):
        return ""
    candidates = document.get("candidates")
    if not isinstance(candidates, list):
        return ""
    titles = [
        item["title"].strip()
        for item in candidates
        if isinstance(item, Mapping)
        and item.get("selected") is True
        and isinstance(item.get("title"), str)
        and item["title"].strip()
    ]
    return titles[0] if len(titles) == 1 else ""


def _discover(
    config: Mapping[str, Any],
    channel: Mapping[str, Any],
    state: Store,
    channel_slug: str,
    research_path: Any,
) -> dict[str, Any]:
    if research_path is not None:
        return load_research(research_path, channel_slug)
    try:
        module = importlib.import_module("contentfactory.scout")
    except ModuleNotFoundError as exc:
        name = exc.name or ""
        if name == "contentfactory.scout" or name.startswith("contentfactory"):
            raise PilotError(
                "pilot: contentfactory.scout is not installed yet; "
                "pass --research PATH with a validated local copy"
            ) from exc
        raise
    discover = getattr(module, "discover", None)
    if not callable(discover):
        raise PilotError("pilot: contentfactory.scout has no discover() function")
    past = []
    for episode in state.list_episodes(channel_slug):
        if not isinstance(episode, Mapping):
            continue
        for value in (episode.get("topic"), _selected_title(episode)):
            text = str(value or "").strip()
            if text and text not in past:
                past.append(text)
    try:
        document = discover(channel, config, LLM(config), past)
    except StageError as exc:
        raise PilotError(f"pilot: scout refused: {exc}") from exc
    return validate_research(document)


def review_episode(episode_dir: Path, research: Mapping[str, Any]) -> list[str]:
    episode_dir = Path(episode_dir)
    problems: list[str] = []
    excerpts: dict[str, list[str]] = {}
    evidence = research.get("evidence")
    for item in evidence if isinstance(evidence, list) else []:
        if isinstance(item, Mapping):
            url = str(item.get("url") or "").strip()
            excerpt = str(item.get("excerpt") or "").strip()
            if url and excerpt:
                excerpts.setdefault(url, []).append(excerpt)
    anchors = {"title", "hook", "payoff"}
    final = episode_dir / "artifacts" / "final.mp4"
    actual = sha256_file(final)
    if actual is None:
        problems.append("artifacts/final.mp4 is missing")

    qa = _read_json(episode_dir / "qa/report.json")
    if not isinstance(qa, Mapping):
        problems.append("qa/report.json is missing")
    else:
        overall = qa.get("overall")
        if overall != "pass":
            problems.append(f"verify overall is {overall!r}, not 'pass'")
        recorded = qa.get("video_sha256")
        if not isinstance(recorded, str) or not re.fullmatch(r"[0-9a-f]{64}", recorded):
            problems.append("qa/report.json has no video_sha256 for the current render")
        elif actual is not None and recorded != actual:
            problems.append("qa/report.json is stale for artifacts/final.mp4 (video_sha256 mismatch)")

    expected: list[tuple[str, str, str]] = []
    script = _read_json(episode_dir / "script.json")
    if not isinstance(script, Mapping):
        problems.append("script.json is missing")
    else:
        hook = str(research["hook"])
        payoff = str(research["payoff"])
        if str(script.get("hook") or "").strip() != hook:
            problems.append("script.hook does not match the selected research hook")
        beats = script.get("beats") if isinstance(script.get("beats"), list) else []
        for beat in beats:
            if isinstance(beat, Mapping) and beat.get("id"):
                anchors.add(str(beat["id"]).strip())
        first = ""
        if beats and isinstance(beats[0], Mapping):
            first = str(beats[0].get("narration") or "")
        if not first.strip().startswith(hook):
            problems.append("the selected hook is not spoken first")
        if str(script.get("payoff") or "").strip() != payoff:
            problems.append("script.payoff does not preserve the research payoff")
        elif beats and isinstance(beats[-1], Mapping):
            if topic_key(payoff) not in topic_key(str(beats[-1].get("narration") or "")):
                problems.append("the closing beat does not deliver the research payoff")
        claims = script.get("claims")
        for claim in claims if isinstance(claims, list) else []:
            if not isinstance(claim, Mapping):
                problems.append("script claims must be objects")
                continue
            text = str(claim.get("text") or "").strip()
            if not text:
                problems.append(f"script claim {claim.get('id') or '?'} has empty text")
                continue
            expected.append((text, str(claim.get("kind") or "").strip().lower(), "claim"))
        expected.append((hook, "number" if re.search(r"\d", hook) else "statement", "hook"))
        expected.append((payoff, "number" if re.search(r"\d", payoff) else "statement", "payoff"))

    validated_sources: set[str] = set()
    expected_urls = {str(url).strip() for url in (research.get("sources") or [])}
    sources_document = _read_json(episode_dir / "sources.json")
    if not isinstance(sources_document, Mapping) or not isinstance(sources_document.get("urls"), list):
        problems.append("sources.json has no validated URLs")
    else:
        for url in sources_document["urls"]:
            if _source_ok(url):
                validated_sources.add(url.strip())
            else:
                problems.append(f"sources.json contains an unvalidated URL: {url!r}")
        if not validated_sources:
            problems.append("sources.json has no validated URLs")
        elif validated_sources != expected_urls:
            problems.append("sources.json does not match the validated research sources")

    ledger_verdicts: dict[str, str] = {}
    factcheck = _read_json(episode_dir / "factcheck.json")
    if not isinstance(factcheck, Mapping):
        problems.append("factcheck.json is missing")
    else:
        if factcheck.get("pass") is not True:
            problems.append("factcheck pass is not true")
        if factcheck.get("schema") != 2 or factcheck.get("quote_checked") is not True:
            problems.append("factcheck.json predates quote verification; rerun the factcheck stage")
        ledger = factcheck.get("claims")
        if not isinstance(ledger, list) or not ledger:
            problems.append("factcheck ledger has no claims")
            ledger = []
        ledger_ids: set[str] = set()
        for entry in ledger:
            if not isinstance(entry, Mapping):
                problems.append("factcheck claims must be objects")
                continue
            raw_id = entry.get("id")
            if not isinstance(raw_id, str) or not raw_id.strip():
                problems.append("factcheck claim with a malformed claim id")
                continue
            claim_id = raw_id.strip()
            if claim_id in ledger_ids:
                problems.append(f"factcheck claim {claim_id} appears more than once")
                continue
            ledger_ids.add(claim_id)
            text = str(entry.get("text") or "").strip()
            if not text:
                problems.append(f"factcheck claim {claim_id} has empty text")
                continue
            kind = str(entry.get("kind") or "").strip().lower()
            if kind not in LEDGER_KINDS:
                problems.append(
                    f"factcheck claim {claim_id} has no usable claim kind; rerun the factcheck stage"
                )
            line = str(entry.get("line") or "").strip()
            if line and line not in anchors:
                problems.append(f"factcheck claim {claim_id} names a nonexistent claim line {line!r}")
            verdict = str(entry.get("verdict") or "").strip().lower()
            if verdict not in VERDICTS:
                problems.append(f"factcheck claim {claim_id} has an invalid verdict {verdict!r}")
                continue
            ledger_verdicts.setdefault(topic_key(text), verdict)
            if verdict == "contradicted":
                problems.append(
                    f"factcheck claim {claim_id} is contradicted: {str(entry.get('reason') or '')[:160]}"
                )
            if kind in BLOCKING_KINDS and verdict != "supported":
                problems.append(f"factcheck claim {claim_id} is {verdict}, not supported")
            if str(entry.get("severity") or "") == "high" and verdict != "supported":
                problems.append(f"high-severity claim {claim_id} is {verdict}, not supported")
            if verdict in {"supported", "contradicted"}:
                quote = str(entry.get("evidence_quote") or "").strip()
                normalized_quote = _norm(quote)
                if len(normalized_quote) < MIN_QUOTE_CHARS:
                    problems.append(
                        f"supported claim {claim_id} has no quoted evidence of at least "
                        f"{MIN_QUOTE_CHARS} characters"
                    )
                cited = entry.get("sources") if isinstance(entry.get("sources"), list) else []
                cited = [url.strip() for url in cited if isinstance(url, str)]
                if not cited:
                    problems.append(f"supported claim {claim_id} cites no fetched source")
                for url in cited:
                    if not _public_https(url):
                        problems.append(
                            f"claim {claim_id} cites a URL that is not public HTTPS: {url!r}"
                        )
                if validated_sources and not any(url in validated_sources for url in cited):
                    problems.append(f"supported claim {claim_id} does not cite the validated source pack")
                if normalized_quote:
                    quote_key = _quote_key(quote)
                    bound = any(
                        quote_key in _quote_key(excerpt)
                        for url in cited
                        for excerpt in excerpts.get(url, [])
                    )
                    if not bound:
                        problems.append(
                            f"claim {claim_id} quotes evidence that is not in the saved research "
                            "excerpt for its cited source"
                        )

    for text, kind, label in expected:
        verdict = ledger_verdicts.get(topic_key(text))
        if verdict is None:
            if label == "claim":
                problems.append(f"script claim {text[:60]!r} is missing from the factcheck ledger")
            else:
                problems.append(f"the {label} was not fact-checked")
            continue
        if verdict == "contradicted":
            problems.append(f"script claim {text[:60]!r} is contradicted")
        if kind in {"number", "date"} and verdict != "supported":
            problems.append(f"script claim {text[:60]!r} is {verdict}, not supported")
    return list(dict.fromkeys(problems))


def _hold(episode_dir: Path, problems: list[str]) -> None:
    approval_dir = episode_dir / "approval"
    approval_dir.mkdir(parents=True, exist_ok=True)
    _write_json(
        approval_dir / "held.json",
        {"status": "held", "reasons": list(problems), "held_at": utcnow()},
    )
    request = approval_dir / "request.json"
    if request.is_file():
        request.unlink()


def _request_review(episode_dir: Path, slug: str, channel_slug: str, research: Mapping[str, Any]) -> dict[str, Any]:
    script = _read_json(episode_dir / "script.json") or {}
    qa = _read_json(episode_dir / "qa/report.json") or {}
    factcheck = _read_json(episode_dir / "factcheck.json")
    measured = qa.get("measured") if isinstance(qa.get("measured"), Mapping) else {}
    episode = {
        "slug": slug,
        "channel": channel_slug,
        "title": str(script.get("title") or research["topic"]),
        "hook": str(script.get("hook") or research["hook"]),
    }
    metadata = {
        "title": episode["title"],
        "hook": episode["hook"],
        "duration_s": measured.get("duration_s") or qa.get("duration_s") or 0.0,
        "video_path": str((episode_dir / "artifacts" / "final.mp4").resolve()),
    }
    document = approval.request(episode_dir, episode, metadata, factcheck, telegram=dict(NO_TELEGRAM))
    if (document.get("telegram") or {}).get("sent"):
        raise PilotError("pilot: an approval notification was sent; the pilot must stay local")
    return document


def run(
    slug: str,
    channel_slug: str = "tech-explainers",
    renderer: str = "hyperframes",
    research_path: Any = None,
    *,
    config: Mapping[str, Any] | None = None,
    store: Store | None = None,
) -> dict[str, Any]:
    cfg = config or load()
    channel = load_channel(channel_slug, root=cfg.get("root"))
    _check_renderer(channel, renderer)
    owns_store = store is None
    state = store or Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        try:
            episode = state.get(slug)
        except NotFound:
            episode = None
        if episode is None:
            research = _discover(cfg, channel, state, channel_slug, research_path)
            episode = state.create_episode(slug, channel_slug, research["topic"], renderer, _spec(channel))
            episode_dir = Path(episode["episode_dir"])
            _install_inputs(episode_dir, research, renderer)
        else:
            episode_dir = Path(episode["episode_dir"])
            research = _resume_inputs(episode_dir, renderer, research_path, channel_slug)

        try:
            report = run_episode(slug, from_stage="script", to_stage="verify", config=cfg, store=state)
        except StageError as exc:
            reason = " ".join(str(exc).split())[:400]
            _hold(episode_dir, [f"stage failed: {reason}"])
            state.set_status(slug, "held")
            raise PilotHeld(f"stage failed: {exc}") from exc
        if report["failed"]:
            state.set_status(slug, "held")
            raise PilotHeld(f"stage(s) failed: {', '.join(report['failed'])}")
        problems = review_episode(episode_dir, research)
        if problems:
            _hold(episode_dir, problems)
            state.set_status(slug, "held")
            raise PilotHeld("; ".join(problems))
        document = _request_review(episode_dir, slug, channel_slug, research)
        state.set_status(slug, "review")
        return {
            "slug": slug,
            "executed": list(report["executed"]),
            "skipped": list(report["skipped"]),
            "request": str(episode_dir / "approval" / "request.json"),
            "video_sha256": document.get("video_sha256"),
        }
    finally:
        if owns_store:
            state.close()
