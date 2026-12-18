"""HyperFrames renderer — the pinned CLI, one command builder.

Composition is produced by ``videofactory.render.compose`` (the proven recipe);
this module owns the ``npx hyperframes@0.7.63`` invocations so the compose stage
and the render stage can never drift into two different command builders. The
renderer emits the silent video only: narration mastering and muxing are
renderer-agnostic and live in ``stages/render.py``.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from pathlib import Path

from videofactory.render.compose import ComposeError, compose_episode, project_dir

from ..contracts import RenderContext, RenderError, RenderResult

NAME = "hyperframes"
DEFAULT_PIN = "0.7.63"
CHECK_TIMEOUT_S = 300
RENDER_TIMEOUT_S = 1800
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CACHE_DIR = REPO_ROOT / ".cache" / "hyperframes"
DEFAULT_PYTHON = REPO_ROOT / ".venvs" / "tts" / "bin" / "python"


def pin() -> str:
    return os.environ.get("HYPERFRAMES_CLI_PIN") or DEFAULT_PIN


def hyperframes_env() -> dict[str, str]:
    """Child environment: no ``PYTHONPATH``, cache and TTS interpreter pinned."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.setdefault("HYPERFRAMES_CACHE_DIR", str(DEFAULT_CACHE_DIR))
    env.setdefault("HYPERFRAMES_PYTHON", str(DEFAULT_PYTHON))
    return env


def check_command(engine_pin: str | None = None) -> list[str]:
    return ["npx", "--yes", f"hyperframes@{engine_pin or pin()}", "check"]


def render_command(
    *,
    output: str | Path,
    quality: str = "high",
    engine_pin: str | None = None,
) -> list[str]:
    return [
        "npx",
        "--yes",
        f"hyperframes@{engine_pin or pin()}",
        "render",
        "--quality",
        str(quality),
        "--output",
        str(output),
    ]


def _tail(text: str, limit: int = 20) -> str:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return "\n".join(lines[-limit:])


def check_project(project: str | Path, *, timeout: int = CHECK_TIMEOUT_S) -> subprocess.CompletedProcess:
    """Run the pinned ``hyperframes check`` inside a composition directory."""
    return subprocess.run(
        check_command(),
        cwd=str(project),
        env=hyperframes_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def available() -> tuple[bool, str]:
    """``(usable, detail)`` — never raises."""
    npx = shutil.which("npx")
    if not npx:
        return False, "npx not found on PATH"
    node = shutil.which("node")
    if not node:
        return False, "node not found on PATH"
    return True, f"hyperframes@{pin()} via {npx}"


def ensure_composition(ctx: RenderContext) -> Path:
    """Compose the project when it is not on disk; check it when we just did."""
    project = project_dir(ctx.episode_dir)
    if (project / "index.html").is_file():
        return project
    try:
        composed = compose_episode(ctx.episode_dir, slug="")
    except ComposeError as exc:
        raise RenderError(f"hyperframes: cannot compose {ctx.episode_dir}: {exc}") from exc
    project = composed.out_dir
    checked = check_project(project)
    if checked.returncode != 0:
        raise RenderError(
            f"hyperframes check failed ({checked.returncode}) in {project}:\n"
            f"{_tail(checked.stderr or checked.stdout)}"
        )
    ctx.log(f"hyperframes: composed {composed.scene_count} scene(s) into {project}")
    return project


def render(ctx: RenderContext) -> RenderResult:
    """Render the composed project to ``ctx.out_path`` (video only)."""
    project = ensure_composition(ctx)
    output = Path(ctx.out_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)

    command = render_command(output=output, quality=ctx.quality)
    ctx.log(f"hyperframes: {' '.join(shlex.quote(part) for part in command)}")
    try:
        completed = subprocess.run(
            command,
            cwd=str(project),
            env=hyperframes_env(),
            capture_output=True,
            text=True,
            timeout=RENDER_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderError(
            f"hyperframes render timed out after {RENDER_TIMEOUT_S}s in {project}"
        ) from exc

    log = f"{completed.stdout or ''}\n{completed.stderr or ''}"
    if completed.returncode != 0:
        raise RenderError(
            f"hyperframes render failed ({completed.returncode}) in {project}:\n{_tail(log)}"
        )
    if not output.is_file() or output.stat().st_size == 0:
        raise RenderError(f"hyperframes render wrote no video to {output}:\n{_tail(log)}")

    return RenderResult(
        video=output,
        engine=NAME,
        details={
            "project": str(project),
            "command": shlex.join(command),
            "pin": pin(),
            "log_tail": _tail(log, limit=12),
        },
    )


class HyperFramesRenderer:
    """Contract-shaped adapter (``contracts.Renderer``)."""

    name = NAME

    def available(self) -> tuple[bool, str]:
        return available()

    def render(self, ctx: RenderContext) -> RenderResult:
        return render(ctx)


renderer = HyperFramesRenderer()

__all__ = [
    "CHECK_TIMEOUT_S",
    "DEFAULT_PIN",
    "HyperFramesRenderer",
    "NAME",
    "RENDER_TIMEOUT_S",
    "available",
    "check_command",
    "check_project",
    "ensure_composition",
    "hyperframes_env",
    "pin",
    "render",
    "render_command",
    "renderer",
]
