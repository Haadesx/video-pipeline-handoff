"""Shared contracts between the content-factory pipeline and its stages.

Nothing here imports a renderer, a provider SDK or the video-factory package:
every worker can code against these types without touching another worker's files.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

STAGES: tuple[str, ...] = (
    "trend",
    "strategy",
    "script",
    "factcheck",
    "storyboard",
    "narrate",
    "captions",
    "compose",
    "render",
    "verify",
    "approval",
    "publish",
    "analytics",
    "learn",
)

DEFAULT_RETRIES = 2


class CFError(Exception):
    """Base error for the content factory."""


class StageError(CFError):
    """A stage violated its contract."""


class RenderError(CFError):
    """A renderer failed; the message names the command and the tail of its output."""


class CredentialError(CFError):
    """A required credential is absent or unusable."""


class PolicyError(CFError):
    """An action is refused by policy (publishing, spending, overwriting)."""


@dataclass
class StageContext:
    """Everything a stage may read. Stages never reach for global state."""

    episode_dir: Path
    slug: str
    channel: Mapping[str, Any]
    config: Mapping[str, Any]
    stage: str
    force: bool = False
    log: Callable[[str], None] = print
    llm: Any = None
    store: Any = None

    def path(self, *parts: str) -> Path:
        return self.episode_dir.joinpath(*parts)

    def read_json(self, relative: str, default: Any = None) -> Any:
        path = self.path(relative)
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))

    def write_json(self, relative: str, document: Any) -> Path:
        path = self.path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return path

    def require(self, relative: str) -> Any:
        value = self.read_json(relative)
        if value is None:
            raise StageError(f"{self.stage}: required input {relative} is missing")
        return value


@dataclass
class StageResult:
    artifact: str | None = None
    outputs: tuple[str, ...] = ()
    cost_usd: float = 0.0
    metrics: dict[str, Any] = field(default_factory=dict)
    skipped: str | None = None
    note: str = ""


@dataclass
class RenderContext:
    episode_dir: Path
    scenes: Mapping[str, Any]
    timings: Mapping[str, Any]
    captions: Mapping[str, Any]
    out_path: Path
    quality: str
    channel: Mapping[str, Any]
    log: Callable[[str], None]

    def path(self, *parts: str) -> Path:
        return self.episode_dir.joinpath(*parts)


@dataclass
class RenderResult:
    video: Path
    engine: str
    details: dict[str, Any] = field(default_factory=dict)


class Renderer(Protocol):
    name: str

    def available(self) -> tuple[bool, str]:
        """Return (usable, detail). Never raises."""
        ...

    def render(self, ctx: RenderContext) -> RenderResult:
        """Render an episode; raise RenderError with the failing command and output tail."""
        ...


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def topic_key(text: str) -> str:
    """Normalize a topic for duplicate prevention."""
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in text).split())
