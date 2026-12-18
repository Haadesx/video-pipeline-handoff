"""Configuration loading and credential resolution for the content factory.

The YAML file names credentials; it never stores them. `resolve_key` reads an
environment variable, the exact line in ``~/.hermes/.env``, or the JSON output
of a provider CLI command. Secrets are returned to callers and never printed.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any, Mapping

import yaml

from .contracts import CFError, CredentialError

CONFIG_NAME = Path("config") / "content_factory.yaml"
PRICES_NAME = Path("config") / "prices.yaml"
CHANNELS_DIR = Path("config") / "channels"
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
KEY_COMMAND_TIMEOUT_S = 60


class ConfigError(CFError):
    """A missing or malformed configuration file."""


def repo_root() -> Path:
    """Resolve the factory root (``CF_ROOT`` overrides discovery)."""
    override = os.environ.get("CF_ROOT")
    if override:
        return Path(override).expanduser().resolve()
    for candidate in Path(__file__).resolve().parents:
        if (candidate / CONFIG_NAME).is_file():
            return candidate
    raise ConfigError("cannot locate config/content_factory.yaml; set CF_ROOT to the project root")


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


def _check(data: dict, path: Path) -> None:
    providers = data.get("providers")
    if not isinstance(providers, dict):
        raise ConfigError(f"{path}: missing mapping 'providers'")
    default = providers.get("default")
    if not isinstance(default, str) or not default:
        raise ConfigError(f"{path}: providers.default must name a provider")
    if not isinstance(providers.get(default), dict):
        raise ConfigError(f"{path}: providers.default {default!r} is not defined")
    if not providers[default].get("base_url"):
        raise ConfigError(f"{path}: providers.{default}.base_url is required")

    factory = data.get("factory")
    if not isinstance(factory, dict):
        raise ConfigError(f"{path}: missing mapping 'factory'")

    budget = data.get("budget")
    if budget is not None:
        if not isinstance(budget, dict):
            raise ConfigError(f"{path}: budget must be a mapping")
        limit = budget.get("per_video_usd")
        if limit is not None and (
            isinstance(limit, bool) or not isinstance(limit, (int, float)) or limit < 0
        ):
            raise ConfigError(f"{path}: budget.per_video_usd must be a number >= 0")

    retries = data.get("retries")
    if retries is not None:
        if not isinstance(retries, dict):
            raise ConfigError(f"{path}: retries must be a mapping")
        attempts = retries.get("max_attempts")
        if attempts is not None and (
            isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 1
        ):
            raise ConfigError(f"{path}: retries.max_attempts must be an integer >= 1")


def _resolve_path(base: Path, value: str) -> Path:
    return (base / Path(value).expanduser()).resolve()


def _apply_prices(config: dict[str, Any], base: Path) -> None:
    """Attach a pinned estimate to any provider named in ``config/prices.yaml``.

    The price table is optional so a minimal config still loads; when present it
    maps ``"<provider>:<model>"`` (or a bare model id) to per-million rates. The
    provider keeps its explicit ``billing`` value: this is an estimate, never a
    measured bill, and a subscription route stays at $0.
    """
    path = base / PRICES_NAME
    if not path.is_file():
        return
    prices = _read_yaml(path, "price table")
    models = prices.get("models")
    if not isinstance(models, dict):
        return
    providers = config.get("providers")
    if not isinstance(providers, dict):
        return
    for name, entry in providers.items():
        if not isinstance(entry, dict):
            continue
        model = entry.get("model")
        if not isinstance(model, str) or not model:
            continue
        rates = models.get(f"{name}:{model}")
        if not isinstance(rates, dict):
            rates = models.get(model)
        if not isinstance(rates, dict):
            continue
        input_rate = rates.get("input_per_1m")
        output_rate = rates.get("output_per_1m")
        for rate in (input_rate, output_rate):
            if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate < 0:
                break
        else:
            entry.setdefault(
                "pricing",
                {"input_per_m": float(input_rate), "output_per_m": float(output_rate)},
            )
            entry.setdefault("billing", "metered")


def load(root: str | Path | None = None) -> dict[str, Any]:
    """Load ``config/content_factory.yaml`` as a dict with absolute paths.

    ``factory.episodes_dir``, ``factory.data_dir`` and ``factory.db_path`` are
    resolved against the repository root. A top-level ``root`` key carries the
    resolved root. The YAML itself is never modified.
    """
    base = Path(root).expanduser().resolve() if root is not None else repo_root()
    path = base / CONFIG_NAME
    data = _read_yaml(path, "content factory")
    _check(data, path)

    config = copy.deepcopy(data)
    config["root"] = base
    factory = config["factory"]
    factory.setdefault("episodes_dir", "episodes")
    factory.setdefault("data_dir", "data")
    for key in ("episodes_dir", "data_dir"):
        if not isinstance(factory[key], str) or not factory[key]:
            raise ConfigError(f"{path}: factory.{key} must be a non-empty path string")
    factory["episodes_dir"] = _resolve_path(base, factory["episodes_dir"])
    factory["data_dir"] = _resolve_path(base, factory["data_dir"])
    factory["db_path"] = factory["data_dir"] / "factory.db"
    _apply_prices(config, base)
    return config


def load_channel(slug: str, root: str | Path | None = None) -> dict[str, Any]:
    """Load one ``config/channels/<slug>.yaml`` file."""
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ConfigError(
            f"invalid channel {slug!r}: use 1-64 lowercase letters, digits or hyphens"
        )
    base = Path(root).expanduser().resolve() if root is not None else repo_root()
    path = base / CHANNELS_DIR / f"{slug}.yaml"
    data = _read_yaml(path, f"channel {slug!r}")
    data.setdefault("slug", slug)
    return data


def _env_file_value(name: str) -> str | None:
    """Read exactly ``name`` from ~/.hermes/.env without interpreting anything else."""
    path = Path.home() / ".hermes" / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, separator, value = line.partition("=")
        if not separator or key.strip() != name:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        return value or None
    return None


def _find_token(document: Any) -> str | None:
    if isinstance(document, str):
        return document.strip() or None
    if isinstance(document, Mapping):
        for key in ("token", "access_token"):
            value = document.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for value in document.values():
            found = _find_token(value)
            if found:
                return found
    elif isinstance(document, list):
        for value in document:
            found = _find_token(value)
            if found:
                return found
    return None


def resolve_key(entry: Mapping[str, Any]) -> str | None:
    """Resolve a provider credential.

    Supports ``key_env`` (environment, then the exact key in ~/.hermes/.env)
    and ``key_cmd`` (subprocess whose JSON output contains token/access_token).
    Returns ``None`` for a deliberately keyless provider (e.g. local Ollama).
    """
    if not isinstance(entry, Mapping):
        raise CredentialError("provider entry must be a mapping")

    env_name = entry.get("key_env")
    if env_name:
        value = os.environ.get(str(env_name))
        if value and value.strip():
            return value.strip()
        value = _env_file_value(str(env_name))
        if value:
            return value
        raise CredentialError(
            f"credential {env_name} is not set (checked the environment and ~/.hermes/.env)"
        )

    command = entry.get("key_cmd")
    if command:
        if not isinstance(command, str) or not command.strip():
            raise CredentialError("key_cmd must be a non-empty command string")
        executable = shlex.split(command)[0]
        try:
            completed = subprocess.run(
                shlex.split(command),
                capture_output=True,
                text=True,
                timeout=KEY_COMMAND_TIMEOUT_S,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CredentialError(f"credential command for {executable!r} failed: {exc}") from exc
        if completed.returncode != 0:
            raise CredentialError(
                f"credential command for {executable!r} exited {completed.returncode}"
            )
        try:
            document = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise CredentialError(f"credential command for {executable!r} did not return JSON") from exc
        token = _find_token(document)
        if not token:
            raise CredentialError(
                f"credential command for {executable!r} returned no token/access_token"
            )
        return token

    # An explicit empty key_env (or no key fields at all) means "keyless".
    return None
