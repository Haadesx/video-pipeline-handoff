"""Learn stage: persist a per-episode lesson locally, then mirror it into Hindsight.

Hindsight is an enhancement, never a dependency: the local insight file is
written before the network call, and an unreachable bank leaves the episode green
with ``hindsight.ok = false``.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Mapping

from ..contracts import StageContext, StageResult
from ..hindsight import Hindsight

PASS_VALUES = {True, "ok", "pass", "passed", "green", "done"}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        for key in ("text", "line", "hook", "title"):
            if key in value:
                return _text(value[key])
    return str(value)


def _number(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _first_number(source: Mapping[str, Any], keys: tuple[str, ...]) -> float:
    for key in keys:
        if key in source and source[key] is not None:
            return _number(source[key])
    return 0.0


def _duration_s(episode: Mapping[str, Any], script: Mapping[str, Any], qa: Mapping[str, Any]) -> float:
    for key in ("duration_s", "duration"):
        if qa.get(key) is not None:
            return _number(qa[key])
    measured = _mapping(qa.get("measured"))
    if measured.get("duration_s") is not None:
        return _number(measured["duration_s"])
    for source in (script, episode):
        for key in ("duration_s", "duration"):
            if source.get(key) is not None:
                return _number(source[key])
    return 0.0


def _checks(qa: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize verify's list of {name, status} (or a fixture map) to name -> status."""
    raw = qa.get("checks")
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, list):
        return {
            str(check.get("name")): check.get("status")
            for check in raw
            if isinstance(check, Mapping) and check.get("name")
        }
    return {}


def _raw_checks(qa: Mapping[str, Any]) -> Any:
    """Keep the source shape in the insight document (list from verify, map in fixtures)."""
    raw = qa.get("checks")
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, list):
        return list(raw)
    return {}


def _qa_pass(qa: Mapping[str, Any]) -> bool:
    overall = str(qa.get("overall") or "").strip().lower()
    if overall:
        if overall in {"pass", "pass_with_skips", "passed", "ok"}:
            return True
        if overall in {"fail", "failed", "error"}:
            return False
    for key in ("pass", "passed", "ok"):
        if key in qa:
            value = qa[key]
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes", "pass", "passed", "ok"}
            return bool(value)
    checks = _checks(qa)
    if checks:
        statuses = [str(value).strip().lower() for value in checks.values()]
        if any(status in {"fail", "failed", "error"} for status in statuses):
            return False
        return all(status in PASS_VALUES or status == "skipped" for status in statuses)
    return False


def _lesson(
    qa_pass: bool,
    duration_s: float,
    renderer: str,
    topic: str,
    checks: Mapping[str, Any],
    tokens: int,
    cost_usd: float,
) -> str:
    if qa_pass:
        return (
            f"{renderer} delivered a {duration_s:.0f}s episode on {topic!r} that passed every QA gate "
            f"at {tokens} tokens / ${cost_usd:.3f}. Reuse this hook-and-beat shape for adjacent explainers."
        )
    failing = [
        str(name)
        for name, value in checks.items()
        if str(value).strip().lower() in {"fail", "failed", "error"}
    ][:3]
    detail = ", ".join(failing) if failing else "see qa/report.json"
    return (
        f"{renderer} produced a {duration_s:.0f}s episode on {topic!r} that failed QA ({detail}); "
        f"fix those gates before the next render."
    )


def _memory_content(
    slug: str,
    channel_slug: str,
    topic: str,
    hook: str,
    renderer: str,
    duration_s: float,
    qa_pass: bool,
    tokens: int,
    cost_usd: float,
    lesson: str,
) -> str:
    return "\n".join(
        [
            f"Episode: {slug} ({channel_slug})",
            f"Topic: {topic}",
            f"Hook: {hook}",
            f"Renderer: {renderer}",
            f"Duration: {duration_s:.1f}s",
            f"QA: {'pass' if qa_pass else 'fail'}",
            f"Cost: {tokens} tokens / ${cost_usd:.3f}",
            f"Lesson: {lesson}",
        ]
    )


def run(ctx: StageContext) -> StageResult:
    script = ctx.read_json("script.json", {}) or {}
    strategy = ctx.read_json("strategy.json", {}) or {}
    qa = ctx.read_json("qa/report.json", {}) or {}
    bench = ctx.read_json("bench/report.json", {}) or {}
    decision = ctx.read_json("approval/decision.json", {}) or {}
    episode = ctx.read_json("episode.json", {}) or {}

    channel = ctx.channel or {}
    channel_slug = str(channel.get("slug") or episode.get("channel") or "")
    topic = _text(strategy.get("topic") or script.get("title") or episode.get("topic") or ctx.slug)
    hook = _text(script.get("hook") or episode.get("hook"))
    duration_s = _duration_s(episode, script, qa)
    checks = _raw_checks(qa)
    check_statuses = _checks(qa)
    qa_pass = _qa_pass(qa)
    tokens = int(
        _first_number(bench, ("tokens", "total_tokens", "prompt_tokens", "completion_tokens"))
    )
    cost_usd = _first_number(bench, ("cost_usd", "cost"))
    production_seconds = _first_number(bench, ("production_seconds", "wall_seconds"))

    renderer_order = _mapping(channel.get("renderers")).get("order") or []
    if isinstance(renderer_order, str):
        renderer_order = [renderer_order]
    renderer = str(
        episode.get("renderer")
        or script.get("renderer")
        or next(iter(renderer_order), "unknown")
    )
    lesson = _lesson(qa_pass, duration_s, renderer, topic, check_statuses, tokens, cost_usd)

    insight: dict[str, Any] = {
        "channel": channel_slug,
        "episode": ctx.slug,
        "topic": topic,
        "hook": hook,
        "renderer": renderer,
        "duration_s": duration_s,
        "qa_pass": qa_pass,
        "checks": checks,
        "check_statuses": check_statuses,
        "tokens": tokens,
        "cost_usd": cost_usd,
        "production_seconds": production_seconds,
        "lesson": lesson,
        "approval_status": decision.get("status"),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hindsight": {"ok": False, "error": "not attempted"},
    }
    ctx.write_json("learn/insight.json", insight)

    declared_tags = [
        str(tag) for tag in (_mapping(channel.get("hindsight")).get("tags") or [])
    ]
    channel_tag = next(
        (tag for tag in declared_tags if tag.startswith("channel:")),
        f"channel:{channel_slug or ctx.slug}",
    )
    tags = list(dict.fromkeys(declared_tags + [channel_tag, f"episode:{ctx.slug}"]))
    hindsight_cfg = _mapping(ctx.config.get("hindsight"))

    ok = False
    recalled_ids: list[str] = []
    try:
        client = Hindsight(
            base_url=str(hindsight_cfg.get("base_url") or "http://127.0.0.1:8888"),
            bank=str(hindsight_cfg.get("bank") or "hermes-shared"),
            timeout=_number(hindsight_cfg.get("timeout_s"), 20.0),
            api_key=os.environ.get("HINDSIGHT_API_KEY"),
        )
        content = _memory_content(
            ctx.slug,
            channel_slug,
            topic,
            hook,
            renderer,
            duration_s,
            qa_pass,
            tokens,
            cost_usd,
            lesson,
        )
        retained = client.retain(content, "content-factory production outcome", tags)
        recalled = client.recall(query=topic, tags=[channel_tag], limit=3)
        recalled_ids = [
            str(result["id"])
            for result in recalled
            if isinstance(result, Mapping) and result.get("id")
        ]
        insight["hindsight"] = {
            "ok": True,
            "bank": client.bank,
            "tags": tags,
            "retained_items": retained.get("items_count"),
            "recalled_ids": recalled_ids,
            "recalled": len(recalled),
        }
        ok = True
    except Exception as exc:  # Hindsight is optional; never fail the episode
        insight["hindsight"] = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }

    ctx.write_json("learn/insight.json", insight)
    return StageResult(
        artifact="learn/insight.json",
        metrics={
            "hindsight_ok": ok,
            "recalled_ids": recalled_ids,
        },
    )
