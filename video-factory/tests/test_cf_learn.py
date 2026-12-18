"""Learn stage: writes the insight locally, retains/recalls in Hindsight, never fails the episode."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from contentfactory.contracts import StageContext


class QueueHandler(BaseHTTPRequestHandler):
    records: list[dict] = []
    queued: list[tuple[int, dict]] = []

    def _record(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        QueueHandler.records.append(
            {"path": self.path, "body": body, "headers": dict(self.headers)}
        )
        code, payload = (200, {})
        if QueueHandler.queued:
            code, payload = QueueHandler.queued.pop(0)
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())

    do_POST = _record

    def do_GET(self):
        self._record()

    def log_message(self, *args):
        pass


@pytest.fixture
def hindsight_server(monkeypatch):
    QueueHandler.records = []
    QueueHandler.queued = [
        (
            200,
            {"success": True, "bank_id": "content", "items_count": 1, "async": False},
        ),
        (
            200,
            {
                "results": [
                    {"id": "mem-1", "text": "older lesson"},
                    {"id": "mem-2", "text": "another lesson"},
                ]
            },
        ),
    ]
    server = HTTPServer(("127.0.0.1", 0), QueueHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("HINDSIGHT_API_KEY", "test-key")
    yield server, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def make_episode(tmp_path, with_bench=True):
    episode_dir = tmp_path / "wifi-airtime"
    (episode_dir / "artifacts").mkdir(parents=True)
    (episode_dir / "artifacts" / "final.mp4").write_bytes(b"learn-video")
    (episode_dir / "script.json").write_text(
        json.dumps(
            {
                "title": "Why your Wi-Fi slows down",
                "hook": "Your Wi-Fi is not slow. It is waiting its turn.",
                "duration_s": 44.0,
            }
        )
    )
    (episode_dir / "qa").mkdir()
    (episode_dir / "qa" / "report.json").write_text(
        json.dumps(
            {
                "pass": True,
                "duration_s": 44.0,
                "checks": {"duration": "ok", "loudness": "ok", "captions": "ok"},
            }
        )
    )
    (episode_dir / "approval").mkdir()
    (episode_dir / "approval" / "decision.json").write_text(
        json.dumps(
            {
                "status": "approved",
                "video_sha256": "abc",
                "decided_at": "2026-12-02T20:00:00+00:00",
                "note": "ship it",
            }
        )
    )
    if with_bench:
        (episode_dir / "bench").mkdir()
        (episode_dir / "bench" / "report.json").write_text(
            json.dumps(
                {
                    "tokens": 1234,
                    "cost_usd": 0.04,
                    "production_seconds": 321.0,
                }
            )
        )
    return episode_dir


def make_ctx(episode_dir, base_url, timeout_s=2.0):
    return StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel={
            "slug": "tech-explainers",
            "hindsight": {"tags": ["content-factory", "channel:tech-explainers"]},
        },
        config={
            "hindsight": {
                "base_url": base_url,
                "bank": "content-factory-test",
                "timeout_s": timeout_s,
            }
        },
        stage="learn",
        log=lambda _line: None,
    )


def test_learn_writes_insight_then_retains_and_recalls(hindsight_server, tmp_path):
    from contentfactory.stages import learn

    server, base = hindsight_server
    episode_dir = make_episode(tmp_path)

    result = learn.run(make_ctx(episode_dir, base))

    insight = json.loads((episode_dir / "learn" / "insight.json").read_text())
    assert insight["channel"] == "tech-explainers"
    assert insight["episode"] == "wifi-airtime"
    assert insight["topic"] == "Why your Wi-Fi slows down"
    assert insight["hook"].startswith("Your Wi-Fi is not slow")
    assert insight["duration_s"] == 44.0
    assert insight["qa_pass"] is True
    assert insight["checks"]["captions"] == "ok"
    assert insight["tokens"] == 1234
    assert insight["cost_usd"] == 0.04
    assert insight["production_seconds"] == 321.0
    assert isinstance(insight["lesson"], str) and insight["lesson"]
    assert insight["hindsight"]["ok"] is True
    assert insight["hindsight"]["recalled_ids"] == ["mem-1", "mem-2"]

    assert result.artifact == "learn/insight.json"
    assert result.metrics["hindsight_ok"] is True
    assert result.skipped is None

    assert len(QueueHandler.records) == 2
    retain_body = json.loads(QueueHandler.records[0]["body"])
    assert QueueHandler.records[0]["path"] == (
        "/v1/default/banks/content-factory-test/memories"
    )
    item = retain_body["items"][0]
    assert item["context"] == "content-factory production outcome"
    assert "content-factory" in item["tags"]
    assert "channel:tech-explainers" in item["tags"]
    assert "episode:wifi-airtime" in item["tags"]
    assert "Why your Wi-Fi slows down" in item["content"]
    assert insight["lesson"] in item["content"]

    recall_body = json.loads(QueueHandler.records[1]["body"])
    assert QueueHandler.records[1]["path"].endswith("/memories/recall")
    assert recall_body["query"] == "Why your Wi-Fi slows down"
    assert recall_body["tags"] == ["channel:tech-explainers"]


def test_learn_survives_unreachable_hindsight_and_still_writes_locally(tmp_path):
    from contentfactory.stages import learn

    episode_dir = make_episode(tmp_path)
    ctx = make_ctx(episode_dir, f"http://127.0.0.1:{free_port()}", timeout_s=0.2)

    result = learn.run(ctx)

    insight = json.loads((episode_dir / "learn" / "insight.json").read_text())
    assert insight["hindsight"]["ok"] is False
    assert insight["hindsight"]["error"]
    assert insight["lesson"]
    assert result.artifact == "learn/insight.json"
    assert result.metrics["hindsight_ok"] is False
    assert result.skipped is None


def test_learn_without_bench_defaults_the_measurements(tmp_path):
    from contentfactory.stages import learn

    episode_dir = make_episode(tmp_path, with_bench=False)
    ctx = make_ctx(episode_dir, f"http://127.0.0.1:{free_port()}", timeout_s=0.2)

    learn.run(ctx)

    insight = json.loads((episode_dir / "learn" / "insight.json").read_text())
    assert insight["tokens"] == 0
    assert insight["cost_usd"] == 0.0
    assert insight["production_seconds"] == 0.0
    assert insight["qa_pass"] is True


def test_learn_understands_the_verify_report_shape(tmp_path):
    from contentfactory.stages import learn

    episode_dir = make_episode(tmp_path)
    (episode_dir / "qa" / "report.json").write_text(
        json.dumps(
            {
                "overall": "pass_with_skips",
                "measured": {"duration_s": 43.2},
                "checks": [
                    {"name": "duration", "status": "pass"},
                    {"name": "contact_sheet", "status": "skipped"},
                ],
                "failed": [],
                "skipped": ["contact_sheet"],
            }
        )
    )
    ctx = make_ctx(episode_dir, f"http://127.0.0.1:{free_port()}", timeout_s=0.2)

    learn.run(ctx)

    insight = json.loads((episode_dir / "learn" / "insight.json").read_text())
    assert insight["qa_pass"] is True
    assert insight["duration_s"] == 43.2
    assert insight["checks"] == [
        {"name": "duration", "status": "pass"},
        {"name": "contact_sheet", "status": "skipped"},
    ]
    assert insight["check_statuses"] == {"duration": "pass", "contact_sheet": "skipped"}
