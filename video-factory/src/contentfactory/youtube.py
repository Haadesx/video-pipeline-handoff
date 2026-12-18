import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import publish
from .config import load, load_channel
from .contracts import CFError, CredentialError, PolicyError, sha256_json

API_BASE = "https://www.googleapis.com/youtube/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
UPLOAD_PATH = "/upload/youtube/v3/videos"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ROLES = ("client_id", "client_secret", "refresh_token")
TIMEOUT_S = 300
VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}\Z")
RANGE_RE = re.compile(r"bytes=0-(\d+)\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


class UploadError(CFError):
    pass


class Response:
    def __init__(self, status, headers=None, body=b""):
        self.status = status
        self.headers = dict(headers or {})
        self.body = body

    def header(self, name):
        for key, value in self.headers.items():
            if str(key).lower() == str(name).lower():
                return value
        return None

    def json(self):
        return json.loads(self.body.decode("utf-8"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _urlopen(request):
    try:
        with _OPENER.open(request, timeout=TIMEOUT_S) as response:
            return Response(
                response.status, dict(response.headers.items()), response.read()
            )
    except urllib.error.HTTPError as exc:
        headers = dict(exc.headers.items()) if exc.headers else {}
        try:
            body = exc.read()
        except Exception:
            body = b""
        return Response(exc.code, headers, body)


def _read_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise UploadError(f"STATE_UNREADABLE: {path.name} is not valid JSON") from None


def _read_persistent(path, code):
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise UploadError(f"{code}: {path.name} is not valid JSON") from None
    if document is None:
        raise UploadError(f"{code}: {path.name} is null")
    return document


def _write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    data = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    descriptor = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _video_id_ok(value):
    return isinstance(value, str) and bool(VIDEO_ID_RE.match(value))


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _youtube_cfg(channel):
    return _mapping(_mapping(channel).get("youtube"))


def _require_switches(config, channel):
    config_publish = _mapping(_mapping(config).get("publish"))
    channel_publish = _mapping(_mapping(channel).get("publish"))
    if config_publish.get("enabled") is not True:
        raise PolicyError("SKIPPED_BY_POLICY: factory publish.enabled is not true")
    if channel_publish.get("enabled") is not True:
        raise PolicyError("SKIPPED_BY_POLICY: publishing disabled for channel")
    if config_publish.get("require_approval") is not True:
        raise PolicyError(
            "APPROVAL_POLICY_DISABLED: factory publish.require_approval is not true"
        )
    if channel_publish.get("require_approval") is not True:
        raise PolicyError(
            "APPROVAL_POLICY_DISABLED: channel publish.require_approval is not true"
        )


def _credential_names(channel):
    credentials = _mapping(_mapping(channel).get("publish")).get("credentials")
    if isinstance(credentials, dict):
        names = {}
        for role in ROLES:
            value = credentials.get(role)
            if not isinstance(value, str) or not value.strip():
                raise CredentialError(
                    "youtube: channel.publish.credentials must name client_id, "
                    "client_secret and refresh_token env vars"
                )
            names[role] = value.strip()
        return names
    if isinstance(credentials, (list, tuple)):
        values = [str(value).strip() for value in credentials]
        if len(values) != 3 or any(not value for value in values):
            raise CredentialError(
                "youtube: channel.publish.credentials must list exactly 3 env vars "
                "(client_id, client_secret, refresh_token)"
            )
        return dict(zip(ROLES, values))
    raise CredentialError(
        "youtube: channel.publish.credentials must map roles to env vars"
    )


def _credential_values(names):
    values = {}
    missing = []
    for role in ROLES:
        env_name = names.get(role)
        value = os.environ.get(env_name) if isinstance(env_name, str) else None
        if not value:
            missing.append(env_name or role)
        else:
            values[role] = value.strip()
    if missing:
        raise CredentialError(f"youtube: missing credentials: {', '.join(missing)}")
    return values


def _qa_gate(episode_dir, video_sha):
    report = _read_json(episode_dir / "qa" / "report.json")
    if not isinstance(report, dict):
        raise PolicyError("QA_NOT_PASSED: qa/report.json is missing")
    if report.get("overall") != "pass":
        raise PolicyError(
            f"QA_NOT_PASSED: qa/report.json overall is {report.get('overall')!r}, not 'pass'"
        )
    recorded = report.get("video_sha256")
    if not isinstance(recorded, str) or not recorded:
        raise PolicyError("QA_STALE: qa/report.json has no video_sha256")
    if recorded != video_sha:
        raise PolicyError(
            "QA_STALE: qa/report.json video_sha256 does not match final.mp4"
        )


def _factcheck_gate(episode_dir):
    document = _read_json(episode_dir / "factcheck.json")
    if not isinstance(document, dict):
        raise PolicyError("FACTCHECK_REQUIRED: factcheck.json is missing")
    claims = document.get("claims")
    if not isinstance(claims, list) or not claims:
        raise PolicyError("FACTCHECK_REQUIRED: factcheck.json has no claims")
    if document.get("pass") is not True:
        raise PolicyError("FACTCHECK_NOT_CLEAN: factcheck.json did not pass")
    for claim in claims:
        if not isinstance(claim, dict):
            raise PolicyError("FACTCHECK_NOT_CLEAN: malformed claim")
        identifier = claim.get("id") or "?"
        if str(claim.get("verdict") or "").strip().lower() != "supported":
            raise PolicyError(
                f"FACTCHECK_NOT_CLEAN: claim {identifier} is not supported"
            )
        sources = claim.get("sources")
        if not isinstance(sources, list) or not any(
            isinstance(source, str) and source.strip() for source in sources
        ):
            raise PolicyError(
                f"FACTCHECK_NOT_CLEAN: claim {identifier} has no citations"
            )


def build_metadata(plan, channel):
    youtube_cfg = _youtube_cfg(channel)
    snippet = {
        "title": str(plan.get("title") or ""),
        "description": str(plan.get("description") or ""),
    }
    tags = youtube_cfg.get("tags")
    if isinstance(tags, (list, tuple)):
        cleaned = [str(tag).strip() for tag in tags if str(tag).strip()]
        if cleaned:
            snippet["tags"] = cleaned
    snippet["categoryId"] = str(youtube_cfg.get("category_id") or "27")
    return {"snippet": snippet, "status": {"privacyStatus": "private"}}


def metadata_sha256(metadata):
    return sha256_json(metadata)


def _release_gate(episode_dir, channel, plan, digest):
    release = _read_json(episode_dir / "youtube" / "release.json")
    expected = f"expected metadata_sha256 {digest}"
    if not isinstance(release, dict) or release.get("status") != "released":
        raise PolicyError(
            f"RELEASE_REQUIRED: youtube/release.json is missing or not released ({expected})"
        )
    if not isinstance(release.get("confirmed_by"), str) or not release[
        "confirmed_by"
    ].strip():
        raise PolicyError(
            f"RELEASE_REQUIRED: youtube/release.json has no confirmed_by ({expected})"
        )
    if release.get("privacy") != "private":
        raise PolicyError("RELEASE_STALE: release privacy must be private")
    if release.get("video_sha256") != plan.get("video_sha256"):
        raise PolicyError(
            "RELEASE_STALE: release video_sha256 does not match final.mp4"
        )
    if release.get("metadata_sha256") != digest:
        raise PolicyError(
            f"RELEASE_STALE: release metadata_sha256 does not match approved metadata ({expected})"
        )
    if release.get("title") != plan.get("title"):
        raise PolicyError("RELEASE_STALE: release title does not match approved metadata")
    config_id = str(_youtube_cfg(channel).get("channel_id") or "").strip()
    release_id = str(release.get("channel_id") or "").strip()
    if not release_id:
        raise PolicyError("RELEASE_CHANNEL_MISMATCH: release has no channel_id")
    if config_id and config_id != release_id:
        raise PolicyError(
            f"RELEASE_CHANNEL_MISMATCH: release channel {release_id} != "
            f"channel.youtube.channel_id {config_id}"
        )
    confirmed_at = _parse_time(release.get("confirmed_at"))
    approved_at = _parse_time(plan.get("approved_at"))
    if confirmed_at is None or approved_at is None:
        raise PolicyError(
            "RELEASE_STALE: release confirmed_at or approval decided_at is missing or invalid"
        )
    if confirmed_at < approved_at:
        raise PolicyError(
            "RELEASE_STALE: release confirmation predates the approval decision"
        )
    return release, release_id


def _receipt_valid(receipt):
    return (
        isinstance(receipt, dict)
        and receipt.get("status") == "verified"
        and _video_id_ok(receipt.get("video_id"))
        and isinstance(receipt.get("channel_id"), str)
        and bool(receipt["channel_id"].strip())
        and receipt.get("privacy_status") == "private"
        and isinstance(receipt.get("video_sha256"), str)
        and bool(SHA256_RE.match(receipt["video_sha256"]))
    )


def preflight(episode_dir, episode, channel, config):
    episode_dir = Path(episode_dir)
    receipt = _read_persistent(
        episode_dir / "youtube" / "receipt.json", "RECEIPT_UNREADABLE"
    )
    if receipt is not None:
        if _receipt_valid(receipt):
            return _already(receipt)
        raise UploadError(
            "RECEIPT_UNREADABLE: youtube/receipt.json exists but is not a verified receipt"
        )
    _require_switches(config, channel)
    plan = publish.plan(episode_dir, episode, channel, config)
    platforms = [str(item).strip().lower() for item in plan.get("platforms") or []]
    if "youtube" not in platforms:
        raise PolicyError(
            "PLATFORM_NOT_ENABLED: channel publish.platforms does not include youtube"
        )
    names = _credential_names(channel)
    _qa_gate(episode_dir, plan["video_sha256"])
    _factcheck_gate(episode_dir)
    metadata = build_metadata(plan, channel)
    digest = metadata_sha256(metadata)
    _release, intended = _release_gate(episode_dir, channel, plan, digest)
    return {
        "status": "READY_FOR_UPLOAD",
        "slug": plan.get("slug"),
        "channel": plan.get("channel"),
        "title": plan.get("title"),
        "video": plan.get("video"),
        "video_sha256": plan.get("video_sha256"),
        "approved_at": plan.get("approved_at"),
        "metadata": metadata,
        "metadata_sha256": digest,
        "channel_id": intended,
        "privacy": "private",
        "credentials": names,
        "release": "youtube/release.json",
    }


def _already(receipt):
    return {
        "status": "ALREADY_UPLOADED",
        "video_id": receipt.get("video_id"),
        "channel_id": receipt.get("channel_id"),
        "privacy": receipt.get("privacy_status"),
        "video_sha256": receipt.get("video_sha256"),
        "receipt": "youtube/receipt.json",
    }


def _scrub_values(values, session=None):
    scrubbed = [str(value) for value in values if value]
    if session:
        scrubbed.append(str(session))
        parsed = urllib.parse.urlsplit(str(session))
        for value in urllib.parse.parse_qs(parsed.query).get("upload_id", []):
            if value:
                scrubbed.append(value)
    return scrubbed


def _safe_values(message, values):
    text = str(message)
    for value in values:
        if value:
            text = text.replace(str(value), "[redacted]")
    return text


def _json_object(response, code):
    try:
        payload = response.json()
    except Exception:
        raise UploadError(f"{code}: response body is not JSON") from None
    if not isinstance(payload, dict):
        raise UploadError(f"{code}: response body is not an object")
    return payload


def _access_token(transport, values, secrets):
    body = urllib.parse.urlencode(
        {
            "client_id": values["client_id"],
            "client_secret": values["client_secret"],
            "refresh_token": values["refresh_token"],
            "grant_type": "refresh_token",
        }
    ).encode()
    request = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        response = transport(request)
    except Exception as exc:
        raise UploadError(
            _safe_values(f"TOKEN_EXCHANGE_FAILED: {type(exc).__name__}: {exc}", secrets)
        ) from None
    status = int(getattr(response, "status", 0) or 0)
    if status != 200:
        raise UploadError(f"TOKEN_EXCHANGE_FAILED: HTTP {status}")
    payload = _json_object(response, "TOKEN_EXCHANGE_FAILED")
    token = payload.get("access_token")
    if not isinstance(token, str) or not token.strip():
        raise UploadError("TOKEN_EXCHANGE_FAILED: response has no access_token")
    return token.strip()


def _authenticate(transport, token, intended, secrets):
    if not intended:
        raise UploadError("CHANNEL_IDENTITY_UNVERIFIED: no intended channel id")
    request = urllib.request.Request(
        f"{API_BASE}/channels?part=id&mine=true",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        response = transport(request)
    except Exception as exc:
        raise UploadError(
            _safe_values(
                f"CHANNEL_IDENTITY_UNVERIFIED: {type(exc).__name__}: {exc}", secrets
            )
        ) from None
    status = int(getattr(response, "status", 0) or 0)
    if status != 200:
        raise UploadError(f"CHANNEL_IDENTITY_UNVERIFIED: HTTP {status}")
    payload = _json_object(response, "CHANNEL_IDENTITY_UNVERIFIED")
    items = payload.get("items")
    found_ids = []
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("id"):
                found_ids.append(str(item["id"]))
    found_ids = sorted(set(found_ids))
    if found_ids == [intended]:
        return intended
    if intended in found_ids:
        raise PolicyError(
            "CHANNEL_MISMATCH: the token exposes multiple channels "
            f"({', '.join(found_ids)}); cannot bind the upload target to {intended}"
        )
    if found_ids:
        raise PolicyError(
            "CHANNEL_MISMATCH: authenticated channels "
            f"{', '.join(found_ids)} do not include intended {intended}"
        )
    raise UploadError("CHANNEL_IDENTITY_UNVERIFIED: no channel returned for the token")


def _require_trusted_upload_url(url):
    parsed = urllib.parse.urlsplit(str(url))
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if (
        parsed.scheme != "https"
        or not (host == "googleapis.com" or host.endswith(".googleapis.com"))
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port not in (None, 443)
        or not parsed.path.startswith(UPLOAD_PATH)
    ):
        raise PolicyError(
            "UNTRUSTED_UPLOAD_HOST: refusing to send credentials or bytes to "
            f"{host or 'an unknown host'!r}"
        )


def _initiate(transport, token, metadata, size, secrets):
    url = (
        f"{UPLOAD_URL}?uploadType=resumable&part=snippet,status"
        "&notifySubscribers=false"
    )
    body = json.dumps(metadata, ensure_ascii=False).encode()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(size),
    }
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        response = transport(request)
    except Exception as exc:
        raise UploadError(
            _safe_values(f"UPLOAD_INIT_FAILED: {type(exc).__name__}: {exc}", secrets)
        ) from None
    status = int(getattr(response, "status", 0) or 0)
    if status not in (200, 201):
        raise UploadError(f"UPLOAD_INIT_FAILED: HTTP {status}")
    location = response.header("location")
    if not isinstance(location, str) or not location.strip():
        raise UploadError("UPLOAD_INIT_FAILED: response has no Location session URI")
    location = location.strip()
    _require_trusted_upload_url(location)
    return location


def _state_path(episode_dir):
    return Path(episode_dir) / "youtube" / "state.json"


def _expectation(plan):
    video = Path(plan["video"])
    if not video.is_file():
        raise UploadError("VIDEO_MISSING: approved final.mp4 is missing")
    return {
        "video_sha256": plan["video_sha256"],
        "metadata_sha256": plan["metadata_sha256"],
        "channel_id": plan["channel_id"],
        "title": plan["title"],
        "bytes_total": video.stat().st_size,
        "privacy": "private",
    }


def _check_binding(record, expected):
    if not isinstance(record, dict):
        raise UploadError("STATE_UNREADABLE: upload binding is not a mapping")
    if record.get("privacy") != "private":
        raise PolicyError("UPLOAD_STATE_INVALID: privacy binding is not private")
    if record.get("video_sha256") != expected["video_sha256"]:
        raise PolicyError(
            "APPROVAL_STALE: video hash does not match the approved final.mp4"
        )
    if record.get("metadata_sha256") != expected["metadata_sha256"]:
        raise PolicyError(
            "APPROVAL_STALE: metadata digest does not match the approved metadata"
        )
    if record.get("title") != expected["title"]:
        raise PolicyError("APPROVAL_STALE: title does not match the approved metadata")
    if record.get("channel_id") != expected["channel_id"]:
        raise PolicyError(
            "CHANNEL_MISMATCH: upload target channel does not match the intended channel"
        )
    if record.get("bytes_total") != expected["bytes_total"]:
        raise PolicyError(
            "APPROVAL_STALE: size does not match the approved final.mp4"
        )


def _session_state(state, expected):
    if state.get("status") not in ("session_started", "uploading", "ambiguous"):
        raise UploadError(
            "STATE_UNREADABLE: youtube/state.json has an unexpected status "
            f"{state.get('status')!r}"
        )
    session = state.get("session_uri")
    if not isinstance(session, str) or not session.strip():
        raise UploadError("STATE_UNREADABLE: state has no session_uri")
    _require_trusted_upload_url(session)
    total = state.get("bytes_total")
    if not isinstance(total, int) or isinstance(total, bool) or total <= 0:
        raise UploadError("STATE_UNREADABLE: state has an invalid bytes_total")
    sent = state.get("bytes_sent")
    if not isinstance(sent, int) or isinstance(sent, bool) or sent < 0 or sent > total:
        raise UploadError("STATE_UNREADABLE: state has an invalid bytes_sent")
    _check_binding(state, expected)
    return session.strip()


def _recheck_point(episode_dir, episode, channel, config, record):
    def check():
        plan = preflight(episode_dir, episode, channel, config)
        if plan.get("status") != "READY_FOR_UPLOAD":
            raise UploadError(
                "UPLOAD_STATE_INVALID: episode is no longer ready for upload"
            )
        _check_binding(record, _expectation(plan))

    return check


def _send_bytes(
    episode_dir,
    transport,
    token,
    session,
    data,
    state,
    offset,
    expected,
    secrets,
    log,
    recheck,
):
    total = len(data)
    if total <= 0:
        raise UploadError("VIDEO_MISSING: final.mp4 is empty")
    if offset < 0 or offset >= total:
        raise UploadError("UPLOAD_STATE_INVALID: recorded byte offset is out of range")
    scrub = _scrub_values([*secrets, token], session)
    state["status"] = "uploading"
    state["bytes_sent"] = offset
    _write_json(_state_path(episode_dir), state)
    log(f"youtube: uploading {total - offset} of {total} bytes")
    while offset < total:
        try:
            recheck()
        except CFError:
            state["status"] = "ambiguous"
            state["bytes_sent"] = offset
            state["reason"] = "consent recheck failed"
            _write_json(_state_path(episode_dir), state)
            raise
        chunk = data[offset:]
        request = urllib.request.Request(
            session,
            data=chunk,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {offset}-{total - 1}/{total}",
            },
            method="PUT",
        )
        try:
            response = transport(request)
        except Exception as exc:
            state["status"] = "ambiguous"
            state["bytes_sent"] = offset
            state["reason"] = "network"
            _write_json(_state_path(episode_dir), state)
            raise UploadError(
                _safe_values(
                    f"UPLOAD_AMBIGUOUS: {type(exc).__name__}: {exc}", scrub
                )
            ) from None
        status = int(getattr(response, "status", 0) or 0)
        if status in (200, 201):
            try:
                payload = _json_object(response, "UPLOAD_RESPONSE_INVALID")
            except UploadError:
                state["status"] = "ambiguous"
                state["reason"] = "invalid upload response"
                _write_json(_state_path(episode_dir), state)
                raise
            video_id = str(payload.get("id") or "")
            if not _video_id_ok(video_id):
                state["status"] = "ambiguous"
                state["reason"] = "missing video id"
                _write_json(_state_path(episode_dir), state)
                raise UploadError(
                    "UPLOAD_RESPONSE_INVALID: upload completed without a valid video id"
                )
            state["video_id"] = video_id
            state["status"] = "unverified"
            state["bytes_sent"] = total
            _write_json(_state_path(episode_dir), state)
            log("youtube: bytes accepted; verifying read-back")
            return _verify_and_receipt(
                episode_dir,
                transport,
                token,
                video_id,
                expected["channel_id"],
                state,
                secrets,
                log,
            )
        if status == 308:
            value = response.header("range")
            match = (
                RANGE_RE.match(str(value).strip().lower())
                if value is not None
                else None
            )
            if match is None:
                state["status"] = "ambiguous"
                state["reason"] = "no usable committed range"
                _write_json(_state_path(episode_dir), state)
                raise UploadError(
                    "UPLOAD_STALLED: server reported no usable committed byte range"
                )
            new_offset = int(match.group(1)) + 1
            if new_offset <= offset or new_offset > total:
                state["status"] = "ambiguous"
                state["reason"] = "range did not advance"
                _write_json(_state_path(episode_dir), state)
                raise UploadError(
                    "UPLOAD_STALLED: committed byte range did not advance"
                )
            offset = new_offset
            state["bytes_sent"] = offset
            _write_json(_state_path(episode_dir), state)
            if offset >= total:
                state["status"] = "ambiguous"
                state["reason"] = "complete without resource"
                _write_json(_state_path(episode_dir), state)
                raise UploadError(
                    "UPLOAD_COMPLETE_UNCONFIRMED: all bytes committed without a video id; "
                    "check YouTube Studio before retrying"
                )
            continue
        state["status"] = "ambiguous"
        state["bytes_sent"] = offset
        state["reason"] = f"HTTP {status}"
        _write_json(_state_path(episode_dir), state)
        raise UploadError(f"UPLOAD_REJECTED: HTTP {status}")
    raise UploadError("UPLOAD_STATE_INVALID: upload ended without a response")


def _resume_session(
    episode_dir, transport, token, state, session, expected, secrets, log, recheck
):
    total = state["bytes_total"]
    scrub = _scrub_values([*secrets, token], session)
    request = urllib.request.Request(
        session,
        data=b"",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Range": f"bytes */{total}",
            "Content-Length": "0",
        },
        method="PUT",
    )
    try:
        response = transport(request)
    except Exception as exc:
        state["status"] = "ambiguous"
        state["reason"] = "status query network error"
        _write_json(_state_path(episode_dir), state)
        raise UploadError(
            _safe_values(f"UPLOAD_AMBIGUOUS: {type(exc).__name__}: {exc}", scrub)
        ) from None
    status = int(getattr(response, "status", 0) or 0)
    if status in (200, 201):
        payload = _json_object(response, "UPLOAD_RESPONSE_INVALID")
        video_id = str(payload.get("id") or "")
        if not _video_id_ok(video_id):
            state["status"] = "ambiguous"
            state["reason"] = "missing video id"
            _write_json(_state_path(episode_dir), state)
            raise UploadError(
                "UPLOAD_RESPONSE_INVALID: session completed without a valid video id"
            )
        state["video_id"] = video_id
        state["status"] = "unverified"
        state["bytes_sent"] = total
        _write_json(_state_path(episode_dir), state)
        return _verify_and_receipt(
            episode_dir,
            transport,
            token,
            video_id,
            expected["channel_id"],
            state,
            secrets,
            log,
        )
    if status == 308:
        value = response.header("range")
        if value is None:
            offset = 0
        else:
            match = RANGE_RE.match(str(value).strip().lower())
            if match is None:
                state["status"] = "ambiguous"
                state["reason"] = "malformed committed range"
                _write_json(_state_path(episode_dir), state)
                raise UploadError(
                    "UPLOAD_STALLED: server reported a malformed committed byte range"
                )
            offset = int(match.group(1)) + 1
        if offset < state["bytes_sent"]:
            state["status"] = "ambiguous"
            state["reason"] = "committed range regressed"
            _write_json(_state_path(episode_dir), state)
            raise UploadError(
                "UPLOAD_STATE_INVALID: committed byte range regressed below the recorded offset"
            )
        if offset > total:
            state["status"] = "ambiguous"
            state["reason"] = "offset exceeds total"
            _write_json(_state_path(episode_dir), state)
            raise UploadError(
                "UPLOAD_STATE_INVALID: server reported more bytes than the file holds"
            )
        if offset >= total:
            state["status"] = "ambiguous"
            state["reason"] = "complete without resource"
            _write_json(_state_path(episode_dir), state)
            raise UploadError(
                "UPLOAD_COMPLETE_UNCONFIRMED: all bytes committed without a video id; "
                "check YouTube Studio before retrying"
            )
        video_path = Path(episode_dir) / "artifacts" / "final.mp4"
        if not video_path.is_file():
            raise UploadError("VIDEO_MISSING: artifacts/final.mp4 is missing")
        data = video_path.read_bytes()
        if len(data) != total:
            raise UploadError("VIDEO_CHANGED: final.mp4 size changed after approval")
        if hashlib.sha256(data).hexdigest() != state.get("video_sha256"):
            raise PolicyError("APPROVAL_STALE: final.mp4 changed after approval")
        return _send_bytes(
            episode_dir,
            transport,
            token,
            session,
            data,
            state,
            offset,
            expected,
            secrets,
            log,
            recheck,
        )
    state["status"] = "ambiguous"
    state["reason"] = f"HTTP {status}"
    _write_json(_state_path(episode_dir), state)
    if status in (404, 410):
        raise UploadError(
            "UPLOAD_SESSION_LOST: the resumable session is gone; the video may already "
            "exist. Check YouTube Studio before deleting youtube/state.json"
        )
    raise UploadError(f"UPLOAD_STATUS_FAILED: HTTP {status}")


def _verify_and_receipt(
    episode_dir, transport, token, video_id, intended, state, secrets, log
):
    if not intended:
        raise UploadError("STATE_UNREADABLE: no intended channel id to verify against")
    scrub = _scrub_values([*secrets, token], state.get("session_uri"))
    request = urllib.request.Request(
        f"{API_BASE}/videos?part=snippet,status&id={urllib.parse.quote(video_id)}",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
    )
    try:
        response = transport(request)
    except Exception as exc:
        raise UploadError(
            _safe_values(f"READBACK_FAILED: {type(exc).__name__}: {exc}", scrub)
        ) from None
    status = int(getattr(response, "status", 0) or 0)
    if status != 200:
        raise UploadError(f"READBACK_FAILED: HTTP {status}")
    payload = _json_object(response, "READBACK_FAILED")
    items = payload.get("items")
    item = None
    if isinstance(items, list):
        for candidate in items:
            if isinstance(candidate, dict) and candidate.get("id") == video_id:
                item = candidate
                break
    if item is None:
        raise UploadError("READBACK_FAILED: uploaded video id was not returned")
    snippet = _mapping(item.get("snippet"))
    status_block = _mapping(item.get("status"))
    found_channel = str(snippet.get("channelId") or "")
    privacy = str(status_block.get("privacyStatus") or "")
    if found_channel != intended:
        raise UploadError(
            f"READBACK_MISMATCH: channel {found_channel or 'missing'} != intended {intended}"
        )
    if privacy != "private":
        raise UploadError(
            f"READBACK_MISMATCH: privacy {privacy or 'missing'} != private"
        )
    receipt_path = Path(episode_dir) / "youtube" / "receipt.json"
    existing = _read_persistent(receipt_path, "RECEIPT_UNREADABLE")
    if existing is not None:
        if not isinstance(existing, dict) or existing.get("video_id") != video_id:
            raise UploadError(
                "RECEIPT_CONFLICT: youtube/receipt.json belongs to another video"
            )
        return _already(existing)
    receipt = {
        "status": "verified",
        "video_id": video_id,
        "channel_id": intended,
        "privacy_status": "private",
        "video_sha256": state.get("video_sha256"),
        "metadata_sha256": state.get("metadata_sha256"),
        "title": state.get("title", ""),
        "verified_at": _now(),
    }
    _write_json(receipt_path, receipt)
    log(f"youtube: verified {video_id} as private on {intended}")
    return {
        "status": "VERIFIED",
        "video_id": video_id,
        "channel_id": intended,
        "privacy": "private",
        "video_sha256": receipt["video_sha256"],
        "metadata_sha256": receipt["metadata_sha256"],
        "receipt": "youtube/receipt.json",
    }


def _acquire_lock(episode_dir):
    directory = Path(episode_dir) / "youtube"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "upload.lock"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise PolicyError(
            "UPLOAD_LOCKED: youtube/upload.lock exists; another upload is running or "
            "a crashed run needs manual review"
        ) from None
    os.write(descriptor, json.dumps({"pid": os.getpid(), "started_at": _now()}).encode())
    return descriptor, path


def _release_lock(handle):
    descriptor, path = handle
    try:
        os.close(descriptor)
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def upload(episode_dir, episode, channel, config, transport=None, log=print):
    episode_dir = Path(episode_dir)
    log = log or (lambda _line: None)
    receipt = _read_persistent(
        episode_dir / "youtube" / "receipt.json", "RECEIPT_UNREADABLE"
    )
    if receipt is not None:
        if _receipt_valid(receipt):
            return _already(receipt)
        raise UploadError(
            "RECEIPT_UNREADABLE: youtube/receipt.json exists but is not a verified receipt"
        )
    _require_switches(config, channel)
    transport = transport or _urlopen
    handle = _acquire_lock(episode_dir)
    try:
        state = _read_persistent(_state_path(episode_dir), "STATE_UNREADABLE")
        if state is not None and not isinstance(state, dict):
            raise UploadError("STATE_UNREADABLE: youtube/state.json is not a mapping")
        plan = preflight(episode_dir, episode, channel, config)
        if plan.get("status") != "READY_FOR_UPLOAD":
            return plan
        expected = _expectation(plan)
        if state is not None:
            status = state.get("status")
            if status == "unverified":
                if not _video_id_ok(state.get("video_id")):
                    raise UploadError(
                        "STATE_UNREADABLE: unverified state has no valid video id"
                    )
                _check_binding(state, expected)
                values = _credential_values(plan["credentials"])
                secrets = list(values.values())
                intended = expected["channel_id"]
                token = _access_token(transport, values, secrets)
                _authenticate(transport, token, intended, secrets)
                log(f"youtube: re-verifying {state['video_id']}")
                return _verify_and_receipt(
                    episode_dir,
                    transport,
                    token,
                    state["video_id"],
                    intended,
                    state,
                    secrets,
                    log,
                )
            if status in ("session_started", "uploading", "ambiguous") and state.get(
                "session_uri"
            ):
                session = _session_state(state, expected)
                values = _credential_values(plan["credentials"])
                secrets = list(values.values())
                intended = expected["channel_id"]
                token = _access_token(transport, values, secrets)
                _authenticate(transport, token, intended, secrets)
                log("youtube: resuming stored upload session")
                return _resume_session(
                    episode_dir,
                    transport,
                    token,
                    state,
                    session,
                    expected,
                    secrets,
                    log,
                    _recheck_point(episode_dir, episode, channel, config, state),
                )
            if status == "ambiguous":
                raise UploadError(
                    "UPLOAD_AMBIGUOUS: youtube/state.json records an interrupted upload "
                    "without a resumable session; check YouTube Studio before deleting it"
                )
            raise UploadError(
                "STATE_UNREADABLE: youtube/state.json has no usable resumable session "
                f"({status!r})"
            )
        values = _credential_values(plan["credentials"])
        secrets = list(values.values())
        video = Path(plan["video"])
        if not video.is_file():
            raise UploadError("VIDEO_MISSING: approved final.mp4 is missing")
        data = video.read_bytes()
        if hashlib.sha256(data).hexdigest() != plan["video_sha256"]:
            raise PolicyError("APPROVAL_STALE: final.mp4 changed after approval")
        if len(data) != expected["bytes_total"]:
            raise UploadError("VIDEO_CHANGED: final.mp4 changed after approval")
        intended = expected["channel_id"]
        token = _access_token(transport, values, secrets)
        _authenticate(transport, token, intended, secrets)
        _recheck_point(episode_dir, episode, channel, config, expected)()
        metadata = plan["metadata"]
        session = _initiate(transport, token, metadata, len(data), secrets)
        state = {
            "status": "session_started",
            "session_uri": session,
            "privacy": "private",
            "channel_id": intended,
            "video_sha256": plan["video_sha256"],
            "metadata_sha256": plan["metadata_sha256"],
            "bytes_total": len(data),
            "bytes_sent": 0,
            "title": expected["title"],
            "started_at": _now(),
        }
        _write_json(_state_path(episode_dir), state)
        log("youtube: session started")
        return _send_bytes(
            episode_dir,
            transport,
            token,
            session,
            data,
            state,
            0,
            expected,
            secrets,
            log,
            _recheck_point(episode_dir, episode, channel, config, state),
        )
    finally:
        _release_lock(handle)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="contentfactory.youtube")
    parser.add_argument("episode")
    parser.add_argument("--channel", default=None)
    parser.add_argument("--root", default=None)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args(argv)
    try:
        config = load(args.root)
        episode_dir = Path(args.episode).expanduser().resolve()
        episode = _read_json(episode_dir / "episode.json") or {}
        if not isinstance(episode, dict):
            episode = {}
        episode.setdefault("slug", episode_dir.name)
        slug = args.channel or str(episode.get("channel") or "")
        if not slug:
            raise PolicyError(
                "CHANNEL_REQUIRED: episode.json has no channel and --channel was not given"
            )
        channel = load_channel(slug, args.root)
        if args.preflight:
            result = preflight(episode_dir, episode, channel, config)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        result = upload(episode_dir, episode, channel, config)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (PolicyError, CredentialError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except UploadError as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 3
    except CFError as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:
        print(f"failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
