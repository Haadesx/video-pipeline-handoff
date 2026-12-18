from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import storyboard
from videofactory.render import components as comp
from videofactory.render.compose import compose_episode
from videofactory.render.tokens import Frame
from render_fixtures import scene, timings_document, write_episode

ROOT = Path(__file__).resolve().parents[1]

CHANNEL = yaml.safe_load((ROOT / "config" / "channels" / "tech-explainers.yaml").read_text(encoding="utf-8"))
CHROME = Path.home() / (
    ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2/"
    "chrome-headless-shell-mac-arm64/chrome-headless-shell"
)
GATE = ROOT / "verification" / "collision_gate.mjs"

PORTRAIT = Frame(width=1080, height=1920)
LANDSCAPE = Frame()
PORTRAIT_CTX = comp.RenderContext(scene_id="scene-01", start_s=0.0, duration_s=5.0, frame=PORTRAIT)

KINETIC_WRAPPING = ("At 8pm your video call freezes", "while the speed test still reads", "full bars.")
TERMINAL_WRAPPING = {
    "title": "8pm — one radio, a dozen neighbours",
    "lines": [
        {"time": "20:00", "kind": "info", "text": "router joins the queue"},
        {"time": "20:00", "kind": "warn", "text": "neighbours ahead: 12"},
        {"time": "20:00", "kind": "warn", "text": "radios available: 1"},
        {"time": "20:00", "kind": "fail", "text": "only one radio can talk at a time"},
        {"time": "20:00", "kind": "info", "text": "your turn waits for the queue to drain"},
    ],
    "counter": {"label": "neighbours ahead in queue", "to": 12},
}
KINETIC_SHORT = ("Full bars", "Call freezes")


def _leading_is_legible(font_px: float, line_height: float) -> bool:
    return line_height * font_px >= 1.25 * font_px


def _ktext_line_height(css: str) -> float:
    rule = re.search(r"\.vf-ktext-line\s*\{[^}]*\}", css).group(0)
    return float(re.search(r"line-height:\s*([\d.]+)", rule).group(1))


def _ktext_font_px(css: str, count: int) -> float:
    modifier = re.search(rf"\.vf-ktext--n{count} \.vf-ktext-line \{{\s*font-size: ([\d.]+)px", css)
    if modifier:
        return float(modifier.group(1))
    rule = re.search(r"\.vf-ktext-line\s*\{[^}]*\}", css).group(0)
    return float(re.search(r"font-size:\s*([\d.]+)px", rule).group(1))


def test_kinetic_line_leading_clears_the_measured_glyph_box():
    css = comp.kinetic_text({"lines": list(KINETIC_WRAPPING)}, PORTRAIT_CTX).css
    line_height = _ktext_line_height(css)
    for count in (1, 2, 3):
        font_px = _ktext_font_px(css, count)
        assert _leading_is_legible(font_px, line_height), (
            f"{font_px:g}px lines with line-height {line_height:g} put the glyph box "
            f"({font_px * 1.2445:.1f}px) across the next line's box"
        )


def test_leading_check_rejects_the_measured_1_18_leading():
    assert not _leading_is_legible(84, 1.18)
    assert not _leading_is_legible(44, 1.2)
    assert _leading_is_legible(84, 1.28)
    assert _leading_is_legible(132, 1.3)


def test_terminal_line_boxes_size_to_their_wrapped_text():
    css = comp.terminal_panel(TERMINAL_WRAPPING, PORTRAIT_CTX).css
    rule = re.search(r"\.vf-term-line\s*\{[^}]*\}", css).group(0)
    assert re.search(r"(?:^|[;{]\s*)height:\s*(?:calc|\d)", rule) is None, (
        "a fixed per-line height cannot hold a bullet that wraps onto a second line; "
        f"it runs into the next bullet's box: {rule}"
    )


def _gate(index_html: Path, out: Path, *, step: str = "0.5", min_text: int = 1) -> dict:
    if shutil.which("node") is None or not CHROME.exists():
        pytest.skip("headless collision gate needs node and the pinned chrome-headless-shell")
    proc = subprocess.run(
        ["node", str(GATE), str(index_html), "--out", str(out), "--step", step, "--min-text", str(min_text)],
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, "TMPDIR": str(out.parent)},
    )
    assert out.is_file(), proc.stdout + proc.stderr
    return json.loads(out.read_text(encoding="utf-8"))


def _codes(report: dict) -> dict:
    counts: dict[str, int] = {}
    for failure in report["failures"]:
        counts[failure["code"]] = counts.get(failure["code"], 0) + 1
    return counts


def _compose(tmp_path: Path, scenes: list[dict], *, aspect: str = "9:16", frames: int = 150):
    spec = {"schema": 1, "episode": "layout-fixture", "aspect": aspect, "fps": 30, "scenes": scenes}
    timings = timings_document(tuple(item["id"] for item in scenes), frames=frames)
    episode = write_episode(tmp_path, spec=spec, timings=timings)
    return compose_episode(episode, out_dir=episode / "build" / "composition")


def test_portrait_kinetic_text_wrapped_lines_do_not_collide(tmp_path):
    project = _compose(tmp_path, [scene("scene-01", "KineticText", {"lines": list(KINETIC_WRAPPING)})])
    report = _gate(project.index_html, tmp_path / "kinetic.json")
    assert "TEXT_OVERLAP" not in _codes(report), json.dumps(report["failures"][:4], indent=1)
    assert report["status"] == "PASS"


def test_portrait_terminal_panel_wrapped_lines_do_not_collide(tmp_path):
    project = _compose(tmp_path, [scene("scene-01", "TerminalPanel", TERMINAL_WRAPPING)])
    report = _gate(project.index_html, tmp_path / "terminal.json")
    assert not {"TEXT_OVERLAP", "TEXT_CLIPPED", "OWNER_OVERFLOW"} & set(_codes(report)), json.dumps(
        report["failures"][:4], indent=1
    )


def test_portrait_gate_flags_a_deliberately_overlapped_scene(tmp_path):
    project = _compose(tmp_path, [scene("scene-01", "KineticText", {"lines": list(KINETIC_SHORT)})])
    html = project.index_html.read_text(encoding="utf-8")
    project.index_html.write_text(html.replace("</head>", "<style>.vf-ktext-line { line-height: 0.72 !important; }</style></head>"), encoding="utf-8")
    report = _gate(project.index_html, tmp_path / "negative.json")
    assert "TEXT_OVERLAP" in _codes(report)
    assert report["status"] == "FAIL"


def test_clean_short_phrase_portrait_storyboard_reports_coverage_not_collisions(tmp_path):
    project = _compose(tmp_path, [scene("scene-01", "KineticText", {"lines": list(KINETIC_SHORT)})])
    report = _gate(project.index_html, tmp_path / "clean.json", min_text=20)
    assert "TEXT_OVERLAP" not in _codes(report), json.dumps(report["failures"][:4], indent=1)
    assert report["max_text_fragments"] < 20
    assert set(_codes(report)) == {"COVERAGE"}


def test_landscape_kinetic_text_keeps_its_layout(tmp_path):
    project = _compose(tmp_path, [scene("scene-01", "KineticText", {"lines": list(KINETIC_WRAPPING)})], aspect="16:9")
    report = _gate(project.index_html, tmp_path / "landscape.json")
    assert "TEXT_OVERLAP" not in _codes(report), json.dumps(report["failures"][:4], indent=1)
    assert report["status"] == "PASS"


RESEARCH = {
    "topic": "wifi queueing",
    "opening_visual": "A frozen video call beside a full-bars speed test",
    "hook": "Your call freezes while the bars stay full",
    "payoff": "You bought a queue position, not speed",
}
TERMINAL_INVENTED = {
    "title": "8pm queue",
    "lines": [{"time": "20:00", "kind": "warn", "text": "neighbours ahead: 12"}],
    "counter": {"label": "neighbours ahead", "to": 12},
}
CHART_INVENTED = {
    "title": "reported vs actual",
    "x_label": "minutes",
    "note": "queue depth",
    "series": [
        {"name": "reported", "color_key": "accent", "points": [40, 38, 36]},
        {"name": "actual", "color_key": "danger", "points": [12, 11, 10]},
    ],
}


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError("FakeLLM ran out of responses")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _ctx(tmp_path: Path, llm, research=None) -> StageContext:
    episode = tmp_path / "episodes" / "layout-episode"
    episode.mkdir(parents=True, exist_ok=True)
    (episode / "strategy.json").write_text(json.dumps({"topic": "t", "renderer": "hyperframes"}), encoding="utf-8")
    if research is not None:
        (episode / "research.json").write_text(json.dumps(research), encoding="utf-8")
    return StageContext(
        episode_dir=episode,
        slug="layout-episode",
        channel=CHANNEL,
        config={},
        stage="storyboard",
        llm=llm,
    )


def _script(ctx: StageContext, narration: str) -> None:
    ctx.write_json(
        "script.json",
        {"title": "t", "hook": "h", "beats": [{"id": "beat-01", "narration": narration, "on_screen": "", "visual": ""}], "claims": []},
    )


def test_research_backed_terminal_counter_must_come_from_the_narration(tmp_path):
    llm = FakeLLM([{"component": "TerminalPanel"}, TERMINAL_INVENTED, TERMINAL_INVENTED])
    ctx = _ctx(tmp_path, llm, research=RESEARCH)
    _script(ctx, "Your router waits behind a dozen neighbours.")

    with pytest.raises(StageError) as exc:
        storyboard.run(ctx)

    assert "12" in str(exc.value)
    assert "12" in llm.calls[2]["prompt"]
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_research_backed_terminal_counter_grounded_in_the_narration_is_accepted(tmp_path):
    llm = FakeLLM([{"component": "TerminalPanel"}, TERMINAL_INVENTED])
    ctx = _ctx(tmp_path, llm, research=RESEARCH)
    _script(ctx, "Your router waits behind 12 neighbours and 1 radio talks at a time.")

    storyboard.run(ctx)

    document = json.loads((ctx.episode_dir / "scenes.json").read_text(encoding="utf-8"))
    assert document["scenes"][0]["props"]["counter"]["to"] == 12


def test_research_backed_chart_points_must_come_from_the_narration(tmp_path):
    llm = FakeLLM([{"component": "MetricLineChart"}, CHART_INVENTED, CHART_INVENTED])
    ctx = _ctx(tmp_path, llm, research=RESEARCH)
    _script(ctx, "The bars stay full while the call freezes.")

    with pytest.raises(StageError) as exc:
        storyboard.run(ctx)

    assert "40" in str(exc.value)
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_terminal_props_without_research_stay_unconstrained(tmp_path):
    llm = FakeLLM([{"component": "TerminalPanel"}, TERMINAL_INVENTED])
    ctx = _ctx(tmp_path, llm)
    _script(ctx, "Your router waits behind a dozen neighbours.")

    storyboard.run(ctx)

    assert (ctx.episode_dir / "scenes.json").exists()


def _copy_builder(source: Path, sandbox: Path) -> Path:
    sandbox.mkdir(parents=True, exist_ok=True)
    (sandbox / "src").symlink_to(ROOT / "src", target_is_directory=True)
    copy = sandbox / source.name
    copy.write_text(source.read_text(encoding="utf-8").replace(str(ROOT), str(sandbox)), encoding="utf-8")
    return copy


def _run_builder(builder: Path, sandbox: Path) -> subprocess.CompletedProcess:
    env = {key: value for key, value in os.environ.items() if key not in {"VF_ROOT", "VF_LAYOUT_PROOF"}}
    env["VF_ROOT"] = str(sandbox)
    return subprocess.run(
        [sys.executable, str(builder)], capture_output=True, text=True, timeout=300, cwd=sandbox, env=env
    )


def _sandbox_episode(sandbox: Path, name: str = "wifi-airtime") -> Path:
    source = ROOT / "episodes" / "wifi-airtime"
    episode = sandbox / "episodes" / name
    (episode / "build").mkdir(parents=True)
    shutil.copy2(source / "scenes.json", episode / "scenes.json")
    shutil.copytree(source / "scenes", episode / "scenes")
    shutil.copy2(source / "build" / "timings.json", episode / "build" / "timings.json")
    shutil.copy2(source / "build" / "captions.json", episode / "build" / "captions.json")
    return episode


def test_layout_builder_refuses_to_reuse_an_existing_proof(tmp_path):
    sandbox = tmp_path / "layout"
    _sandbox_episode(sandbox)
    marker = sandbox / ".cache" / "layout-proof" / "episodes" / "wifi-airtime-layout" / "keep.txt"
    marker.parent.mkdir(parents=True)
    marker.write_text("existing proof\n", encoding="utf-8")
    builder = _copy_builder(ROOT / "reports" / "tdd" / "layout-build-fixture.py", sandbox)

    proc = _run_builder(builder, sandbox)

    assert proc.returncode != 0
    assert marker.is_file()
    assert marker.read_text(encoding="utf-8") == "existing proof\n"


def test_visual_proof_builder_refuses_to_reuse_an_existing_scratch_path(tmp_path):
    sandbox = tmp_path / "visual"
    _sandbox_episode(sandbox)
    marker = sandbox / ".cache" / "visual-proof" / "episodes" / "wifi-airtime-visual" / "keep.txt"
    marker.parent.mkdir(parents=True)
    marker.write_text("existing proof\n", encoding="utf-8")
    builder = _copy_builder(ROOT / "reports" / "tdd" / "visual-proof-build-fixture.py", sandbox)

    proc = _run_builder(builder, sandbox)

    assert proc.returncode != 0
    assert marker.is_file()
    assert marker.read_text(encoding="utf-8") == "existing proof\n"
