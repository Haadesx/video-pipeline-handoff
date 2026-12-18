"""Configuration, provider pricing and dependency checks (TASKS.md T1)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

import yaml

FACTORY_FILE = "factory.yaml"
PRICES_FILE = "prices.yaml"
SCHEMA_FILE = Path("schema") / "manifest.schema.json"

MODES = ("zero-paid", "deepseek", "hybrid", "rig")

# The pinned HyperFrames CLI resolves its local TTS cache from this variable,
# and ~/.cache/hyperframes otherwise.
HYPERFRAMES_CACHE_ENV = "HYPERFRAMES_CACHE_DIR"
HYPERFRAMES_CACHE_DEFAULT = "~/.cache/hyperframes"
KOKORO_MODEL_FILENAME = "kokoro-v1.0.onnx"

# The v1 pipeline (architecture review ruling). Stage order is code-owned: it is
# the contract the state machine, the CLI and prices.yaml are all written against.
# config/factory.yaml is read for budgets/limits/render settings only.
STAGE_ORDER = ("INGEST", "PLAN", "NARRATE", "COMPOSE", "RENDER", "VERIFY", "REVIEW")


class ConfigError(Exception):
    """Configuration or environment problem, reported as a one-line CLI error."""


@dataclass(frozen=True)
class Config:
    root: Path
    factory: Mapping
    prices: Mapping

    # --- paths ---------------------------------------------------------

    def path(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    @property
    def episodes_dir(self) -> Path:
        return self.path(self.factory["factory"].get("episodes_dir", "episodes"))

    @property
    def output_dir(self) -> Path:
        return self.path(self.factory["factory"].get("output_dir", "out"))

    @property
    def schema_path(self) -> Path:
        return self.path(*SCHEMA_FILE.parts)

    # --- pipeline ------------------------------------------------------

    @property
    def stages(self) -> tuple[str, ...]:
        return STAGE_ORDER

    @property
    def fps(self) -> int:
        return int(self.factory["render"].get("fps", 30))

    @property
    def presets(self) -> dict[str, str]:
        return dict(self.factory["render"].get("presets") or {})

    def preset_quality(self, preset: str) -> str:
        try:
            return self.presets[preset]
        except KeyError:
            raise ConfigError(
                f"unknown preset {preset!r}; known presets: {', '.join(sorted(self.presets))}"
            ) from None

    def stage_plan(self, stage: str) -> tuple[str, float]:
        """Resolved provider and estimated USD cost for one stage."""
        try:
            entry = self.prices["stages"][stage]
        except KeyError:
            raise ConfigError(f"prices.yaml has no entry for stage {stage!r}") from None

        provider = entry["provider"]
        if provider != "reasoning":
            return provider, 0.0
        if self.mode == "zero-paid":
            return "local", 0.0
        if self.mode == "rig":
            return "rig:local", 0.0

        model = self.prices["reasoning_provider"]
        rates = self.prices["models"][model]
        cost = (
            float(entry.get("est_prompt_tokens", 0)) / 1_000_000 * float(rates["input_per_1m"])
            + float(entry.get("est_completion_tokens", 0)) / 1_000_000 * float(rates["output_per_1m"])
        )
        return model, round(cost, 6)

    # --- limits and money ----------------------------------------------

    @property
    def per_stage_retries(self) -> int:
        return int(self.factory["limits"]["per_stage_retries"])

    @property
    def stage_timeout_s(self) -> int:
        return int(self.factory["limits"].get("stage_timeout_s", 1800))

    @property
    def mode(self) -> str:
        return str(self.factory["providers"]["mode"])

    @property
    def budget_per_video(self) -> float:
        return float(self.factory["providers"]["budgets_usd"]["per_video"])

    @property
    def budget_cumulative(self) -> float:
        return float(self.factory["providers"]["budgets_usd"]["cumulative"])


# --- loading --------------------------------------------------------------


def load_config(root: str | Path | None = None) -> Config:
    base = Path(root).expanduser().resolve() if root is not None else find_root()
    factory_path = base / "config" / FACTORY_FILE
    prices_path = base / "config" / PRICES_FILE
    factory = _read_yaml(factory_path, "factory")
    prices = _read_yaml(prices_path, "price")
    _check_factory(factory, factory_path)
    _check_prices(prices, prices_path)
    return Config(root=base, factory=factory, prices=prices)


def find_root() -> Path:
    env = os.environ.get("VF_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve().parents[2]
    for candidate in (here, *here.parents):
        if (candidate / "config" / FACTORY_FILE).is_file():
            return candidate
    raise ConfigError("cannot locate config/factory.yaml; set VF_ROOT to the project root")


def _read_yaml(path: Path, label: str) -> dict:
    if not path.is_file():
        raise ConfigError(f"missing {label} config: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a YAML mapping")
    return data


def _check_factory(factory: dict, path: Path) -> None:
    for key in ("factory", "render", "providers", "limits"):
        if not isinstance(factory.get(key), dict):
            raise ConfigError(f"{path}: missing mapping '{key}'")

    mode = factory["providers"].get("mode")
    if mode not in MODES:
        raise ConfigError(f"{path}: providers.mode must be one of {list(MODES)}, got {mode!r}")

    budgets = factory["providers"].get("budgets_usd")
    if not isinstance(budgets, dict) or "per_video" not in budgets or "cumulative" not in budgets:
        raise ConfigError(f"{path}: providers.budgets_usd must define per_video and cumulative")
    for key in ("per_video", "cumulative"):
        value = budgets[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ConfigError(f"{path}: providers.budgets_usd.{key} must be a number >= 0")

    limits = factory["limits"]
    retries = limits.get("per_stage_retries")
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 1:
        raise ConfigError(f"{path}: limits.per_stage_retries must be an integer >= 1")
    timeout = limits.get("stage_timeout_s", 1800)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ConfigError(f"{path}: limits.stage_timeout_s must be a positive number")

    if not isinstance(factory["render"].get("presets"), dict) or not factory["render"]["presets"]:
        raise ConfigError(f"{path}: render.presets must define at least one preset")


def _check_prices(prices: dict, path: Path) -> None:
    if not isinstance(prices.get("models"), dict) or not isinstance(prices.get("stages"), dict):
        raise ConfigError(f"{path}: must define 'models' and 'stages' mappings")

    model = prices.get("reasoning_provider")
    if model not in prices["models"]:
        raise ConfigError(f"{path}: reasoning_provider {model!r} is missing from models")
    for name, rates in prices["models"].items():
        for key in ("input_per_1m", "output_per_1m"):
            value = rates.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"{path}: models.{name}.{key} must be a number >= 0")

    for stage in STAGE_ORDER:
        entry = prices["stages"].get(stage)
        if not isinstance(entry, dict) or not entry.get("provider"):
            raise ConfigError(f"{path}: no price entry for stage {stage!r}")


# --- dependency doctor ----------------------------------------------------


@dataclass(frozen=True)
class Dependency:
    name: str
    required: bool
    kind: str  # "exe" | "path" | "file"
    targets: tuple[str, ...]
    # Optional late-bound candidate list; takes precedence over `targets`.
    resolve: Callable[[], tuple[str, ...]] | None = None


@dataclass(frozen=True)
class CheckResult:
    name: str
    required: bool
    ok: bool
    detail: str


def kokoro_model_paths() -> tuple[str, ...]:
    """Candidate Kokoro ONNX files, in the order the factory resolves them.

    $HYPERFRAMES_CACHE_DIR/tts/models/kokoro-v1.0.onnx when the variable is set,
    then ~/.cache/hyperframes/tts/models/kokoro-v1.0.onnx. Another tool's
    `kokoro-82m-coreml` CoreML bundle is not this model and is deliberately
    absent from the candidates (it used to make doctor report a false ok).
    """
    relative = Path("tts") / "models" / KOKORO_MODEL_FILENAME
    paths: list[str] = []
    cache_dir = os.environ.get(HYPERFRAMES_CACHE_ENV, "").strip()
    if cache_dir:
        paths.append(str(Path(cache_dir).expanduser() / relative))
    paths.append(str(Path(HYPERFRAMES_CACHE_DEFAULT).expanduser() / relative))
    return tuple(paths)


DEPENDENCIES = (
    Dependency("node", True, "exe", ("node",)),
    Dependency("ffmpeg", True, "exe", ("ffmpeg",)),
    Dependency("google chrome", True, "path", ("/Applications/Google Chrome.app",)),
    Dependency("hyperframes", True, "exe", ("hyperframes",)),
    Dependency("whisper-cpp", False, "exe", ("whisper-cli", "whisper-cpp", "whisper-cpp-cli")),
    Dependency(
        "kokoro model",
        False,
        "file",
        (f"{HYPERFRAMES_CACHE_DEFAULT}/tts/models/{KOKORO_MODEL_FILENAME}",),
        resolve=kokoro_model_paths,
    ),
)


def probe_dependency(dep: Dependency, *, which=None, exists=None, isfile=None) -> CheckResult:
    """Check one dependency.

    `exists`/`isfile` are the test seams: a caller that supplies a fake `exists`
    is describing a fake filesystem, so it answers file checks too unless a
    dedicated `isfile` is given.
    """
    which = which or shutil.which
    fake_fs = exists is not None
    exists = exists or os.path.exists
    isfile = isfile or (exists if fake_fs else os.path.isfile)

    targets = dep.resolve() if dep.resolve is not None else dep.targets
    for target in targets:
        expanded = os.path.expanduser(target)
        if dep.kind == "exe":
            found = which(expanded)
        elif dep.kind == "file":
            found = expanded if isfile(expanded) else None
        else:
            found = expanded if exists(expanded) else None
        if found:
            return CheckResult(dep.name, dep.required, True, found)
    return CheckResult(dep.name, dep.required, False, _not_found_detail(targets))


def _not_found_detail(targets: tuple[str, ...]) -> str:
    shown = [os.path.expanduser(target) for target in targets]
    if len(shown) == 1:
        looked = shown[0]
    else:
        looked = ", ".join(shown[:-1]) + f" and {shown[-1]}"
    return f"not found (looked in {looked})"


def run_doctor(*, which=None, exists=None, isfile=None) -> list[CheckResult]:
    return [
        probe_dependency(dep, which=which, exists=exists, isfile=isfile) for dep in DEPENDENCIES
    ]


def missing_required(results: list[CheckResult]) -> list[str]:
    return [result.name for result in results if result.required and not result.ok]
