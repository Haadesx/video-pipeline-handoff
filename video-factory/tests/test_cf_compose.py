"""Content-factory compose/render stages and the renderer registry.

Command builders are asserted literally (the CLI pin is a contract). The stage
tests replace only the network/render seams; the render test still exercises the
real ffmpeg concat → loudnorm master → mux chain on a tiny generated video.
"""

from __future__ import annotations

import array
import json
import math
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from contentfactory import renderers
from contentfactory.contracts import RenderContext, RenderResult, StageContext, StageError
from contentfactory.renderers import hyperframes as hyperframes_renderer
from contentfactory.stages import compose as compose_stage
from contentfactory.stages import render as render_stage


def write_sine(path: Path, seconds: float = 1.0, rate: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = int(round(seconds * rate))
    buffer = array.array(
        "h", (int(8000 * math.sin(2 * math.pi * 220 * index / rate)) for index in range(samples))
    )
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(buffer.tobytes())
    return path


def make_episode(tmp_path: Path) -> Path:
    episode = tmp_path / "episode"
    (episode / "build").mkdir(parents=True)
    (episode / "artifacts").mkdir()
    document = {
        "schema": 1,
        "episode": "episode",
        "aspect": "16:9",
        "fps": 30,
        "scenes": [
            {
                "id": "scene-01",
                "component": "KineticText",
                "narration": "scenes/scene-01.txt",
                "props": {"lines": ["one"]},
            },
            {
                "id": "scene-02",
                "component": "KineticText",
                "narration": "scenes/scene-02.txt",
                "props": {"lines": ["two"]},
            },
        ],
    }
    (episode / "scenes.json").write_text(json.dumps(document), encoding="utf-8")
    write_sine(episode / "build" / "resampled" / "00-scene-01.wav")
    write_sine(episode / "build" / "resampled" / "01-scene-02.wav")
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": 30,
        "total_frames": 60,
        "scenes": [
            {"scene_id": "scene-01", "script": "one", "start_frame": 0, "duration_frames": 30},
            {"scene_id": "scene-02", "script": "two", "start_frame": 30, "duration_frames": 30},
        ],
    }
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    captions = {"schema": 1, "precision": "word", "fps": 30, "total_frames": 60, "scenes": []}
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    return episode


def context(episode: Path, renderer: str = "hyperframes", **overrides) -> StageContext:
    values = {
        "episode_dir": episode,
        "slug": "episode",
        "channel": {"voice": "af_heart", "format": {"fps": 30}},
        "config": {"render": {"default": renderer}},
        "stage": "compose",
    }
    values.update(overrides)
    return StageContext(**values)


# --- command builders ------------------------------------------------------


def test_check_command_is_pinned_and_exact():
    assert hyperframes_renderer.check_command() == [
        "npx",
        "--yes",
        "hyperframes@0.7.63",
        "check",
    ]


def test_render_command_is_pinned_and_exact(tmp_path):
    output = tmp_path / "artifacts" / "video.mp4"
    assert hyperframes_renderer.render_command(output=output, quality="high") == [
        "npx",
        "--yes",
        "hyperframes@0.7.63",
        "render",
        "--quality",
        "high",
        "--output",
        str(output),
    ]


def test_hyperframes_env_strips_pythonpath_and_keeps_the_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHONPATH", "/poisoned/site-packages")
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("HYPERFRAMES_PYTHON", "/venv/bin/python")

    env = hyperframes_renderer.hyperframes_env()

    assert "PYTHONPATH" not in env
    assert env["HYPERFRAMES_CACHE_DIR"] == str(tmp_path / "cache")
    assert env["HYPERFRAMES_PYTHON"] == "/venv/bin/python"


# --- renderer registry -----------------------------------------------------


def test_registry_returns_the_hyperframes_renderer():
    module = renderers.get("hyperframes")

    assert hasattr(module, "available")
    assert hasattr(module, "render")
    ok, detail = module.available()
    assert ok is True, detail


def test_registry_refuses_unknown_renderers():
    with pytest.raises(ValueError) as error:
        renderers.get("imaginary")
    assert "imaginary" in str(error.value)


# --- compose stage ---------------------------------------------------------


def test_compose_stage_runs_check_in_the_project_dir(monkeypatch, tmp_path):
    episode = make_episode(tmp_path)
    calls: list[dict] = []

    def fake_compose(episode_dir, **_kwargs):
        project = Path(episode_dir) / "build" / "composition"
        project.mkdir(parents=True, exist_ok=True)
        (project / "index.html").write_text("<html></html>", encoding="utf-8")
        return SimpleNamespace(scene_count=2, duration_s=4.0, files=())

    def fake_check(project, *, timeout=300):
        calls.append({"project": Path(project), "timeout": timeout})
        return subprocess.CompletedProcess(["check"], 0, "check ok", "")

    monkeypatch.setattr(compose_stage, "compose_episode", fake_compose)
    monkeypatch.setattr(hyperframes_renderer, "check_project", fake_check)

    result = compose_stage.run(context(episode))

    assert result.artifact == "build/composition/index.html"
    assert result.metrics["errors"] == 0
    assert calls and calls[0]["project"] == episode / "build" / "composition"
    assert calls[0]["timeout"] == 300


def test_compose_stage_fails_closed_on_check_errors(monkeypatch, tmp_path):
    episode = make_episode(tmp_path)

    def fake_compose(episode_dir, **_kwargs):
        project = Path(episode_dir) / "build" / "composition"
        project.mkdir(parents=True, exist_ok=True)
        (project / "index.html").write_text("<html></html>", encoding="utf-8")
        return SimpleNamespace(scene_count=2, duration_s=4.0, files=())

    monkeypatch.setattr(compose_stage, "compose_episode", fake_compose)
    monkeypatch.setattr(
        hyperframes_renderer,
        "check_project",
        lambda project, *, timeout=300: subprocess.CompletedProcess(
            ["check"], 1, "", "TEXT_OVERLAP scene-01 cue 2"
        ),
    )

    with pytest.raises(StageError) as error:
        compose_stage.run(context(episode))
    assert "TEXT_OVERLAP" in str(error.value)


def test_compose_stage_skips_for_other_renderers(tmp_path):
    episode = make_episode(tmp_path)
    result = compose_stage.run(context(episode, renderer="ffmpeg"))

    assert result.skipped
    assert "ffmpeg" in result.skipped.lower()


# --- render stage ----------------------------------------------------------


class FakeRenderer:
    name = "fake"

    def __init__(self, path: Path):
        self.path = path

    def available(self):
        return True, "fake renderer"

    def render(self, ctx: RenderContext) -> RenderResult:
        ctx.out_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "color=c=0x203040:s=320x240:r=30:d=2",
                "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:duration=2",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-shortest", str(ctx.out_path),
            ],
            check=True,
        )
        return RenderResult(video=ctx.out_path, engine=self.name, details={"fake": True})


def test_render_stage_muxes_a_renderer_output(monkeypatch, tmp_path):
    episode = make_episode(tmp_path)
    fake = FakeRenderer(episode / "artifacts" / "video.mp4")
    monkeypatch.setattr(renderers, "get", lambda name: fake)

    result = render_stage.run(context(episode, renderer="fake", stage="render"))

    final = episode / "artifacts" / "final.mp4"
    assert final.is_file() and final.stat().st_size > 0
    assert (episode / "artifacts" / "narration-mastered.wav").is_file()
    assert (episode / "build" / "narration-raw.wav").is_file()
    assert result.artifact == "artifacts/final.mp4"
    assert result.metrics["width"] == 320
    assert result.metrics["height"] == 240
    assert result.metrics["fps"] == pytest.approx(30.0, abs=0.01)
    assert result.metrics["duration_s"] > 0
    assert result.metrics["bytes"] > 0


def test_render_stage_fails_when_the_renderer_is_unavailable(monkeypatch, tmp_path):
    episode = make_episode(tmp_path)
    fake = FakeRenderer(episode / "artifacts" / "video.mp4")
    monkeypatch.setattr(fake, "available", lambda: (False, "no chromium"))
    monkeypatch.setattr(renderers, "get", lambda name: fake)

    with pytest.raises(StageError) as error:
        render_stage.run(context(episode, renderer="fake", stage="render"))
    assert "no chromium" in str(error.value)
