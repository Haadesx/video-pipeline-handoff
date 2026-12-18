"""Hindsight client: retain/recall shape, retry once on 5xx, 4xx raises with body."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from contentfactory.hindsight import Hindsight, HindsightError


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
    QueueHandler.queued = []
    server = HTTPServer(("127.0.0.1", 0), QueueHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_retain_posts_items_with_content_context_and_tags(hindsight_server):
    server, base = hindsight_server
    QueueHandler.queued = [
        (200, {"success": True, "bank_id": "content", "items_count": 1, "async": False})
    ]
    client = Hindsight(base, "content", timeout=5, api_key="secret-key")

    result = client.retain(
        "A 41s episode on Wi-Fi airtime passed QA.",
        "content-factory production outcome",
        ["content-factory", "channel:tech-explainers"],
    )

    assert result["success"] is True
    record = QueueHandler.records[0]
    assert record["path"] == "/v1/default/banks/content/memories"
    assert record["headers"].get("Authorization") == "Bearer secret-key"
    payload = json.loads(record["body"])
    assert len(payload["items"]) == 1
    item = payload["items"][0]
    assert item["content"].startswith("A 41s episode")
    assert item["context"] == "content-factory production outcome"
    assert item["tags"] == ["content-factory", "channel:tech-explainers"]
    assert "metadata" not in item


def test_recall_posts_query_and_tags_and_slices_to_limit(hindsight_server):
    server, base = hindsight_server
    results = [{"id": f"mem-{i}", "text": f"fact {i}"} for i in range(7)]
    QueueHandler.queued = [(200, {"results": results})]
    client = Hindsight(base, "content", timeout=5)

    hits = client.recall("wifi airtime", tags=["channel:tech-explainers"], limit=3)

    assert [hit["id"] for hit in hits] == ["mem-0", "mem-1", "mem-2"]
    record = QueueHandler.records[0]
    assert record["path"] == "/v1/default/banks/content/memories/recall"
    payload = json.loads(record["body"])
    assert payload["query"] == "wifi airtime"
    assert payload["tags"] == ["channel:tech-explainers"]
    assert "limit" not in payload


def test_health_reads_health_endpoint(hindsight_server):
    server, base = hindsight_server
    QueueHandler.queued = [(200, {"status": "healthy", "database": "connected"})]
    client = Hindsight(base, "content", timeout=5)

    assert client.health()["status"] == "healthy"
    assert QueueHandler.records[0]["path"] == "/health"


def test_retries_once_after_a_5xx(hindsight_server):
    server, base = hindsight_server
    QueueHandler.queued = [
        (503, {"detail": "warming up"}),
        (200, {"success": True, "bank_id": "content", "items_count": 1, "async": False}),
    ]
    client = Hindsight(base, "content", timeout=5, retry_delay=0)

    result = client.retain("hello", "context", [])

    assert result["success"] is True
    assert len(QueueHandler.records) == 2


def test_4xx_raises_with_the_response_body(hindsight_server):
    server, base = hindsight_server
    QueueHandler.queued = [(422, {"detail": [{"msg": "content is required"}]})]
    client = Hindsight(base, "content", timeout=5, retry_delay=0)

    with pytest.raises(HindsightError) as excinfo:
        client.retain("", "context", [])

    message = str(excinfo.value)
    assert "422" in message
    assert "content is required" in message
    assert len(QueueHandler.records) == 1


def test_unreachable_raises_hindsight_error():
    client = Hindsight("http://127.0.0.1:9", "content", timeout=0.2, retry_delay=0)
    with pytest.raises(HindsightError):
        client.health()


def test_stats_reads_bank_stats(hindsight_server):
    server, base = hindsight_server
    QueueHandler.queued = [
        (200, {"bank_id": "content", "total_nodes": 12, "total_documents": 1})
    ]
    client = Hindsight(base, "content", timeout=5)

    stats = client.stats()

    assert stats["total_nodes"] == 12
    assert QueueHandler.records[0]["path"] == "/v1/default/banks/content/stats"
