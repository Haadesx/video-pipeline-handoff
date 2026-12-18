"""Durable SQLite state for the content factory.

The database is the queue and the ledger: episodes, per-stage runs, LLM
spend, approvals and learn events. WAL mode plus a per-episode flock (owned by
the pipeline) makes a killed run resumable and a concurrent run impossible.

Schema follows docs/CONTENT-FACTORY-ARCHITECTURE.md §4 exactly.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from .contracts import CFError, topic_key

SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
DECISIONS = ("approved", "rejected")

SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    channel TEXT NOT NULL,
    topic TEXT NOT NULL,
    topic_key TEXT NOT NULL,
    renderer TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(channel, topic_key)
);
CREATE TABLE IF NOT EXISTS stage_runs (
    id INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    artifact TEXT,
    artifact_sha TEXT,
    cost_usd REAL NOT NULL DEFAULT 0,
    started_at TEXT,
    finished_at TEXT,
    error TEXT,
    UNIQUE(episode_id, stage, input_hash)
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY,
    episode_id INTEGER REFERENCES episodes(id) ON DELETE SET NULL,
    stage TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    video_sha TEXT NOT NULL,
    status TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    note TEXT,
    UNIQUE(episode_id, video_sha)
);
CREATE TABLE IF NOT EXISTS learn_events (
    id INTEGER PRIMARY KEY,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    hindsight_id TEXT,
    created_at TEXT NOT NULL
);
"""


class StateError(CFError):
    """Impossible or malformed state."""


class DuplicateEpisode(StateError):
    """The slug or the (channel, topic) pair already exists."""


class NotFound(StateError):
    """No such episode or row."""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _write_json_atomic(path: Path, document: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, indent=2, ensure_ascii=False, default=str) + "\n"
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


class Store:
    """One SQLite connection bound to one factory root."""

    def __init__(self, db_path: str | Path, episodes_dir: str | Path | None = None) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.episodes_dir = (
            Path(episodes_dir).expanduser().resolve()
            if episodes_dir is not None
            else self.db_path.parent.parent / "episodes"
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=30000")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # --- lifecycle ----------------------------------------------------

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # --- episodes -----------------------------------------------------

    def episode_dir(self, slug: str) -> Path:
        return self.episodes_dir / slug

    def _episode_id(self, slug: str) -> int:
        row = self._conn.execute("SELECT id FROM episodes WHERE slug=?", (slug,)).fetchone()
        if row is None:
            raise NotFound(f"no episode {slug!r} in {self.db_path}")
        return int(row["id"])

    def _row_to_episode(self, row: sqlite3.Row) -> dict[str, Any]:
        episode = dict(row)
        episode["episode_dir"] = str(self.episode_dir(row["slug"]))
        episode["spec"] = {}
        document = self.episode_dir(row["slug"]) / "episode.json"
        if document.is_file():
            try:
                episode["spec"] = json.loads(document.read_text(encoding="utf-8")).get("spec", {})
            except json.JSONDecodeError:
                episode["spec"] = {}
        return episode

    def create_episode(
        self,
        slug: str,
        channel: str,
        topic: str,
        renderer: str,
        spec: Mapping[str, Any] | None,
        *,
        force_topic: bool = False,
    ) -> dict[str, Any]:
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            raise StateError(
                f"invalid slug {slug!r}: use 1-64 lowercase letters, digits or hyphens (e.g. 'retry-loops')"
            )
        if not isinstance(topic, str) or not topic.strip():
            raise StateError("topic must not be empty")
        key = topic_key(topic)

        path = self.episode_dir(slug)
        if path.exists() and any(path.iterdir()):
            raise DuplicateEpisode(f"episode {slug!r} already exists: {path}")

        existing = self._conn.execute("SELECT slug FROM episodes WHERE slug=?", (slug,)).fetchone()
        if existing is not None:
            raise DuplicateEpisode(f"episode {slug!r} already exists")

        clash = self._conn.execute(
            "SELECT slug FROM episodes WHERE channel=? AND topic_key=?", (channel, key)
        ).fetchone()
        if clash is not None:
            if not force_topic:
                raise DuplicateEpisode(
                    f"topic is already covered by episode {clash['slug']!r} on channel {channel!r}; "
                    "pass --force-topic to make it anyway"
                )
            key = f"{key}#{slug}"

        now = utcnow()
        document = {
            "slug": slug,
            "channel": channel,
            "topic": topic,
            "topic_key": key,
            "renderer": renderer,
            "spec": dict(spec or {}),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
        }
        path.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(path / "episode.json", document)
        try:
            cursor = self._conn.execute(
                """INSERT INTO episodes(slug, channel, topic, topic_key, renderer, status, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (slug, channel, topic, key, renderer, "pending", now, now),
            )
            self._conn.commit()
        except sqlite3.IntegrityError as exc:
            (path / "episode.json").unlink(missing_ok=True)
            try:
                path.rmdir()
            except OSError:
                pass
            raise DuplicateEpisode(f"episode {slug!r} conflicts with existing state: {exc}") from exc
        document["id"] = int(cursor.lastrowid)
        document["episode_dir"] = str(path)
        return document

    def get(self, slug: str) -> dict[str, Any]:
        row = self._conn.execute("SELECT * FROM episodes WHERE slug=?", (slug,)).fetchone()
        if row is None:
            raise NotFound(f"no episode {slug!r} in {self.db_path}")
        return self._row_to_episode(row)

    def list_episodes(self, channel: str | None = None) -> list[dict[str, Any]]:
        if channel is None:
            rows = self._conn.execute("SELECT * FROM episodes ORDER BY id").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM episodes WHERE channel=? ORDER BY id", (channel,)
            ).fetchall()
        return [self._row_to_episode(row) for row in rows]

    def set_status(self, slug: str, status: str) -> None:
        if not isinstance(status, str) or not status:
            raise StateError("episode status must be a non-empty string")
        cursor = self._conn.execute(
            "UPDATE episodes SET status=?, updated_at=? WHERE slug=?", (status, utcnow(), slug)
        )
        self._conn.commit()
        if cursor.rowcount == 0:
            raise NotFound(f"no episode {slug!r} in {self.db_path}")

    # --- stage runs ---------------------------------------------------

    def start_stage(self, slug: str, stage: str, input_hash: str) -> int:
        episode_id = self._episode_id(slug)
        if not stage:
            raise StateError("stage must not be empty")
        if not input_hash:
            raise StateError("input_hash must not be empty")
        row = self._conn.execute(
            "SELECT id, attempt FROM stage_runs WHERE episode_id=? AND stage=? AND input_hash=?",
            (episode_id, stage, input_hash),
        ).fetchone()
        now = utcnow()
        if row is None:
            self._conn.execute(
                """INSERT INTO stage_runs(episode_id, stage, attempt, status, input_hash, started_at)
                   VALUES(?,?,?,?,?,?)""",
                (episode_id, stage, 1, "running", input_hash, now),
            )
            attempt = 1
        else:
            attempt = int(row["attempt"]) + 1
            self._conn.execute(
                """UPDATE stage_runs
                   SET attempt=?, status='running', started_at=?, finished_at=NULL,
                       artifact=NULL, artifact_sha=NULL, cost_usd=0, error=NULL
                   WHERE id=?""",
                (attempt, now, row["id"]),
            )
        self._conn.execute("UPDATE episodes SET updated_at=? WHERE id=?", (now, episode_id))
        self._conn.commit()
        return attempt

    def finish_stage(
        self,
        slug: str,
        stage: str,
        status: str,
        artifact: str | None = None,
        artifact_sha: str | None = None,
        cost: float = 0.0,
        error: str | None = None,
        input_hash: str | None = None,
    ) -> None:
        episode_id = self._episode_id(slug)
        if input_hash is None:
            row = self._conn.execute(
                "SELECT id FROM stage_runs WHERE episode_id=? AND stage=? ORDER BY id DESC LIMIT 1",
                (episode_id, stage),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT id FROM stage_runs WHERE episode_id=? AND stage=? AND input_hash=? ORDER BY id DESC LIMIT 1",
                (episode_id, stage, input_hash),
            ).fetchone()
        if row is None:
            raise StateError(f"stage {stage!r} was not started for episode {slug!r}")
        now = utcnow()
        self._conn.execute(
            """UPDATE stage_runs
               SET status=?, artifact=?, artifact_sha=?, cost_usd=?, finished_at=?, error=?
               WHERE id=?""",
            (status, artifact, artifact_sha, float(cost), now, error, row["id"]),
        )
        self._conn.execute("UPDATE episodes SET updated_at=? WHERE id=?", (now, episode_id))
        self._conn.commit()

    def find_done(self, slug: str, stage: str, input_hash: str) -> dict[str, Any] | None:
        episode_id = self._episode_id(slug)
        row = self._conn.execute(
            """SELECT * FROM stage_runs
               WHERE episode_id=? AND stage=? AND input_hash=? AND status='done'
               ORDER BY id DESC LIMIT 1""",
            (episode_id, stage, input_hash),
        ).fetchone()
        return dict(row) if row is not None else None

    def history(self, slug: str) -> list[dict[str, Any]]:
        episode_id = self._episode_id(slug)
        rows = self._conn.execute(
            "SELECT * FROM stage_runs WHERE episode_id=? ORDER BY id", (episode_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def reset_stages(self, slug: str, stages: Iterable[str]) -> int:
        episode_id = self._episode_id(slug)
        names = list(stages)
        if not names:
            return 0
        placeholders = ",".join("?" for _ in names)
        cursor = self._conn.execute(
            f"UPDATE stage_runs SET status='pending', finished_at=NULL WHERE episode_id=? AND stage IN ({placeholders})",
            (episode_id, *names),
        )
        self._conn.commit()
        return cursor.rowcount

    def interrupt_running(self, slug: str) -> int:
        episode_id = self._episode_id(slug)
        cursor = self._conn.execute(
            "UPDATE stage_runs SET status='interrupted', finished_at=? WHERE episode_id=? AND status='running'",
            (utcnow(), episode_id),
        )
        self._conn.commit()
        return cursor.rowcount

    # --- LLM ledger ---------------------------------------------------

    def record_llm(
        self,
        episode_slug: str | None,
        stage: str,
        provider: str,
        model: str,
        prompt_tokens: int = 0,
        cached_tokens: int = 0,
        completion_tokens: int = 0,
        cost_usd: float = 0.0,
        duration_ms: int = 0,
    ) -> int:
        episode_id = self._episode_id(episode_slug) if episode_slug else None
        cursor = self._conn.execute(
            """INSERT INTO llm_calls(episode_id, stage, provider, model, prompt_tokens, cached_tokens,
                                     completion_tokens, cost_usd, duration_ms, created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                episode_id,
                stage,
                provider,
                model,
                int(prompt_tokens),
                int(cached_tokens),
                int(completion_tokens),
                float(cost_usd),
                int(duration_ms),
                utcnow(),
            ),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def budget_spent(self, slug: str) -> float:
        episode_id = self._episode_id(slug)
        row = self._conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM llm_calls WHERE episode_id=?",
            (episode_id,),
        ).fetchone()
        return float(row["total"])

    def llm_by_stage(self, slug: str | None = None) -> dict[str, dict[str, float]]:
        if slug is None:
            rows = self._conn.execute(
                """SELECT stage, COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,
                          COALESCE(SUM(completion_tokens),0) AS completion_tokens,
                          COALESCE(SUM(cost_usd),0) AS cost_usd
                   FROM llm_calls GROUP BY stage"""
            ).fetchall()
        else:
            episode_id = self._episode_id(slug)
            rows = self._conn.execute(
                """SELECT stage, COALESCE(SUM(prompt_tokens),0) AS prompt_tokens,
                          COALESCE(SUM(completion_tokens),0) AS completion_tokens,
                          COALESCE(SUM(cost_usd),0) AS cost_usd
                   FROM llm_calls WHERE episode_id=? GROUP BY stage""",
                (episode_id,),
            ).fetchall()
        return {
            row["stage"]: {
                "prompt_tokens": int(row["prompt_tokens"]),
                "completion_tokens": int(row["completion_tokens"]),
                "cost_usd": float(row["cost_usd"]),
            }
            for row in rows
        }

    # --- approvals ----------------------------------------------------

    def request_approval(self, slug: str, video_sha: str, note: str | None = None) -> dict[str, Any]:
        episode = self.get(slug)
        now = utcnow()
        self._conn.execute(
            """INSERT INTO approvals(episode_id, channel, video_sha, status, requested_at, note)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(episode_id, video_sha) DO NOTHING""",
            (episode["id"], episode["channel"], video_sha, "pending", now, note),
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT * FROM approvals WHERE episode_id=? AND video_sha=?",
            (episode["id"], video_sha),
        ).fetchone()
        return dict(row)

    def latest_approval(self, slug: str, status: str | None = "pending") -> dict[str, Any] | None:
        episode_id = self._episode_id(slug)
        if status is None:
            row = self._conn.execute(
                "SELECT * FROM approvals WHERE episode_id=? ORDER BY id DESC LIMIT 1",
                (episode_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM approvals WHERE episode_id=? AND status=? ORDER BY id DESC LIMIT 1",
                (episode_id, status),
            ).fetchone()
        return dict(row) if row is not None else None

    def decide_approval(
        self, slug: str, video_sha: str | None, decision: str, note: str | None = None
    ) -> dict[str, Any]:
        decision = (decision or "").strip().lower()
        if decision not in DECISIONS:
            raise StateError("decision must be 'approved' or 'rejected'")
        episode_id = self._episode_id(slug)
        if video_sha is None:
            row = self._conn.execute(
                "SELECT * FROM approvals WHERE episode_id=? AND status='pending' ORDER BY id DESC LIMIT 1",
                (episode_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM approvals WHERE episode_id=? AND video_sha=?",
                (episode_id, video_sha),
            ).fetchone()
        if row is None:
            raise NotFound(f"no approval request for episode {slug!r}")
        if row["status"] != "pending":
            raise StateError(
                f"approval for episode {slug!r} is already {row['status']!r}"
            )
        self._conn.execute(
            "UPDATE approvals SET status=?, decided_at=?, note=? WHERE id=?",
            (decision, utcnow(), note if note is not None else row["note"], row["id"]),
        )
        self._conn.commit()
        updated = self._conn.execute("SELECT * FROM approvals WHERE id=?", (row["id"],)).fetchone()
        return dict(updated)

    # --- learn events -------------------------------------------------

    def record_learn(
        self,
        slug: str,
        kind: str,
        payload: Any,
        hindsight_id: str | None = None,
    ) -> int:
        episode = self.get(slug)
        cursor = self._conn.execute(
            """INSERT INTO learn_events(episode_id, channel, kind, payload, hindsight_id, created_at)
               VALUES(?,?,?,?,?,?)""",
            (
                episode["id"],
                episode["channel"],
                kind,
                json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str),
                hindsight_id,
                utcnow(),
            ),
        )
        self._conn.commit()
        return int(cursor.lastrowid)
