"""Trend stage: measure YouTube outliers and write trend.json.

Missing trend data never fails an episode. The stage records NO_DATA so the
pipeline can pause that episode while other channels keep running.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .. import trend
from ..contracts import StageContext, StageResult


def _cache_root(ctx: StageContext) -> Path:
    factory = (ctx.config or {}).get("factory") or {}
    configured = factory.get("cache_dir") if isinstance(factory, Mapping) else None
    if configured:
        return Path(configured)

    episode_dir = Path(ctx.episode_dir)
    for parent in episode_dir.parents:
        if (parent / "config" / "content_factory.yaml").is_file():
            return parent / ".cache"
    parents = episode_dir.parents
    if len(parents) >= 2:
        return parents[1] / ".cache"
    return episode_dir / ".cache"


def run(ctx: StageContext) -> StageResult:
    channel = ctx.channel or {}
    trend_cfg = channel.get("trend") if isinstance(channel, Mapping) else None
    if not isinstance(trend_cfg, Mapping) or not trend_cfg.get("queries"):
        ctx.log("trend: channel has no trend queries; skipping")
        return StageResult(skipped="NO_TREND_CONFIG", metrics={"outliers": 0, "errors": 1})

    document = trend.discover(channel, _cache_root(ctx), ctx.log)
    ctx.write_json("trend.json", document)

    outliers = document.get("outliers") or []
    errors = document.get("errors") or []
    metrics = {"outliers": len(outliers), "errors": len(errors)}
    ctx.log(f"trend: {metrics['outliers']} outliers, {metrics['errors']} errors")

    if errors and not outliers:
        return StageResult(artifact="trend.json", metrics=metrics, skipped="NO_DATA")
    return StageResult(artifact="trend.json", metrics=metrics)
