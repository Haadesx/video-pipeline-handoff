"""Stage machine: run, reuse, retry and resume content-factory episodes.

Stages are imported lazily from ``contentfactory.stages.<stage>`` and receive a
`StageContext`. A stage is reused only when its declared inputs (upstream
artifact hashes + its config slice) hash to the same value and its artifact
still exists. A per-episode flock makes concurrent runs impossible.
"""

from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Mapping

from .config import load, load_channel
from .contracts import CFError, STAGES, StageContext, StageError, StageResult, sha256_file
from .llm import LLM
from .state import Store, utcnow
from . import model_routes

# Declared inputs per stage, relative to episodes/<slug>/.
STAGE_INPUTS: dict[str, tuple[str, ...]] = {
    "trend": (),
    "strategy": ("trend.json",),
    "script": ("strategy.json", "factcheck.feedback.json"),
    "factcheck": ("script.json", "sources.json"),
    "storyboard": ("script.json",),
    "narrate": ("scenes.json",),
    "captions": ("scenes.json", "build/directed-manifest.json"),
    "compose": ("scenes.json", "build/timings.json", "build/captions.json"),
    "render": ("scenes.json", "build/timings.json", "build/captions.json"),
    "verify": ("artifacts/final.mp4",),
    "approval": ("artifacts/final.mp4", "qa/report.json"),
    "publish": ("approval/decision.json",),
    "analytics": (),
    "learn": ("qa/report.json", "bench/report.json"),
}

SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")


class PipelineError(CFError):
    """The pipeline cannot run this episode right now."""


class MissingStageError(StageError):
    """No module implements a declared stage."""


class StageFailed(StageError):
    """A stage failed after every allowed attempt."""

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())[:400]


def _hash_json(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def _section(mapping: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = mapping.get(key) if isinstance(mapping, Mapping) else None
    return dict(value) if isinstance(value, Mapping) else {}


def config_slice(stage: str, channel: Mapping[str, Any], config: Mapping[str, Any]) -> dict[str, Any]:
    """The stage-relevant configuration that participates in its input hash."""
    data: dict[str, Any] = {"channel": _section(channel, stage), "global": _section(config, stage)}
    if stage in ("compose", "render", "verify"):
        data["render"] = _section(config, "render")
    if stage == "approval":
        data["approval"] = _section(config, "approval")
    if stage == "publish":
        data["publish"] = _section(config, "publish")
    route = model_routes.hash_identity(config, stage)
    if route is not None:
        data["llm_route"] = route
    return data


def stage_input_hash(
    episode_dir: Path,
    stage: str,
    channel: Mapping[str, Any],
    config: Mapping[str, Any],
) -> str:
    inputs = {
        relative: sha256_file(Path(episode_dir) / relative)
        for relative in STAGE_INPUTS[stage]
    }
    return _hash_json(
        {"stage": stage, "inputs": inputs, "config": config_slice(stage, channel, config)}
    )


def _artifact_ok(episode_dir: Path, row: Mapping[str, Any]) -> bool:
    artifact = row.get("artifact")
    if not artifact:
        return True
    return (Path(episode_dir) / str(artifact)).is_file()


def _write_json_atomic(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(document, indent=2, ensure_ascii=False, default=str) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _import_stage(stage: str):
    module_name = f"contentfactory.stages.{stage}"
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name == module_name or (exc.name or "").startswith("contentfactory.stages"):
            raise MissingStageError(
                f"stage {stage!r} has no implementation: {module_name}"
            ) from exc
        raise


@contextmanager
def _episode_lock(episode_dir: Path, slug: str):
    episode_dir.mkdir(parents=True, exist_ok=True)
    handle = (episode_dir / ".lock").open("a+")
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PipelineError(f"episode {slug!r} is locked by another process") from exc
        yield
    finally:
        try:
            fcntl.flock(handle, fcntl.LOCK_UN)
        finally:
            handle.close()


def _selected_stages(from_stage: str | None, force: Iterable[str], to_stage: str | None = None) -> list[str]:
    force_set = set(force or ())
    unknown = sorted(force_set - set(STAGES))
    if unknown:
        raise PipelineError(f"unknown stage(s) in --force: {', '.join(unknown)}")
    stages = list(STAGES)
    if from_stage is not None:
        if from_stage not in STAGES:
            raise PipelineError(
                f"unknown stage {from_stage!r}; known stages: {', '.join(STAGES)}"
            )
        stages = stages[STAGES.index(from_stage) :]
    if to_stage is not None:
        if to_stage not in STAGES:
            raise PipelineError(
                f"unknown stage {to_stage!r}; known stages: {', '.join(STAGES)}"
            )
        stages = [stage for stage in stages if STAGES.index(stage) <= STAGES.index(to_stage)]
        if not stages:
            raise PipelineError(f"from stage {from_stage!r} comes after to stage {to_stage!r}")
    return stages


def run_episode(
    slug: str,
    from_stage: str | None = None,
    force: Iterable[str] = (),
    dry_run: bool = False,
    to_stage: str | None = None,
    *,
    config: Mapping[str, Any] | None = None,
    store: Store | None = None,
) -> dict[str, Any]:
    """Run every pending stage of one episode and return the run report."""
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise PipelineError(f"invalid episode slug {slug!r}")
    if isinstance(force, str):
        force = (force,)
    cfg = config or load()
    stages = _selected_stages(from_stage, force, to_stage)
    force_set = set(force or ())
    episodes_dir = Path(cfg["factory"]["episodes_dir"])
    episode_dir = episodes_dir / slug

    if dry_run:
        return _dry_run(slug, stages, force_set, cfg, episode_dir)

    owns_store = store is None
    state = store or Store(cfg["factory"]["db_path"], episodes_dir=episodes_dir)
    report: dict[str, Any] = {"executed": [], "skipped": [], "failed": [], "cost": 0.0}
    try:
        episode = state.get(slug)
        channel = load_channel(str(episode["channel"]), root=cfg.get("root"))
        max_attempts = int((cfg.get("retries") or {}).get("max_attempts", 2))
        llm = LLM(cfg, state, slug)

        with _episode_lock(episode_dir, slug):
            state.interrupt_running(slug)
            state.set_status(slug, "running")

            def execute(stage: str) -> StageResult | None:
                input_hash = stage_input_hash(episode_dir, stage, channel, cfg)
                done = state.find_done(slug, stage, input_hash)
                if done is not None and stage not in force_set and _artifact_ok(episode_dir, done):
                    report["skipped"].append(stage)
                    return None

                module = _import_stage(stage)
                for attempt in range(1, max_attempts + 1):
                    state.start_stage(slug, stage, input_hash)
                    try:
                        context = StageContext(
                            episode_dir=episode_dir,
                            slug=slug,
                            channel=channel,
                            config=cfg,
                            stage=stage,
                            force=stage in force_set,
                            log=print,
                            llm=llm,
                            store=state,
                        )
                        result = module.run(context)
                        if not isinstance(result, StageResult):
                            raise StageError(
                                f"{stage}: run() returned {type(result).__name__}, expected StageResult"
                            )
                        artifact = str(result.artifact) if result.artifact else None
                        artifact_sha = None
                        if artifact:
                            target = (episode_dir / artifact).resolve()
                            if not target.is_relative_to(episode_dir.resolve()):
                                raise StageError(f"{stage}: artifact path {artifact!r} escapes the episode")
                            artifact_sha = sha256_file(target)
                            if artifact_sha is None:
                                raise StageError(
                                    f"{stage}: declared artifact {artifact!r} was not written"
                                )
                        status = "skipped" if result.skipped else "done"
                        state.finish_stage(
                            slug,
                            stage,
                            status,
                            artifact=artifact,
                            artifact_sha=artifact_sha,
                            cost=float(result.cost_usd or 0.0),
                            input_hash=input_hash,
                        )
                        report["cost"] += float(result.cost_usd or 0.0)
                        if status == "skipped":
                            report["skipped"].append(stage)
                        else:
                            report["executed"].append(stage)
                        return result
                    except Exception as exc:  # noqa: BLE001 - every stage failure is recorded
                        error = f"{stage}: {_one_line(exc)}"
                        state.finish_stage(slug, stage, "failed", error=error, input_hash=input_hash)
                        if attempt >= max_attempts:
                            raise StageFailed(stage, error) from exc
                        print(f"{stage}: attempt {attempt} failed, retrying: {error}")
                raise AssertionError("stage attempt loop exhausted")

            def factcheck_loop(first: StageResult) -> None:
                if first.metrics.get("pass") is not False:
                    return
                max_rewrites = int((channel.get("factcheck") or {}).get("max_rewrites", 2))
                flags = first.metrics.get("flags") or []
                for round_number in range(1, max_rewrites + 1):
                    _write_json_atomic(
                        episode_dir / "factcheck.feedback.json",
                        {
                            "round": round_number,
                            "flags": flags,
                            "verdict": first.metrics.get("verdict", ""),
                            "written_at": utcnow(),
                        },
                    )
                    state.reset_stages(slug, ("script", "factcheck"))
                    execute("script")
                    rewritten = execute("factcheck")
                    if rewritten is None or rewritten.metrics.get("pass") is not False:
                        return
                    flags = rewritten.metrics.get("flags") or flags
                raise StageError(
                    f"factcheck failed after {max_rewrites} rewrites for episode {slug!r}: {_one_line(flags)}"
                )

            for stage in stages:
                try:
                    result = execute(stage)
                    if result is not None and stage == "factcheck":
                        factcheck_loop(result)
                except StageFailed as exc:
                    state.set_status(slug, "failed")
                    report["failed"].append(exc.stage)
                    return report
                except StageError:
                    state.set_status(slug, "failed")
                    raise

            state.set_status(slug, "complete")
            return report
    finally:
        if owns_store:
            state.close()


def _dry_run(
    slug: str,
    stages: list[str],
    force: set[str],
    cfg: Mapping[str, Any],
    episode_dir: Path,
) -> dict[str, Any]:
    document_path = episode_dir / "episode.json"
    if not document_path.is_file():
        raise PipelineError(f"no episode {slug!r} at {episode_dir}")
    try:
        document = json.loads(document_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineError(f"episode.json for {slug!r} is not valid JSON: {exc}") from exc
    channel = load_channel(str(document.get("channel", "")), root=cfg.get("root"))
    for stage in stages:
        input_hash = stage_input_hash(episode_dir, stage, channel, cfg)
        suffix = " (forced)" if stage in force else ""
        print(f"{stage}: would run (input {input_hash[:12]}){suffix}")
    return {"executed": [], "skipped": [], "failed": [], "cost": 0.0}
