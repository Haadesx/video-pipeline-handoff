"""Remotion renderer adapter for the content factory.

The React project lives in ``<repo>/remotion`` and is pinned/installed locally.
This module is deliberately import-safe: nothing from Node or Remotion is
imported here, and :meth:`RemotionRenderer.available` reports a reason instead
of raising when the project or its dependencies are absent.

The renderer produces **video only**. The pipeline's render stage masters and
muxes the narration afterwards, so no audio is embedded here.
"""

from __future__ import annotations

import copy
import json
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Mapping

from ..contracts import RenderContext, RenderError, RenderResult

REPO_ROOT = Path(__file__).resolve().parents[3]
PROJECT_DIR = REPO_ROOT / "remotion"
ENTRY = "src/index.ts"
COMPOSITION = "Episode"

DEFAULT_WIDTH = 1080
DEFAULT_HEIGHT = 1920
DEFAULT_FPS = 30
TIMEOUT_S = 1800

DEFAULT_STYLE: dict[str, Any] = {
    "paper": "#F4EFE6",
    "ink": "#1E1A16",
    "accent": "#D9480F",
    "kicker": "CONTENT FACTORY",
}

CHROME_CANDIDATES: tuple[str, ...] = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
)


def chrome_executable() -> str | None:
    """Return a real Chrome/Chromium path, or None to use Remotion's bundled browser.

    ``CF_REMOTION_CHROME`` wins when it points at an existing executable; then
    the usual macOS bundle paths and PATH names are probed. Never raises.
    """
    override = os.environ.get("CF_REMOTION_CHROME", "").strip()
    if override and Path(override).is_file():
        return override
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _positive_int(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _fps_for(timings: Mapping[str, Any]) -> int:
    fps = _positive_int(timings.get("fps"))
    return fps or DEFAULT_FPS


def total_frames_for(timings: Mapping[str, Any]) -> int:
    """The only source of composition length: ``timings.total_frames``."""
    return _positive_int(timings.get("total_frames"))


def build_props(ctx: RenderContext) -> dict[str, Any]:
    """Snapshot the episode documents into Remotion ``inputProps``.

    Deep copies matter: a render can outlive the stage that produced the
    documents, and a props file must not mutate under a running encoder.
    """
    channel = ctx.channel if isinstance(ctx.channel, Mapping) else {}
    style = dict(DEFAULT_STYLE)
    channel_style = channel.get("style")
    if isinstance(channel_style, Mapping):
        style.update({str(key): value for key, value in channel_style.items() if isinstance(key, str)})

    scenes = ctx.scenes if isinstance(ctx.scenes, Mapping) else {}
    timings = ctx.timings if isinstance(ctx.timings, Mapping) else {}
    captions = ctx.captions if isinstance(ctx.captions, Mapping) else {}

    return {
        "scenes": copy.deepcopy(dict(scenes)),
        "timings": copy.deepcopy(dict(timings)),
        "captions": copy.deepcopy(dict(captions)),
        "style": style,
    }


def build_command(
    *,
    project_dir: Path | str,
    props_path: Path | str,
    out_path: Path | str,
    total_frames: int,
    chrome: str | None = None,
    fps: int = DEFAULT_FPS,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
) -> list[str]:
    """The exact Remotion CLI invocation for one vertical episode.

    ``project_dir`` is the working directory the caller must run the command in;
    it is explicit so the adapter can never silently render another checkout.
    """
    frames = _positive_int(total_frames)
    if frames <= 0:
        raise ValueError("total_frames must be a positive integer")
    props_abs = os.path.abspath(str(props_path))
    out_abs = os.path.abspath(str(out_path))

    command = [
        "npx",
        "remotion",
        "render",
        ENTRY,
        COMPOSITION,
        out_abs,
        f"--props={props_abs}",
        f"--width={int(width)}",
        f"--height={int(height)}",
        f"--fps={int(fps)}",
        f"--frames=0-{frames - 1}",
        "--codec=h264",
        "--crf=16",
        "--pixel-format=yuv420p",
        # bt709 + limited range is what makes ffprobe report `yuv420p` rather
        # than the full-range `yuvj420p` alias ffmpeg picks for RGB sources.
        "--color-space=bt709",
    ]
    if chrome:
        command.append(f"--browser-executable={chrome}")
    return command


def _tail(text: str, lines: int = 40) -> str:
    rows = [row for row in (text or "").strip().splitlines() if row.strip()]
    return "\n".join(rows[-lines:])


def _output_tail(proc: subprocess.CompletedProcess[str]) -> str:
    stderr = _tail(proc.stderr or "")
    stdout = _tail(proc.stdout or "")
    return "\n".join(part for part in (stderr, stdout) if part)


class RemotionRenderer:
    """Renderer protocol implementation backed by the local Remotion project."""

    name = "remotion"

    def available(self) -> tuple[bool, str]:
        try:
            node = shutil.which("node")
            npx = shutil.which("npx")
            if not node:
                return False, "node is not on PATH"
            if not npx:
                return False, "npx is not on PATH"
            project = Path(PROJECT_DIR)
            if not (project / "package.json").is_file():
                return False, f"remotion project is missing: {project}"
            if not (project / ENTRY).is_file():
                return False, f"remotion entry is missing: {project / ENTRY}"
            if not (project / "node_modules" / "remotion").is_dir():
                return False, "remotion dependencies are not installed (run npm install in remotion/)"
            if not (project / "node_modules" / "@remotion" / "cli").is_dir():
                return False, "@remotion/cli is not installed (run npm install in remotion/)"
            return True, f"node={node}, npx={npx}, project={project}"
        except Exception as exc:  # availability must never raise
            return False, f"remotion availability probe failed: {exc}"

    def render(self, ctx: RenderContext) -> RenderResult:
        usable, detail = self.available()
        if not usable:
            raise RenderError(f"remotion unavailable: {detail}")

        timings = ctx.timings if isinstance(ctx.timings, Mapping) else {}
        frames = total_frames_for(timings)
        if frames <= 0:
            raise RenderError("remotion: timings.total_frames must be a positive integer")
        fps = _fps_for(timings)

        project = Path(PROJECT_DIR)
        props_path = project / "props.json"
        props = build_props(ctx)
        project.mkdir(parents=True, exist_ok=True)
        staging = props_path.with_suffix(".json.tmp")
        staging.write_text(json.dumps(props, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(staging, props_path)

        out_path = Path(ctx.out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        chrome = chrome_executable()
        command = build_command(
            project_dir=project,
            props_path=props_path,
            out_path=out_path,
            total_frames=frames,
            chrome=chrome,
            fps=fps,
        )
        if callable(getattr(ctx, "log", None)):
            ctx.log(f"remotion: {shlex.join(command)}")

        env = os.environ.copy()
        env.setdefault("CI", "1")
        env.setdefault("NO_UPDATE_NOTIFIER", "1")

        started = time.monotonic()
        try:
            proc = subprocess.run(
                command,
                cwd=str(project),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_S,
                env=env,
            )
        except FileNotFoundError as exc:
            raise RenderError(f"remotion render could not start: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            tail = _tail((exc.stderr or "") if isinstance(exc.stderr, str) else "")
            raise RenderError(
                f"remotion render timed out after {TIMEOUT_S}s: {shlex.join(command)}"
                + (f"\n{tail}" if tail else "")
            ) from exc

        elapsed = round(time.monotonic() - started, 2)
        if proc.returncode != 0:
            raise RenderError(
                f"remotion render failed (exit {proc.returncode}): {shlex.join(command)}\n{_output_tail(proc)}"
            )
        if not out_path.is_file() or out_path.stat().st_size <= 0:
            raise RenderError(
                f"remotion reported success but produced no video: {out_path}\n{_output_tail(proc)}"
            )

        return RenderResult(
            video=out_path,
            engine=self.name,
            details={
                "command": command,
                "props": str(props_path),
                "frames": frames,
                "fps": fps,
                "width": DEFAULT_WIDTH,
                "height": DEFAULT_HEIGHT,
                "duration_s": round(frames / fps, 3),
                "elapsed_s": elapsed,
                "output_bytes": out_path.stat().st_size,
                "chrome": chrome,
                "stdout_tail": _tail(proc.stdout or "", 20),
            },
        )


renderer = RemotionRenderer()

__all__ = [
    "DEFAULT_HEIGHT",
    "DEFAULT_WIDTH",
    "ENTRY",
    "COMPOSITION",
    "PROJECT_DIR",
    "RemotionRenderer",
    "build_command",
    "build_props",
    "chrome_executable",
    "renderer",
    "total_frames_for",
]
