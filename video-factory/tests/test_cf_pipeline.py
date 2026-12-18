"""Pipeline stage-machine tests.

Stages are replaced with in-memory fakes registered in sys.modules, so the
tests exercise ordering, hashing, retries, the factcheck rewrite loop and the
episode lock without rendering anything.
"""

from __future__ import annotations

import fcntl
import json
import shutil
import sys
import types
from pathlib import Path

import pytest

from contentfactory import config as cf_config
from contentfactory.contracts import STAGES, StageError, StageResult
from contentfactory.pipeline import PipelineError, run_episode
from contentfactory.state import Store

REPO = Path(__file__).resolve().parents[1]

STAGE_ARTIFACTS = {
    "trend": "trend.json",
    "strategy": "strategy.json",
    "script": "script.json",
    "factcheck": "factcheck.json",
    "storyboard": "scenes.json",
    "narrate": "build/directed-manifest.json",
    "captions": "build/captions.json",
    "compose": "build/compose.json",
    "render": "artifacts/final.mp4",
    "verify": "qa/report.json",
    "approval": "approval/request.json",
    "publish": "publish/plan.json",
    "analytics": "analytics/report.json",
    "learn": "learn/insight.json",
}


@pytest.fixture
def factory(tmp_path, monkeypatch):
    root = tmp_path / "factory"
    shutil.copytree(REPO / "config", root / "config")
    (root / "data").mkdir()
    (root / "episodes").mkdir()
    monkeypatch.setenv("CF_ROOT", str(root))
    return root


def make_episode(slug="demo"):
    cfg = cf_config.load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    store.create_episode(slug, "tech-explainers", "Why Wi-Fi airtime is shared", "hyperframes", {"aspect": "9:16"})
    store.close()


def read_episode(slug="demo"):
    cfg = cf_config.load()
    return Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])


def default_run(stage, calls):
    def run(ctx):
        calls[stage] = calls.get(stage, 0) + 1
        artifact = STAGE_ARTIFACTS[stage]
        path = ctx.path(artifact)
        if artifact.endswith(".mp4"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(f"{stage}-{calls[stage]}".encode())
        else:
            ctx.write_json(artifact, {"stage": stage, "call": calls[stage]})
        skipped = None
        if stage == "publish":
            skipped = "SKIPPED_BY_POLICY"
        elif stage == "analytics":
            skipped = "NO_PUBLISHED_VIDEOS"
        return StageResult(
            artifact=artifact,
            cost_usd=0.0 if skipped else 0.01,
            metrics={"pass": True} if stage == "factcheck" else {},
            skipped=skipped,
        )

    return run


def install_stages(monkeypatch, overrides=None):
    overrides = overrides or {}
    calls: dict[str, int] = {}
    package = types.ModuleType("contentfactory.stages")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "contentfactory.stages", package)
    for stage in STAGES:
        module = types.ModuleType(f"contentfactory.stages.{stage}")
        module.run = overrides.get(stage) or default_run(stage, calls)
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return calls


def test_full_run_executes_stages_writes_state_and_reports(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()

    report = run_episode("demo")

    assert report["failed"] == []
    assert len(report["executed"]) == 12
    assert set(report["skipped"]) == {"publish", "analytics"}
    assert report["cost"] == pytest.approx(0.12)

    store = read_episode()
    try:
        episode = store.get("demo")
        assert episode["status"] == "complete"
        for artifact in STAGE_ARTIFACTS.values():
            assert (store.episode_dir("demo") / artifact).is_file(), artifact
        history = {row["stage"]: row for row in store.history("demo")}
        assert history["trend"]["status"] == "done"
        assert history["publish"]["status"] == "skipped"
    finally:
        store.close()


def test_second_run_reuses_every_done_stage(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()
    run_episode("demo")

    report = run_episode("demo")

    assert report["executed"] == []
    assert report["failed"] == []
    assert len(report["skipped"]) == 14


def test_changing_an_upstream_artifact_invalidates_dependents(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()
    run_episode("demo")
    store = read_episode()
    (store.episode_dir("demo") / "trend.json").write_text('{"changed": true}', encoding="utf-8")
    store.close()

    report = run_episode("demo")

    assert "trend" not in report["executed"]
    assert "strategy" in report["executed"]
    assert len(report["executed"]) >= 3


def test_force_reruns_a_named_stage_and_its_dependents(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()
    run_episode("demo")

    report = run_episode("demo", force=("render",))

    assert "render" in report["executed"]
    assert "trend" not in report["executed"]
    assert "verify" in report["executed"]


def test_dry_run_prints_a_plan_and_writes_nothing(factory, monkeypatch, capsys):
    install_stages(monkeypatch)
    make_episode()
    store = read_episode()
    episode_dir = store.episode_dir("demo")
    before = {path.relative_to(episode_dir) for path in episode_dir.rglob("*")}
    before_json = (episode_dir / "episode.json").read_bytes()
    store.close()

    report = run_episode("demo", dry_run=True)

    assert report == {"executed": [], "skipped": [], "failed": [], "cost": 0.0}
    output = capsys.readouterr().out
    assert "trend" in output and "would run" in output
    store = read_episode()
    try:
        assert store.history("demo") == []
        after = {path.relative_to(episode_dir) for path in episode_dir.rglob("*")}
        assert after == before
        assert (episode_dir / "episode.json").read_bytes() == before_json
    finally:
        store.close()


def test_from_stage_starts_at_the_requested_stage(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()

    report = run_episode("demo", from_stage="render")

    assert report["executed"][0] == "render"
    assert "trend" not in report["executed"]


def test_missing_stage_module_raises_stage_error_naming_it(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()
    monkeypatch.delitem(sys.modules, "contentfactory.stages.storyboard")

    with pytest.raises(StageError, match="storyboard") as caught:
        run_episode("demo")
    assert "storyboard" in str(caught.value)


def test_a_failing_stage_is_retried_then_reported(factory, monkeypatch):
    def boom(ctx):
        raise RuntimeError("boom")

    install_stages(monkeypatch, {"trend": boom})
    make_episode()

    report = run_episode("demo")

    assert report["failed"] == ["trend"]
    assert report["executed"] == []
    store = read_episode()
    try:
        row = store.history("demo")[0]
        assert row["status"] == "failed"
        assert row["attempt"] == 2
        assert "boom" in row["error"]
        assert store.get("demo")["status"] == "failed"
    finally:
        store.close()


def test_factcheck_failure_writes_feedback_and_rewrites_script(factory, monkeypatch):
    calls: dict[str, int] = {}

    def factcheck(ctx):
        calls["factcheck"] = calls.get("factcheck", 0) + 1
        passed = calls["factcheck"] >= 2
        flags = [] if passed else [{"claim": "wifi is airtime", "issue": "unsupported"}]
        ctx.write_json("factcheck.json", {"round": calls["factcheck"], "pass": passed, "flags": flags})
        return StageResult(artifact="factcheck.json", metrics={"pass": passed, "flags": flags})

    install_stages(monkeypatch, {"factcheck": factcheck})
    make_episode()

    report = run_episode("demo")

    assert report["failed"] == []
    assert calls["factcheck"] == 2
    assert report["executed"].count("script") == 2
    assert report["executed"].count("factcheck") == 2
    store = read_episode()
    try:
        feedback_path = store.episode_dir("demo") / "factcheck.feedback.json"
    finally:
        store.close()
    feedback = json.loads(feedback_path.read_text(encoding="utf-8"))
    assert feedback["flags"][0]["issue"] == "unsupported"


def test_factcheck_gives_up_after_max_rewrites(factory, monkeypatch):
    calls: dict[str, int] = {"factcheck": 0}

    def factcheck(ctx):
        calls["factcheck"] += 1
        ctx.write_json("factcheck.json", {"pass": False, "flags": ["bad"]})
        return StageResult(artifact="factcheck.json", metrics={"pass": False, "flags": ["bad"]})

    install_stages(monkeypatch, {"factcheck": factcheck})
    make_episode()

    with pytest.raises(StageError, match="factcheck"):
        run_episode("demo")
    assert calls["factcheck"] == 3


def test_concurrent_run_is_refused_by_the_episode_lock(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()
    store = read_episode()
    episode_dir = store.episode_dir("demo")
    store.close()
    lock_path = episode_dir / ".lock"
    handle = lock_path.open("a+")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with pytest.raises(PipelineError, match="locked"):
            run_episode("demo")
    finally:
        fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()
