"""State-store contract tests (content factory core).

Every test uses a throwaway SQLite file and episode directory under tmp_path;
nothing touches the repository's data/ or episodes/.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from contentfactory.state import DuplicateEpisode, NotFound, StateError, Store


@pytest.fixture
def store(tmp_path):
    instance = Store(tmp_path / "data" / "factory.db", episodes_dir=tmp_path / "episodes")
    yield instance
    instance.close()


def new_episode(store, slug="demo", channel="tech-explainers", topic="Why Wi-Fi airtime is shared", renderer="hyperframes", spec=None, force_topic=False):
    return store.create_episode(slug, channel, topic, renderer, spec or {"aspect": "9:16", "fps": 30}, force_topic=force_topic)


def test_schema_has_exactly_the_documented_tables(store):
    tables = {
        row[0]
        for row in store._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert tables == {"episodes", "stage_runs", "llm_calls", "approvals", "learn_events"}


def test_sqlite_uses_wal_and_foreign_keys(store):
    assert store._conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    assert store._conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_create_episode_writes_episode_json_and_returns_row(store):
    episode = new_episode(store, spec={"aspect": "9:16", "fps": 30, "width": 1080})

    assert episode["slug"] == "demo"
    assert episode["channel"] == "tech-explainers"
    assert episode["topic"] == "Why Wi-Fi airtime is shared"
    assert episode["renderer"] == "hyperframes"
    assert episode["status"] == "pending"
    assert episode["spec"]["fps"] == 30
    assert episode["topic_key"] == "why wi fi airtime is shared"

    episode_dir = store.episode_dir("demo")
    assert episode_dir.is_dir()
    document = json.loads((episode_dir / "episode.json").read_text(encoding="utf-8"))
    assert document["slug"] == "demo"
    assert document["spec"]["aspect"] == "9:16"
    assert not list(episode_dir.glob("*.tmp"))


def test_create_episode_rejects_invalid_slugs(store):
    for slug in ("", "Demo", "demo_1", "-demo", "a" * 65, "demo/../x"):
        with pytest.raises(StateError, match="slug"):
            new_episode(store, slug=slug)
    assert store.list_episodes() == []


def test_duplicate_topic_on_same_channel_is_refused(store):
    new_episode(store, topic="Why Wi-Fi airtime is shared")
    with pytest.raises(DuplicateEpisode, match="already"):
        new_episode(store, slug="other", topic="why   wi-fi AIRTIME is shared!")


def test_same_topic_on_another_channel_is_allowed(store):
    new_episode(store, channel="tech-explainers")
    second = new_episode(store, slug="other", channel="other-channel")
    assert second["channel"] == "other-channel"


def test_force_topic_allows_a_repeat(store):
    new_episode(store, channel="tech-explainers")
    second = new_episode(
        store,
        slug="other",
        channel="tech-explainers",
        topic="Why Wi-Fi airtime is shared",
        force_topic=True,
    )
    assert second["topic_key"].startswith("why wi fi airtime is shared")
    assert len(store.list_episodes()) == 2


def test_get_missing_episode_names_the_slug(store):
    with pytest.raises(NotFound, match="ghost"):
        store.get("ghost")


def test_list_episodes_filters_by_channel(store):
    new_episode(store, slug="one", channel="tech-explainers", topic="one")
    new_episode(store, slug="two", channel="other", topic="two")
    assert [row["slug"] for row in store.list_episodes(channel="tech-explainers")] == ["one"]
    assert len(store.list_episodes()) == 2


def test_set_status_updates_episode(store):
    new_episode(store)
    store.set_status("demo", "complete")
    assert store.get("demo")["status"] == "complete"


def test_stage_lifecycle_and_idempotent_lookup(store):
    new_episode(store)
    attempt = store.start_stage("demo", "strategy", "hash-1")
    assert attempt == 1
    assert store.find_done("demo", "strategy", "hash-1") is None

    store.finish_stage(
        "demo",
        "strategy",
        "done",
        artifact="strategy.json",
        artifact_sha="deadbeef",
        cost=0.12,
        input_hash="hash-1",
    )
    row = store.find_done("demo", "strategy", "hash-1")
    assert row is not None
    assert row["status"] == "done"
    assert row["artifact"] == "strategy.json"
    assert row["artifact_sha"] == "deadbeef"
    assert row["cost_usd"] == pytest.approx(0.12)
    assert store.find_done("demo", "strategy", "hash-2") is None

    history = store.history("demo")
    assert len(history) == 1
    assert history[0]["stage"] == "strategy"
    assert history[0]["finished_at"]


def test_retry_increments_attempt_and_reuses_the_row(store):
    new_episode(store)
    assert store.start_stage("demo", "trend", "h") == 1
    assert store.start_stage("demo", "trend", "h") == 2
    store.finish_stage("demo", "trend", "failed", error="boom", input_hash="h")
    history = store.history("demo")
    assert len(history) == 1
    assert history[0]["attempt"] == 2
    assert history[0]["status"] == "failed"
    assert history[0]["error"] == "boom"


def test_finish_stage_without_a_started_row_is_an_error(store):
    new_episode(store)
    with pytest.raises(StateError, match="not started"):
        store.finish_stage("demo", "trend", "done")


def test_record_llm_and_budget_spent(store):
    new_episode(store)
    store.record_llm("demo", "script", "p", "m", prompt_tokens=10, cached_tokens=2, completion_tokens=5, cost_usd=0.10, duration_ms=7)
    store.record_llm("demo", "factcheck", "p", "m", prompt_tokens=20, completion_tokens=3, cost_usd=0.25, duration_ms=9)
    store.record_llm(None, "doctor", "p", "m", cost_usd=0.50)
    assert store.budget_spent("demo") == pytest.approx(0.35)


def test_approval_request_is_idempotent_and_decidable(store):
    new_episode(store)
    first = store.request_approval("demo", "sha-1", note="please review")
    second = store.request_approval("demo", "sha-1")
    assert first["id"] == second["id"]
    assert first["status"] == "pending"
    assert store.latest_approval("demo")["video_sha"] == "sha-1"

    decided = store.decide_approval("demo", "sha-1", "approved", note="ship it")
    assert decided["status"] == "approved"
    assert decided["note"] == "ship it"
    assert store.latest_approval("demo") is None

    with pytest.raises(StateError, match="already"):
        store.decide_approval("demo", "sha-1", "rejected")


def test_approval_rejects_unknown_decision(store):
    new_episode(store)
    store.request_approval("demo", "sha-1")
    with pytest.raises(StateError, match="approved"):
        store.decide_approval("demo", "sha-1", "maybe")


def test_record_learn_persists_json_payload(store):
    new_episode(store)
    row_id = store.record_learn("demo", "lesson", {"hook": "worked", "n": 2}, hindsight_id="h-1")
    row = store._conn.execute("SELECT * FROM learn_events WHERE id=?", (row_id,)).fetchone()
    assert json.loads(row["payload"]) == {"hook": "worked", "n": 2}
    assert row["hindsight_id"] == "h-1"
    assert row["channel"] == "tech-explainers"


def test_reset_and_interrupt_helpers(store):
    new_episode(store)
    store.start_stage("demo", "script", "h")
    assert store.interrupt_running("demo") == 1
    assert store.history("demo")[0]["status"] == "interrupted"
    assert store.reset_stages("demo", ["script", "factcheck"]) == 1
    assert store.history("demo")[0]["status"] == "pending"
