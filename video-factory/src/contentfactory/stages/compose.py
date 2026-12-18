"""Compose stage — build and check the HyperFrames project.

Composition is HyperFrames-specific; other renderers get an explicit skip so the
pipeline records why nothing was built instead of a silent green.
"""

from __future__ import annotations

import subprocess

from videofactory.render.compose import ComposeError, compose_episode, project_dir

from ..contracts import StageContext, StageError, StageResult
from ..renderers import hyperframes as hf
from .render import episode_renderer

ARTIFACT = "build/composition/index.html"


def _tail(completed: subprocess.CompletedProcess, limit: int = 20) -> str:
    text = (completed.stderr or "").strip() or (completed.stdout or "").strip()
    lines = [line for line in text.splitlines() if line.strip()]
    return "\n".join(lines[-limit:])


def run(ctx: StageContext) -> StageResult:
    name = episode_renderer(ctx)
    if name != hf.NAME:
        return StageResult(
            skipped=f"RENDERER_{name.upper()}",
            note=f"compose: {name} projects are built by their own renderer",
        )

    try:
        composed = compose_episode(ctx.episode_dir, slug="")
    except (ComposeError, OSError, ValueError) as exc:
        raise StageError(f"compose: cannot build the HyperFrames project: {exc}") from exc

    project = project_dir(ctx.episode_dir)
    try:
        checked = hf.check_project(project, timeout=hf.CHECK_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise StageError(
            f"compose: hyperframes check timed out after {hf.CHECK_TIMEOUT_S}s in {project}"
        ) from exc
    except OSError as exc:
        raise StageError(f"compose: cannot run hyperframes check in {project}: {exc}") from exc

    if checked.returncode != 0:
        raise StageError(
            f"compose: hyperframes check failed ({checked.returncode}) in {project}:\n"
            f"{_tail(checked)}"
        )

    index = ctx.episode_dir / ARTIFACT
    if not index.is_file():
        raise StageError(f"compose: check passed but {ARTIFACT} is missing")

    ctx.log(f"compose: {composed.scene_count} scene(s), {composed.duration_s:.2f}s, check clean")
    metrics = {
        "errors": 0,
        "scenes": int(composed.scene_count),
        "duration_s": round(float(composed.duration_s), 3),
        "check": _tail(checked, limit=3),
    }
    return StageResult(artifact=ARTIFACT, outputs=(ARTIFACT,), metrics=metrics)


__all__ = ["ARTIFACT", "run"]
