"""Local approval queue with an optional, fail-closed Telegram delivery.

The queue is the source of truth: ``approval/request.json`` is written before any
network call, so a Telegram outage never loses the request. Nothing here polls
Telegram (``getUpdates`` is deliberately absent: the Hermes gateway may own a
different bot).
"""

from __future__ import annotations

import json
import os
import secrets
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .contracts import CFError, sha256_file

MISSING_TOKEN_DETAIL = "CF_TELEGRAM_BOT_TOKEN not configured"
MISSING_CHAT_DETAIL = "CF_TELEGRAM_CHAT_ID not configured"
TELEGRAM_API_DEFAULT = "https://api.telegram.org"
MAX_VIDEO_BYTES = 50 * 1024 * 1024


class ApprovalError(CFError):
    """The approval queue is missing an input or has an inconsistent receipt."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write_json(path: Path, document: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Mapping):
        for key in ("text", "line", "hook", "title"):
            if key in value:
                return _text(value[key])
    return str(value)


def _truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "pass", "passed", "ok", "supported"}
    return bool(value)


def _factcheck_pass(factcheck: Any) -> bool:
    """Fail closed: only an explicit pass, or a clean claim ledger, counts."""
    if not isinstance(factcheck, Mapping):
        return False
    for key in ("pass", "passed", "ok"):
        if key in factcheck:
            return _truthy(factcheck[key])
    claims = factcheck.get("claims")
    if isinstance(claims, list) and claims:
        verdicts = [
            str(claim.get("verdict", "")).strip().lower()
            for claim in claims
            if isinstance(claim, Mapping)
        ]
        return bool(verdicts) and not any(
            verdict in {"contradicted", "unsupported", "fail", "failed", "error"}
            for verdict in verdicts
        )
    contradicted = factcheck.get("contradicted")
    unsupported = factcheck.get("unsupported")
    if contradicted is not None or unsupported is not None:
        try:
            return int(contradicted or 0) == 0 and int(unsupported or 0) == 0
        except (TypeError, ValueError):
            return False
    return False


def request(
    episode_dir: Path,
    episode: Mapping[str, Any],
    metadata: Mapping[str, Any],
    factcheck: Any,
    telegram: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write ``approval/request.json`` and try the optional Telegram notification.

    The local request is written first and always survives a Telegram failure.
    A missing video refuses the request: there is nothing for a human to approve.
    """
    episode_dir = Path(episode_dir)
    episode = dict(episode or {})
    metadata = dict(metadata or {})

    video_path = Path(metadata.get("video_path") or episode_dir / "artifacts" / "final.mp4")
    if not video_path.is_file():
        raise ApprovalError(f"approval: video {video_path} is missing (expected artifacts/final.mp4)")
    video_sha = sha256_file(video_path)

    slug = str(episode.get("slug") or episode_dir.name)
    document: dict[str, Any] = {
        "status": "pending",
        "slug": slug,
        "video_sha256": video_sha,
        "title": _text(metadata.get("title") or episode.get("title") or episode.get("topic") or slug),
        "hook": _text(metadata.get("hook") or episode.get("hook")),
        "duration_s": _as_float(metadata.get("duration_s") or episode.get("duration_s")),
        "factcheck_pass": _factcheck_pass(factcheck),
        "requested_at": _now(),
        "video_path": str(video_path.resolve()),
        "telegram": {"sent": False, "detail": MISSING_TOKEN_DETAIL},
    }

    request_path = episode_dir / "approval" / "request.json"
    _write_json(request_path, document)

    config = dict(telegram or {})
    token = config.get("token")
    if token is None:
        token = os.environ.get(str(config.get("token_env") or "CF_TELEGRAM_BOT_TOKEN"))
    chat_id = config.get("chat_id")
    if chat_id in (None, ""):
        chat_id = os.environ.get(str(config.get("chat_env") or "CF_TELEGRAM_CHAT_ID"))

    result = send_request(token, chat_id, document)
    document["telegram"] = {
        "sent": bool(result.get("sent")),
        "detail": str(result.get("detail") or ""),
    }
    if result.get("message_id") is not None:
        document["telegram"]["message_id"] = result["message_id"]
    if result.get("method"):
        document["telegram"]["method"] = result["method"]
    _write_json(request_path, document)
    return document


def decide(episode_dir: Path, approve: bool, note: str = "") -> dict[str, Any]:
    """Record a human decision against the exact video hash that was requested."""
    episode_dir = Path(episode_dir)
    approved_request = _read_json(episode_dir / "approval" / "request.json")
    if not approved_request:
        raise ApprovalError("approval: request.json is missing; nothing to decide")

    document = {
        "status": "approved" if approve else "rejected",
        "slug": approved_request.get("slug") or episode_dir.name,
        "video_sha256": approved_request.get("video_sha256"),
        "title": approved_request.get("title"),
        "note": str(note or ""),
        "decided_at": _now(),
    }
    _write_json(episode_dir / "approval" / "decision.json", document)
    return document


def status(episode_dir: Path) -> str:
    """Return pending / approved / rejected, or ``missing`` when no request exists."""
    episode_dir = Path(episode_dir)
    decision = _read_json(episode_dir / "approval" / "decision.json")
    if decision:
        value = str(decision.get("status") or "")
        if value in {"pending", "approved", "rejected"}:
            return value
        return "missing"
    if _read_json(episode_dir / "approval" / "request.json"):
        return "pending"
    return "missing"


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _caption(document: Mapping[str, Any]) -> str:
    duration = _as_float(document.get("duration_s"))
    factcheck = "PASS" if document.get("factcheck_pass") else "NOT PASSED"
    lines = [
        str(document.get("title") or "Episode ready for review"),
        str(document.get("hook") or ""),
        f"{duration:.0f}s · factcheck {factcheck}",
        "Approve to publish, or Edit to send it back.",
    ]
    return "\n\n".join(line for line in lines if line)[:1024]


def _keyboard(document: Mapping[str, Any]) -> dict[str, Any]:
    slug = str(document.get("slug") or "episode")
    approve = f"cf:approve:{slug}"[:64]
    edit = f"cf:edit:{slug}"[:64]
    return {
        "inline_keyboard": [
            [
                {"text": "✅ Approve", "callback_data": approve},
                {"text": "✏️ Edit", "callback_data": edit},
            ]
        ]
    }


def _telegram_method(size_bytes: int) -> str:
    """Bot API caps bot uploads at 50 MB; larger files go as documents."""
    return "sendVideo" if size_bytes <= MAX_VIDEO_BYTES else "sendDocument"


def _api_base() -> str:
    return os.environ.get("CF_TELEGRAM_API_BASE", TELEGRAM_API_DEFAULT).rstrip("/")


def _post_multipart(
    url: str,
    fields: Mapping[str, str],
    file_field: str,
    file_path: Path,
    content_type: str,
) -> dict[str, Any]:
    boundary = f"----CF{secrets.token_hex(12)}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    chunks.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
    )
    chunks.append(file_path.read_bytes())
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)

    http_request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(http_request, timeout=120) as response:
            payload = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    return json.loads(payload)


def send_request(token: str | None, chat_id: str | None, request: Mapping[str, Any]) -> dict[str, Any]:
    """Deliver one approval card. Never raises; every failure is ``sent: False``."""
    try:
        return _send_request(token, chat_id, request)
    except Exception as exc:  # even malformed input must fail closed
        return {"sent": False, "detail": f"telegram send failed: {type(exc).__name__}: {exc}"}


def _send_request(token: str | None, chat_id: str | None, request: Mapping[str, Any]) -> dict[str, Any]:
    if not token:
        return {"sent": False, "detail": MISSING_TOKEN_DETAIL}
    if chat_id in (None, ""):
        return {"sent": False, "detail": MISSING_CHAT_DETAIL}

    video_value = request.get("video_path")
    if not video_value:
        return {"sent": False, "detail": "approval request has no video_path"}
    video = Path(str(video_value))
    if not video.is_file():
        return {"sent": False, "detail": f"video not found: {video}"}

    method = _telegram_method(video.stat().st_size)
    file_field = "video" if method == "sendVideo" else "document"
    content_type = "video/mp4" if method == "sendVideo" else "application/octet-stream"
    url = f"{_api_base()}/bot{token}/{method}"
    fields = {
        "chat_id": str(chat_id),
        "caption": _caption(request),
        "reply_markup": json.dumps(_keyboard(request), ensure_ascii=False),
    }

    try:
        payload = _post_multipart(url, fields, file_field, video, content_type)
        if not payload.get("ok"):
            return {
                "sent": False,
                "detail": f"telegram rejected the upload: {payload.get('description', 'unknown error')}",
            }
        result = payload.get("result") or {}
        return {
            "sent": True,
            "detail": "sent",
            "method": method,
            "message_id": result.get("message_id"),
        }
    except Exception as exc:  # fail closed, never fail the episode on a notification
        return {"sent": False, "detail": f"telegram send failed: {type(exc).__name__}: {exc}"}
