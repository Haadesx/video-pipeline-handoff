"""Shared fixtures for the T1 suite.

Every test runs against a throwaway factory root built from the repository's
real config/ and schema/, so the tests exercise the shipped files without
writing anywhere near the working tree.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A disposable project root: config/ + schema/ + empty episodes/."""
    root = tmp_path / "factory"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    shutil.copytree(REPO_ROOT / "schema", root / "schema")
    (root / "episodes").mkdir()
    monkeypatch.setenv("VF_ROOT", str(root))
    return root


@pytest.fixture
def config(project):
    from videofactory.config import load_config

    return load_config()


@pytest.fixture
def set_config(project):
    """Edit config/factory.yaml in the temp project: set_config(**{"a.b": value})."""

    def _set(**overrides):
        path = project / "config" / "factory.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for dotted, value in overrides.items():
            node = data
            *parents, leaf = dotted.split(".")
            for key in parents:
                node = node[key]
            node[leaf] = value
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return project

    return _set


@pytest.fixture
def edit_prices(project):
    def _edit(mutate):
        path = project / "config" / "prices.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        mutate(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return project

    return _edit


@pytest.fixture
def episode(config):
    """A created episode: returns (episode_dir, manifest_dict)."""
    from videofactory import manifest as mf

    return mf.create_episode(
        config.episodes_dir,
        "demo",
        "retry loops",
        config.stages,
        spec=mf.default_spec(fps=config.fps),
        schema=mf.load_schema(config.schema_path),
    )
