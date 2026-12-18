"""MotionScene — the HyperFrames-only action scene, end to end.

The contract is intentionally small: a grid, persistent subjects, an optional
cursor, and an ordered list of changes. The representative case is a row of
tiles scanned left to right where the highlighted trail stops on the tile that
changed.

These tests exercise the real pipeline: the published schema, the typed
validator, the renderer and the composed timeline. They were written before the
implementation; the RED run is reports/tdd/cloud-motion-red.txt.
"""

from __future__ import annotations

import copy
import html as html_lib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contentfactory.contracts import StageContext, StageError  # noqa: E402
from contentfactory.stages import storyboard  # noqa: E402
from videofactory.render import compose  # noqa: E402
from videofactory.render import motion_scene  # noqa: E402
from videofactory.render import spec as scenes  # noqa: E402
from render_fixtures import (  # noqa: E402
    captions_document,
    spec_document,
    timings_document,
)

TIMELINE_TIME = re.compile(r",\s*([0-9]+(?:\.[0-9]+)?)\);")


# --- fixtures -------------------------------------------------------------


def motion_props() -> dict:
    """Rows of tiles, a cursor, and a changed tile where the trail stops."""
    return {
        "title": "Token check",
        "grid": {"rows": 2, "cols": 4},
        "subjects": [
            {"id": "t1", "label": "GET", "glyph": "tile", "row": 0, "col": 0, "tone": "idle"},
            {"id": "t2", "label": "GET", "glyph": "tile", "row": 0, "col": 1, "tone": "idle"},
            {"id": "t3", "label": "GET", "glyph": "tile", "row": 0, "col": 2, "tone": "idle"},
            {"id": "t4", "label": "GOT", "glyph": "tile", "row": 0, "col": 3, "tone": "idle"},
        ],
        "cursor": {"label": "scan", "row": 0, "col": 0},
        "steps": [
            {"kind": "cursor", "to": "t1", "at": 0.2},
            {"kind": "cursor", "to": "t2", "at": 0.5},
            {"kind": "cursor", "to": "t3", "at": 0.8},
            {"kind": "cursor", "to": "t4", "at": 1.1, "tone": "danger"},
        ],
    }


def lane_props() -> dict:
    """Packets crossing to a shared lane — the second authored shape."""
    return {
        "title": "Shared lane",
        "grid": {"rows": 2, "cols": 4},
        "subjects": [
            {"id": "p1", "label": "packet", "glyph": "packet", "row": 0, "col": 0, "tone": "idle"},
            {"id": "p2", "label": "packet", "glyph": "packet", "row": 0, "col": 2, "tone": "idle"},
            {"id": "p3", "label": "packet", "glyph": "packet", "row": 0, "col": 3, "tone": "idle"},
        ],
        "steps": [
            {"kind": "move", "subject": "p1", "to_cell": [1, 0], "at": 0.3},
            {"kind": "move", "subject": "p2", "to_cell": [1, 1], "at": 0.7},
            {"kind": "move", "subject": "p3", "to_cell": [1, 2], "at": 1.1, "tone": "success"},
        ],
    }


def motion_document() -> dict:
    document = copy.deepcopy(spec_document())
    document["scenes"][1] = {
        "id": "scene-02",
        "component": "MotionScene",
        "narration": "narration/scene-02.txt",
        "props": motion_props(),
    }
    return document


def validate_motion(props: dict) -> dict:
    document = motion_document()
    document["scenes"][1]["props"] = props
    return scenes.validate_scene_spec(document)


def mutated(mutate) -> dict:
    document = copy.deepcopy(motion_document())
    mutate(document["scenes"][1]["props"])
    return document


# --- schema validation: positive -----------------------------------------


def test_motion_scene_is_a_known_scene_component():
    document = scenes.validate_scene_spec(motion_document())
    assert document["scenes"][1]["component"] == "MotionScene"
    assert "MotionScene" in scenes.KNOWN_COMPONENTS
    assert scenes.COMPONENTS == (
        "TerminalPanel",
        "MetricLineChart",
        "FlowDiagram",
        "KineticText",
    ), "the classic component registry must stay stable"


def test_representative_tile_scan_validates():
    document = validate_motion(motion_props())
    assert document["scenes"][1]["props"]["steps"][-1]["to"] == "t4"


def test_packet_lane_motion_validates():
    document = validate_motion(lane_props())
    assert document["scenes"][1]["props"]["grid"] == {"rows": 2, "cols": 4}


def test_schema_file_publishes_the_motion_props():
    schema = scenes.load_scene_schema()
    assert "motionSceneProps" in schema["$defs"]
    assert "MotionScene" in schema["$defs"]["componentId"]["enum"]
    assert set(schema["$defs"]["motionSceneProps"]["required"]) == set(
        scenes.MOTION_REQUIRED["MotionScene"]
    )


# --- schema validation: references and positions --------------------------


def test_unknown_cursor_target_is_rejected():
    document = mutated(lambda props: props["steps"][0].update(to="ghost"))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "ghost" in str(excinfo.value)
    assert "unknown subject" in str(excinfo.value)


def test_unknown_move_subject_is_rejected():
    def mutate(props):
        props["steps"][-1] = {
            "kind": "move",
            "subject": "ghost",
            "to_cell": [1, 1],
            "at": 1.1,
        }

    document = mutated(mutate)
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "ghost" in str(excinfo.value)


def test_subject_outside_the_grid_is_rejected():
    document = mutated(lambda props: props["subjects"][0].update(col=4))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "outside the 4-column grid" in str(excinfo.value) or "grid" in str(excinfo.value)


def test_two_subjects_may_not_share_a_cell():
    document = mutated(lambda props: props["subjects"][1].update(col=0))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "same cell" in str(excinfo.value)


def test_move_into_an_occupied_cell_is_rejected():
    props = motion_props()
    props["subjects"].append(
        {"id": "x1", "label": "hold", "glyph": "dot", "row": 1, "col": 0, "tone": "idle"}
    )
    props["steps"].append({"kind": "move", "subject": "x1", "to_cell": [0, 0], "at": 1.3})
    document = motion_document()
    document["scenes"][1]["props"] = props
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "occupied" in str(excinfo.value)


def test_cursor_step_without_a_cursor_is_rejected():
    document = mutated(lambda props: props.pop("cursor"))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "cursor" in str(excinfo.value)


def test_move_outside_the_grid_is_rejected():
    document = mutated(lambda props: props["steps"].append(
        {"kind": "move", "subject": "t1", "to_cell": [9, 0], "at": 1.2}
    ))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "outside" in str(excinfo.value)


# --- schema validation: steps and safety ----------------------------------


def test_steps_must_be_ordered_keyframes():
    document = mutated(lambda props: props["steps"][1].update(at=0.1))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "increasing" in str(excinfo.value)


def test_at_is_all_or_none_across_steps():
    document = mutated(lambda props: props["steps"][-1].pop("at"))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "all specify 'at' or all omit it" in str(excinfo.value)


def test_a_no_op_step_is_rejected():
    document = mutated(
        lambda props: props.update(
            steps=[{"kind": "cursor", "to": "t1", "tone": "idle", "at": 0.2}]
        )
    )
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "changes nothing" in str(excinfo.value)


def test_unknown_step_kind_is_rejected():
    document = mutated(lambda props: props["steps"][0].update(kind="teleport"))
    with pytest.raises(scenes.InvalidProp):
        scenes.validate_scene_spec(document)


def test_tone_step_requires_a_tone():
    document = mutated(lambda props: props["steps"].append(
        {"kind": "tone", "subject": "t1", "at": 1.2}
    ))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "tone" in str(excinfo.value)


def test_html_in_a_label_is_rejected():
    document = mutated(lambda props: props["subjects"][0].update(label="<script>"))
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "label" in str(excinfo.value)


def test_javascript_in_a_label_is_rejected():
    document = mutated(
        lambda props: props["subjects"][0].update(label="javascript:alert")
    )
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "unsafe" in str(excinfo.value)


def test_motion_scene_cannot_be_an_extra():
    document = copy.deepcopy(spec_document())
    document["scenes"][0]["extras"] = [
        {"component": "MotionScene", "props": motion_props()}
    ]
    with pytest.raises(scenes.InvalidProp) as excinfo:
        scenes.validate_scene_spec(document)
    assert "primary component" in str(excinfo.value)


# --- renderer -------------------------------------------------------------


def test_renderer_emits_markup_css_and_timeline():
    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=7.5, duration_s=2.0)
    rendered = motion_scene.render(motion_props(), ctx)
    assert rendered.component == "MotionScene"
    assert rendered.html.strip()
    assert rendered.css.strip()
    assert rendered.js.strip()
    assert "Token check" in rendered.html
    for label in ("GET", "GOT", "scan"):
        assert label in rendered.html
    assert 'data-component="MotionScene"' in rendered.html
    assert "vf-motion-board" in rendered.html
    assert "<svg" in rendered.html


def test_renderer_is_deterministic_and_offline():
    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=0.0, duration_s=2.0)
    first = motion_scene.render(motion_props(), ctx)
    second = motion_scene.render(motion_props(), ctx)
    assert first == second
    for banned in ("Date.now", "performance.now", "Math.random", "repeat: -1", "http://", "https://"):
        assert banned not in first.html
        assert banned not in first.js
    assert "<br" not in first.html


def test_timeline_uses_scene_relative_offsets_plus_the_scene_start():
    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=7.5, duration_s=2.0)
    rendered = motion_scene.render(motion_props(), ctx)
    times = [float(value) for value in TIMELINE_TIME.findall(rendered.js)]
    assert times
    assert min(times) >= 7.5
    for relative in (0.2, 0.5, 0.8, 1.1):
        assert pytest.approx(7.5 + relative) in times


def test_cursor_trail_stops_on_the_changed_tile():
    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=0.0, duration_s=2.0)
    rendered = motion_scene.render(motion_props(), ctx)
    moves = re.findall(
        r'tl\.to\("#[^"]*-cursor", \{ x: (-?[0-9.]+), y: (-?[0-9.]+)', rendered.js
    )
    assert len(moves) == 4
    # 4 columns on a 1920x1080 frame: 1726 px of content -> 431.5 px per column.
    assert moves == [("0", "0"), ("431.5", "0"), ("863", "0"), ("1294.5", "0")]
    assert "left:" not in rendered.js and "top:" not in rendered.js
    assert 'borderColor: "#FF6B6B"' in rendered.js


def test_packet_moves_land_on_the_shared_lane():
    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=0.0, duration_s=2.0)
    rendered = motion_scene.render(lane_props(), ctx)
    assert 'id="scene-02-0-subject-p1"' in rendered.html
    assert "left:" not in rendered.js and "top:" not in rendered.js
    assert "x: -431.5" in rendered.js
    assert "y: 324.2" in rendered.js


def test_cue_beats_schedule_steps_when_at_is_omitted():
    props = motion_props()
    for step in props["steps"]:
        step.pop("at")
    times = motion_scene.step_times(props, duration_s=2.0, beats=(0.2, 0.5, 0.8, 1.1))
    assert times == [0.2, 0.5, 0.8, 1.1]

    ctx = compose.comp.RenderContext(scene_id="scene-02", start_s=4.0, duration_s=2.0)
    rendered = motion_scene.render(props, ctx, beats=(0.2, 0.5, 0.8, 1.1))
    rendered_times = [float(value) for value in TIMELINE_TIME.findall(rendered.js)]
    for beat in (4.2, 4.5, 4.8, 5.1):
        assert pytest.approx(beat) in rendered_times


def test_a_step_past_the_scene_end_is_rejected_by_the_scheduler():
    props = motion_props()
    props["steps"][-1]["at"] = 1.9
    with pytest.raises(motion_scene.MotionSceneError):
        motion_scene.step_times(props, duration_s=2.0)


# --- compose --------------------------------------------------------------


def _compose_with_motion(tmp_path, props: dict) -> str:
    spec = motion_document()
    spec["scenes"][1]["props"] = props
    timings = timings_document(("scene-01", "scene-02", "scene-03"))
    captions = captions_document(timings)
    episode = tmp_path / "episodes" / spec["episode"]
    (episode / "build").mkdir(parents=True)
    (episode / "scenes.json").write_text(json.dumps(spec), encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    return compose.compose_episode(episode).index_html.read_text(encoding="utf-8")


def _write_single_motion_episode(tmp_path, props: dict):
    spec = {
        "schema": 1,
        "episode": "motion-seek",
        "aspect": "16:9",
        "fps": 30,
        "scenes": [
            {
                "id": "scene-01",
                "component": "MotionScene",
                "narration": "narration/scene-01.txt",
                "props": props,
            }
        ],
    }
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": 30,
        "total_frames": 90,
        "scenes": [
            {
                "scene_id": "scene-01",
                "script": "One spoken line.",
                "script_hash": "0" * 64,
                "audio_hash": "1" * 64,
                "audio_samples": 90 * 1600,
                "sample_rate": 48000,
                "start_frame": 0,
                "duration_frames": 90,
                "residual_samples": 0,
                "resampled_wav": "resampled/scene-01.wav",
            }
        ],
    }
    captions = {
        "schema": 1,
        "precision": "phrase",
        "fps": 30,
        "total_frames": 90,
        "max_cue_seconds": 12.0,
        "scenes": [{"scene_id": "scene-01", "coverage": 0.0, "cues": []}],
    }
    episode = tmp_path / "episodes" / spec["episode"]
    (episode / "build").mkdir(parents=True)
    (episode / "scenes.json").write_text(json.dumps(spec), encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    return compose.compose_episode(episode)


def _chrome_headless() -> Path | None:
    candidates = sorted(
        Path.home().glob(
            ".cache/hyperframes/chrome/chrome-headless-shell/*/"
            "chrome-headless-shell-mac-*/chrome-headless-shell"
        )
    )
    return candidates[-1] if candidates else None


def _seek_measurements(project, times: list[float], selectors: list[str]) -> list[dict]:
    """Load the real composition in chrome-headless-shell, seek GSAP, measure boxes."""
    chrome = _chrome_headless()
    assert chrome, "chrome-headless-shell (HyperFrames) is required for the seek test"
    probe = """
<script>
window.addEventListener('load', function () {
  var tl = window.__timelines.main;
  var out = [];
  var times = %s;
  var selectors = %s;
  times.forEach(function (t) {
    tl.seek(t);
    var board = document.querySelector('.vf-motion-board').getBoundingClientRect();
    var boxes = {};
    selectors.forEach(function (sel) {
      var el = document.querySelector(sel);
      var rect = el.getBoundingClientRect();
      var style = getComputedStyle(el);
      boxes[sel] = {cx: rect.x + rect.width / 2, cy: rect.y + rect.height / 2,
                    left: style.left, top: style.top, transform: style.transform};
    });
    out.push({t: t, board: {x: board.x, y: board.y, w: board.width, h: board.height},
              boxes: boxes});
  });
  document.documentElement.setAttribute('data-vf-seek', JSON.stringify(out));
});
</script>
""" % (json.dumps(times), json.dumps(selectors))
    html = project.index_html.read_text(encoding="utf-8").replace("</body>", probe + "</body>")
    probe_path = project.out_dir / "seek-probe.html"
    probe_path.write_text(html, encoding="utf-8")
    result = subprocess.run(
        [
            str(chrome),
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--allow-file-access-from-files",
            "--virtual-time-budget=4000",
            "--dump-dom",
            probe_path.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"chrome failed: {result.stderr[-800:]}"
    match = re.search(r'data-vf-seek="([^"]+)"', result.stdout)
    assert match, "the seek probe did not run; no data-vf-seek attribute in the DOM dump"
    return json.loads(html_lib.unescape(match.group(1)))


def _expected_centre(board: dict, rows: int, cols: int, row: int, col: int) -> tuple[float, float]:
    return (
        board["x"] + 1 + (col + 0.5) / cols * (board["w"] - 2),
        board["y"] + 1 + (row + 0.5) / rows * (board["h"] - 2),
    )


def seek_props() -> dict:
    return {
        "title": "Token check",
        "grid": {"rows": 3, "cols": 4},
        "subjects": [
            {"id": "t1", "label": "GET", "glyph": "tile", "row": 0, "col": 0, "tone": "idle"},
            {"id": "t2", "label": "GET", "glyph": "tile", "row": 0, "col": 1, "tone": "idle"},
            {"id": "t4", "label": "GOT", "glyph": "tile", "row": 0, "col": 3, "tone": "idle"},
            {"id": "p1", "label": "packet", "glyph": "packet", "row": 2, "col": 0, "tone": "idle"},
        ],
        "cursor": {"label": "scan", "row": 0, "col": 0},
        "steps": [
            {"kind": "cursor", "to": "t1", "at": 0.2},
            {"kind": "cursor", "to": "t2", "at": 0.5},
            {"kind": "cursor", "to": "t4", "at": 0.9, "tone": "danger"},
            {"kind": "move", "subject": "p1", "to_cell": [1, 2], "at": 1.3},
            {"kind": "move", "subject": "p1", "to_cell": [1, 3], "at": 2.0},
        ],
    }


def test_motion_seeks_with_transform_offsets_and_no_layout_motion(tmp_path):
    """HyperFrames rejects left/top tweens; seek must move x/y transforms, not layout."""
    project = _write_single_motion_episode(tmp_path, seek_props())
    measurements = _seek_measurements(
        project,
        [0.0, 0.9, 1.3, 1.95, 2.7],
        [".vf-motion-cursor", "#scene-01-0-subject-p1"],
    )
    initial, cursor_one, cursor_two, after_move_one, after_move_two = measurements
    cursor_sel = ".vf-motion-cursor"
    packet_sel = "#scene-01-0-subject-p1"

    for measurement, selector, cell in (
        (initial, cursor_sel, (0, 0)),
        (initial, packet_sel, (2, 0)),
    ):
        expected = _expected_centre(measurement["board"], 3, 4, *cell)
        got = measurement["boxes"][selector]
        assert got["cx"] == pytest.approx(expected[0], abs=1.5)
        assert got["cy"] == pytest.approx(expected[1], abs=1.5)

    for measurement, selector, cell in (
        (cursor_one, cursor_sel, (0, 1)),
        (cursor_two, cursor_sel, (0, 3)),
        (after_move_one, packet_sel, (1, 2)),
        (after_move_two, packet_sel, (1, 3)),
    ):
        expected = _expected_centre(measurement["board"], 3, 4, *cell)
        got = measurement["boxes"][selector]
        assert got["cx"] == pytest.approx(expected[0], abs=1.5)
        assert got["cy"] == pytest.approx(expected[1], abs=1.5)

    first_cursor = initial["boxes"][cursor_sel]
    moved_cursor = cursor_one["boxes"][cursor_sel]
    final_cursor = cursor_two["boxes"][cursor_sel]
    assert (moved_cursor["left"], moved_cursor["top"]) == (
        first_cursor["left"],
        first_cursor["top"],
    ), "the cursor's layout position must not animate (gsap_non_transform_motion)"
    assert moved_cursor["transform"] != first_cursor["transform"], "the first cursor move must be a transform"
    assert final_cursor["transform"] != moved_cursor["transform"], "the second cursor move must be a transform"

    first_packet = initial["boxes"][packet_sel]
    for measurement in (after_move_one, after_move_two):
        moved = measurement["boxes"][packet_sel]
        assert (moved["left"], moved["top"]) == (first_packet["left"], first_packet["top"]), (
            "the packet's layout position must not animate (gsap_non_transform_motion)"
        )
        assert moved["transform"] != first_packet["transform"], "the packet must move by transform"
    assert (
        after_move_two["boxes"][packet_sel]["transform"]
        != after_move_one["boxes"][packet_sel]["transform"]
    ), "the second move must continue from the first transform offset"


def test_compose_writes_motion_scene_markup_and_absolute_times(tmp_path):
    spec = motion_document()
    timings = timings_document(("scene-01", "scene-02", "scene-03"))
    captions = captions_document(timings)
    episode = tmp_path / "episodes" / spec["episode"]
    (episode / "build").mkdir(parents=True)
    (episode / "scenes.json").write_text(json.dumps(spec), encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")

    project = compose.compose_episode(episode)
    html = project.index_html.read_text(encoding="utf-8")
    assert 'data-component="MotionScene"' in html
    assert "Token check" in html
    assert "vf-motion-cursor" in html
    times = [float(value) for value in TIMELINE_TIME.findall(html)]
    for absolute in (2.2, 2.5, 2.8, 3.1):
        assert pytest.approx(absolute) in times, "scene 2 starts at 2.0 s; motion times are absolute"


def test_compose_rejects_a_keyframe_past_the_scene_window(tmp_path):
    spec = motion_document()
    spec["scenes"][1]["props"]["steps"][-1]["at"] = 1.9
    timings = timings_document(("scene-01", "scene-02", "scene-03"))
    captions = captions_document(timings)
    episode = tmp_path / "episodes" / spec["episode"]
    (episode / "build").mkdir(parents=True)
    (episode / "scenes.json").write_text(json.dumps(spec), encoding="utf-8")
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")

    with pytest.raises(compose.ComposeError, match="MotionScene"):
        compose.compose_episode(episode)


NODE = shutil.which("node")


@pytest.mark.parametrize(
    "motion_name, props",
    [("cursor", motion_props()), ("move", lane_props())],
)
def test_composed_timeline_is_valid_javascript(tmp_path, motion_name, props):
    """HyperFrames check rejects illegal percentage literals; parse the real timeline."""
    assert NODE, "node is required to syntax-check the composed timeline"
    html = _compose_with_motion(tmp_path, props)
    scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
    assert len(scripts) == 1, "the composition must carry exactly one inline timeline script"
    script_path = tmp_path / f"timeline-{motion_name}.js"
    script_path.write_text(scripts[0], encoding="utf-8")

    checked = subprocess.run(
        [NODE, "--check", str(script_path)], capture_output=True, text=True
    )
    assert checked.returncode == 0, (
        f"{motion_name} MotionScene timeline is invalid JavaScript:\n{checked.stderr.strip()}"
    )


# --- storyboard -----------------------------------------------------------


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


CHANNEL = {
    "slug": "tech-explainers",
    "renderers": {
        "capabilities": {
            "hyperframes": ["TerminalPanel", "MetricLineChart", "FlowDiagram", "KineticText", "MotionScene"],
            "remotion": ["TerminalPanel", "MetricLineChart", "FlowDiagram", "KineticText"],
        }
    },
    "format": {"aspect": "9:16", "fps": 30},
}


def make_ctx(tmp_path, llm, renderer="hyperframes"):
    episode = tmp_path / "episodes" / "motion-storyboard"
    episode.mkdir(parents=True)
    ctx = StageContext(
        episode_dir=episode,
        slug="motion-storyboard",
        channel=CHANNEL,
        config={},
        stage="storyboard",
        llm=llm,
    )
    ctx.write_json(
        "strategy.json",
        {"schema": 1, "topic": "tokens", "angle": "a", "tension": "t", "why": "w",
         "renderer": renderer, "topic_key": "tokens"},
    )
    ctx.write_json(
        "script.json",
        {
            "schema": 1,
            "title": "Tokens",
            "hook": "One token is not the other.",
            "beats": [
                {"id": "beat-01", "narration": "Two tokens look the same.", "on_screen": "tokens", "visual": "two strips"},
                {"id": "beat-02", "narration": "The last tile is different.", "on_screen": "scan", "visual": "a cursor scans the row"},
            ],
            "claims": [],
            "total_words": 12,
        },
    )
    return ctx


def test_storyboard_selects_motion_scene_and_composes_its_timeline(tmp_path):
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["Two tokens."]},
            {"component": "MotionScene"},
            motion_props(),
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    storyboard.run(ctx)

    document = json.loads((ctx.episode_dir / "scenes.json").read_text(encoding="utf-8"))
    assert [scene["component"] for scene in document["scenes"]] == [
        "KineticText",
        "MotionScene",
    ]

    timings = timings_document(("beat-01", "beat-02"))
    captions = captions_document(timings)
    (ctx.episode_dir / "build").mkdir()
    (ctx.episode_dir / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (ctx.episode_dir / "build" / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
    project = compose.compose_episode(ctx.episode_dir)
    html = project.index_html.read_text(encoding="utf-8")
    assert "Token check" in html
    times = [float(value) for value in TIMELINE_TIME.findall(html)]
    for absolute in (2.2, 2.5, 2.8, 3.1):
        assert pytest.approx(absolute) in times, "the second scene starts at 2.0 s"
    assert len(re.findall(r'class="vf-motion-cursor"', html)) == 1


def test_storyboard_does_not_offer_motion_scene_to_remotion(tmp_path):
    llm = FakeLLM([{"component": "MotionScene"}])
    ctx = make_ctx(tmp_path, llm, renderer="remotion")
    with pytest.raises(StageError) as excinfo:
        storyboard.run(ctx)
    assert "MotionScene" in str(excinfo.value)
    assert "not supported by renderer 'remotion'" in str(excinfo.value)
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_storyboard_rejects_an_ungrounded_motion_number(tmp_path):
    props = motion_props()
    props["subjects"][0]["label"] = "404"
    llm = FakeLLM(
        [
            {"component": "MotionScene"},
            props,
            props,
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    with pytest.raises(StageError) as excinfo:
        storyboard.run(ctx)
    assert "404" in str(excinfo.value)
    assert "not in the narration" in str(excinfo.value)


def test_motion_props_prompt_teaches_zero_based_bounds_with_a_valid_example(tmp_path):
    """A live run put a subject at col 5 on a 5-column grid: the prompt must teach bounds."""
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["Two tokens."]},
            {"component": "MotionScene"},
            {"title": "only a title"},  # rejected, so the corrective turn is exercised too
            motion_props(),
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    storyboard.run(ctx)

    motion_calls = [
        call for call in llm.calls if "Return the props object for MotionScene" in call["prompt"]
    ]
    assert len(motion_calls) == 2, "the initial and corrective MotionScene props prompts must both carry the rule"
    for call in motion_calls:
        prompt = call["prompt"]
        system = call["system"]
        lowered = prompt.lower()

        assert "zero-based" in lowered
        assert "row is 0..rows-1" in lowered
        assert "col is 0..cols-1" in lowered
        assert "rows first, cols second" in lowered
        assert "equal to rows or cols is out of range" in lowered
        assert "the cursor's row/col and every to_cell" in lowered
        assert "[row, col] use the same bounds" in lowered
        assert "cursor" in lowered and "to_cell" in lowered
        assert "zero-based" in system.lower(), "the system prompt must repeat the coordinate rule"

        match = re.search(r"```json\s*(\{.*\})\s*```", prompt, re.DOTALL)
        assert match, "the props prompt must carry a tiny valid MotionScene example"
        example = json.loads(match.group(1))
        grid = example["grid"]
        for subject in example["subjects"]:
            assert 0 <= subject["row"] < grid["rows"]
            assert 0 <= subject["col"] < grid["cols"]
        assert any(subject["row"] == grid["rows"] - 1 for subject in example["subjects"])
        assert any(subject["col"] == grid["cols"] - 1 for subject in example["subjects"])
        cursor = example["cursor"]
        assert 0 <= cursor["row"] < grid["rows"]
        assert 0 <= cursor["col"] < grid["cols"]
        for step in example["steps"]:
            if "to_cell" in step:
                assert 0 <= step["to_cell"][0] < grid["rows"]
                assert 0 <= step["to_cell"][1] < grid["cols"]

        document = copy.deepcopy(motion_document())
        document["scenes"][1]["props"] = example
        scenes.validate_scene_spec(document)
