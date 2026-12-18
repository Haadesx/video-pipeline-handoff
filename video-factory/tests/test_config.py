"""T1 config: factory.yaml + prices.yaml loading, provider resolution, doctor."""

from __future__ import annotations

from pathlib import Path

import pytest

from videofactory import config as cfgmod
from videofactory.config import (
    DEPENDENCIES,
    ConfigError,
    load_config,
    missing_required,
    run_doctor,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_STAGES = ("INGEST", "PLAN", "NARRATE", "COMPOSE", "RENDER", "VERIFY", "REVIEW")


def test_loads_factory_and_prices(config):
    assert config.stages == EXPECTED_STAGES
    assert config.per_stage_retries == 2
    assert config.stage_timeout_s == 1800
    assert config.mode == "zero-paid"
    assert config.budget_per_video == 0
    assert config.budget_cumulative == 0
    assert config.fps == 30
    assert config.presets == {"draft": "draft", "final": "high"}
    assert config.episodes_dir == config.root / "episodes"
    assert config.schema_path == config.root / "schema" / "manifest.schema.json"


def test_legacy_stage_list_in_factory_yaml_does_not_win(config):
    # config/factory.yaml is read-only for T1 and still carries the legacy
    # 12-stage list; the v1 contract order is owned by config.STAGE_ORDER.
    assert "research" not in config.stages
    assert "script" not in config.stages


def test_every_stage_resolves_a_provider_and_a_cost(config):
    for stage in config.stages:
        provider, cost = config.stage_plan(stage)
        assert provider, f"{stage} has no provider"
        assert cost >= 0, f"{stage} has a negative estimate"


def test_zero_paid_mode_estimates_nothing(config):
    assert [config.stage_plan(stage)[1] for stage in config.stages] == [0.0] * len(config.stages)
    assert config.stage_plan("PLAN")[0] == "local"
    assert config.stage_plan("INGEST")[0] == "local"
    assert config.stage_plan("NARRATE")[0] == "kokoro"
    assert config.stage_plan("RENDER")[0] == "hyperframes"


def test_deepseek_mode_prices_reasoning_stages(set_config):
    set_config(**{"providers.mode": "deepseek"})
    cfg = load_config()
    provider, cost = cfg.stage_plan("PLAN")
    assert provider == "deepseek:deepseek-flash"
    assert cost > 0
    # local stages stay free even in a paid mode
    assert cfg.stage_plan("RENDER") == ("hyperframes", 0.0)


def test_rig_mode_is_free_and_does_not_use_the_paid_model(set_config):
    set_config(**{"providers.mode": "rig"})
    cfg = load_config()
    assert cfg.stage_plan("PLAN") == ("rig:local", 0.0)


def test_unknown_preset_rejected(config):
    with pytest.raises(ConfigError) as exc:
        config.preset_quality("cinema")
    assert "cinema" in str(exc.value)


def test_missing_config_file_raises_a_clear_error(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(tmp_path / "nowhere")
    assert "factory.yaml" in str(exc.value)


def test_malformed_yaml_raises_a_clear_error(project):
    (project / "config" / "factory.yaml").write_text("stages: [oops\n", encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config()
    assert "YAML" in str(exc.value)


def test_stage_without_a_price_entry_is_rejected(edit_prices):
    edit_prices(lambda data: data["stages"].pop("VERIFY"))
    with pytest.raises(ConfigError) as exc:
        load_config()
    assert "VERIFY" in str(exc.value)


def test_missing_budget_block_is_rejected(project):
    import yaml

    path = project / "config" / "factory.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["providers"].pop("budgets_usd")
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config()
    assert "budgets_usd" in str(exc.value)


def test_unknown_mode_is_rejected(set_config):
    set_config(**{"providers.mode": "free-lunch"})
    with pytest.raises(ConfigError) as exc:
        load_config()
    assert "providers.mode" in str(exc.value)


def test_repository_config_loads():
    cfg = load_config(REPO_ROOT)
    assert cfg.stages[0] == "INGEST"
    assert cfg.stages[-1] == "REVIEW"


def test_dependency_table_matches_the_contract():
    assert [d.name for d in DEPENDENCIES] == [
        "node",
        "ffmpeg",
        "google chrome",
        "hyperframes",
        "whisper-cpp",
        "kokoro model",
    ]
    assert [d.name for d in DEPENDENCIES if d.required] == [
        "node",
        "ffmpeg",
        "google chrome",
        "hyperframes",
    ]


def test_probe_reports_found_and_missing():
    def fake_which(name):
        return "/usr/bin/node" if name == "node" else None

    def fake_exists(path):
        return path == "/Applications/Google Chrome.app"

    results = run_doctor(which=fake_which, exists=fake_exists)
    by_name = {r.name: r for r in results}
    assert by_name["node"].ok and by_name["node"].detail == "/usr/bin/node"
    assert not by_name["ffmpeg"].ok and by_name["ffmpeg"].required
    assert not by_name["whisper-cpp"].ok and not by_name["whisper-cpp"].required
    assert missing_required(results) == ["ffmpeg", "hyperframes"]


def test_all_required_present_leaves_nothing_missing():
    def fake_which(name):
        return f"/opt/bin/{name}"

    results = run_doctor(which=fake_which, exists=lambda path: True)
    assert missing_required(results) == []
    assert all(r.ok for r in results)


def test_real_environment_satisfies_required_dependencies():
    results = run_doctor()
    assert missing_required(results) == [], [r.name for r in results if not r.ok]
    assert len(results) == 6


def test_config_paths_are_absolute(config):
    assert config.root.is_absolute()
    assert config.episodes_dir.is_absolute()
    assert cfgmod.STAGE_ORDER == EXPECTED_STAGES


# --- kokoro detection -----------------------------------------------------
#
# The model the factory actually narrates with is HyperFrames' ONNX file, at
# $HYPERFRAMES_CACHE_DIR/tts/models/kokoro-v1.0.onnx or the default
# ~/.cache/hyperframes/tts/models/kokoro-v1.0.onnx. Every test below builds that
# layout under tmp_path and points HOME (and the env var) at it, so the real
# machine state never decides the result.


def _kokoro_result():
    return {result.name: result for result in run_doctor()}["kokoro model"]


def test_fluidaudio_coreml_bundle_does_not_satisfy_the_kokoro_model(tmp_path, monkeypatch):
    """Regression: another tool's CoreML bundle used to be probed as our model."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HYPERFRAMES_CACHE_DIR", raising=False)
    fluidaudio = tmp_path / ".cache" / "fluidaudio" / "Models" / "kokoro-82m-coreml"
    fluidaudio.mkdir(parents=True)

    result = _kokoro_result()

    assert not result.ok
    assert not result.required
    assert str(fluidaudio) not in result.detail


def test_kokoro_model_in_hyperframes_cache_dir_is_detected(tmp_path, monkeypatch):
    cache_dir = tmp_path / "hf-cache"
    model = cache_dir / "tts" / "models" / "kokoro-v1.0.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"\x00")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(cache_dir))

    result = _kokoro_result()

    assert result.ok
    assert result.detail == str(model)


def test_kokoro_model_in_the_default_home_cache_is_detected(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HYPERFRAMES_CACHE_DIR", raising=False)
    model = tmp_path / ".cache" / "hyperframes" / "tts" / "models" / "kokoro-v1.0.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"\x00")

    result = _kokoro_result()

    assert result.ok
    assert result.detail == str(model)


def test_kokoro_models_dir_without_the_onnx_file_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HYPERFRAMES_CACHE_DIR", raising=False)
    (tmp_path / ".cache" / "hyperframes" / "tts" / "models").mkdir(parents=True)

    result = _kokoro_result()

    assert not result.ok
    assert (tmp_path / ".cache/hyperframes/tts/models/kokoro-v1.0.onnx").exists() is False


def test_kokoro_onnx_target_must_be_a_file_not_a_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("HYPERFRAMES_CACHE_DIR", raising=False)
    onnx = tmp_path / ".cache" / "hyperframes" / "tts" / "models" / "kokoro-v1.0.onnx"
    onnx.mkdir(parents=True)

    assert not _kokoro_result().ok


def test_kokoro_env_cache_dir_falls_back_to_the_home_cache(tmp_path, monkeypatch):
    cache_dir = tmp_path / "hf-cache"
    cache_dir.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(cache_dir))
    model = tmp_path / ".cache" / "hyperframes" / "tts" / "models" / "kokoro-v1.0.onnx"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"\x00")

    result = _kokoro_result()

    assert result.ok
    assert result.detail == str(model)


def test_kokoro_missing_message_names_both_candidate_paths(tmp_path, monkeypatch):
    cache_dir = tmp_path / "hf-cache"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(cache_dir))

    result = _kokoro_result()

    assert not result.ok
    assert result.detail == (
        f"not found (looked in {cache_dir}/tts/models/kokoro-v1.0.onnx "
        f"and {home}/.cache/hyperframes/tts/models/kokoro-v1.0.onnx)"
    )
