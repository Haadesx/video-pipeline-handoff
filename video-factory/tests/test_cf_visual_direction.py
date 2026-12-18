"""Visual direction — portrait mechanism animation, opening legibility, display copy gates."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from contentfactory.contracts import StageContext, StageError  # noqa: E402
from contentfactory.stages import storyboard  # noqa: E402
from videofactory.render import components as comp  # noqa: E402
from videofactory.render.tokens import Frame  # noqa: E402

CHANNEL = yaml.safe_load((ROOT / "config" / "channels" / "tech-explainers.yaml").read_text(encoding="utf-8"))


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


def make_ctx(tmp_path: Path, llm, research=None) -> StageContext:
    episode = tmp_path / "episodes" / "visual-episode"
    episode.mkdir(parents=True, exist_ok=True)
    (episode / "strategy.json").write_text(json.dumps({"topic": "t", "renderer": "hyperframes"}), encoding="utf-8")
    if research is not None:
        (episode / "research.json").write_text(json.dumps(research), encoding="utf-8")
    return StageContext(
        episode_dir=episode,
        slug="visual-episode",
        channel=CHANNEL,
        config={},
        stage="storyboard",
        llm=llm,
    )


def write_script(ctx: StageContext, beats) -> None:
    ctx.write_json("script.json", {"title": "t", "hook": "h", "beats": beats, "claims": []})


def beat(narration, scene_id="beat-01", on_screen="", visual=""):
    return {"id": scene_id, "narration": narration, "on_screen": on_screen, "visual": visual}


# --- storyboard: visual direction reaches the props ------------------------


def test_visual_direction_reaches_the_props_prompt(tmp_path):
    llm = FakeLLM([{"component": "KineticText"}, {"lines": ["One channel", "A dozen routers"]}])
    ctx = make_ctx(tmp_path, llm)
    write_script(
        ctx,
        [
            beat(
                "Your router shares one 5 GHz channel with every neighbour.",
                on_screen="One channel, a dozen routers",
                visual="Apartment block, every router on one shared line",
            )
        ],
    )

    storyboard.run(ctx)

    assert len(llm.calls) == 2
    props_prompt = llm.calls[1]["prompt"]
    assert "One channel, a dozen routers" in props_prompt
    assert "Apartment block, every router on one shared line" in props_prompt


def test_research_opening_visual_and_payoff_reach_the_storyboard(tmp_path):
    research = {
        "topic": "wifi queueing",
        "opening_visual": "A frozen video call beside a full-bars speed test",
        "hook": "Your video call freezes while the speed test reads full bars",
        "payoff": "You bought a queue position, not speed",
    }
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["Frozen call", "Full bars"]},
            {"component": "KineticText"},
            {"lines": ["A place in line", "Not speed"]},
        ]
    )
    ctx = make_ctx(tmp_path, llm, research=research)
    write_script(ctx, [beat("Your call freezes while the bars stay full.", "beat-01"), beat("You bought line position, not speed.", "beat-02")])

    storyboard.run(ctx)

    assert "A frozen video call beside a full-bars speed test" in llm.calls[0]["prompt"]
    assert "A frozen video call beside a full-bars speed test" in llm.calls[1]["prompt"]
    assert "You bought a queue position, not speed" in llm.calls[3]["prompt"]


def test_kinetic_text_rejects_a_duplicated_narration_paragraph(tmp_path):
    narration = "At 8pm your video call freezes while the speed test still reads full bars."
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": [narration]},
            {"lines": ["Frozen call", "Full bars"]},
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    write_script(ctx, [beat(narration)])

    storyboard.run(ctx)

    retry_prompt = llm.calls[2]["prompt"]
    assert "8 words" in retry_prompt
    document = json.loads((ctx.episode_dir / "scenes.json").read_text(encoding="utf-8"))
    assert document["scenes"][0]["props"]["lines"] == ["Frozen call", "Full bars"]


def test_kinetic_text_rejects_a_number_the_narration_never_says(tmp_path):
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["You lose 40% of every call"]},
            {"lines": ["Full bars, frozen call"]},
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    write_script(ctx, [beat("Your call freezes while the speed test reads full bars.")])

    storyboard.run(ctx)

    retry_prompt = llm.calls[2]["prompt"]
    assert "40" in retry_prompt
    assert "narration" in retry_prompt
    document = json.loads((ctx.episode_dir / "scenes.json").read_text(encoding="utf-8"))
    assert "40" not in json.dumps(document["scenes"][0]["props"])


def test_third_identical_component_is_asked_to_vary(tmp_path):
    terminal = {
        "title": "One shared channel",
        "lines": [{"time": "20:00", "kind": "warn", "text": "one radio at a time"}],
        "counter": {"label": "routers waiting", "to": 12},
    }
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["One channel"]},
            {"component": "KineticText"},
            {"lines": ["A dozen routers"]},
            {"component": "TerminalPanel"},
            terminal,
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    write_script(ctx, [beat("One channel.", "beat-01"), beat("A dozen routers.", "beat-02"), beat("Only one radio talks.", "beat-03")])

    storyboard.run(ctx)

    third_choice = llm.calls[4]["prompt"]
    assert "Variation rule" in third_choice
    assert "KineticText" in third_choice
    document = json.loads((ctx.episode_dir / "scenes.json").read_text(encoding="utf-8"))
    assert [scene["component"] for scene in document["scenes"]] == ["KineticText", "KineticText", "TerminalPanel"]


def test_three_identical_components_stop_the_storyboard(tmp_path):
    llm = FakeLLM(
        [
            {"component": "KineticText"},
            {"lines": ["One channel"]},
            {"component": "KineticText"},
            {"lines": ["A dozen routers"]},
            {"component": "KineticText"},
            {"component": "KineticText"},
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    write_script(ctx, [beat("One channel.", "beat-01"), beat("A dozen routers.", "beat-02"), beat("Only one radio talks.", "beat-03")])

    with pytest.raises(StageError, match="three consecutive KineticText"):
        storyboard.run(ctx)

    assert "Variation rule" in llm.calls[4]["prompt"]
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_portrait_flow_rejects_an_overlong_node_label():
    props = {
        "nodes": [
            {"id": "a", "label": "Your router"},
            {"id": "b", "label": "One shared 5 GHz channel"},
            {"id": "c", "label": "Every neighbour in the building"},
        ],
        "edges": [{"from": "a", "to": "b", "label": "shares"}],
    }
    error = storyboard._portrait_error(props, "9:16", "FlowDiagram")
    assert error and "18 characters" in error


# --- components: portrait mechanism animation --------------------------


def ctx(width=1080, height=1920, duration=5.0, start=0.0):
    return comp.RenderContext(scene_id="scene-01", start_s=start, duration_s=duration, frame=Frame(width=width, height=height))


def flow_props():
    return {
        "nodes": [
            {"id": "your-router", "label": "Your router"},
            {"id": "5ghz-channel", "label": "One 5 GHz channel"},
            {"id": "neighbour-router", "label": "Neighbour routers"},
        ],
        "edges": [
            {"from": "your-router", "to": "5ghz-channel", "label": "shares"},
            {"from": "neighbour-router", "to": "5ghz-channel", "label": "shares"},
        ],
    }


def node_styles(html: str) -> list[tuple[float, float, float, float]]:
    return [
        (float(left), float(top), float(width), float(height))
        for left, top, width, height in re.findall(
            r'vf-flow-node[^"]*"[^>]*style="left: ([\d.]+)px; top: ([\d.]+)px; width: ([\d.]+)px; height: ([\d.]+)px;',
            html,
        )
    ]


def edge_labels(html: str) -> list[tuple[float, float]]:
    return [
        (float(x), float(y))
        for x, y in re.findall(r'class="vf-flow-edge-label"[^>]* x="([\d.]+)" y="([\d.]+)"', html)
    ]


def test_portrait_flow_stacks_large_stages_vertically():
    rendered = comp.flow_diagram(flow_props(), ctx())
    styles = node_styles(rendered.html)
    assert len(styles) == 3
    lefts = {left for left, _top, _width, _height in styles}
    tops = [top for _left, top, _width, _height in styles]
    assert len(lefts) == 1, f"stages must share one column, got lefts {sorted(lefts)}"
    assert tops == sorted(tops) and len(set(tops)) == 3, f"stages must stack vertically, got tops {tops}"
    widths = {width for _left, _top, width, _height in styles}
    assert widths == {972.0}, f"stages must span the content width, got {widths}"
    assert "font-size: 44px" in rendered.html


def test_portrait_flow_symbols_are_inline_and_label_specific():
    rendered = comp.flow_diagram(flow_props(), ctx())
    assert rendered.html.count('class="vf-flow-symbol"') == 3
    assert rendered.html.count('data-symbol="router"') == 1
    assert rendered.html.count('data-symbol="neighbours"') == 1
    assert rendered.html.count('data-symbol="channel"') == 1
    assert "<svg" in rendered.html
    assert "http://" not in rendered.html and "https://" not in rendered.html


def test_portrait_flow_edge_labels_never_share_an_anchor():
    cycle = {
        "nodes": [
            {"id": "streamer", "label": "Extra streamer"},
            {"id": "queue", "label": "Shared queue"},
            {"id": "router", "label": "Router waits"},
        ],
        "edges": [
            {"from": "streamer", "to": "queue", "label": "adds frames"},
            {"from": "queue", "to": "router", "label": "waits its turn"},
            {"from": "router", "to": "queue", "label": "buys position, not speed"},
        ],
    }
    for props in (flow_props(), cycle):
        labels = edge_labels(comp.flow_diagram(props, ctx()).html)
        assert len(labels) == len(props["edges"])
        for first in range(len(labels)):
            for second in range(first + 1, len(labels)):
                dx = abs(labels[first][0] - labels[second][0])
                dy = abs(labels[first][1] - labels[second][1])
                assert dx >= 120 or dy >= 40, f"edge labels collide: {labels[first]} and {labels[second]}"


def test_portrait_flow_carries_a_moving_signal_packet():
    props = flow_props()
    rendered = comp.flow_diagram(props, ctx())
    assert rendered.html.count('class="vf-flow-packet"') == len(props["edges"])
    assert rendered.js.count("onUpdate") >= len(props["edges"])
    assert '.setAttribute("cx"' in rendered.js
    assert "repeat: -1" not in rendered.js and "repeat:-1" not in rendered.js


def test_portrait_flow_keeps_nonlinear_edges():
    props = {
        "nodes": [
            {"id": "bandwidth", "label": "Bandwidth paid"},
            {"id": "queue", "label": "Place in line"},
            {"id": "speed", "label": "Actual speed"},
        ],
        "edges": [
            {"from": "bandwidth", "to": "queue", "label": "buys"},
            {"from": "bandwidth", "to": "speed", "label": "not speed"},
        ],
    }
    rendered = comp.flow_diagram(props, ctx())
    assert rendered.html.count("marker-end=") == 2
    assert rendered.html.count('class="vf-flow-packet"') == 2
    assert 'data-node="bandwidth"' in rendered.html
    assert 'data-node="speed"' in rendered.html
    assert "not speed" in rendered.html


def test_stop_badge_only_marks_a_real_terminal_stage():
    rendered = comp.flow_diagram(flow_props(), ctx())
    assert "vf-flow-badge" not in rendered.html
    assert ">stop<" not in rendered.html
    assert "vf-flow-node--terminal" not in rendered.html

    terminal = {
        "nodes": [
            {"id": "attempt", "label": "Attempt"},
            {"id": "retry", "label": "Bounded retry"},
            {"id": "stop", "label": "Stop / escalate"},
        ],
        "edges": [
            {"from": "attempt", "to": "retry", "label": "on failure"},
            {"from": "retry", "to": "stop", "label": "cap hit"},
        ],
    }
    marked = comp.flow_diagram(terminal, ctx())
    assert "vf-flow-badge" in marked.html
    assert ">stop<" in marked.html


def test_landscape_flow_layout_is_preserved():
    props = {
        "nodes": [
            {"id": "attempt", "label": "attempt"},
            {"id": "retry", "label": "bounded retry"},
            {"id": "spend", "label": "spend limit"},
            {"id": "stop", "label": "stop / escalate"},
        ],
        "edges": [
            {"from": "attempt", "to": "retry", "label": "on failure"},
            {"from": "retry", "to": "spend", "label": "each attempt billed"},
            {"from": "spend", "to": "stop", "label": "cap hit"},
        ],
    }
    rendered = comp.flow_diagram(props, ctx(width=1920, height=1080))
    styles = node_styles(rendered.html)
    assert len(styles) == 4
    tops = {top for _left, top, _width, _height in styles}
    assert len(tops) == 1, f"landscape stays a single row, got tops {tops}"
    lefts = [left for left, _top, _width, _height in styles]
    assert lefts == sorted(lefts)
    assert 'class="vf-flow-symbol"' not in rendered.html


# --- components: a legible first frame ----------------------------------


def opening_props():
    return {
        "TerminalPanel": {
            "title": "shared channel",
            "lines": [{"time": "20:00", "kind": "warn", "text": "one radio at a time"}],
            "counter": {"label": "routers waiting", "to": 12},
        },
        "MetricLineChart": {
            "title": "queue depth",
            "x_label": "minutes",
            "note": "illustrative",
            "series": [
                {"name": "a", "color_key": "accent", "points": [1, 2, 3]},
                {"name": "b", "color_key": "muted", "points": [3, 2, 1]},
            ],
        },
        "FlowDiagram": flow_props(),
        "KineticText": {"lines": ["Frozen call", "Full bars"]},
    }


@pytest.mark.parametrize("name", ["TerminalPanel", "MetricLineChart", "FlowDiagram", "KineticText"])
def test_first_frame_of_the_episode_is_legible(name):
    rendered = comp.render_component(name, opening_props()[name], ctx(start=0.0))
    assert "opacity: 0.9" in rendered.js, f"{name} hides its content on the opening frame"
    assert "opacity: 0," not in rendered.js


@pytest.mark.parametrize("name", ["TerminalPanel", "FlowDiagram", "KineticText"])
def test_later_scenes_keep_their_entrance(name):
    rendered = comp.render_component(name, opening_props()[name], ctx(start=3.0))
    assert "opacity: 0.9" not in rendered.js
    assert "opacity: 0," in rendered.js
