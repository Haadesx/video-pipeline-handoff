"""Approval stage: turn the rendered episode into a reviewable request."""

from __future__ import annotations

import os
from typing import Any, Mapping

from .. import approval
from ..contracts import StageContext, StageResult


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


def _duration_s(episode: Mapping[str, Any], script: Mapping[str, Any], qa: Mapping[str, Any]) -> float:
    for key in ("duration_s", "duration"):
        value = qa.get(key)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
    measured = qa.get("measured")
    if isinstance(measured, Mapping) and measured.get("duration_s") is not None:
        try:
            return float(measured["duration_s"])
        except (TypeError, ValueError):
            pass
    for source in (script, episode):
        for key in ("duration_s", "duration"):
            value = source.get(key)
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    continue
    return 0.0


def _episode_record(ctx: StageContext, script: Mapping[str, Any], strategy: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "slug": ctx.slug,
        "channel": str(ctx.channel.get("slug") or ""),
        "topic": _text(strategy.get("topic") or script.get("title") or ctx.slug),
        "title": _text(script.get("title") or strategy.get("topic") or ctx.slug),
        "hook": _text(script.get("hook")),
    }


def run(ctx: StageContext) -> StageResult:
    decision = ctx.read_json("approval/decision.json")
    if decision:
        request = ctx.read_json("approval/request.json", {}) or {}
        telegram = _mapping(request.get("telegram"))
        return StageResult(
            artifact="approval/decision.json",
            metrics={
                "status": decision.get("status", "unknown"),
                "telegram_sent": bool(telegram.get("sent")),
            },
        )

    script = ctx.read_json("script.json", {}) or {}
    strategy = ctx.read_json("strategy.json", {}) or {}
    qa = ctx.read_json("qa/report.json", {}) or {}
    factcheck = ctx.read_json("factcheck.json")

    episode = _episode_record(ctx, script, strategy)
    metadata = {
        "title": episode["title"],
        "hook": episode["hook"],
        "duration_s": _duration_s(episode, script, qa),
    }

    approval_cfg = _mapping(ctx.config.get("approval"))
    token_env = str(approval_cfg.get("telegram_bot_env") or "CF_TELEGRAM_BOT_TOKEN")
    chat_env = str(approval_cfg.get("telegram_chat_env") or "CF_TELEGRAM_CHAT_ID")
    telegram = {
        "token": os.environ.get(token_env),
        "chat_id": os.environ.get(chat_env),
        "token_env": token_env,
        "chat_env": chat_env,
    }

    document = approval.request(ctx.episode_dir, episode, metadata, factcheck, telegram=telegram)
    return StageResult(
        artifact="approval/request.json",
        metrics={
            "status": document["status"],
            "telegram_sent": bool(document["telegram"]["sent"]),
        },
    )
