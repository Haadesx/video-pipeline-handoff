"""T1 stage machine: plan, idempotency, staleness, retries, budget, lock."""

from __future__ import annotations

import json
import os

import pytest

from videofactory import manifest as mf
from videofactory import stages as st
from videofactory.config import load_config


def make_runner(counter, calls):
    """A fake stage: appends one line to `counter`, writes <stage>.md, returns it."""

    def run(ctx):
        calls.append(ctx.stage)
        counter.parent.mkdir(parents=True, exist_ok=True)
        with counter.open("a", encoding="utf-8") as fh:
            fh.write(f"{ctx.stage}\n")
        artifact = f"{ctx.stage.lower()}.md"
        (ctx.episode / artifact).write_text(f"{ctx.stage} call {len(calls)}\n", encoding="utf-8")
        return st.StageResult(artifact=artifact)

    return run


class FakeStages:
    def __init__(self, config, tmp_path):
        self.counter = tmp_path / "calls.log"
        self.calls: list[str] = []
        self.map = {stage: make_runner(self.counter, self.calls) for stage in config.stages}


@pytest.fixture
def fakes(config, tmp_path):
    return FakeStages(config, tmp_path)


def test_plan_covers_every_stage_with_provider_and_cost(config, episode):
    path, manifest = episode
    rows = st.build_plan(config, path, manifest)
    assert [row.stage for row in rows] == list(config.stages)
    assert [row.action for row in rows] == ["run"] * len(config.stages)
    assert all(row.provider for row in rows)
    assert all(row.estimated_cost_usd >= 0 for row in rows)


def test_zero_paid_plan_costs_nothing(config, episode):
    path, manifest = episode
    rows = st.build_plan(config, path, manifest)
    assert st.plan_cost(rows) == 0.0
    assert st.remaining_budget(config, mf.spend(manifest)) == 0.0


def test_deepseek_plan_has_a_nonzero_estimate(set_config, episode):
    set_config(**{"providers.mode": "deepseek"})
    cfg = load_config()
    path, manifest = episode
    rows = st.build_plan(cfg, path, manifest)
    assert st.plan_cost(rows) > 0
    plan_row = next(row for row in rows if row.stage == "PLAN")
    assert plan_row.provider == "deepseek:deepseek-flash"
    assert plan_row.estimated_cost_usd > 0


def test_second_run_of_unchanged_stage_is_skipped(config, episode, tmp_path):
    path, manifest = episode
    counter = tmp_path / "calls.log"
    calls: list[str] = []
    runner = make_runner(counter, calls)

    assert st.run_stage(config, path, manifest, "PLAN", runner) == "executed"
    reloaded = mf.load_manifest(path, schema=mf.load_schema(config.schema_path))
    assert st.run_stage(config, path, reloaded, "PLAN", runner) == "skipped"

    assert counter.read_text().splitlines() == ["PLAN"]
    assert calls == ["PLAN"]


def test_full_run_then_second_run_executes_nothing(config, episode, fakes):
    path, manifest = episode
    first = st.run_episode(config, path, manifest, fakes.map)
    assert first.executed == list(config.stages)
    assert first.skipped == []

    reloaded = mf.load_manifest(path, schema=mf.load_schema(config.schema_path))
    second = st.run_episode(config, path, reloaded, fakes.map)
    assert second.executed == []
    assert second.skipped == list(config.stages)
    assert fakes.counter.read_text().splitlines() == list(config.stages)


def test_upstream_change_marks_downstream_stale_not_done(config, episode, tmp_path):
    path, manifest = episode
    counter = tmp_path / "calls.log"
    calls: list[str] = []
    runner = make_runner(counter, calls)
    st.run_stage(config, path, manifest, "INGEST", runner)
    st.run_stage(config, path, manifest, "PLAN", runner)
    assert manifest["stages"]["PLAN"]["status"] == "done"

    (path / "ingest.md").write_text("rewritten upstream\n", encoding="utf-8")
    transitions = mf.refresh(path, manifest, order=config.stages, timeout_s=config.stage_timeout_s)

    assert ("PLAN", "done", "stale") in transitions
    assert manifest["stages"]["PLAN"]["status"] == "stale"
    assert manifest["stages"]["PLAN"]["status"] != "done"


def test_run_resumes_at_the_stale_stage_and_reruns_downstream(config, episode, fakes):
    path, manifest = episode
    st.run_episode(config, path, manifest, fakes.map)
    fakes.calls.clear()

    (path / "plan.md").write_text("plan rewritten\n", encoding="utf-8")
    report = st.run_episode(config, path, manifest, fakes.map)

    assert report.executed[0] == "PLAN"
    assert "NARRATE" in report.executed
    assert "REVIEW" in report.executed
    assert "INGEST" not in report.executed


def test_force_re_runs_a_done_stage(config, episode, fakes):
    path, manifest = episode
    st.run_episode(config, path, manifest, fakes.map)
    fakes.calls.clear()

    report = st.run_episode(config, path, manifest, fakes.map, force=("NARRATE",))
    assert "NARRATE" in report.executed
    assert manifest["stages"]["NARRATE"]["attempts"] == 2


def test_retry_limit_refuses_the_third_attempt(config, episode):
    path, manifest = episode
    calls: list[str] = []

    def failing(ctx):
        calls.append(ctx.stage)
        raise RuntimeError("boom")

    for expected in (1, 2):
        with pytest.raises(st.StageFailed):
            st.run_stage(config, path, manifest, "PLAN", failing)
        assert manifest["stages"]["PLAN"]["attempts"] == expected
        assert manifest["stages"]["PLAN"]["status"] == "failed"

    with pytest.raises(st.RetryLimit) as exc:
        st.run_stage(config, path, manifest, "PLAN", failing)
    assert st.RETRY_LIMIT in str(exc.value)
    assert manifest["stages"]["PLAN"]["status"] == "failed"
    assert calls == ["PLAN", "PLAN"]


def test_retry_then_success_marks_the_stage_done(config, episode):
    path, manifest = episode
    calls: list[str] = []

    def flaky(ctx):
        calls.append(ctx.stage)
        if len(calls) == 1:
            raise RuntimeError("transient")
        (ctx.episode / "plan.md").write_text("ok\n", encoding="utf-8")
        return st.StageResult(artifact="plan.md")

    with pytest.raises(st.StageFailed):
        st.run_stage(config, path, manifest, "PLAN", flaky)
    assert st.run_stage(config, path, manifest, "PLAN", flaky) == "executed"
    assert manifest["stages"]["PLAN"]["status"] == "done"
    assert manifest["stages"]["PLAN"]["attempts"] == 2


def test_budget_refuses_before_any_runner_call(set_config, episode):
    set_config(**{"providers.mode": "deepseek", "providers.budgets_usd.per_video": 0.001})
    cfg = load_config()
    path, manifest = episode
    called: list[str] = []

    def runner(ctx):
        called.append(ctx.stage)
        raise AssertionError("runner must not be called when the budget is exceeded")

    with pytest.raises(st.BudgetExceeded) as exc:
        st.run_episode(cfg, path, manifest, {"PLAN": runner}, start="PLAN")
    assert st.BUDGET_EXCEEDED in str(exc.value)
    assert called == []
    assert manifest["stages"]["PLAN"]["status"] == "pending"
    assert manifest["stages"]["PLAN"]["attempts"] == 0


def test_budget_zero_refuses_any_positive_estimate():
    with pytest.raises(st.BudgetExceeded) as exc:
        st.check_budget(0.000001, budget_usd=0.0, spent_usd=0.0)
    assert st.BUDGET_EXCEEDED in str(exc.value)
    st.check_budget(0.0, budget_usd=0.0, spent_usd=0.0)


def test_remaining_budget_subtracts_recorded_spend():
    with pytest.raises(st.BudgetExceeded):
        st.check_budget(0.02, budget_usd=0.05, spent_usd=0.04)
    st.check_budget(0.01, budget_usd=0.05, spent_usd=0.04)


def test_zero_paid_mode_runs_with_a_zero_budget(config, episode, fakes):
    path, manifest = episode
    report = st.run_episode(config, path, manifest, fakes.map)
    assert report.estimated_cost_usd == 0.0
    assert manifest["stages"]["REVIEW"]["status"] == "done"


def test_unknown_stage_name_is_refused(config, episode):
    path, manifest = episode
    with pytest.raises(st.UnknownStage) as exc:
        st.stage_order(config, start="MONTAGE")
    assert "unknown stage" in str(exc.value)
    with pytest.raises(st.UnknownStage):
        st.run_stage(config, path, manifest, "MONTAGE", lambda ctx: None)


def test_lowercase_stage_names_are_accepted(config, episode, fakes):
    path, manifest = episode
    st.run_episode(config, path, manifest, fakes.map, start="render")
    assert manifest["stages"]["RENDER"]["status"] == "done"


def test_unknown_force_stage_is_refused(config, episode):
    path, manifest = episode
    with pytest.raises(st.UnknownStage):
        st.run_episode(config, path, manifest, {}, force=("MONTAGE",))


def test_missing_runner_reports_not_implemented(config, episode):
    path, manifest = episode
    with pytest.raises(st.NoRunner) as exc:
        st.run_episode(config, path, manifest, {})
    assert st.NOT_IMPLEMENTED in str(exc.value)
    assert manifest["stages"]["INGEST"]["status"] == "pending"


def test_dry_run_plans_without_executing_or_writing_artifacts(config, episode, fakes):
    path, manifest = episode
    report = st.run_episode(config, path, manifest, fakes.map, dry_run=True)

    assert report.executed == []
    assert fakes.calls == []
    assert not fakes.counter.exists()
    assert not (path / "ingest.md").exists()
    assert manifest["plan"]["estimated_cost_usd"] == report.estimated_cost_usd
    assert [row.stage for row in report.rows] == list(config.stages)
    assert not (path / mf.LOCK_NAME).exists()


def test_interrupted_running_stage_is_marked_stale_and_refused(config, episode, fakes):
    path, manifest = episode
    mf.begin(path, manifest, "NARRATE", provider="kokoro")
    mf.save_manifest(path, manifest)
    fakes.calls.clear()

    with pytest.raises(st.IncompleteRun) as exc:
        st.run_episode(config, path, manifest, fakes.map)
    message = str(exc.value)
    assert "running" in message and "force" in message.lower()
    assert manifest["stages"]["NARRATE"]["status"] == "stale"
    assert fakes.calls == []

    report = st.run_episode(config, path, manifest, fakes.map, force=("NARRATE",))
    assert "NARRATE" in report.executed
    assert manifest["stages"]["NARRATE"]["status"] == "done"


def test_an_old_interrupted_stage_still_requires_force(config, episode, fakes):
    path, manifest = episode
    mf.begin(path, manifest, "RENDER", provider="hyperframes")
    manifest["stages"]["RENDER"]["started_at"] = "2020-01-01T00:00:00Z"
    mf.save_manifest(path, manifest)
    fakes.calls.clear()

    with pytest.raises(st.IncompleteRun) as exc:
        st.run_episode(config, path, manifest, fakes.map)
    assert "RENDER" in str(exc.value)
    assert manifest["stages"]["RENDER"]["status"] == "stale"
    assert fakes.calls == []


def test_second_concurrent_run_is_refused_by_the_lock(config, episode, fakes):
    path, manifest = episode
    (path / mf.LOCK_NAME).write_text(json.dumps({"pid": os.getpid(), "at": mf.utcnow()}))
    try:
        with pytest.raises(mf.EpisodeLocked) as exc:
            st.run_episode(config, path, manifest, fakes.map)
        assert "LOCKED" in str(exc.value)
        assert fakes.calls == []
    finally:
        (path / mf.LOCK_NAME).unlink(missing_ok=True)


def test_lock_is_released_after_a_successful_run(config, episode, fakes):
    path, manifest = episode
    st.run_episode(config, path, manifest, fakes.map)
    assert not (path / mf.LOCK_NAME).exists()


def test_lock_is_released_after_a_failed_run(config, episode):
    path, manifest = episode

    def failing(ctx):
        raise RuntimeError("boom")

    with pytest.raises(st.StageFailed):
        st.run_episode(config, path, manifest, {"INGEST": failing})
    assert not (path / mf.LOCK_NAME).exists()
    assert manifest["stages"]["INGEST"]["status"] == "failed"
