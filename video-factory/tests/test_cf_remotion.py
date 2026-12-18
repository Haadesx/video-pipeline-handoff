"""Contract tests for the Remotion renderer (written before the project exists).

Red run: ``contentfactory.renderers.remotion`` does not exist, so every test
fails at import. Green run: the module and ``remotion/`` project satisfy the
props/command/render contract.
"""

from __future__ import annotations

import importlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
REMOTION_DIR = REPO / "remotion"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def renderer_module():
    """Import lazily so the red run fails at test time, not collection time."""
    return importlib.import_module("contentfactory.renderers.remotion")


def make_ctx(tmp_path: Path):
    scenes = {
        "schema": 1,
        "episode": "remotion-contract",
        "aspect": "9:16",
        "fps": 30,
        "scenes": [
            {
                "id": "scene-01",
                "component": "KineticText",
                "narration": "scenes/scene-01.txt",
                "props": {
                    "lines": ["Bounded. Visible. Cheap."],
                    "kicker": "retry loops",
                },
            },
            {
                "id": "scene-02",
                "component": "MetricChart",
                "narration": "scenes/scene-02.txt",
                "props": {
                    "title": "spend vs completed work",
                    "x_label": "attempts",
                    "series": [
                        {"name": "spend ($)", "color_key": "danger", "points": [0, 1, 2, 4, 8, 16]},
                        {"name": "completed", "color_key": "muted", "points": [0, 0, 0, 0, 0, 0]},
                    ],
                    "note": "illustrative data, not a measured run",
                },
                "extras": [
                    {"component": "KineticText", "props": {"lines": ["Cap the loop."]}}
                ],
            },
        ],
    }
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": 30,
        "total_frames": 90,
        "scenes": [
            {"scene_id": "scene-01", "start_frame": 0, "duration_frames": 45},
            {"scene_id": "scene-02", "start_frame": 45, "duration_frames": 45},
        ],
    }
    captions = {
        "schema": 1,
        "fps": 30,
        "total_frames": 90,
        "scenes": [
            {
                "scene_id": "scene-01",
                "cues": [
                    {
                        "start_s": 0.0,
                        "end_s": 1.4,
                        "start_frame": 0,
                        "end_frame": 42,
                        "text": "a retry loop is a budget",
                        "lines": ["a retry loop is a budget"],
                    }
                ],
            },
            {
                "scene_id": "scene-02",
                "cues": [
                    {
                        "start_s": 1.5,
                        "end_s": 2.9,
                        "start_frame": 45,
                        "end_frame": 87,
                        "text": "spend climbs, work does not",
                        "lines": ["spend climbs,", "work does not"],
                    }
                ],
            },
        ],
    }
    return SimpleNamespace(
        episode_dir=tmp_path,
        scenes=scenes,
        timings=timings,
        captions=captions,
        out_path=tmp_path / "artifacts" / "video.mp4",
        quality="standard",
        channel={"slug": "demo", "style": {"accent": "#C2410C", "kicker": "DEMO CHANNEL"}},
        log=lambda message: None,
    )


def fake_project(tmp_path: Path) -> Path:
    project = tmp_path / "remotion"
    (project / "src").mkdir(parents=True)
    (project / "package.json").write_text('{"name": "fake"}', encoding="utf-8")
    (project / "src" / "index.ts").write_text("// fake entry\n", encoding="utf-8")
    return project


def test_module_exposes_named_renderer():
    module = renderer_module()
    assert module.renderer.name == "remotion"
    assert callable(module.renderer.available)
    assert callable(module.renderer.render)


def test_props_builder_copies_scenes_timings_captions_and_style(tmp_path):
    module = renderer_module()
    ctx = make_ctx(tmp_path)

    props = module.build_props(ctx)

    assert set(props) == {"scenes", "timings", "captions", "style"}
    assert [scene["id"] for scene in props["scenes"]["scenes"]] == ["scene-01", "scene-02"]
    assert props["timings"]["total_frames"] == 90
    assert props["timings"]["scenes"][1]["start_frame"] == 45
    assert props["captions"]["scenes"][0]["cues"][0]["text"] == "a retry loop is a budget"
    assert props["style"]["paper"] == "#F4EFE6"
    assert props["style"]["accent"] == "#C2410C"
    assert props["style"]["kicker"] == "DEMO CHANNEL"

    # The renderer must snapshot the documents: a later pipeline mutation of
    # ctx.scenes cannot change a props file that is already being rendered.
    props["scenes"]["scenes"][0]["props"]["lines"].append("mutated")
    assert ctx.scenes["scenes"][0]["props"]["lines"] == ["Bounded. Visible. Cheap."]


def test_command_targets_entry_composition_and_vertical_frame_range(tmp_path):
    module = renderer_module()
    props_path = tmp_path / "props.json"
    out_path = tmp_path / "out" / "episode.mp4"

    cmd = module.build_command(
        project_dir=REMOTION_DIR,
        props_path=props_path,
        out_path=out_path,
        total_frames=90,
        chrome=None,
    )

    assert cmd[:3] == ["npx", "remotion", "render"]
    assert cmd[3] == "src/index.ts"
    assert cmd[4] == "Episode"
    assert cmd[5] == str(out_path)
    assert f"--props={props_path}" in cmd
    assert "--width=1080" in cmd
    assert "--height=1920" in cmd
    assert "--fps=30" in cmd
    assert "--frames=0-89" in cmd
    assert "--codec=h264" in cmd
    assert "--crf=16" in cmd
    assert "--pixel-format=yuv420p" in cmd
    assert "--color-space=bt709" in cmd
    assert not any(arg.startswith("--browser-executable") for arg in cmd)


def test_missing_chrome_omits_browser_executable_flag(tmp_path, monkeypatch):
    module = renderer_module()
    monkeypatch.setattr(module, "chrome_executable", lambda: None)
    cmd = module.build_command(
        project_dir=REMOTION_DIR,
        props_path=tmp_path / "props.json",
        out_path=tmp_path / "out.mp4",
        total_frames=30,
        chrome=module.chrome_executable(),
    )
    assert not any(arg.startswith("--browser-executable") for arg in cmd)


def test_detected_chrome_is_passed_as_browser_executable(tmp_path, monkeypatch):
    module = renderer_module()
    monkeypatch.setattr(module, "chrome_executable", lambda: CHROME)
    cmd = module.build_command(
        project_dir=REMOTION_DIR,
        props_path=tmp_path / "props.json",
        out_path=tmp_path / "out.mp4",
        total_frames=30,
        chrome=module.chrome_executable(),
    )
    assert f"--browser-executable={CHROME}" in cmd


def test_available_reports_missing_project_without_raising(tmp_path, monkeypatch):
    module = renderer_module()
    monkeypatch.setattr(module, "PROJECT_DIR", tmp_path / "absent")
    ok, detail = module.renderer.available()
    assert ok is False
    assert isinstance(detail, str) and detail


def test_render_writes_props_runs_remotion_and_returns_render_result(tmp_path, monkeypatch):
    module = renderer_module()
    project = fake_project(tmp_path)
    monkeypatch.setattr(module, "PROJECT_DIR", project)
    monkeypatch.setattr(module, "chrome_executable", lambda: None)
    monkeypatch.setattr(module.renderer, "available", lambda: (True, "fake"))

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        out = Path(cmd[5])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"fake-mp4")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    ctx = make_ctx(tmp_path)

    result = module.renderer.render(ctx)

    assert isinstance(result, module.RenderResult)
    assert result.engine == "remotion"
    assert result.video == ctx.out_path
    assert result.video.is_file()

    props_path = project / "props.json"
    props = json.loads(props_path.read_text(encoding="utf-8"))
    assert props["timings"]["total_frames"] == 90

    cmd, kwargs = calls[0]
    assert kwargs["timeout"] == 1800
    assert Path(kwargs["cwd"]) == project
    assert f"--props={props_path}" in cmd
    assert "--frames=0-89" in cmd
    assert not any(arg.startswith("--browser-executable") for arg in cmd)


def test_render_error_names_the_command_and_output_tail(tmp_path, monkeypatch):
    module = renderer_module()
    project = fake_project(tmp_path)
    monkeypatch.setattr(module, "PROJECT_DIR", project)
    monkeypatch.setattr(module, "chrome_executable", lambda: None)
    monkeypatch.setattr(module.renderer, "available", lambda: (True, "fake"))

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 1, stdout="", stderr="Error: could not open browser\n  at render.ts:42\n"
        )

    monkeypatch.setattr(module.subprocess, "run", fake_run)

    with pytest.raises(module.RenderError) as excinfo:
        module.renderer.render(make_ctx(tmp_path))

    message = str(excinfo.value)
    assert "npx remotion render" in message
    assert "could not open browser" in message


def test_render_rejects_timings_without_frames(tmp_path, monkeypatch):
    module = renderer_module()
    project = fake_project(tmp_path)
    monkeypatch.setattr(module, "PROJECT_DIR", project)
    monkeypatch.setattr(module.renderer, "available", lambda: (True, "fake"))
    ctx = make_ctx(tmp_path)
    ctx.timings = dict(ctx.timings, total_frames=0)

    with pytest.raises(module.RenderError):
        module.renderer.render(ctx)


@pytest.mark.skipif(
    not (REMOTION_DIR / "node_modules").is_dir(),
    reason="remotion dependencies are not installed (run npm install in remotion/)",
)
def test_local_project_is_usable_when_dependencies_are_installed():
    module = renderer_module()
    ok, detail = module.renderer.available()
    assert ok is True, detail
    assert (REMOTION_DIR / "node_modules" / "remotion").is_dir()
    assert (REMOTION_DIR / "node_modules" / "@remotion" / "cli").is_dir()
