"""TDD suite for the FFmpeg 'field notes' content-factory renderer.

Contract under test (all pure helpers unless stated):

    load_episode(ctx)              -> (scenes, timings, captions)
    ffmpeg_binary()                -> str            (PATH or libass-capable override)
    ffmpeg_available()             -> (bool, detail)
    ffmpeg_has_captions(binary)    -> bool
    build_help(binary)             -> str
    FONT_CANDIDATES / load_font()  -> serif / monospace / sans faces
    FIELD_NOTES theme              -> paper #E8E1D3, ink #1B4D3E, accent #C2410C
    wrap_text(text, font, max_width) -> list[str]   (never breaks a word)
    terminal_line_times(scene, start_frame, duration_frames, fps) -> list[int]
    chart_points(points, width, height, padding) -> list[(x, y)]
    ass_timestamp(seconds) / ass_escape(text) -> valid ASS tokens
    write_ass(captions, path, fps) -> Path  (valid style, <=2 lines per cue)
    camera_at(scene_index, frame_in_scene, duration_frames) -> Camera
    camera_crop(camera, ...)       -> (box, output_size) clamped in bounds
    frame_plan(scenes, timings, captions) -> FramePlan
    FramePlan.playhead(frame)      -> (scene_index, frame_in_scene)
    build_ffmpeg_command(...)      -> list[str]
    RENDERER / render(ctx)         -> RenderResult / RenderError on unsupported component
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

FFMPEG = Path("/Users/vareshpatel/.hermes/tools/ffmpeg-9.0.1-darwin-arm64/ffmpeg")
SMOKE_FIXTURE = REPO_ROOT / "episodes" / "_renderer-smoke"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def load_module():
    """Import the renderer from its file so tests do not need renderers/__init__."""
    path = SRC / "contentfactory" / "renderers" / "ffmpeg.py"
    if not path.is_file():
        pytest.fail(f"renderer module missing: {path}")
    name = "cf_renderer_ffmpeg"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ff():
    return load_module()


def text_factory(scenes: list[dict], fps: int = 30):
    timings = {"schema": 1, "fps": fps, "total_frames": 0, "scenes": []}
    start = 0
    for scene in scenes:
        frames = scene.pop("_frames")
        timings["scenes"].append(
            {"scene_id": scene["id"], "start_frame": start, "duration_frames": frames}
        )
        start += frames
    timings["total_frames"] = start
    return timings


def make_captions(cues, fps=30):
    return {
        "schema": 1,
        "fps": fps,
        "scenes": [
            {
                "scene_id": "s1",
                "cues": [
                    {
                        "cue_id": f"s1-{i:03d}",
                        "start_s": c[0],
                        "end_s": c[1],
                        "text": c[2],
                        "lines": [c[2]],
                    }
                    for i, c in enumerate(cues)
                ],
            }
        ],
    }


# ---------------------------------------------------------------------------
# module surface / theme
# ---------------------------------------------------------------------------

def test_module_surface(ff):
    assert ff.RENDERER.name == "ffmpeg"
    assert ff.FIELD_NOTES.paper == (0xE8, 0xE1, 0xD3)
    assert ff.FIELD_NOTES.ink == (0x1B, 0x4D, 0x3E)
    assert ff.FIELD_NOTES.accent == (0xC2, 0x41, 0x0C)
    assert ff.FIELD_NOTES.safe_margin == 72
    assert ff.FIELD_NOTES.caption_band == 320
    assert ff.FIELD_NOTES.width == 1080 and ff.FIELD_NOTES.height == 1920
    assert ff.FIELD_NOTES.fps == 30


def test_supported_components_exact(ff):
    assert set(ff.SUPPORTED_COMPONENTS) == {"KineticText", "TerminalPanel", "MetricLineChart"}


def test_fonts_load(ff):
    serif = ff.load_font(64, "serif")
    mono = ff.load_font(32, "mono")
    sans = ff.load_font(32, "sans")
    assert serif.getlength("Retries are not progress.") > 200
    assert mono.getlength("POST /v1/chat 429") > 100
    assert sans.getlength("illustrative data") > 100


# ---------------------------------------------------------------------------
# text wrapping
# ---------------------------------------------------------------------------

def test_wrap_text_never_breaks_words(ff):
    font = ff.load_font(52, "serif")
    text = "Sixteen dollars, for a job that ended eight hours earlier."
    lines = ff.wrap_text(text, font, 820)
    assert len(lines) >= 2
    assert " ".join(lines) == text
    truth = text.split()
    seen = []
    for line in lines:
        seen.extend(line.split())
        assert font.getlength(line) <= 820
    assert seen == truth


def test_wrap_text_stays_inside_1080_safe_area(ff):
    font = ff.load_font(48, "serif")
    text = (
        "Cap retries at three. Give every job a dollar ceiling. When either "
        "limit trips, stop and hand it to a human."
    )
    lines = ff.wrap_text(text, font, 936)
    assert lines
    for line in lines:
        assert font.getlength(line) <= 936


def test_wrap_text_splits_giant_unbreakable_token(ff):
    font = ff.load_font(40, "mono")
    token = "x" * 400
    lines = ff.wrap_text(token, font, 500)
    assert len(lines) > 1
    assert "".join(lines) == token


# ---------------------------------------------------------------------------
# terminal line timing
# ---------------------------------------------------------------------------

def test_terminal_line_times_with_inline_timestamps(ff):
    scene = {
        "props": {
            "lines": [
                {"time": "09:00:01", "kind": "fail", "text": "a"},
                {"time": "09:00:09", "kind": "fail", "text": "b"},
                {"time": "09:00:32", "kind": "fail", "text": "c"},
                {"time": "09:01:41", "kind": "fail", "text": "d"},
            ]
        }
    }
    fps = 30
    frames = ff.terminal_line_times(scene, start_frame=0, duration_frames=180, fps=fps)
    assert frames[0] == 0
    assert frames == sorted(frames)
    assert all(0 <= f < 180 for f in frames)
    # 661 s after the first stamp out of 99 s total is beyond the scene: clamped before end.
    assert frames[-1] < 180
    # Strictly increasing so two lines never pop on the same frame.
    assert len(set(frames)) == len(frames)


def test_terminal_line_times_evenly_staged(ff):
    scene = {"props": {"lines": [{"text": str(i)} for i in range(5)]}}
    frames = ff.terminal_line_times(scene, start_frame=100, duration_frames=200, fps=30)
    assert len(frames) == 5
    assert frames == sorted(frames)
    assert len(set(frames)) == 5
    assert frames[0] >= 100 and frames[-1] < 300


def test_terminal_line_times_empty(ff):
    assert ff.terminal_line_times({"props": {}}, 0, 90, 30) == []


# ---------------------------------------------------------------------------
# chart mapping
# ---------------------------------------------------------------------------

def test_chart_points_corners(ff):
    pts = ff.chart_points([0, 5, 10], width=800, height=400, padding=40)
    assert len(pts) == 3
    assert pts[0] == (40, 360)          # min value sits on the baseline
    assert pts[-1] == (800 - 40, 40)    # max value sits at the top line
    assert pts[1][0] == pytest.approx(400)
    assert pts[1][1] == pytest.approx(200)


def test_chart_points_flat_series(ff):
    pts = ff.chart_points([0, 0, 0], width=800, height=400, padding=40)
    ys = {p[1] for p in pts}
    assert len(ys) == 1
    assert all(40 <= y <= 360 for _, y in pts)


def test_chart_points_negative_values(ff):
    pts = ff.chart_points([-10, 0, 10], width=800, height=400, padding=40)
    assert pts[0][1] == 360
    assert pts[2][1] == 40
    assert pts[1][1] == pytest.approx(200)


# ---------------------------------------------------------------------------
# ASS captions
# ---------------------------------------------------------------------------

def test_ass_timestamp_format(ff):
    assert ff.ass_timestamp(0) == "0:00:00.00"
    assert ff.ass_timestamp(1.7) == "0:00:01.70"
    assert ff.ass_timestamp(61.5) == "0:01:01.50"
    assert ff.ass_timestamp(3661.234) == "1:01:01.23"
    assert re.fullmatch(r"\d+:\d{2}:\d{2}\.\d{2}", ff.ass_timestamp(3725.999))


def test_ass_escape(ff):
    assert ff.ass_escape("plain text") == "plain text"
    assert ff.ass_escape("100{retries}") == "100\\{retries\\}"
    assert ff.ass_escape("back\\slash") == "back\\\\slash"
    assert "\\N" in ff.ass_escape("line one\nline two")
    assert "\n" not in ff.ass_escape("line one\nline two")
    assert ff.ass_escape("a{b}c") == "a\\{b\\}c"


def test_write_ass_structure(ff, tmp_path):
    captions = make_captions(
        [
            (0.0, 1.2, "You asked for one log check."),
            (1.2, 2.5, "Sixteen dollars, for a job that ended eight hours earlier."),
            (2.5, 3.6, "Retries are not progress. {No.}"),
            (3.6, 4.0, "Your budget can."),
        ]
    )
    path = ff.write_ass(captions, tmp_path / "captions.ass", fps=30, style={"font": "Helvetica Neue", "size": 52})
    assert path.is_file()
    body = path.read_text(encoding="utf-8")

    assert "PlayResX: 1080" in body
    assert "PlayResY: 1920" in body
    assert ",140,1\n" in body              # MarginV=140 in the style record
    assert "\\MarginV140" in body          # event override
    assert ",52," in body                  # font size in the style record
    assert "Style: FieldNotes" in body
    assert "\\{No.\\}" in body
    assert body.count("Dialogue:") == 4
    assert "0:00:00.00" in body and "0:00:01.20" in body
    assert body.count("Dialogue:") == len(re.findall(r"^Dialogue:", body, flags=re.MULTILINE))
    # Bottom-centre alignment declared in the style (19th of the 22 fields
    # after the style name).
    style = next(l for l in body.splitlines() if l.startswith("Style: FieldNotes,"))
    fields = style.split("Style: FieldNotes,")[1].split(",")
    assert fields[17].strip() == "2"   # Alignment is the 18th field after the name


def test_write_ass_limits_to_two_lines(ff, tmp_path):
    long_text = " ".join(["word"] * 60)
    captions = make_captions([(0.0, 3.0, long_text)])
    path = ff.write_ass(captions, tmp_path / "long.ass", fps=30)
    events = [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue:")]
    assert len(events) == 1
    text = events[0].split(",", 9)[9]
    assert text.count("\\N") <= 1, text
    for line in text.split("\\N"):
        assert len(line) >= 1


def test_write_ass_timestamps_monotonic_and_ordered(ff, tmp_path):
    captions = make_captions(
        [
            (0.0, 0.5, "one"),
            (0.5, 1.0, "two"),
            (1.0, 60.0, "three"),
        ]
    )
    path = ff.write_ass(captions, tmp_path / "mono.ass", fps=30)
    events = [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue:")]
    pattern = re.compile(r"Dialogue: 0,(\d+:\d{2}:\d{2}\.\d{2}),(\d+:\d{2}:\d{2}\.\d{2}),")
    prev_end = -1.0
    for line in events:
        match = pattern.match(line)
        assert match, line
        start = _ts(match.group(1))
        end = _ts(match.group(2))
        assert end > start
        assert start >= prev_end - 1e-9
        prev_end = end


def _ts(value: str) -> float:
    h, m, rest = value.split(":")
    s, cs = rest.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------

def test_camera_zoom_range_and_determinism(ff):
    start = ff.camera_at(0, 0, 180)
    mid = ff.camera_at(0, 90, 180)
    end = ff.camera_at(1, 179, 180)
    assert start.zoom == pytest.approx(1.0, abs=1e-6)
    assert 1.0 <= mid.zoom <= 1.040001
    assert end.zoom <= 1.040001
    assert ff.camera_at(2, 50, 200) == ff.camera_at(2, 50, 200)


def test_camera_crop_in_bounds_and_shrinks(ff):
    width, height = 1080, 1920
    full_box, out = ff.camera_crop(ff.camera_at(0, 0, 120), width, height)
    zoom_box, _ = ff.camera_crop(ff.camera_at(0, 119, 120), width, height)
    assert out == (width, height)
    assert full_box == (0, 0, width, height)
    x0, y0, x1, y1 = zoom_box
    assert 0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height
    assert (x1 - x0) < width
    assert (y1 - y0) < height
    assert (x1 - x0) / (y1 - y0) == pytest.approx(width / height, rel=1e-3)


def test_camera_moves_within_scene(ff):
    a = ff.camera_at(0, 10, 300)
    b = ff.camera_at(0, 150, 300)
    assert (a.zoom, a.pan_x, a.pan_y) != (b.zoom, b.pan_x, b.pan_y)


# ---------------------------------------------------------------------------
# frame plan
# ---------------------------------------------------------------------------

def test_frame_plan_maps_frames(ff):
    scenes = [
        {"id": "a", "_frames": 30},
        {"id": "b", "_frames": 60},
        {"id": "c", "_frames": 30},
    ]
    timings = text_factory(scenes)
    plan = ff.frame_plan(scenes, timings, make_captions([(0.0, 4.0, "x")]))
    assert plan.total_frames == 120
    assert [s.duration_frames for s in plan.scenes] == [30, 60, 30]
    assert plan.playhead(0)[0] == 0
    assert plan.playhead(29)[0] == 0
    assert plan.playhead(30)[0] == 1
    assert plan.playhead(89)[0] == 1
    assert plan.playhead(120 - 1)[0] == 2
    with pytest.raises(ValueError):
        plan.playhead(120)


def test_frame_plan_uses_real_timings(ff):
    scenes = [{"id": "s1"}, {"id": "s2"}]
    timings = {
        "fps": 30,
        "total_frames": 100,
        "scenes": [
            {"scene_id": "s1", "start_frame": 0, "duration_frames": 40},
            {"scene_id": "s2", "start_frame": 40, "duration_frames": 60},
        ],
    }
    plan = ff.frame_plan(scenes, timings, make_captions([]))
    assert plan.total_frames == 100
    assert plan.playhead(41) == (1, 1)


def test_frame_plan_rejects_empty(ff):
    with pytest.raises(ValueError):
        ff.frame_plan([], {"fps": 30, "total_frames": 0, "scenes": []}, make_captions([]))


# ---------------------------------------------------------------------------
# command builder
# ---------------------------------------------------------------------------

def test_build_command_core(ff):
    cmd = ff.build_ffmpeg_command(
        binary="/opt/homebrew/bin/ffmpeg",
        ass_path=Path("/tmp/ep build/captions.ass"),
        out_path=Path("/tmp/out.mp4"),
        width=1080,
        height=1920,
        fps=30,
        frames=120,
        crf=18,
    )
    joined = " ".join(cmd)
    assert cmd[0] == "/opt/homebrew/bin/ffmpeg"
    assert "-f" in cmd and cmd[cmd.index("-f") + 1] == "rawvideo"
    assert "1080x1920" in cmd
    assert "-framerate" in cmd and cmd[cmd.index("-framerate") + 1] == "30"
    assert "libx264" in cmd and "yuv420p" in cmd
    assert "-crf" in cmd and cmd[cmd.index("-crf") + 1] == "18"
    assert "subtitles=" in joined
    assert "anullsrc" in joined
    assert "-shortest" in cmd
    assert str(Path("/tmp/out.mp4")) in cmd
    # duration guard equals frames / fps
    assert "-t" in cmd and float(cmd[cmd.index("-t") + 1]) == pytest.approx(4.0)


def test_build_command_escapes_ass_path(ff):
    cmd = ff.build_ffmpeg_command(
        binary="ffmpeg",
        ass_path=Path("/tmp/ep build: one/captions's.ass"),
        out_path=Path("/tmp/out.mp4"),
        width=1080,
        height=1920,
        fps=30,
        frames=30,
        crf=18,
    )
    vf = cmd[cmd.index("-vf") + 1]
    assert vf.startswith("subtitles=")
    assert "\\:" in vf and "\\'" in vf
    # The suffix itself is naturally still ".ass"; what matters is that the
    # path is escaped, not that the extension changed.
    assert "\\:\\ one" in vf and "\\'s.ass" in vf


def test_build_command_silent_audio_optional(ff):
    base = dict(
        binary="ffmpeg",
        ass_path=Path("/tmp/c.ass"),
        out_path=Path("/tmp/out.mp4"),
        width=1080,
        height=1920,
        fps=30,
        frames=30,
        crf=18,
    )
    with_audio = " ".join(ff.build_ffmpeg_command(**base, silent_audio=True))
    without = " ".join(ff.build_ffmpeg_command(**base, silent_audio=False))
    assert "anullsrc" in with_audio
    assert "anullsrc" not in without
    assert "-an" in without


# ---------------------------------------------------------------------------
# renderer behaviour
# ---------------------------------------------------------------------------

def test_available_reports_binary(ff):
    ok, detail = ff.ffmpeg_available("/opt/homebrew/bin/ffmpeg")
    assert isinstance(ok, bool)
    assert isinstance(detail, str)


def test_load_episode_rejects_unknown_component(ff, tmp_path):
    scenes = {"scenes": [{"id": "s1", "component": "FlowDiagram", "props": {}}]}
    ctx = _ctx(tmp_path, scenes, {"fps": 30, "total_frames": 30, "scenes": [{"scene_id": "s1", "start_frame": 0, "duration_frames": 30}]}, {"scenes": []})
    with pytest.raises(ff.RenderError) as err:
        ff.load_episode(ctx)
    assert "FlowDiagram" in str(err.value)


def test_load_episode_result_shape(ff, tmp_path):
    scenes, timings, captions = ff.load_episode(_ctx(tmp_path, *_fixture_docs()))
    assert scenes["scenes"][0]["id"] == "s1"
    assert timings["total_frames"] == 90
    assert captions["scenes"][0]["cues"][0]["text"] == "Hello."


def test_load_episode_missing_files(ff, tmp_path):
    scenes = {"scenes": [{"id": "s1", "component": "KineticText", "props": {"lines": ["x"]}}]}
    timings = {"fps": 30, "total_frames": 30, "scenes": [{"scene_id": "s1", "start_frame": 0, "duration_frames": 30}]}
    ctx = _ctx(tmp_path, scenes, timings, {"scenes": []})
    (tmp_path / "episode" / "build" / "captions.json").unlink()
    with pytest.raises(ff.RenderError) as err:
        ff.load_episode(ctx)
    assert "captions.json" in str(err.value)


# ---------------------------------------------------------------------------
# real render (short integration test)
# ---------------------------------------------------------------------------

def _fixture_docs():
    scenes = {
        "schema": 1,
        "fps": 30,
        "scenes": [
            {"id": "s1", "component": "KineticText", "props": {"lines": ["Retries are not progress."]}},
        ],
    }
    timings = {
        "schema": 1,
        "fps": 30,
        "sample_rate": 48000,
        "total_frames": 90,
        "scenes": [
            {"scene_id": "s1", "start_frame": 0, "duration_frames": 90},
        ],
    }
    captions = {
        "schema": 1,
        "fps": 30,
        "scenes": [
            {
                "scene_id": "s1",
                "cues": [
                    {"cue_id": "s1-000", "start_s": 0.0, "end_s": 1.5, "text": "Hello."},
                    {"cue_id": "s1-001", "start_s": 1.5, "end_s": 3.0, "text": "The budget can tell."},
                ],
            }
        ],
    }
    return scenes, timings, captions


def _ctx(tmp_path, scenes, timings, captions):
    from contentfactory.contracts import RenderContext

    episode = tmp_path / "episode"
    (episode / "build").mkdir(parents=True, exist_ok=True)
    (episode / "scenes.json").write_text(json.dumps(scenes), encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    return RenderContext(
        episode_dir=episode,
        scenes=scenes,
        timings=timings,
        captions=captions,
        out_path=episode / "artifacts" / "video.mp4",
        quality="medium",
        channel={"slug": "test"},
        log=lambda msg: None,
    )


def ffmpeg_ok() -> bool:
    import subprocess

    binary = FFMPEG if FFMPEG.is_file() else shutil.which("ffmpeg")
    if not binary:
        return False
    try:
        out = subprocess.run([str(binary), "-filters"], capture_output=True, text=True, timeout=20)
    except OSError:
        return False
    return " subtitles " in out.stdout


@pytest.mark.skipif(not ffmpeg_ok(), reason="no libass-capable ffmpeg on this host")
def test_render_integration_produces_video(ff, tmp_path):
    ctx = _ctx(tmp_path, *_fixture_docs())
    result = ff.render(ctx)
    assert result.engine == "ffmpeg"
    assert result.video.is_file() and result.video.stat().st_size > 10_000
    assert result.details["frames"] == 90
    assert result.details["scenes"] == 1
    assert result.details["encoder"].startswith("libx264")

