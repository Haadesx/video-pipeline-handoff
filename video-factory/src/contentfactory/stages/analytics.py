"""Analytics stage: public stats only, skipped until there is something to read."""

from __future__ import annotations

from .. import analytics
from ..contracts import StageContext, StageResult

SKIP_STATUSES = ("NO_PUBLISHED_VIDEOS", "CREDENTIALS_MISSING", "ANALYTICS_DISABLED")


def run(ctx: StageContext) -> StageResult:
    script = ctx.read_json("script.json", {}) or {}
    strategy = ctx.read_json("strategy.json", {}) or {}
    episode_record = ctx.read_json("episode.json", {}) or {}
    receipt = ctx.read_json("publish/receipt.json", {}) or {}
    episode = {
        **episode_record,
        "slug": ctx.slug,
        "channel": str(ctx.channel.get("slug") or ""),
        "topic": strategy.get("topic") or script.get("title") or ctx.slug,
        "published_videos": episode_record.get("published_videos") or receipt.get("videos", []),
    }

    report = analytics.collect(ctx.episode_dir, episode, ctx.channel, ctx.config)
    status = str(report.get("status") or "")
    if status in SKIP_STATUSES:
        return StageResult(skipped=status, metrics={"status": status, **report})

    return StageResult(
        artifact="analytics/report.json",
        metrics={
            "status": status,
            "views": (report.get("totals") or {}).get("views", 0),
        },
    )
