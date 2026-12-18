"""Strategy stage: choose one tension-shaped topic and write ``strategy.json``.

Inputs (all optional except the channel): ``trend.json`` and the ``episode.json``
files of sibling episodes. A non-empty ``topic`` in this episode's own
``episode.json`` is **pinned**: it is copied verbatim into the strategy and the
model only supplies angle, tension, why and renderer.

Fail-closed rules: the renderer must be one the channel declares, and the topic
must not normalize to a topic this channel has already produced.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from contentfactory.contracts import StageContext, StageError, StageResult, topic_key

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"

TOPIC_FIELDS = ("topic", "angle", "tension", "why", "renderer")
STRATEGY_SCHEMA = {
    "required": list(TOPIC_FIELDS),
    "types": {field: "string" for field in TOPIC_FIELDS},
}


def _render_prompt(name: str, **values: str) -> str:
    """Load a prompt file and substitute ``{{placeholders}}`` (no templating engine)."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _temperature(ctx: StageContext, stage: str, default: float) -> float:
    llm_config = ctx.config.get("llm") if isinstance(ctx.config, Mapping) else None
    temperatures = (llm_config or {}).get("temperature") or {}
    try:
        return float(temperatures.get(stage, default))
    except (TypeError, ValueError):
        return default


def episode_topic(document: Any) -> str:
    """The topic an ``episode.json`` declares, or ``""`` when it has none."""
    if not isinstance(document, Mapping):
        return ""

    value = document.get("topic")
    if isinstance(value, str) and value.strip():
        return value.strip()
    spec = document.get("spec")
    if isinstance(spec, Mapping):
        value = spec.get("topic")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _past_topics(ctx: StageContext) -> list[tuple[str, str]]:
    """(episode slug, topic) for every sibling episode except this one."""
    published: list[tuple[str, str]] = []
    root = ctx.episode_dir.parent
    if not root.is_dir():
        return published
    own = ctx.episode_dir.resolve()
    for path in sorted(root.glob("*/episode.json")):
        if path.parent.resolve() == own:
            continue
        try:
            topic = episode_topic(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            topic = ""
        if topic:
            published.append((path.parent.name, topic))
    return published


def _trend_summary(ctx: StageContext) -> str:
    trend = ctx.read_json("trend.json")
    if not isinstance(trend, Mapping):
        return "NO_DATA"
    lines: list[str] = []
    checked = trend.get("channels_checked")
    if checked:
        lines.append(f"channels_checked: {checked}")
    outliers = trend.get("outliers") or []
    if isinstance(outliers, list):
        for item in outliers[:8]:
            if isinstance(item, Mapping):
                bits = [
                    str(item[key])
                    for key in ("title", "views", "multiple", "url")
                    if item.get(key) is not None
                ]
                if bits:
                    lines.append(" | ".join(bits))
            elif item:
                lines.append(str(item))
    return "\n".join(lines) if lines else "NO_DATA"


def run(ctx: StageContext) -> StageResult:
    capabilities = (ctx.channel.get("renderers") or {}).get("capabilities") or {}
    renderers = [name for name in capabilities if capabilities[name]]
    if not renderers:
        raise StageError("strategy: channel declares no usable renderers")

    episode = ctx.read_json("episode.json", default=None)
    pinned = episode_topic(episode)
    pinned_renderer = ""
    if isinstance(episode, Mapping):
        candidate = str(episode.get("renderer") or "").strip()
        if candidate:
            if candidate not in capabilities or not capabilities[candidate]:
                raise StageError(
                    f"strategy: episode renderer {candidate!r} is not configured for this channel; "
                    f"choose one of: {', '.join(renderers)}"
                )
            pinned_renderer = candidate
    forced_key = episode.get("topic_key") if isinstance(episode, Mapping) else ""
    allow_duplicate = isinstance(forced_key, str) and "#" in forced_key
    past = _past_topics(ctx)
    past_block = "\n".join(f"- {topic} (episode: {slug})" for slug, topic in past) or "none yet"
    prompt = _render_prompt(
        "strategy",
        niche=str(ctx.channel.get("niche") or "general interest"),
        audience=str(ctx.channel.get("audience") or "a general audience"),
        renderers=", ".join(renderers),
        past_topics=past_block,
        trend=_trend_summary(ctx),
    )

    ask = "Return the strategy JSON object now."
    if pinned:
        ask += (
            f'\nThe episode topic is pinned to: "{pinned}". Use that exact topic string '
            'as "topic"; only angle, tension, why and renderer are yours to choose.'
        )

    document = ctx.llm.json(
        stage="strategy",
        system=prompt,
        prompt=ask,
        schema=STRATEGY_SCHEMA,
        temperature=_temperature(ctx, "strategy", 0.7),
        max_tokens=700,
    )
    if not isinstance(document, Mapping):
        raise StageError("strategy: model did not return a JSON object")

    for field in TOPIC_FIELDS:
        value = document.get(field)
        if field == "topic" and pinned:
            continue
        if not isinstance(value, str) or not value.strip():
            raise StageError(f"strategy: model returned an empty or non-string {field!r}")

    topic = pinned or document["topic"].strip()
    renderer = pinned_renderer or document["renderer"].strip()
    if renderer not in capabilities or not capabilities[renderer]:
        raise StageError(
            f"strategy: renderer {renderer!r} is not configured for this channel; "
            f"choose one of: {', '.join(renderers)}"
        )

    key = topic_key(topic)
    if not key:
        raise StageError(f"strategy: topic {topic!r} has no usable topic_key")
    for slug, used_topic in past:
        if not allow_duplicate and topic_key(used_topic) == key:
            raise StageError(
                f"strategy: duplicate topic {topic!r} — already used by episode {slug!r} "
                f"({used_topic!r})"
            )

    ctx.write_json(
        "strategy.json",
        {
            "schema": 1,
            "topic": topic,
            "angle": document["angle"].strip(),
            "tension": document["tension"].strip(),
            "why": document["why"].strip(),
            "renderer": renderer,
            "topic_key": key,
            "pinned": bool(pinned),
        },
    )
    ctx.log(f"strategy: {topic!r} via {renderer}")
    return StageResult(
        artifact="strategy.json",
        cost_usd=0.0,
        metrics={"renderer": renderer, "pinned": bool(pinned), "topic_key": key},
    )
