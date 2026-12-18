"""CLI tests: doctor, new, run, status, list, approvals, bench, report."""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

import pytest

from contentfactory import cli
from contentfactory import config as cf_config
from contentfactory.contracts import STAGES, StageResult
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


def open_store():
    cfg = cf_config.load()
    return Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])


def create_episode(slug="demo"):
    store = open_store()
    store.create_episode(slug, "tech-explainers", "Why Wi-Fi airtime is shared", "hyperframes", {"aspect": "9:16"})
    store.close()


def new_cli(slug="demo", *extra):
    return cli.main(["new", slug, "--channel", "tech-explainers", "--renderer", "hyperframes", "--topic", "Why Wi-Fi airtime is shared", *extra])


def install_fake_stages(monkeypatch):
    package = types.ModuleType("contentfactory.stages")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "contentfactory.stages", package)
    for stage in STAGES:
        module = types.ModuleType(f"contentfactory.stages.{stage}")

        def run(ctx, _stage=stage):
            artifact = ARTIFACTS[_stage]
            path = ctx.path(artifact)
            if artifact.endswith(".mp4"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"mp4")
            else:
                ctx.write_json(artifact, {"stage": _stage})
            skipped = "SKIPPED_BY_POLICY" if _stage == "publish" else "NO_PUBLISHED_VIDEOS" if _stage == "analytics" else None
            return StageResult(artifact=artifact, metrics={"pass": True}, skipped=skipped)

        module.run = run
        monkeypatch.setitem(sys.modules, module.__name__, module)


def patch_doctor(monkeypatch, *, ffmpeg="/opt/homebrew/bin/ffmpeg"):
    def fake_which(name):
        return None if name == "ffmpeg" and ffmpeg is None else f"/usr/local/bin/{name}"

    monkeypatch.setattr(cli, "which", fake_which)
    monkeypatch.setattr(cli, "_run", lambda cmd, timeout=30: (0, "0.7.63\n"))
    monkeypatch.setattr(cli, "_http_ok", lambda url, timeout=2.0: (True, "healthy"))
    monkeypatch.setattr(cli, "_tailnet_ok", lambda cfg: (True, "reachable"))
    monkeypatch.setattr(cli, "_key_len", lambda entry: 64)
    monkeypatch.setattr(cli, "_find_kokoro", lambda: Path("/fake/kokoro-v1.0.onnx"))
    monkeypatch.setattr(cli, "_disk_free", lambda root: 100 * 1024**3)


def test_new_list_and_status(factory, capsys):
    assert new_cli() == 0
    assert "created episode demo" in capsys.readouterr().out

    assert cli.main(["list"]) == 0
    listed = capsys.readouterr().out
    assert "demo" in listed and "tech-explainers" in listed

    assert cli.main(["status", "demo"]) == 0
    table = capsys.readouterr().out
    assert "trend" in table
    assert "pending" in table


def test_new_rejects_unknown_channel(factory, capsys):
    rc = cli.main(["new", "demo", "--channel", "nope", "--topic", "x"])
    assert rc == 3
    assert "channel" in capsys.readouterr().err


def test_new_rejects_a_renderer_the_channel_does_not_support(factory, capsys):
    rc = cli.main(["new", "demo", "--channel", "tech-explainers", "--renderer", "blender", "--topic", "x"])
    assert rc == 3
    assert "renderer" in capsys.readouterr().err


def test_new_refuses_a_duplicate_topic(factory, capsys):
    assert new_cli() == 0
    rc = cli.main(["new", "other", "--channel", "tech-explainers", "--topic", "why wi-fi airtime is shared!"])
    assert rc == 3
    assert "already" in capsys.readouterr().err


def test_doctor_reports_every_dependency(factory, monkeypatch, capsys):
    patch_doctor(monkeypatch)
    assert cli.main(["doctor"]) == 0
    output = capsys.readouterr().out
    for name in ("python", "ffmpeg", "node", "hyperframes", "whisper-cli", "kokoro", "yt-dlp", "hindsight", "disk"):
        assert name in output.lower()


def test_doctor_fails_when_a_required_tool_is_missing(factory, monkeypatch, capsys):
    patch_doctor(monkeypatch, ffmpeg=None)
    assert cli.main(["doctor"]) == 3
    output = capsys.readouterr().out
    assert "FAIL" in output and "ffmpeg" in output


def test_run_dry_run_writes_nothing(factory, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    create_episode()
    assert cli.main(["run", "demo", "--dry-run"]) == 0
    assert "would run" in capsys.readouterr().out
    store = open_store()
    try:
        assert store.history("demo") == []
    finally:
        store.close()


def test_run_reports_a_missing_stage(factory, monkeypatch, capsys):
    for name in [name for name in sys.modules if name.startswith("contentfactory.stages")]:
        monkeypatch.delitem(sys.modules, name)
    package = types.ModuleType("contentfactory.stages")
    package.__path__ = []
    monkeypatch.setitem(sys.modules, "contentfactory.stages", package)
    create_episode()
    rc = cli.main(["run", "demo"])
    assert rc == 3
    assert "trend" in capsys.readouterr().err


def test_run_success_with_fake_stages(factory, monkeypatch, capsys):
    install_fake_stages(monkeypatch)
    create_episode()
    assert cli.main(["run", "demo"]) == 0
    output = capsys.readouterr().out
    assert "executed" in output.lower()
    store = open_store()
    try:
        assert store.get("demo")["status"] == "complete"
    finally:
        store.close()


def test_approve_falls_back_to_a_local_decision_file(factory, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_approval_module", lambda: None)
    create_episode()
    assert cli.main(["approve", "demo", "--note", "looks good"]) == 0
    decisions = list((factory / "episodes" / "demo" / "approval").glob("decision.json"))
    assert decisions, "decision.json was not written"
    document = json.loads(decisions[0].read_text(encoding="utf-8"))
    assert document["status"] == "approved"
    assert document["note"] == "looks good"
    assert "approved" in capsys.readouterr().out


def test_reject_writes_a_rejected_decision(factory, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_approval_module", lambda: None)
    create_episode()
    assert cli.main(["reject", "demo"]) == 0
    document = json.loads((factory / "episodes" / "demo" / "approval" / "decision.json").read_text(encoding="utf-8"))
    assert document["status"] == "rejected"
    assert "rejected" in capsys.readouterr().out


def test_approve_uses_the_approval_module_when_installed(factory, monkeypatch, capsys):
    calls = []

    def decide(episode_dir, approve, note=""):
        calls.append((Path(episode_dir).name, "approved" if approve else "rejected", note))
        return {"status": "approved" if approve else "rejected"}

    module = types.ModuleType("contentfactory.approval")
    module.decide = decide
    monkeypatch.setitem(sys.modules, "contentfactory.approval", module)
    create_episode()

    assert cli.main(["approve", "demo", "--note", "ok"]) == 0
    assert calls == [("demo", "approved", "ok")]
    assert not (factory / "episodes" / "demo" / "approval" / "decision.json").exists()
    assert "approved" in capsys.readouterr().out


def test_bench_writes_a_report_and_prints_a_table(factory, capsys):
    create_episode()
    store = open_store()
    try:
        store.start_stage("demo", "script", "h")
        store.finish_stage("demo", "script", "done", artifact="script.json", artifact_sha="x", cost=0.03, input_hash="h")
        store.record_llm("demo", "script", "p", "m", prompt_tokens=10, completion_tokens=5, cost_usd=0.03)
    finally:
        store.close()

    assert cli.main(["bench", "demo"]) == 0
    report = json.loads((factory / "episodes" / "demo" / "bench" / "report.json").read_text(encoding="utf-8"))
    assert report["stages"][0]["stage"] == "script"
    assert report["stages"][0]["prompt_tokens"] == 10
    assert "script" in capsys.readouterr().out


def test_report_prints_episode_summary(factory, capsys):
    create_episode()
    assert cli.main(["report", "demo"]) == 0
    output = capsys.readouterr().out
    assert "demo" in output
    assert "budget" in output.lower()


def test_status_of_an_unknown_episode_fails(factory, capsys):
    assert cli.main(["status", "ghost"]) == 3
    assert "ghost" in capsys.readouterr().err


# --- config contract ------------------------------------------------------


def test_config_load_resolves_repo_paths(factory):
    cfg = cf_config.load()
    assert cfg["root"] == factory.resolve()
    assert cfg["factory"]["episodes_dir"] == (factory / "episodes").resolve()
    assert cfg["factory"]["data_dir"] == (factory / "data").resolve()
    assert cfg["factory"]["db_path"] == (factory / "data" / "factory.db").resolve()
    assert cf_config.repo_root() == factory.resolve()
    channel = cf_config.load_channel("tech-explainers")
    assert channel["slug"] == "tech-explainers"
    assert channel["format"]["aspect"] == "9:16"


def test_config_load_rejects_a_missing_file(tmp_path):
    with pytest.raises(cf_config.ConfigError, match="missing"):
        cf_config.load(tmp_path)


def test_load_channel_rejects_traversal():
    with pytest.raises(cf_config.ConfigError, match="invalid channel"):
        cf_config.load_channel("../secrets")


def test_resolve_key_reads_the_environment(monkeypatch):
    monkeypatch.setenv("CF_TEST_RESOLVE_KEY", "abc-123")
    assert cf_config.resolve_key({"key_env": "CF_TEST_RESOLVE_KEY"}) == "abc-123"


def test_resolve_key_reads_exactly_one_key_from_the_env_file(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".hermes").mkdir(parents=True)
    (home / ".hermes" / ".env").write_text(
        "# comment\nOTHER=not-this\nCF_TEST_FILE_KEY = \"file-secret\"\nexport CF_TEST_EXPORTED=exported-value\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CF_TEST_FILE_KEY", raising=False)
    monkeypatch.delenv("CF_TEST_EXPORTED", raising=False)
    assert cf_config.resolve_key({"key_env": "CF_TEST_FILE_KEY"}) == "file-secret"
    assert cf_config.resolve_key({"key_env": "CF_TEST_EXPORTED"}) == "exported-value"
    with pytest.raises(cf_config.CredentialError) as caught:
        cf_config.resolve_key({"key_env": "CF_TEST_ABSENT"})
    assert "file-secret" not in str(caught.value)


def test_resolve_key_runs_a_json_key_command(tmp_path):
    script = tmp_path / "key.py"
    script.write_text("import json; print(json.dumps({'data': {'access_token': 'cmd-token'}}))\n", encoding="utf-8")
    assert cf_config.resolve_key({"key_cmd": f"{sys.executable} {script}"}) == "cmd-token"


def test_resolve_key_command_failure_never_echoes_output(tmp_path):
    script = tmp_path / "boom.py"
    script.write_text("import sys; print('super-secret-on-stdout'); sys.exit(4)\n", encoding="utf-8")
    with pytest.raises(cf_config.CredentialError, match="exited 4") as caught:
        cf_config.resolve_key({"key_cmd": f"{sys.executable} {script}"})
    assert "super-secret-on-stdout" not in str(caught.value)


def test_resolve_key_is_optional_for_keyless_providers():
    assert cf_config.resolve_key({"key_env": ""}) is None
    assert cf_config.resolve_key({}) is None
