"""Publish stage: policy gate only. It may build a plan, never upload."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from .. import publish
from ..contracts import PolicyError, StageContext, StageResult


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _episode_record(ctx: StageContext) -> dict[str, Any]:
    script = ctx.read_json("script.json", {}) or {}
    strategy = ctx.read_json("strategy.json", {}) or {}
    episode = ctx.read_json("episode.json", {}) or {}
    return {
        "slug": ctx.slug,
        "channel": str(ctx.channel.get("slug") or ""),
        "topic": strategy.get("topic") or script.get("title") or ctx.slug,
        "title": script.get("title") or strategy.get("topic") or ctx.slug,
        "hook": script.get("hook"),
        "renderer": episode.get("renderer"),
    }


def _write_skip(ctx: StageContext, status: str, reason: str) -> str:
    ctx.write_json(
        "publish/plan.json",
        {
            "status": status,
            "reason": reason,
            "channel": str(ctx.channel.get("slug") or ""),
            "slug": ctx.slug,
            "upload": False,
            "planned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    )
    return "publish/plan.json"


def run(ctx: StageContext) -> StageResult:
    try:
        document = publish.plan(ctx.episode_dir, _episode_record(ctx), ctx.channel, ctx.config)
    except PolicyError as exc:
        message = str(exc)
        if message.startswith("SKIPPED_BY_POLICY"):
            artifact = _write_skip(ctx, "SKIPPED_BY_POLICY", message)
            return StageResult(
                artifact=artifact,
                skipped="SKIPPED_BY_POLICY",
                metrics={"reason": message},
            )
        if message.startswith("APPROVAL_REQUIRED"):
            artifact = _write_skip(ctx, "APPROVAL_REQUIRED", message)
            return StageResult(
                artifact=artifact,
                skipped="APPROVAL_REQUIRED",
                metrics={"reason": message},
            )
        raise

    ctx.write_json("publish/plan.json", document)
    return StageResult(
        artifact="publish/plan.json",
        metrics={"status": document.get("status"), "platforms": document.get("platforms", [])},
    )
