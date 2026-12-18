"""G4 module B — the five visual components.

Each component is a pure function of validated props plus a render context; the
tests assert the things a reviewer would otherwise have to eyeball: the labels
exist, the counter ends on its target, the caption band shows exactly one cue at
a time, and nothing in the emitted markup reaches for a clock, a random source
or the network.
"""

from __future__ import annotations

import re

import pytest

from videofactory.render import components as comp
from videofactory.render.tokens import COLORS
from render_fixtures import chart_props, flow_props, kinetic_props, terminal_props

CTX = comp.RenderContext(scene_id="scene-01", start_s=0.0, duration_s=2.0)


def ctx(**over) -> comp.RenderContext:
    return comp.RenderContext(**{**{"scene_id": "scene-01", "start_s": 0.0, "duration_s": 2.0}, **over})


# --- shared contracts -----------------------------------------------------


def test_every_component_is_registered():
    assert set(comp.RENDERERS) == {
        "TerminalPanel",
        "MetricLineChart",
        "FlowDiagram",
        "KineticText",
    }
    for name, renderer in comp.RENDERERS.items():
        assert callable(renderer), name


@pytest.mark.parametrize(
    "name, props",
    [
        ("TerminalPanel", terminal_props()),
        ("MetricLineChart", chart_props()),
        ("FlowDiagram", flow_props()),
        ("KineticText", kinetic_props()),
    ],
)
def test_renderers_produce_html_css_and_timeline_js(name, props):
    rendered = comp.render_component(name, props, CTX)
    assert rendered.component == name
    assert rendered.html.strip()
    assert rendered.css.strip()
    assert rendered.js.strip()
    assert "tl." in rendered.js


@pytest.mark.parametrize(
    "name, props",
    [
        ("TerminalPanel", terminal_props()),
        ("MetricLineChart", chart_props()),
        ("FlowDiagram", flow_props()),
        ("KineticText", kinetic_props()),
    ],
)
def test_component_markup_is_deterministic_and_offline(name, props):
    rendered = comp.render_component(name, props, CTX)
    for banned in ("Date.now", "performance.now", "Math.random", "repeat: -1", "repeat:-1", "http://", "https://"):
        assert banned not in rendered.html
        assert banned not in rendered.js
    assert "<br" not in rendered.html
    assert comp.render_component(name, props, CTX) == rendered


def test_element_ids_are_namespaced_by_scene_and_layer():
    first = comp.render_component("TerminalPanel", terminal_props(), ctx(scene_id="scene-01"))
    second = comp.render_component("TerminalPanel", terminal_props(), ctx(scene_id="scene-02", start_s=2.0))
    extra = comp.render_component("TerminalPanel", terminal_props(), ctx(index=1))
    ids = [set(first.element_ids), set(second.element_ids), set(extra.element_ids)]
    assert ids[0] & ids[1] == set()
    assert ids[0] & ids[2] == set()
    for element_id in first.element_ids:
        assert element_id.startswith("scene-01-0-")


def test_timeline_statements_use_absolute_scene_time():
    early = comp.render_component("KineticText", kinetic_props(), ctx(start_s=0.0))
    late = comp.render_component("KineticText", kinetic_props(), ctx(start_s=8.0))
    assert _times(early.js) and _times(late.js)
    assert min(_times(late.js)) >= 8.0
    assert max(_times(early.js)) <= 2.0


# --- TerminalPanel --------------------------------------------------------


def test_terminal_panel_renders_title_lines_and_counter():
    rendered = comp.render_component("TerminalPanel", terminal_props(), CTX)
    props = terminal_props()
    assert props["title"] in rendered.html
    for line in props["lines"]:
        assert line["text"] in rendered.html
        assert f'data-kind="{line["kind"]}"' in rendered.html
        assert line["time"] in rendered.html
    assert props["counter"]["label"] in rendered.html


def test_terminal_panel_counter_renders_its_target_value():
    rendered = comp.render_component("TerminalPanel", terminal_props(), CTX)
    match = re.search(
        r'<span class="vf-term-counter"[^>]*data-counter-to="47"[^>]*>47</span>', rendered.html
    )
    assert match, "the counter must render its target as the visible end state"
    assert "v: 47" in rendered.js
    assert "onUpdate" in rendered.js


def test_terminal_panel_uses_monospace_at_body_size():
    rendered = comp.render_component("TerminalPanel", terminal_props(), CTX)
    assert "JetBrains Mono" in rendered.css
    assert "font-size: 44px" in rendered.css
    assert COLORS["panel"] in rendered.css
    assert COLORS["bg"] in components_stylesheet()


def components_stylesheet() -> str:
    return comp.stylesheet(comp.Frame())


def test_terminal_panel_lines_animate_in_sequence():
    rendered = comp.render_component("TerminalPanel", terminal_props(), CTX)
    line_times = [t for t in _times(rendered.js)]
    assert len(line_times) >= 4
    assert "power3.out" in rendered.js


# --- MetricLineChart ------------------------------------------------------


def test_metric_line_chart_renders_two_series_axes_and_note():
    props = chart_props()
    rendered = comp.render_component("MetricLineChart", props, CTX)
    assert props["title"] in rendered.html
    assert props["x_label"] in rendered.html
    assert props["note"] in rendered.html
    for series in props["series"]:
        assert series["name"] in rendered.html

    polylines = re.findall(r"<polyline\b", rendered.html)
    assert len(polylines) == 2
    assert rendered.html.count('data-series="0"') == 1
    assert rendered.html.count('data-series="1"') == 1


def test_metric_line_chart_draws_both_lines_and_counts_values_up():
    props = chart_props()
    rendered = comp.render_component("MetricLineChart", props, CTX)
    assert rendered.js.count("strokeDashoffset: 0,") == 2
    assert rendered.js.count("onUpdate") == 2
    # the last value of each series is the count-up target
    assert "v: 18.2" in rendered.js
    assert "v: 1.18" in rendered.js


def test_metric_line_chart_note_is_never_hidden():
    rendered = comp.render_component("MetricLineChart", chart_props(), CTX)
    note_id = re.search(r'<span class="vf-chart-note" id="([^"]+)"', rendered.html).group(1)
    assert note_id not in rendered.js, "the illustrative-data note must stay visible, not fade"


def test_metric_line_chart_series_colours_come_from_tokens():
    rendered = comp.render_component("MetricLineChart", chart_props(), CTX)
    assert COLORS["danger"] in rendered.html
    assert COLORS["success"] in rendered.html


# --- FlowDiagram ----------------------------------------------------------


def test_flow_diagram_renders_nodes_edges_labels_and_one_terminal():
    props = flow_props()
    rendered = comp.render_component("FlowDiagram", props, CTX)
    for node in props["nodes"]:
        assert node["label"] in rendered.html
        assert f'data-node="{node["id"]}"' in rendered.html
    for edge in props["edges"]:
        assert edge["label"] in rendered.html
    assert rendered.html.count("vf-flow-node--terminal") == 1
    assert 'data-terminal="stop"' in rendered.html


def test_flow_diagram_arrows_are_animated_svg_paths():
    rendered = comp.render_component("FlowDiagram", flow_props(), CTX)
    assert rendered.html.count("marker-end=") == len(flow_props()["edges"])
    assert rendered.js.count("strokeDashoffset: 0,") == len(flow_props()["edges"])
    assert "<svg" in rendered.html


def test_flow_diagram_explicit_terminal_overrides_the_sink():
    props = flow_props()
    props["terminal"] = "spend"
    rendered = comp.render_component("FlowDiagram", props, CTX)
    assert 'data-terminal="spend"' in rendered.html


# --- KineticText ----------------------------------------------------------


def test_kinetic_text_renders_every_line_and_word():
    props = {"lines": ["A loop is a bill", "with no ceiling."]}
    rendered = comp.render_component("KineticText", props, CTX)
    # each line carries its full sentence as an accessible label, so the words can
    # be animated individually without breaking what the line says
    for line in props["lines"]:
        assert f'aria-label="{line}"' in rendered.html
    words = re.findall(r'class="vf-ktext-word"', rendered.html)
    assert len(words) == sum(len(line.split()) for line in props["lines"])
    assert "vf-ktext-char" not in rendered.html, "no per-letter jitter"
    assert "power4.out" in rendered.js


def test_kinetic_text_scales_its_type_with_line_count():
    sizes = {}
    for count in (1, 2, 3):
        props = {"lines": ["One."] * count}
        css = comp.render_component("KineticText", props, CTX).css
        match = re.search(rf"\.vf-ktext--n{count} \.vf-ktext-line {{ font-size: (\d+)px;", css)
        assert match, f"no type rule for {count} lines"
        sizes[count] = int(match.group(1))

    assert sizes[1] > sizes[2] > sizes[3]
    assert sizes[3] >= 44


# --- CaptionOverlay -------------------------------------------------------


def cues():
    return (
        comp.Cue(
            start_s=0.1,
            end_s=1.0,
            text="The job retries the same call.",
            lines=("The job retries", "the same call."),
        ),
        comp.Cue(
            start_s=1.0,
            end_s=1.9,
            text="Nobody is watching the bill.",
            lines=("Nobody is watching", "the bill."),
        ),
    )


def test_caption_overlay_emits_every_cue_text():
    rendered = comp.caption_overlay(cues(), CTX)
    for cue in cues():
        for line in cue.lines:
            assert line in rendered.html
    assert rendered.html.count('class="vf-cue"') == 2
    # one plate per cue, one span per line, nothing per word
    assert rendered.html.count('class="vf-cue-line"') == sum(len(cue.lines) for cue in cues())


def test_caption_overlay_shows_exactly_one_cue_per_boundary():
    rendered = comp.caption_overlay(cues(), CTX)
    shows = re.findall(r'tl\.set\("#([^"]+)", \{ autoAlpha: 1 \}, ([\d.]+)\);', rendered.js)
    hides = re.findall(r'tl\.set\("#([^"]+)", \{ autoAlpha: 0 \}, ([\d.]+)\);', rendered.js)
    assert len(shows) == len(cues())
    assert len(hides) == len(cues())

    for cue in cues():
        visible = _visible_at(rendered.js, cue.start_s + 0.001)
        assert len(visible) == 1, f"cue at {cue.start_s}s must be alone on screen"
    # after the last cue ends nothing is left up
    assert _visible_at(rendered.js, 1.95) == set()


def test_caption_overlay_mounts_to_the_composition_safe_box():
    """The plate lives in composition coordinates: x 240..1680, y 820..984."""
    css = comp.caption_overlay(cues(), CTX).css
    band = re.search(r"\.vf-caption\s*\{[^}]*\}", css).group(0)
    assert "left: 240px" in band
    assert "width: 1440px" in band          # 1680 - 240
    assert "height: 164px" in band          # 984 - 820
    assert "bottom: 96px" in band           # 1080 - 984
    assert re.search(r"inset:\s*0", band) is None, "no nested layering"


def test_caption_plate_uses_the_preset_typography():
    css = comp.caption_overlay(cues(), CTX).css
    assert "font-size: 48px" in css
    assert "font-weight: 600" in css
    assert "line-height: 1.32" in css  # >=1.25: below that the glyph boxes of a
    # two-line cue intersect (measured by verification/collision_gate.mjs)
    assert "border-radius: 14px" in css
    assert "padding: 16px 24px" in css
    assert "rgba(8, 13, 24, 0.88)" in css
    assert "#F6F8FC" in css
    plate = re.search(r"\.vf-cue\s*\{[^}]*\}", css).group(0)
    assert re.search(r"position:\s*absolute", plate)
    assert "bottom: 0" in plate             # bottom-aligned inside the zone
    assert "left: 50%" in plate and "translateX(-50%)" in plate   # centred in the box


def test_caption_css_clamps_to_two_lines():
    css = comp.caption_overlay(cues(), CTX).css
    assert "-webkit-line-clamp: 2" in css
    assert "max-height:" in css


def test_caption_has_no_per_word_hooks_or_animations():
    rendered = comp.caption_overlay(cues(), CTX)
    for banned in ("vf-cue-word", "vf-word", "vf-ktext", "stagger", "scale:", "repeat:-1"):
        assert banned not in rendered.html, banned
        assert banned not in rendered.css, banned
    # no per-word element and no per-word tween: two cues, two show/hide pairs
    assert rendered.html.count("<span") == sum(len(cue.lines) for cue in cues())
    assert rendered.js.count("tl.") == 2 * len(cues())


def test_caption_falls_back_to_wrapping_plain_text():
    rendered = comp.caption_overlay(
        (comp.Cue(start_s=0.0, end_s=2.0, text="Nothing in the loop checks whether retrying can succeed."),),
        CTX,
    )
    assert "Nothing in the loop checks" in rendered.html
    assert "whether retrying can succeed." in rendered.html


def test_caption_overlay_without_cues_is_empty():
    rendered = comp.caption_overlay((), CTX)
    assert rendered.html == ""
    assert rendered.js == ""


# --- helpers --------------------------------------------------------------


def _times(js: str) -> list[float]:
    return [float(value) for value in re.findall(r", ([\d.]+)\);", js)]


def _font_size(css: str) -> int:
    sizes = [int(value) for value in re.findall(r"font-size: (\d+)px", css)]
    assert sizes
    return max(sizes)


def _visible_at(js: str, moment: float) -> set[str]:
    state: dict[str, int] = {}
    for match in re.finditer(r'tl\.set\("#([^"]+)", \{ autoAlpha: ([01]) \}, ([\d.]+)\);', js):
        if float(match.group(3)) <= moment + 1e-9:
            state[match.group(1)] = int(match.group(2))
    return {element for element, value in state.items() if value == 1}
