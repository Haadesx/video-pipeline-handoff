"""Pipeline range limits: the pilot runs from script through verify only."""

from __future__ import annotations

import shutil
import sys
import types
from pathlib import Path

import pytest

from contentfactory import config as cf_config
from contentfactory.contracts import STAGES, StageResult
from contentfactory.pipeline import PipelineError, run_episode
from contentfactory.state import Store

REPO = Path(__file__).resolve().parents[1]

ARTIFACTS = {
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


def make_episode():
    cfg = cf_config.load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    store.create_episode("demo", "tech-explainers", "A topic", "hyperframes", {})
    store.close()


def install_stages(monkeypatch, calls=None):
    calls = calls if calls is not None else {}
    package = types.ModuleType("contentfactory.stages")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "contentfactory.stages", package)
    for stage in STAGES:
        module = types.ModuleType(f"contentfactory.stages.{stage}")

        def run(ctx, _stage=stage):
            calls[_stage] = calls.get(_stage, 0) + 1
            artifact = ARTIFACTS[_stage]
            path = ctx.path(artifact)
            if artifact.endswith(".mp4"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"mp4")
            else:
                ctx.write_json(artifact, {"stage": _stage})
            return StageResult(artifact=artifact)

        module.run = run
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return calls


def test_to_stage_stops_the_run_after_verify(factory, monkeypatch):
    calls = install_stages(monkeypatch)
    make_episode()

    report = run_episode("demo", from_stage="script", to_stage="verify")

    assert report["failed"] == []
    assert report["executed"] == ["script", "factcheck", "storyboard", "narrate", "captions", "compose", "render", "verify"]
    assert report["skipped"] == []
    assert set(calls) == set(report["executed"])
    assert "approval" not in calls and "publish" not in calls and "learn" not in calls


def test_to_stage_unknown_is_refused(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()

    with pytest.raises(PipelineError, match="to"):
        run_episode("demo", to_stage="approval-not-a-stage")


def test_a_to_stage_before_the_from_stage_is_refused(factory, monkeypatch):
    install_stages(monkeypatch)
    make_episode()

    with pytest.raises(PipelineError, match="after"):
        run_episode("demo", from_stage="render", to_stage="script")
