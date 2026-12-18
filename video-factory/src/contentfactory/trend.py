"""YouTube trend discovery over yt-dlp public metadata.

No API key, no login, no browser. Every number in the result is measured from a
yt-dlp JSON payload. A failed fetch is reported in ``errors``; it is never
replaced by a guessed view count, median or outlier.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

CACHE_TTL_S = 12 * 60 * 60
TIMEOUT_S = 120
DEFAULT_BINARY = "/Library/Frameworks/Python.framework/Versions/3.12/bin/yt-dlp"


class TrendError(RuntimeError):
    """A yt-dlp invocation failed or returned unusable JSON."""


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    url: str
    channel: str
    channel_id: str
    duration: float | None
    view_count: int | None


def _ytdlp_binary() -> str:
    override = os.environ.get("CF_YTDLP")
    if override:
        return override
    if Path(DEFAULT_BINARY).is_file():
        return DEFAULT_BINARY
    found = shutil.which("yt-dlp")
    if found:
        return found
    raise TrendError("yt-dlp is not installed (set CF_YTDLP or install yt-dlp)")


def _child_env() -> dict[str, str]:
    """Allowlisted environment for yt-dlp.

    The ambient PYTHONPATH on this Mac points at a Hermes venv whose cffi
    version clashes with the Python 3.12 install that owns yt-dlp; dropping it
    is required for the binary to start at all.
    """
    keep = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "SYSTEMROOT", "USER")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    return env


def _ytdlp_json(args: list[str], timeout_s: int = TIMEOUT_S) -> dict[str, Any]:
    """Run yt-dlp and parse one JSON document. Never retries; callers record errors."""
    command = [_ytdlp_binary(), *args]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=_child_env(),
            check=False,
        )
    except FileNotFoundError as exc:
        raise TrendError(f"yt-dlp binary not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TrendError(f"yt-dlp timed out after {timeout_s}s: {' '.join(args)}") from exc

    if proc.returncode != 0:
        tail = " ".join((proc.stderr or "").strip().splitlines()[-2:])
        raise TrendError(f"yt-dlp exited {proc.returncode}: {tail[:400]}")
    try:
        document = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise TrendError(f"yt-dlp returned invalid JSON: {exc}") from exc
    if not isinstance(document, dict):
        raise TrendError("yt-dlp returned JSON that is not an object")
    return document


def _trend_section(channel_cfg: Mapping[str, Any]) -> Mapping[str, Any]:
    section = channel_cfg.get("trend") if isinstance(channel_cfg, Mapping) else None
    if isinstance(section, Mapping):
        return section
    return channel_cfg if isinstance(channel_cfg, Mapping) else {}


def _as_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _video_from_entry(
    entry: Mapping[str, Any],
    *,
    fallback_channel_id: str = "",
    fallback_channel: str = "",
) -> Video | None:
    if not isinstance(entry, Mapping):
        return None
    video_id = _text(entry.get("id"))
    if not video_id:
        return None
    url = _text(entry.get("webpage_url")) or _text(entry.get("url"))
    if not url:
        url = f"https://www.youtube.com/watch?v={video_id}"
    return Video(
        id=video_id,
        title=_text(entry.get("title")),
        url=url,
        channel=_text(entry.get("channel")) or _text(entry.get("uploader")) or fallback_channel,
        channel_id=_text(entry.get("channel_id"))
        or _text(entry.get("uploader_id"))
        or fallback_channel_id,
        duration=_as_float(entry.get("duration")),
        view_count=_as_int(entry.get("view_count")),
    )


def _duration_ok(video: Video, *, shorts_only: bool, max_seconds: float) -> bool:
    if not shorts_only:
        return True
    return video.duration is not None and video.duration <= max_seconds


def _is_outlier(views: int | None, median: float | int | None, multiple: float) -> bool:
    if views is None or median is None or median <= 0 or multiple <= 0:
        return False
    return views >= multiple * median


def _median(values: Iterable[int]) -> float | int | None:
    materialized = [value for value in values if value is not None]
    if not materialized:
        return None
    return statistics.median(materialized)


def _cache_path(cache_dir: Path, key: Mapping[str, Any]) -> Path:
    digest = hashlib.sha256(
        json.dumps(key, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return cache_dir / "cf-trend" / f"{digest}.json"


def _read_cache(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        if time.time() - path.stat().st_mtime >= CACHE_TTL_S:
            return None
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return document if isinstance(document, dict) else None


def _write_cache(path: Path, document: Mapping[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(document, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        # A cache is an optimisation; a read-only cache dir must not kill discovery.
        return


def _search_json(
    query: str,
    *,
    last_n: int,
    shorts_only: bool,
    max_seconds: float,
    cache_dir: Path,
) -> dict[str, Any]:
    key = {
        "query": query,
        "last_n": last_n,
        "shorts_only": shorts_only,
        "max_seconds": max_seconds,
    }
    path = _cache_path(cache_dir, key)
    cached = _read_cache(path)
    if cached is not None:
        return cached
    document = _ytdlp_json(
        ["--flat-playlist", "-J", "--no-warnings", f"ytsearch{last_n}:{query}"]
    )
    entries = document.get("entries")
    cacheable = isinstance(entries, list) and any(
        isinstance(entry, Mapping)
        and (
            _text(entry.get("channel_id"))
            or _text(entry.get("uploader_id"))
            or _text(entry.get("channel"))
        )
        for entry in entries
    )
    # A degraded search payload (no channel identity) must not poison the cache
    # for 12 hours; the next run should retry the fetch.
    if cacheable:
        _write_cache(path, document)
    return document


def _channel_base(channel_id: str) -> str:
    """Channel URL; uploader_id may be an @handle rather than a UC… id."""
    if channel_id.startswith("@"):
        return f"https://www.youtube.com/{channel_id}"
    return f"https://www.youtube.com/channel/{channel_id}"


def _fetch_channel(
    channel_id: str,
    *,
    last_n: int,
    shorts_only: bool,
    max_seconds: float,
) -> tuple[list[Video], list[str]]:
    base = _channel_base(channel_id)
    suffixes = ["/videos"] + (["/shorts"] if shorts_only else [])
    collected: dict[str, Video] = {}
    errors: list[str] = []
    for suffix in suffixes:
        url = base + suffix
        try:
            document = _ytdlp_json(
                [
                    "--flat-playlist",
                    "-J",
                    "--no-warnings",
                    "--playlist-end",
                    str(last_n),
                    url,
                ]
            )
        except TrendError as exc:
            errors.append(f"channel {channel_id}{suffix}: {exc}")
            continue
        for entry in document.get("entries") or []:
            video = _video_from_entry(entry, fallback_channel_id=channel_id)
            if video and _duration_ok(video, shorts_only=shorts_only, max_seconds=max_seconds):
                collected.setdefault(video.id, video)
    return list(collected.values()), errors


def _group_by_channel(videos: Iterable[Video]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    seen: set[str] = set()
    for video in videos:
        if video.id in seen:
            continue
        seen.add(video.id)
        key = video.channel_id or f"handle:{video.channel.casefold()}"
        group = groups.setdefault(
            key,
            {"channel_id": video.channel_id, "handle": video.channel or video.channel_id, "videos": []},
        )
        group["videos"].append(video)
    return sorted(groups.values(), key=lambda item: (-len(item["videos"]), item["handle"].casefold()))


def discover(
    channel_cfg: Mapping[str, Any],
    cache_dir: Path | str,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Measure recent YouTube outliers for a channel config's trend queries.

    Returns ``{'captured_at', 'queries', 'channels_checked', 'outliers', 'errors'}``.
    A failed query or channel fetch lands in ``errors``; the outlier list only
    contains videos whose views and channel median were both measured.
    """
    cfg = _trend_section(channel_cfg)
    queries = [str(query).strip() for query in (cfg.get("queries") or []) if str(query).strip()]
    last_n = max(1, int(cfg.get("last_n", 25)))
    outlier_multiple = float(cfg.get("outlier_multiple", 3))
    shorts_only = bool(cfg.get("shorts_only", True))
    max_seconds = float(cfg.get("max_seconds", 90))
    max_channels = max(0, int(cfg.get("max_channels", 5)))
    cache_root = Path(cache_dir)

    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    errors: list[str] = []
    if not queries:
        return {
            "captured_at": captured_at,
            "queries": [],
            "channels_checked": [],
            "outliers": [],
            "errors": ["trend: no queries configured"],
        }

    per_query: list[Video] = []
    for query in queries:
        try:
            document = _search_json(
                query,
                last_n=last_n,
                shorts_only=shorts_only,
                max_seconds=max_seconds,
                cache_dir=cache_root,
            )
        except TrendError as exc:
            errors.append(f"query {query!r}: {exc}")
            log(f"trend: query failed: {query}: {exc}")
            continue
        entries = document.get("entries") or []
        kept = 0
        for entry in entries:
            video = _video_from_entry(entry)
            if video is None:
                continue
            if not video.channel_id and not video.channel:
                errors.append(f"search result {video.id}: missing channel metadata")
                continue
            if not _duration_ok(video, shorts_only=shorts_only, max_seconds=max_seconds):
                continue
            per_query.append(video)
            kept += 1
        log(f"trend: query {query!r}: {len(entries)} results, {kept} usable")

    groups = _group_by_channel(per_query)
    eligible: list[dict[str, Any]] = []
    for group in groups:
        if not group["channel_id"]:
            errors.append(f"channel {group['handle']!r}: no channel_id in search results")
            continue
        eligible.append(group)

    channels_checked: list[dict[str, Any]] = []
    outliers: list[dict[str, Any]] = []
    for group in eligible[:max_channels]:
        videos, fetch_errors = _fetch_channel(
            group["channel_id"],
            last_n=last_n,
            shorts_only=shorts_only,
            max_seconds=max_seconds,
        )
        errors.extend(fetch_errors)
        if not videos and fetch_errors:
            log(f"trend: channel {group['handle']!r}: every upload fetch failed; not measured")
            continue
        measured = [video.view_count for video in videos if video.view_count is not None]
        median = _median(measured)
        channels_checked.append(
            {
                "handle": group["handle"],
                "median": median,
                "videos_seen": len(videos),
            }
        )
        if median is None or median <= 0:
            log(f"trend: channel {group['handle']!r}: no measurable median; skipped")
            continue
        for video in videos:
            views = video.view_count
            if views is None or not _is_outlier(views, median, outlier_multiple):
                continue
            outliers.append(
                {
                    "id": video.id,
                    "title": video.title,
                    "url": video.url,
                    "channel": video.channel or group["handle"],
                    "views": views,
                    "channel_median": median,
                    "multiple": round(views / median, 2),
                    "duration": video.duration,
                }
            )
        log(
            f"trend: channel {group['handle']!r}: {len(videos)} videos, median {median}, "
            f"{sum(1 for item in outliers if item['channel'] == group['handle'])} outliers"
        )

    outliers.sort(key=lambda item: (-item["multiple"], -item["views"], item["id"]))
    if not channels_checked and not outliers and not errors:
        errors.append("trend: no measurable channel data for the configured queries")
    return {
        "captured_at": captured_at,
        "queries": queries,
        "channels_checked": channels_checked,
        "outliers": outliers,
        "errors": errors,
    }
