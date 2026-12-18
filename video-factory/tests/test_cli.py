"""T1 CLI surface: doctor, episode new, status, run."""

from __future__ import annotations

import json
import os

from videofactory import cli
from videofactory import manifest as mf


def snapshot(root):
    """Every file under root with (size, sha256), for 'wrote nothing' assertions."""
    return {
        str(path.relative_to(root)): (path.stat().st_size, mf.sha256_file(path))
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def planned_stages(stdout):
    known = {"INGEST", "PLAN", "NARRATE", "COMPOSE", "RENDER", "VERIFY", "REVIEW"}
    order = []
    for line in stdout.splitlines():
        head = line.split()
        if head and head[0] in known and head[0] not in order:
            order.append(head[0])
    return order


# --- doctor ---------------------------------------------------------------


def test_doctor_lists_one_line_per_dependency(capsys):
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if line.strip()]
    dependency_lines = [line for line in lines if line.split()[0] in ("ok", "warn", "FAIL")]
    assert len(dependency_lines) == 6
    for name in ("node", "ffmpeg", "google chrome", "hyperframes", "whisper-cpp", "kokoro model"):
        assert any(name in line for line in dependency_lines), name
    assert code == 0


def test_doctor_missing_required_dependency_exits_nonzero(monkeypatch, capsys):
    results = [
        cli.config.CheckResult("node", True, True, "/usr/bin/node"),
        cli.config.CheckResult("ffmpeg", True, False, "not found (searched: ffmpeg)"),
        cli.config.CheckResult("google chrome", True, True, "/Applications/Google Chrome.app"),
        cli.config.CheckResult("hyperframes", True, False, "not found (searched: hyperframes)"),
        cli.config.CheckResult("whisper-cpp", False, False, "not found — optional"),
        cli.config.CheckResult("kokoro model", False, False, "not found — optional"),
    ]
    monkeypatch.setattr(cli, "run_doctor", lambda: results)
    code = cli.main(["doctor"])
    captured = capsys.readouterr()
    assert code == 1
    assert "FAIL" in captured.out
    assert "hyperframes" in captured.out
    assert "hyperframes" in captured.err


def test_doctor_optional_dependency_missing_only_warns(monkeypatch, capsys):
    results = [
        cli.config.CheckResult("node", True, True, "/usr/bin/node"),
        cli.config.CheckResult("ffmpeg", True, True, "/opt/homebrew/bin/ffmpeg"),
        cli.config.CheckResult("google chrome", True, True, "/Applications/Google Chrome.app"),
        cli.config.CheckResult("hyperframes", True, True, "/Users/x/.local/bin/hyperframes"),
        cli.config.CheckResult("whisper-cpp", False, False, "not found — optional"),
        cli.config.CheckResult("kokoro model", False, False, "not found — optional"),
    ]
    monkeypatch.setattr(cli, "run_doctor", lambda: results)
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.count("warn") == 2


# --- episode new ----------------------------------------------------------


def test_episode_new_creates_a_schema_valid_manifest(project, capsys):
    code = cli.main(["episode", "new", "demo", "--topic", "retry loops"])
    assert code == 0
    path = project / "episodes" / "demo"
    assert (path / "manifest.json").is_file()
    for sub in ("sources", "assets", "audio", "work"):
        assert (path / sub).is_dir()
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["slug"] == "demo"
    assert manifest["topic"] == "retry loops"
    assert list(manifest["stages"]) == ["INGEST", "PLAN", "NARRATE", "COMPOSE", "RENDER", "VERIFY", "REVIEW"]
    mf.validate_document(manifest, mf.load_schema(project / "schema" / "manifest.schema.json"))


def test_episode_new_refuses_an_existing_episode(project, capsys):
    assert cli.main(["episode", "new", "demo"]) == 0
    assert cli.main(["episode", "new", "demo"]) == 1
    err = capsys.readouterr().err
    assert "already exists" in err
    assert "Traceback" not in err


def test_episode_new_rejects_a_bad_slug(project, capsys):
    assert cli.main(["episode", "new", "Bad Slug"]) == 1
    err = capsys.readouterr().err
    assert "invalid slug" in err
    assert "Traceback" not in err


# --- status ---------------------------------------------------------------


def test_status_prints_the_stage_table(project, episode, capsys):
    code = cli.main(["status", "demo"])
    out = capsys.readouterr().out
    assert code == 0
    assert "NARRATE" in out
    assert "pending" in out


def test_status_unknown_episode_is_a_clean_error(project, capsys):
    code = cli.main(["status", "ghost"])
    err = capsys.readouterr().err
    assert code == 1
    assert "unknown episode" in err
    assert "Traceback" not in err


def test_status_marks_and_persists_stale_stages(project, config, episode, capsys):
    path, manifest = episode
    (path / "ingest.md").write_text("v1", encoding="utf-8")
    mf.mark_done(path, manifest, "INGEST", artifact="ingest.md")
    (path / "plan.md").write_text("p1", encoding="utf-8")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md")
    mf.save_manifest(path, manifest)
    (path / "ingest.md").write_text("v2", encoding="utf-8")

    assert cli.main(["status", "demo"]) == 0
    out = capsys.readouterr().out
    assert "stale" in out

    on_disk = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk["stages"]["PLAN"]["status"] == "stale"


def test_status_cost_reports_totals(project, episode, capsys):
    path, manifest = episode
    (path / "plan.md").write_text("p", encoding="utf-8")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md", cost_usd=0.5)
    mf.save_manifest(path, manifest)

    assert cli.main(["status", "demo", "--cost"]) == 0
    out = capsys.readouterr().out
    assert "0.5000" in out
    assert "cumulative" in out
    assert "remaining" in out


# --- run ------------------------------------------------------------------


def test_run_dry_run_writes_only_the_manifest(project, episode, capsys):
    path, manifest = episode
    before = snapshot(path)

    assert cli.main(["run", "demo", "--dry-run"]) == 0
    out = capsys.readouterr().out
    after = snapshot(path)

    assert planned_stages(out) == list(manifest["stages"])
    assert "PROVIDER" in out.upper()
    assert "estimated cost" in out.lower()
    assert set(after) == set(before)
    changed = {name for name in after if after[name] != before[name]}
    assert changed == {"manifest.json"}
    plan = json.loads((path / "manifest.json").read_text(encoding="utf-8"))["plan"]
    assert plan["estimated_cost_usd"] == 0.0
    assert plan["preset"] == "final"


def test_run_dry_run_honours_from_and_preset(project, episode, capsys):
    path, manifest = episode
    assert cli.main(["run", "demo", "--dry-run", "--from", "compose", "--preset", "draft"]) == 0
    out = capsys.readouterr().out
    assert planned_stages(out) == ["COMPOSE", "RENDER", "VERIFY", "REVIEW"]
    reloaded = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert reloaded["spec"]["preset"] == "draft"


def test_run_missing_manifest_is_a_clean_error(project, capsys):
    (project / "episodes" / "empty").mkdir()
    code = cli.main(["run", "empty"])
    err = capsys.readouterr().err
    assert code == 1
    assert "no manifest" in err.lower()
    assert "Traceback" not in err


def test_run_corrupt_manifest_is_a_clean_error(project, capsys):
    path = project / "episodes" / "demo"
    path.mkdir(parents=True)
    (path / "manifest.json").write_text("{ not json", encoding="utf-8")
    code = cli.main(["run", "demo"])
    err = capsys.readouterr().err
    assert code == 1
    assert "not valid JSON" in err
    assert "Traceback" not in err


def test_run_unknown_stage_is_a_clean_error(project, episode, capsys):
    code = cli.main(["run", "demo", "--from", "montage"])
    err = capsys.readouterr().err
    assert code == 1
    assert "unknown stage" in err
    assert "Traceback" not in err


def test_run_unknown_episode_is_a_clean_error(project, capsys):
    code = cli.main(["run", "ghost"])
    err = capsys.readouterr().err
    assert code == 1
    assert "unknown episode" in err
    assert "Traceback" not in err


def test_run_budget_exceeded_is_a_clean_error(project, set_config, episode, capsys):
    set_config(**{"providers.mode": "deepseek", "providers.budgets_usd.per_video": 0.001})
    code = cli.main(["run", "demo"])
    err = capsys.readouterr().err
    assert code == 1
    assert "BUDGET_EXCEEDED" in err
    assert "Traceback" not in err


def test_run_without_stage_runners_reports_not_implemented(project, episode, capsys):
    code = cli.main(["run", "demo"])
    err = capsys.readouterr().err
    assert code == 1
    assert "NOT_IMPLEMENTED" in err
    assert "Traceback" not in err


def test_run_refuses_an_interrupted_stage_until_forced(project, episode, capsys):
    path, manifest = episode
    mf.begin(path, manifest, "COMPOSE", provider="local")
    mf.save_manifest(path, manifest)

    code = cli.main(["run", "demo"])
    err = capsys.readouterr().err
    assert code == 1
    assert "--force" in err
    assert "Traceback" not in err
    on_disk = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk["stages"]["COMPOSE"]["status"] == "stale"


def test_run_refuses_when_another_process_holds_the_lock(project, episode, capsys):
    path, _ = episode
    (path / mf.LOCK_NAME).write_text(json.dumps({"pid": os.getpid(), "at": mf.utcnow()}))
    try:
        code = cli.main(["run", "demo"])
        err = capsys.readouterr().err
        assert code == 1
        assert "LOCKED" in err
        assert "Traceback" not in err
    finally:
        (path / mf.LOCK_NAME).unlink(missing_ok=True)
