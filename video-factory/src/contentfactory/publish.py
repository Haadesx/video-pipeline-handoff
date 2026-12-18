"""Publish policy gate. Builds an upload plan; never talks to YouTube in this milestone.

Refusal order is deliberate and tested: channel policy first (cheapest, most
fundamental), then the human approval receipt, then credentials, then freshness
of the approved video hash.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .contracts import CredentialError, PolicyError, sha256_file


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _env_names(value: Any) -> list[str]:
    """Flatten a channel credential declaration into unique env var names."""
    names: list[str] = []

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, str):
            if node.strip() and node.strip() not in names:
                names.append(node.strip())
        elif isinstance(node, Mapping):
            for item in node.values():
                walk(item)
        elif isinstance(node, (list, tuple, set)):
            for item in node:
                walk(item)

    walk(value)
    return names


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        for key in ("text", "line", "hook", "title"):
            if key in value:
                return _text(value[key])
    return str(value)


def plan(
    episode_dir: Path,
    episode: Mapping[str, Any],
    channel: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    episode_dir = Path(episode_dir)
    episode = dict(episode or {})
    channel = dict(channel or {})
    publish_cfg = dict(_mapping(channel.get("publish")))

    # 1. Channel policy. Disabled publishing is not an error; it is a skip.
    if publish_cfg.get("enabled") is not True:
        raise PolicyError("SKIPPED_BY_POLICY: publishing disabled for channel")

    # 2. Human approval of this exact video.
    decision = _read_json(episode_dir / "approval" / "decision.json")
    if not decision or decision.get("status") != "approved":
        raise PolicyError("APPROVAL_REQUIRED")

    # 3. Declared credentials must actually exist in the environment.
    credential_names = _env_names(publish_cfg.get("credentials"))
    if not credential_names:
        raise CredentialError("publish: channel.publish.credentials is not configured")
    missing = [name for name in credential_names if not os.environ.get(name)]
    if missing:
        raise CredentialError(f"publish: missing credentials: {', '.join(missing)}")

    # 4. The approval receipt must cover the bytes that would be uploaded.
    video = episode_dir / "artifacts" / "final.mp4"
    video_sha = sha256_file(video)
    receipt_sha = decision.get("video_sha256") or decision.get("video_sha")
    if not video_sha or not receipt_sha or video_sha != receipt_sha:
        raise PolicyError("APPROVAL_STALE")

    script = _read_json(episode_dir / "script.json") or {}
    title = _text(episode.get("title") or script.get("title") or episode.get("topic") or episode_dir.name)
    hook = _text(episode.get("hook") or script.get("hook"))
    platforms = publish_cfg.get("platforms") or ["youtube"]

    return {
        "status": "READY",
        "channel": str(channel.get("slug") or episode.get("channel") or ""),
        "slug": str(episode.get("slug") or episode_dir.name),
        "title": title,
        "description": _text(episode.get("description") or script.get("description") or hook),
        "platforms": [str(platform) for platform in platforms],
        "video": str(video.resolve()),
        "video_sha256": video_sha,
        "credentials": credential_names,
        "approved_at": decision.get("decided_at"),
        "approval_note": decision.get("note", ""),
        "scheduled_for": publish_cfg.get("schedule_at"),
        "upload": False,
        "planned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def upload(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    """Deliberately unimplemented: this milestone must not reach YouTube."""
    raise NotImplementedError("publish.upload is not implemented in this milestone")
