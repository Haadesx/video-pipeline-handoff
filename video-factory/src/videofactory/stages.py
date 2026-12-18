"""Stage machine: plan, idempotency, retries, budget guard and execution.

The pipeline is linear and code-owned (config.STAGE_ORDER). Every decision that
matters is a small function over the manifest dict, so the same logic serves the
CLI, the tests and whatever runs stages later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

from . import manifest as mf
from .config import Config

BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
RETRY_LIMIT = "RETRY_LIMIT"
NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
INTERRUPTED = "INTERRUPTED"


class StageError(Exception):
    """Stage-machine refusal, reported as a one-line CLI error."""


class UnknownStage(StageError):
    pass


class BudgetExceeded(StageError):
    pass


class RetryLimit(StageError):
    pass


class StageFailed(StageError):
    pass


class NoRunner(StageError):
    pass


class IncompleteRun(StageError):
    pass


@dataclass(frozen=True)
class StageContext:
    episode: Path
    stage: str
    preset: str
    manifest: dict

    def path(self, *parts: str) -> Path:
        return self.episode.joinpath(*parts)


@dataclass(frozen=True)
class StageResult:
    artifact: str | None = None
    outputs: tuple[str, ...] = ()
    cost_usd: float = 0.0
    audio_samples: int | None = None
    sample_rate: int | None = None
    start_frame: int | None = None
    duration_frames: int | None = None


@dataclass(frozen=True)
class PlanRow:
    stage: str
    status: str
    provider: str
    estimated_cost_usd: float
    action: str
    reason: str


@dataclass
class RunReport:
    rows: list[PlanRow] = field(default_factory=list)
    executed: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    estimated_cost_usd: float = 0.0


# --- names and order ------------------------------------------------------


def canonical_stage(cfg: Config, name: str) -> str:
    for stage in cfg.stages:
        if stage.lower() == str(name).strip().lower():
            return stage
    raise UnknownStage(f"unknown stage {name!r}; known stages: {', '.join(cfg.stages)}")


def stage_order(cfg: Config, start: str | None = None) -> list[str]:
    order = list(cfg.stages)
    if start:
        first = canonical_stage(cfg, start)
        order = order[order.index(first):]
    return order


# --- guards ---------------------------------------------------------------


def remaining_budget(cfg: Config, spent: float) -> float:
    return round(cfg.budget_per_video - spent, 6)


def check_budget(estimated_usd: float, *, budget_usd: float, spent_usd: float,
                 stage: str | None = None) -> None:
    remaining = round(budget_usd - spent_usd, 6)
    if round(float(estimated_usd) - remaining, 6) > 0:
        where = f" for stage {stage!r}" if stage else ""
        raise BudgetExceeded(
            f"{BUDGET_EXCEEDED}: estimated ${estimated_usd:.4f}{where} exceeds the remaining budget "
            f"${remaining:.4f} (per_video ${budget_usd:.2f}, spent ${spent_usd:.4f})"
        )


def check_retry(manifest: dict, stage: str, *, retries: int) -> None:
    entry = mf.entry_for(manifest, stage)
    attempts = int(entry.get("attempts", 0))
    if entry.get("status") == "failed" and attempts >= retries:
        raise RetryLimit(
            f"{RETRY_LIMIT}: stage {stage!r} already failed {attempts} time(s); "
            f"per_stage_retries={retries} — fix the cause before trying again"
        )


def check_interrupted(episode, manifest: dict, *, force: Iterable[str] = ()) -> list[str]:
    """A stage left `running` by a dead process becomes `stale` and blocks the run."""
    interrupted = [stage for stage, e in manifest["stages"].items() if e.get("status") == "running"]
    if not interrupted:
        return []
    for stage in interrupted:
        manifest["stages"][stage]["status"] = "stale"
        mf.append_event(episode, {
            "event": "stage_stale",
            "stage": stage,
            "reason": "left in 'running' by a previous process",
        })
    mf.save_manifest(episode, manifest)

    blocked = [stage for stage in interrupted if stage not in force]
    if blocked:
        names = ", ".join(blocked)
        raise IncompleteRun(
            f"{INTERRUPTED}: stage {names} was left 'running' by a previous process and is now "
            f"'stale'; re-run with --force {blocked[0]} to continue"
        )
    return interrupted


# --- idempotency ----------------------------------------------------------


def needs_run(episode, manifest: dict, stage: str) -> tuple[bool, str]:
    entry = mf.entry_for(manifest, stage)
    status = entry.get("status", "pending")
    if status in ("pending", "failed", "stale"):
        return True, status
    if status == "running":
        return True, "resume"
    if status == "skipped":
        return False, "skipped"
    if status == "done":
        if (entry.get("inputs") or {}) != mf.input_hashes(episode, manifest, stage):
            return True, "inputs changed"
        artifact = entry.get("artifact")
        if artifact and mf.sha256_file(Path(episode) / artifact) is None:
            return True, "artifact missing"
        return False, "done"
    return True, f"unknown status {status!r}"


def build_plan(cfg: Config, episode, manifest: dict, *, start: str | None = None,
               force: Iterable[str] = ()) -> list[PlanRow]:
    forced = {canonical_stage(cfg, name) for name in force}
    rows: list[PlanRow] = []
    for stage in stage_order(cfg, start=start):
        entry = mf.entry_for(manifest, stage)
        provider, estimate = cfg.stage_plan(stage)
        run, reason = needs_run(episode, manifest, stage)
        if stage in forced:
            run, reason = True, "forced"
        rows.append(PlanRow(
            stage=stage,
            status=entry.get("status", "pending"),
            provider=provider,
            estimated_cost_usd=estimate,
            action="run" if run else "skip",
            reason=reason,
        ))
    return rows


def plan_cost(rows: Sequence[PlanRow]) -> float:
    return round(sum(row.estimated_cost_usd for row in rows if row.action == "run"), 6)


# --- execution ------------------------------------------------------------


def run_stage(cfg: Config, episode, manifest: dict, stage: str, runner: Callable[[StageContext], StageResult | None],
              *, force: bool = False, preset: str | None = None, now: str | None = None) -> str:
    """Run one stage if needed. Returns "executed" or "skipped"."""
    episode = Path(episode)
    stage = canonical_stage(cfg, stage)
    mf.entry_for(manifest, stage)
    mf.refresh(episode, manifest, order=cfg.stages, timeout_s=cfg.stage_timeout_s, now=now)

    if not force:
        run, _ = needs_run(episode, manifest, stage)
        if not run:
            return "skipped"

    check_retry(manifest, stage, retries=cfg.per_stage_retries)
    provider, estimate = cfg.stage_plan(stage)
    check_budget(estimate, budget_usd=cfg.budget_per_video, spent_usd=mf.spend(manifest), stage=stage)

    mf.begin(episode, manifest, stage, provider=provider, now=now)
    mf.save_manifest(episode, manifest)
    context = StageContext(
        episode=episode,
        stage=stage,
        preset=preset or manifest["spec"]["preset"],
        manifest=manifest,
    )
    try:
        result = runner(context) or StageResult()
    except Exception as exc:
        mf.mark_failed(episode, manifest, stage, error=f"{type(exc).__name__}: {exc}", now=now)
        mf.save_manifest(episode, manifest)
        raise StageFailed(f"stage {stage!r} failed: {type(exc).__name__}: {exc}") from exc

    try:
        mf.mark_done(
            episode, manifest, stage,
            artifact=result.artifact,
            outputs=result.outputs,
            cost_usd=result.cost_usd,
            provider=provider,
            audio_samples=result.audio_samples,
            sample_rate=result.sample_rate,
            start_frame=result.start_frame,
            duration_frames=result.duration_frames,
            now=now,
        )
    except mf.ManifestError as exc:
        mf.mark_failed(episode, manifest, stage, error=str(exc), now=now)
        mf.save_manifest(episode, manifest)
        raise StageFailed(f"stage {stage!r} produced an unusable output: {exc}") from exc
    mf.save_manifest(episode, manifest)
    return "executed"


def run_episode(cfg: Config, episode, manifest: dict, runners: Mapping[str, Callable],
                *, start: str | None = None, force: Sequence[str] = (), preset: str | None = None,
                dry_run: bool = False, now: str | None = None) -> RunReport:
    episode = Path(episode)
    forced = {canonical_stage(cfg, name) for name in force}
    order = stage_order(cfg, start=start)
    if preset:
        cfg.preset_quality(preset)
        manifest["spec"]["preset"] = preset

    with mf.EpisodeLock(episode):
        report = _run_locked(
            cfg, episode, manifest, runners,
            order=order, forced=forced, preset=preset, dry_run=dry_run, now=now,
        )
    return report


def _run_locked(cfg: Config, episode: Path, manifest: dict, runners: Mapping[str, Callable],
                *, order: list[str], forced: set[str], preset: str | None,
                dry_run: bool, now: str | None) -> RunReport:
    if not dry_run:
        check_interrupted(episode, manifest, force=forced)
    mf.refresh(episode, manifest, order=cfg.stages, timeout_s=cfg.stage_timeout_s, now=now)

    rows = build_plan(cfg, episode, manifest, start=None, force=forced)
    if order != list(cfg.stages):
        rows = [row for row in rows if row.stage in order]
    estimate = plan_cost(rows)
    check_budget(estimate, budget_usd=cfg.budget_per_video, spent_usd=mf.spend(manifest))

    if dry_run:
        manifest["plan"] = {
            "generated_at": now or mf.utcnow(),
            "preset": manifest["spec"]["preset"],
            "quality": cfg.preset_quality(manifest["spec"]["preset"]),
            "estimated_cost_usd": estimate,
            "stages": [
                {
                    "stage": row.stage,
                    "provider": row.provider,
                    "estimated_cost_usd": row.estimated_cost_usd,
                    "action": row.action,
                    "reason": row.reason,
                }
                for row in rows
            ],
        }
        mf.save_manifest(episode, manifest)
        return RunReport(
            rows=rows,
            executed=[],
            skipped=[row.stage for row in rows if row.action == "skip"],
            estimated_cost_usd=estimate,
        )

    executed: list[str] = []
    skipped: list[str] = []
    for stage in order:
        mf.refresh(episode, manifest, order=cfg.stages, timeout_s=cfg.stage_timeout_s, now=now)
        run, _ = needs_run(episode, manifest, stage)
        if not run and stage not in forced:
            skipped.append(stage)
            continue
        runner = runners.get(stage)
        if runner is None:
            raise NoRunner(
                f"{NOT_IMPLEMENTED}: no runner for stage {stage!r} (T1 ships the state machine; "
                f"stage runners land with T2+)"
            )
        run_stage(cfg, episode, manifest, stage, runner, force=True, preset=preset, now=now)
        executed.append(stage)

    return RunReport(rows=rows, executed=executed, skipped=skipped, estimated_cost_usd=estimate)
