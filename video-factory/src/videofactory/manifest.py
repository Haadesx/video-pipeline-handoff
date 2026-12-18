"""Episode manifests: creation, schema validation, hashing, staleness, events, lock.

One `manifest.json` per episode (ARCHITECTURE.md, state model). Every write is
atomic (temp file + os.replace). Every stage transition appends a durable line
to `events.jsonl`, and a per-episode lock file keeps two runs from interleaving.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
MANIFEST_NAME = "manifest.json"
EVENTS_NAME = "events.jsonl"
LOCK_NAME = ".lock"
EPISODE_SUBDIRS = ("sources", "assets", "audio", "work")
STATUSES = ("pending", "running", "done", "failed", "skipped", "stale")
SLUG_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")

DEFAULT_SCHEMA = Path(__file__).resolve().parents[2] / "schema" / "manifest.schema.json"


class ManifestError(Exception):
    """Bad or impossible manifest state; reported as a one-line CLI error."""


class MissingManifest(ManifestError):
    pass


class CorruptManifest(ManifestError):
    pass


class SchemaError(ManifestError):
    pass


class EpisodeExists(ManifestError):
    pass


class EpisodeLocked(ManifestError):
    pass


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def default_spec(*, fps: int = 30, preset: str = "final", duration_s: float = 75,
                 aspect: str = "16:9") -> dict:
    return {"duration_s": duration_s, "aspect": aspect, "fps": fps, "preset": preset}


# --- schema ---------------------------------------------------------------


def load_schema(path: str | Path | None = None) -> dict:
    target = Path(path) if path is not None else DEFAULT_SCHEMA
    try:
        schema = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SchemaError(f"schema not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise SchemaError(f"schema is not valid JSON: {target} (line {exc.lineno}: {exc.msg})") from exc
    if not isinstance(schema, dict):
        raise SchemaError(f"schema must be a JSON object: {target}")
    return schema


_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _type_ok(value, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    expected = _TYPES.get(name)
    if expected is None:
        raise SchemaError(f"unsupported schema type {name!r}")
    return isinstance(value, expected)


def _resolve(node: dict, root: dict) -> dict:
    ref = node.get("$ref")
    if ref is None:
        return node
    if not ref.startswith("#/"):
        raise SchemaError(f"unsupported $ref {ref!r}")
    target: object = root
    for part in ref[2:].split("/"):
        if not isinstance(target, dict) or part not in target:
            raise SchemaError(f"unresolvable $ref {ref!r}")
        target = target[part]
    return target  # type: ignore[return-value]


def _errors(value, node: dict, root: dict, path: str) -> list[str]:
    """Validate the JSON Schema subset this project's schema uses."""
    node = _resolve(node, root)
    errors: list[str] = []

    declared = node.get("type")
    if declared is not None:
        names = declared if isinstance(declared, list) else [declared]
        if not any(_type_ok(value, name) for name in names):
            got = "null" if value is None else type(value).__name__
            return [f"{path}: expected {'/'.join(names)}, got {got}"]

    if "const" in node and value != node["const"]:
        errors.append(f"{path}: expected constant {node['const']!r}, got {value!r}")
    if "enum" in node and value not in node["enum"]:
        errors.append(f"{path}: {value!r} is not one of {node['enum']}")

    if isinstance(value, str):
        pattern = node.get("pattern")
        if pattern and re.search(pattern, value) is None:
            errors.append(f"{path}: {value!r} does not match {pattern!r}")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in node and value < node["minimum"]:
            errors.append(f"{path}: {value!r} is below the minimum {node['minimum']!r}")
        if "maximum" in node and value > node["maximum"]:
            errors.append(f"{path}: {value!r} is above the maximum {node['maximum']!r}")
    elif isinstance(value, dict):
        for key in node.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        properties = node.get("properties", {})
        for key, sub in properties.items():
            if key in value:
                errors.extend(_errors(value[key], sub, root, f"{path}.{key}"))
        extra = sorted(set(value) - set(properties))
        additional = node.get("additionalProperties", True)
        if additional is False and extra:
            errors.append(f"{path}: unexpected key(s) {extra}")
        elif isinstance(additional, dict):
            for key in extra:
                errors.extend(_errors(value[key], additional, root, f"{path}.{key}"))
    elif isinstance(value, list):
        items = node.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(value):
                errors.extend(_errors(item, items, root, f"{path}[{index}]"))
        if "minItems" in node and len(value) < node["minItems"]:
            errors.append(f"{path}: fewer than {node['minItems']} items")

    return errors


def validate_document(document: dict, schema: dict) -> None:
    errors = _errors(document, schema, schema, "$")
    if errors:
        shown = "; ".join(errors[:5])
        more = "" if len(errors) <= 5 else f" (+{len(errors) - 5} more)"
        raise SchemaError(f"manifest does not match schema: {shown}{more}")


# --- creation and IO ------------------------------------------------------


def new_manifest(slug: str, topic: str, stages, *, spec: dict, now: str | None = None) -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "slug": slug,
        "created_at": now or utcnow(),
        "topic": topic or "",
        "spec": dict(spec),
        "stages": {stage: _new_entry() for stage in stages},
    }


def _new_entry() -> dict:
    return {
        "status": "pending",
        "started_at": None,
        "finished_at": None,
        "artifact": None,
        "sha256": None,
        "attempts": 0,
        "cost_usd": 0.0,
        "provider": None,
        "inputs": {},
        "outputs": {},
        "error": None,
        "scene_id": None,
        "audio_samples": None,
        "sample_rate": None,
        "start_frame": None,
        "duration_frames": None,
    }


def create_episode(episodes_dir, slug: str, topic: str, stages, *, spec: dict,
                   schema: dict | None = None, now: str | None = None):
    if not SLUG_PATTERN.fullmatch(slug or ""):
        raise ManifestError(
            f"invalid slug {slug!r}: use 1-64 lowercase letters, digits or hyphens (e.g. 'retry-loops')"
        )
    path = Path(episodes_dir) / slug
    manifest_file = path / MANIFEST_NAME
    if manifest_file.exists():
        raise EpisodeExists(f"episode {slug!r} already exists: {manifest_file}")
    if path.exists() and any(path.iterdir()):
        raise EpisodeExists(f"episode directory already exists and is not empty: {path}")

    for sub in EPISODE_SUBDIRS:
        (path / sub).mkdir(parents=True, exist_ok=True)

    manifest = new_manifest(slug, topic, stages, spec=spec, now=now)
    validate_document(manifest, schema or load_schema())
    save_manifest(path, manifest)
    return path, manifest


def load_manifest(episode, *, schema: dict | None = None) -> dict:
    path = Path(episode) / MANIFEST_NAME
    if not path.is_file():
        raise MissingManifest(f"no manifest at {path} — create the episode first: vf episode new {path.parent.name}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CorruptManifest(
            f"manifest is not valid JSON: {path} (line {exc.lineno}, column {exc.colno}: {exc.msg})"
        ) from exc
    except OSError as exc:
        raise ManifestError(f"cannot read manifest {path}: {exc}") from exc
    if not isinstance(document, dict):
        raise CorruptManifest(f"manifest must be a JSON object: {path}")
    validate_document(document, schema or load_schema())
    return document


def save_manifest(episode, manifest: dict) -> None:
    path = Path(episode) / MANIFEST_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".manifest.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def append_event(episode, event: dict) -> None:
    """Append one durable JSON line to events.jsonl (flushed and fsynced)."""
    record = {"at": event.get("at") or utcnow(), **{k: v for k, v in event.items() if k != "at"}}
    path = Path(episode) / EVENTS_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


# --- hashing --------------------------------------------------------------


def sha256_file(path) -> str | None:
    target = Path(path)
    if not target.is_file():
        return None
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stage_order(manifest: dict) -> list[str]:
    return list(manifest.get("stages") or {})


def entry_for(manifest: dict, stage: str) -> dict:
    stages = manifest.get("stages") or {}
    if stage not in stages:
        raise ManifestError(f"manifest has no stage {stage!r}")
    return stages[stage]


def input_hashes(episode, manifest: dict, stage: str, order=None) -> dict[str, str | None]:
    """Hash of every earlier stage's artifact: the pipeline is linear."""
    order = list(order or _stage_order(manifest))
    if stage not in order:
        raise ManifestError(f"manifest has no stage {stage!r}")
    hashes: dict[str, str | None] = {}
    for upstream in order[: order.index(stage)]:
        entry = manifest["stages"].get(upstream) or {}
        artifact = entry.get("artifact")
        hashes[upstream] = sha256_file(Path(episode) / artifact) if artifact else None
    return hashes


def _seconds_since(stamp: str | None, now: str | None) -> float:
    if not stamp:
        return 0.0
    try:
        then = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        current = datetime.fromisoformat((now or utcnow()).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return (current - then).total_seconds()


def refresh(episode, manifest: dict, *, order=None, timeout_s: float | None = None,
            now: str | None = None) -> list[tuple[str, str, str]]:
    """Recompute statuses in place; returns (stage, old, new) transitions."""
    transitions: list[tuple[str, str, str]] = []
    for stage in order or _stage_order(manifest):
        entry = manifest["stages"].get(stage)
        if entry is None:
            continue
        status = entry.get("status", "pending")
        reason = None
        if status == "done":
            artifact = entry.get("artifact")
            if artifact and sha256_file(Path(episode) / artifact) != entry.get("sha256"):
                reason = "artifact changed on disk"
            elif (entry.get("inputs") or {}) != input_hashes(episode, manifest, stage, order):
                reason = "upstream artifact changed"
        elif status == "running" and timeout_s is not None:
            if _seconds_since(entry.get("started_at"), now) > timeout_s:
                reason = f"running longer than stage_timeout_s={timeout_s}"

        if reason:
            entry["status"] = "stale"
            transitions.append((stage, status, "stale"))
            append_event(episode, {"event": "stage_stale", "stage": stage, "reason": reason})
    return transitions


# --- stage transitions ----------------------------------------------------


def begin(episode, manifest: dict, stage: str, *, provider: str | None = None,
          now: str | None = None) -> dict:
    entry = entry_for(manifest, stage)
    stamp = now or utcnow()
    entry["status"] = "running"
    entry["started_at"] = stamp
    entry["finished_at"] = None
    entry["attempts"] = int(entry.get("attempts", 0)) + 1
    entry["provider"] = provider
    entry["error"] = None
    append_event(episode, {
        "event": "stage_started",
        "stage": stage,
        "attempt": entry["attempts"],
        "provider": provider,
    })
    return entry


def mark_done(episode, manifest: dict, stage: str, *, artifact: str | None = None,
              outputs=(), cost_usd: float = 0.0, provider: str | None = None,
              audio_samples: int | None = None, sample_rate: int | None = None,
              start_frame: int | None = None, duration_frames: int | None = None,
              now: str | None = None) -> dict:
    entry = entry_for(manifest, stage)
    declared = ([artifact] if artifact else []) + [item for item in outputs if item]
    digests: dict[str, str] = {}
    for relative in declared:
        digest = sha256_file(Path(episode) / relative)
        if digest is None:
            raise ManifestError(f"stage {stage!r} declared output {relative!r} but the file does not exist")
        digests[relative] = digest

    entry["status"] = "done"
    entry["finished_at"] = now or utcnow()
    entry["artifact"] = artifact
    entry["sha256"] = digests.get(artifact) if artifact else None
    entry["outputs"] = digests
    entry["inputs"] = input_hashes(episode, manifest, stage)
    entry["cost_usd"] = round(float(entry.get("cost_usd", 0.0)) + float(cost_usd), 6)
    if provider:
        entry["provider"] = provider
    entry["error"] = None
    for field, value in (
        ("audio_samples", audio_samples),
        ("sample_rate", sample_rate),
        ("start_frame", start_frame),
        ("duration_frames", duration_frames),
    ):
        if value is not None:
            entry[field] = value

    append_event(episode, {
        "event": "stage_completed",
        "stage": stage,
        "status": "done",
        "artifact": artifact,
        "sha256": entry["sha256"],
        "outputs": digests,
        "inputs": entry["inputs"],
        "cost_usd": entry["cost_usd"],
        "provider": entry.get("provider"),
    })
    return entry


def mark_failed(episode, manifest: dict, stage: str, *, error: str,
                now: str | None = None) -> dict:
    entry = entry_for(manifest, stage)
    entry["status"] = "failed"
    entry["finished_at"] = now or utcnow()
    entry["error"] = str(error)
    append_event(episode, {"event": "stage_failed", "stage": stage, "error": entry["error"]})
    return entry


# --- money ----------------------------------------------------------------


def spend(manifest: dict) -> float:
    stages = manifest.get("stages") or {}
    return round(sum(float(entry.get("cost_usd") or 0.0) for entry in stages.values()), 6)


def cumulative_spend(episodes_dir) -> float:
    total = 0.0
    for path in sorted(Path(episodes_dir).glob(f"*/{MANIFEST_NAME}")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(document, dict):
            total += spend(document)
    return round(total, 6)


# --- single-writer lock ---------------------------------------------------


def _pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
    except PermissionError:
        return True
    except (ProcessLookupError, ValueError, OverflowError, OSError):
        return False
    return True


class EpisodeLock:
    """Per-episode single-writer lock; refuses a second live run."""

    def __init__(self, episode):
        self.path = Path(episode) / LOCK_NAME
        self._held = False

    def acquire(self) -> "EpisodeLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                pid = self._holder_pid()
                if pid is not None and _pid_alive(pid):
                    raise EpisodeLocked(
                        f"LOCKED: episode {self.path.parent.name!r} is already being written by pid {pid} "
                        f"({self.path})"
                    ) from None
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "at": utcnow()}, handle)
            self._held = True
            return self
        raise EpisodeLocked(f"LOCKED: could not acquire {self.path}")

    def _holder_pid(self) -> int | None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return int(payload["pid"])
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            return None

    def release(self) -> None:
        if self._held:
            self.path.unlink(missing_ok=True)
            self._held = False

    def __enter__(self) -> "EpisodeLock":
        return self.acquire()

    def __exit__(self, *exc_info) -> None:
        self.release()
