"""Approval queue: pending -> approved/rejected, Telegram fail-closed, no getUpdates."""

from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from contentfactory import approval
from contentfactory.contracts import StageContext

VIDEO_BYTES = b"fake-mp4-bytes-for-hashing"
METADATA = {
    "title": "Why your Wi-Fi slows down",
    "hook": "Your Wi-Fi is not slow. It is waiting its turn.",
    "duration_s": 41.5,
}
FACTCHECK = {"pass": True, "claims": []}


class RecordingHandler(BaseHTTPRequestHandler):
    records: list[dict] = []
    queued: list[tuple[int, dict]] = []

    def _record(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        RecordingHandler.records.append(
            {"path": self.path, "body": body, "headers": dict(self.headers)}
        )
        code, payload = (200, {"ok": True, "result": {"message_id": 7}})
        if RecordingHandler.queued:
            code, payload = RecordingHandler.queued.pop(0)
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    do_POST = _record

    def do_GET(self):
        self._record()

    def log_message(self, *args):  # silence the test output
        pass


@pytest.fixture
def telegram_server(monkeypatch):
    RecordingHandler.records = []
    RecordingHandler.queued = []
    server = HTTPServer(("127.0.0.1", 0), RecordingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setenv("CF_TELEGRAM_API_BASE", base)
    yield server, base
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("CF_TELEGRAM_BOT_TOKEN", "CF_TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)


def make_episode(tmp_path):
    episode_dir = tmp_path / "episode"
    (episode_dir / "artifacts").mkdir(parents=True)
    (episode_dir / "artifacts" / "final.mp4").write_bytes(VIDEO_BYTES)
    return episode_dir


def test_request_pending_then_approved_then_rejected(tmp_path):
    episode_dir = make_episode(tmp_path)

    document = approval.request(episode_dir, {"slug": "wifi-airtime"}, METADATA, FACTCHECK)
    assert document["status"] == "pending"
    assert document["video_sha256"] == hashlib.sha256(VIDEO_BYTES).hexdigest()
    assert document["title"] == METADATA["title"]
    assert document["hook"] == METADATA["hook"]
    assert document["duration_s"] == 41.5
    assert document["factcheck_pass"] is True
    assert document["telegram"] == {
        "sent": False,
        "detail": "CF_TELEGRAM_BOT_TOKEN not configured",
    }
    assert document["requested_at"]

    saved = json.loads((episode_dir / "approval" / "request.json").read_text())
    assert saved == document
    assert approval.status(episode_dir) == "pending"

    decided = approval.decide(episode_dir, True, note="looks right")
    assert decided["status"] == "approved"
    assert decided["note"] == "looks right"
    assert decided["video_sha256"] == document["video_sha256"]
    assert approval.status(episode_dir) == "approved"

    approval.decide(episode_dir, False, note="hook is too slow")
    assert approval.status(episode_dir) == "rejected"
    assert json.loads((episode_dir / "approval" / "decision.json").read_text())[
        "note"
    ] == "hook is too slow"


def test_status_missing_without_request(tmp_path):
    assert approval.status(tmp_path) == "missing"


def test_request_never_raises_when_telegram_is_unconfigured(tmp_path):
    episode_dir = make_episode(tmp_path)
    document = approval.request(
        episode_dir,
        {"slug": "wifi-airtime"},
        METADATA,
        FACTCHECK,
        telegram={"token": None, "chat_id": None},
    )
    assert document["telegram"]["sent"] is False
    assert document["telegram"]["detail"] == "CF_TELEGRAM_BOT_TOKEN not configured"
    assert (episode_dir / "approval" / "request.json").is_file()


def test_request_requires_a_video(tmp_path):
    episode_dir = tmp_path / "empty"
    episode_dir.mkdir()
    with pytest.raises(Exception) as excinfo:
        approval.request(episode_dir, {"slug": "empty"}, METADATA, FACTCHECK)
    assert "final.mp4" in str(excinfo.value)


def test_send_request_uploads_video_with_approve_buttons(tmp_path, telegram_server):
    server, _base = telegram_server
    video = tmp_path / "final.mp4"
    video.write_bytes(VIDEO_BYTES)
    request = dict(METADATA, slug="wifi-airtime", video_path=str(video))

    result = approval.send_request("123:ABC", "987654", request)

    assert result["sent"] is True
    assert result["method"] == "sendVideo"
    assert result["message_id"] == 7
    assert len(server.RequestHandlerClass.records) == 1
    record = server.RequestHandlerClass.records[0]
    assert record["path"] == "/bot123:ABC/sendVideo"
    assert b'name="chat_id"' in record["body"]
    assert b"987654" in record["body"]
    assert b"Approve" in record["body"]
    assert b"Edit" in record["body"]
    assert b"callback_data" in record["body"]
    assert VIDEO_BYTES in record["body"]
    assert all("getUpdates" not in row["path"] for row in server.RequestHandlerClass.records)


def test_send_request_fails_closed_on_http_error(telegram_server, tmp_path):
    server, _base = telegram_server
    RecordingHandler.queued = [(500, {"ok": False, "description": "boom"})]
    video = tmp_path / "final.mp4"
    video.write_bytes(VIDEO_BYTES)
    result = approval.send_request(
        "123:ABC", "987654", dict(METADATA, slug="x", video_path=str(video))
    )
    assert result["sent"] is False
    assert "500" in result["detail"] or "boom" in result["detail"]


def test_request_persists_failed_telegram_send(tmp_path, telegram_server):
    server, _base = telegram_server
    RecordingHandler.queued = [(502, {"ok": False})]
    episode_dir = make_episode(tmp_path)

    document = approval.request(
        episode_dir,
        {"slug": "wifi-airtime"},
        METADATA,
        FACTCHECK,
        telegram={"token": "1:X", "chat_id": "42"},
    )

    assert document["status"] == "pending"
    assert document["telegram"]["sent"] is False
    saved = json.loads((episode_dir / "approval" / "request.json").read_text())
    assert saved["telegram"]["sent"] is False


def test_telegram_method_switches_to_document_over_50mb():
    assert approval._telegram_method(50 * 1024 * 1024) == "sendVideo"
    assert approval._telegram_method(50 * 1024 * 1024 + 1) == "sendDocument"


def test_stage_approval_writes_request_then_reuses_decision(tmp_path):
    from contentfactory.stages import approval as stage

    episode_dir = make_episode(tmp_path)
    (episode_dir / "script.json").write_text(
        json.dumps(
            {
                "title": METADATA["title"],
                "hook": METADATA["hook"],
                "duration_s": 41.5,
                "beats": [],
            }
        )
    )
    (episode_dir / "qa").mkdir()
    (episode_dir / "qa" / "report.json").write_text(
        json.dumps(
            {
                "overall": "pass",
                "measured": {"duration_s": 41.5},
                "checks": [{"name": "duration", "status": "pass"}],
            }
        )
    )
    (episode_dir / "factcheck.json").write_text(json.dumps(FACTCHECK))
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel={"slug": "tech-explainers"},
        config={
            "approval": {
                "telegram_bot_env": "CF_TELEGRAM_BOT_TOKEN",
                "telegram_chat_env": "CF_TELEGRAM_CHAT_ID",
            }
        },
        stage="approval",
        log=lambda _line: None,
    )

    first = stage.run(ctx)
    assert first.artifact == "approval/request.json"
    assert first.metrics["status"] == "pending"
    assert first.metrics["telegram_sent"] is False
    request = json.loads((episode_dir / "approval" / "request.json").read_text())
    assert request["duration_s"] == 41.5
    assert request["factcheck_pass"] is True

    approval.decide(episode_dir, True, note="ship it")
    second = stage.run(ctx)
    assert second.artifact == "approval/decision.json"
    assert second.metrics["status"] == "approved"
