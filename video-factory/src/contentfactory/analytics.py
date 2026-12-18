"""Post-publish analytics: read public YouTube stats via yt-dlp, never OAuth.

The stage is inert until published IDs exist and the channel declares the
credential names its analytics policy requires. It writes ``analytics/report.json``
only when at least one video actually returned data.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

_YT_ID = re.compile(r"(?:v=|/shorts/|youtu\.be/)([A-Za-z0-9_-]{6,})")


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _env_names(value: Any) -> list[str]:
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


def _normalize_id(value: Any) -> str | None:
    if isinstance(value, Mapping):
        for key in ("video_id", "id", "url", "watch_url"):
            if key in value:
                return _normalize_id(value[key])
        return None
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = _YT_ID.search(text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{6,}", text):
        return text
    return None


def _published_ids(episode_dir: Path, episode: Mapping[str, Any]) -> list[str]:
    """Collect published video IDs from the episode record or a publish receipt."""
    found: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, (list, tuple)):
            for item in value:
                add(item)
        else:
            video_id = _normalize_id(value)
            if video_id and video_id not in found:
                found.append(video_id)

    for key in ("published_videos", "published", "videos", "video_id", "video"):
        if key in episode:
            add(episode[key])

    for relative in ("publish/receipt.json", "publish/plan.json"):
        document = _read_json(episode_dir / relative) or {}
        status = str(document.get("status") or "").upper()
        if status in {"UPLOADED", "PUBLISHED", "LIVE"}:
            for key in ("videos", "published_videos", "video_id", "video"):
                if key in document:
                    add(document[key])

    return found


def _number(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _probe_video(video_id: str) -> dict[str, Any]:
    """Read one public video's stats with yt-dlp (no login, no writes)."""
    executable = os.environ.get("YT_DLP") or shutil.which("yt-dlp")
    if not executable:
        raise RuntimeError("yt-dlp not found on PATH (set YT_DLP to its path)")
    command = [
        executable,
        "--dump-single-json",
        "--skip-download",
        "--no-warnings",
        "--no-playlist",
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-300:]
        raise RuntimeError(f"yt-dlp failed for {video_id}: {detail}")
    data = json.loads(completed.stdout)
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": data.get("title"),
        "view_count": _number(data.get("view_count")),
        "like_count": _number(data.get("like_count")),
        "comment_count": _number(data.get("comment_count")),
        "duration_s": _number(data.get("duration")),
        "upload_date": data.get("upload_date"),
    }


def collect(
    episode_dir: Path,
    episode: Mapping[str, Any],
    channel: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    episode_dir = Path(episode_dir)
    episode = dict(episode or {})
    channel = dict(channel or {})
    analytics_cfg = dict(_mapping(channel.get("analytics")))

    ids = _published_ids(episode_dir, episode)
    if not ids:
        return {"status": "NO_PUBLISHED_VIDEOS"}

    credential_names = _env_names(analytics_cfg.get("credentials"))
    if not credential_names:
        # Some channels declare one credential set under publish; reuse it when
        # the analytics block does not repeat the names.
        credential_names = _env_names(_mapping(channel.get("publish")).get("credentials"))
    if not credential_names:
        return {"status": "CREDENTIALS_MISSING"}
    missing = [name for name in credential_names if not os.environ.get(name)]
    if missing:
        return {"status": "CREDENTIALS_MISSING"}

    if analytics_cfg.get("enabled") is not True:
        return {"status": "ANALYTICS_DISABLED"}

    videos: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for video_id in ids:
        try:
            videos.append(_probe_video(video_id))
        except Exception as exc:  # one bad read must not hide the others
            errors.append({"video_id": video_id, "error": str(exc)[:300]})

    if not videos:
        return {"status": "NO_DATA", "errors": errors}

    report = {
        "status": "OK" if not errors else "PARTIAL",
        "channel": str(channel.get("slug") or episode.get("channel") or ""),
        "slug": str(episode.get("slug") or episode_dir.name),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "yt-dlp public metadata",
        "videos": videos,
        "errors": errors,
        "totals": {
            "views": sum(video.get("view_count") or 0 for video in videos),
            "likes": sum(video.get("like_count") or 0 for video in videos),
            "comments": sum(video.get("comment_count") or 0 for video in videos),
        },
    }
    path = episode_dir / "analytics" / "report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return report
