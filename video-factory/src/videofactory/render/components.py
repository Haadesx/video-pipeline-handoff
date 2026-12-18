"""The five deterministic visual components.

Each component is a pure function — ``(props, RenderContext) -> Rendered`` — that
returns the HTML for one layer, the CSS it needs, and GSAP statements that are
appended to the composition's **single** timeline. Nothing here reads a clock,
random numbers, the network or the DOM; every frame is a function of time.

Conventions:

* every element id is ``<scene-id>-<layer-index>-<slug>`` so ids stay unique
  across the assembled page (a duplicate id renders blank in the producer);
* timeline statements carry **absolute** video time (``ctx.start_s`` + a local
  offset), because there is exactly one timeline for the whole composition;
* text never uses ``<br>`` and transformed elements are block-level and sized;
* the visible end state is in the markup — the timeline animates *into* it.
"""

from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass, field
from typing import Callable, Mapping, Sequence

from .preset import CaptionLayout, load_preset, rgba
from .tokens import (
    BODY_MIN_PX,
    CAPTION_MIN_PX,
    COLORS,
    EDGE,
    FONT_MONO,
    FONT_PROSE,
    SERIES_COLORS,
    TYPE,
    Frame,
    base_css,
)


# --- primitives -----------------------------------------------------------


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def num(value: float) -> str:
    """A short, deterministic decimal literal (no scientific notation, no -0)."""
    if not math.isfinite(value):
        raise ValueError(f"non-finite timeline value: {value!r}")
    if abs(value) < 1e-9:
        return "0"
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def ident(value: str) -> str:
    """A CSS/JS-safe identifier fragment."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", str(value)).strip("-") or "x"


@dataclass(frozen=True)
class Cue:
    """One caption cue in **scene-relative** seconds.

    ``lines`` is the IR's pre-wrapped phrase body (at most two lines). It is
    empty for legacy/hand-written cues, which are wrapped from ``text`` with
    the production preset's limits.
    """

    start_s: float
    end_s: float
    text: str
    lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class RenderContext:
    scene_id: str
    start_s: float
    duration_s: float
    frame: Frame = field(default_factory=Frame)
    index: int = 0  # 0 = primary layer, 1.. = extras
    role: str = "primary"

    @property
    def prefix(self) -> str:
        return f"{ident(self.scene_id)}-{self.index}"

    @property
    def end_s(self) -> float:
        return self.start_s + self.duration_s

    def eid(self, slug: str) -> str:
        return f"{self.prefix}-{slug}"

    def js_name(self, slug: str) -> str:
        return f"vf_{ident(self.scene_id).replace('-', '_')}_{self.index}_{slug}"

    def at(self, local: float) -> str:
        return num(self.start_s + max(0.0, local))


@dataclass(frozen=True)
class Rendered:
    component: str
    html: str
    css: str
    js: str
    element_ids: tuple[str, ...] = ()

    def __bool__(self) -> bool:  # an empty renderer result is falsy
        return bool(self.html or self.js)


# --- shared CSS -----------------------------------------------------------


def _terminal_css() -> str:
    return f"""\
.vf-c--term {{ flex-direction: row; align-items: stretch; gap: 72px; }}
.vf-term-window {{
  flex: 0 0 63%; display: flex; flex-direction: column;
  background: {COLORS['panel']}; border: 1px solid {COLORS['hairline']};
  border-radius: 20px; overflow: hidden;
}}
.vf-term-bar {{ display: flex; align-items: center; gap: 20px; padding: 20px 28px;
  border-bottom: 1px solid {COLORS['hairline']}; }}
.vf-term-dots {{ display: flex; gap: 10px; }}
.vf-term-dots i {{ display: block; width: 14px; height: 14px; border-radius: 50%;
  background: {COLORS['hairline']}; }}
.vf-term-title {{ font-family: {FONT_MONO}; font-size: {TYPE['micro']}px;
  color: {COLORS['muted']}; }}
.vf-term-shell {{ margin-left: auto; font-family: {FONT_MONO}; font-size: 26px;
  color: {COLORS['muted']}; }}
.vf-term-body {{ padding: 26px 32px 30px; display: flex; flex-direction: column; gap: 16px; }}
.vf-term-line {{ display: flex; align-items: baseline; gap: 18px; flex: 1 1 auto; min-height: 0; }}
.vf-term-time {{ flex: 0 0 auto; font-family: {FONT_MONO}; font-size: {TYPE['micro']}px;
  color: {COLORS['muted']}; }}
.vf-term-mark {{ flex: 0 0 12px; display: block; width: 12px; height: 12px;
  border-radius: 3px; background: {COLORS['muted']}; transform: translateY(-2px); }}
.vf-term-line[data-kind="ok"] .vf-term-mark {{ background: {COLORS['success']}; }}
.vf-term-line[data-kind="fail"] .vf-term-mark {{ background: {COLORS['danger']}; }}
.vf-term-line[data-kind="warn"] .vf-term-mark {{ background: {COLORS['warn']}; }}
.vf-term-line[data-kind="info"] .vf-term-mark {{ background: {COLORS['accent']}; }}
.vf-term-text {{ font-family: {FONT_MONO}; font-size: {TYPE['body']}px;
  color: {COLORS['text']}; letter-spacing: -0.01em; }}
.vf-term-aside {{ flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0;
  justify-content: center; align-items: flex-start; gap: 26px; }}
.vf-term-counter-label {{ display: block; font-family: {FONT_MONO}; font-size: 30px;
  letter-spacing: 0.16em; line-height: 1.1; text-transform: uppercase; color: {COLORS['muted']}; }}
.vf-term-counter {{ display: block; font-family: {FONT_MONO}; font-size: 200px; font-weight: 700;
  line-height: 1.16; letter-spacing: -0.05em; color: {COLORS['accent']};
  font-variant-numeric: tabular-nums; }}
.vf-term-counter-rule {{ width: 168px; height: 4px; border-radius: 2px;
  background: {COLORS['hairline']}; }}
"""


def _chart_css() -> str:
    return f"""\
.vf-c--chart {{ flex-direction: column; gap: 18px; }}
.vf-chart-head {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 40px; }}
.vf-chart-titles {{ display: flex; flex-direction: column; gap: 10px; }}
.vf-chart-title {{ font-size: {TYPE['h2']}px; font-weight: 600; letter-spacing: -0.02em;
  color: {COLORS['text']}; }}
.vf-chart-legend {{ display: flex; gap: 30px; list-style: none; }}
.vf-chart-key {{ display: flex; align-items: center; gap: 12px; font-size: {TYPE['small']}px;
  color: {COLORS['muted']}; }}
.vf-chart-key i {{ display: block; width: 24px; height: 6px; border-radius: 3px; }}
.vf-chart-body {{ flex: 1 1 auto; display: flex; align-items: center; min-height: 0; }}
.vf-chart-svg {{ display: block; width: 100%; height: auto; overflow: visible; }}
.vf-chart-rule {{ stroke: {COLORS['hairline']}; stroke-width: 2; }}
.vf-chart-tick {{ font-family: {FONT_MONO}; font-size: 26px; fill: {COLORS['muted']}; }}
.vf-chart-value {{ font-family: {FONT_MONO}; font-size: {TYPE['body']}px; font-weight: 600;
  font-variant-numeric: tabular-nums; }}
.vf-chart-band rect {{ fill: rgba(76,194,255,0.10); stroke: rgba(76,194,255,0.55); stroke-dasharray: 6 6; }}
.vf-chart-band-label {{ font-family:"JetBrains Mono", monospace; font-size:22px; fill:#9AD9FF; letter-spacing:0.14em; }}
.vf-chart-foot {{ display: flex; align-items: baseline; justify-content: space-between; gap: 40px; }}
.vf-chart-x {{ font-family: {FONT_MONO}; font-size: 30px; color: {COLORS['muted']}; }}
.vf-chart-note {{ font-size: {TYPE['small']}px; color: {COLORS['muted']}; }}
"""


def _flow_css() -> str:
    # The callout sits BELOW the diagram band (nodes occupy centre 42 % ± 88 px) and above
    # the caption safe box, so it cannot collide with a node or a caption.
    CALLOUT_CSS = """
.vf-flow-callout { position: absolute; right: 96px; top: 640px; max-width: 720px;
  padding: 14px 22px; border-left: 3px solid #4CC2FF; background: rgba(12,16,21,0.86); }
.vf-flow-callout-text { font-family: 'Inter', sans-serif; font-size: 40px; font-weight: 600;
  line-height: 1.25; color: #F6F8FC; }
"""
    return CALLOUT_CSS + f"""\
.vf-c--flow {{ position: relative; }}
.vf-flow-svg {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
.vf-flow-connectors {{ opacity: 0; visibility: hidden; }}
.vf-flow-node {{
  position: absolute; display: flex; flex-direction: column; justify-content: center;
  align-items: flex-start; gap: 8px; padding: 18px 24px;
  background: {COLORS['panel']}; border: 1px solid {COLORS['hairline']};
  border-radius: 16px;
}}
.vf-flow-index {{ font-family: {FONT_MONO}; font-size: 24px; letter-spacing: 0.14em;
  color: {COLORS['muted']}; }}
.vf-flow-label {{ font-size: {TYPE['body']}px; font-weight: 600; letter-spacing: -0.015em;
  line-height: 1.1; color: {COLORS['text']}; white-space: normal; overflow-wrap: anywhere;
  max-width: 100%; }}
.vf-flow-node--terminal {{ border-color: {COLORS['warn']}; border-width: 2px; }}
.vf-flow-badge {{ font-family: {FONT_MONO}; font-size: 22px; letter-spacing: 0.16em;
  text-transform: uppercase; color: {COLORS['warn']}; }}
.vf-flow-edge {{ fill: none; stroke: {EDGE}; stroke-width: 6; stroke-linecap: round; stroke-opacity: 0.85; }}
.vf-flow-pulse {{ fill: none; stroke: #4CC2FF; stroke-width: 5; stroke-linecap: round; opacity: 0; visibility: hidden; }}
.vf-flow-packet {{ fill: #4CC2FF; opacity: 0; visibility: hidden; }}
.vf-flow-edge-label {{ font-size: 34px; fill: {COLORS['text']}; fill-opacity: 0.75; }}
.vf-flow-node--portrait {{ flex-direction: row; align-items: center; gap: 28px; }}
.vf-flow-text {{ display: flex; flex-direction: column; justify-content: center; gap: 10px;
  min-width: 0; flex: 1 1 auto; }}
.vf-flow-symbol {{ flex: 0 0 190px; display: flex; align-items: center; justify-content: center;
  background: rgba(76,194,255,0.07); border: 1px solid rgba(76,194,255,0.26); border-radius: 20px;
  color: #4CC2FF; }}
.vf-flow-symbol svg {{ display: block; width: 132px; height: 132px; fill: none;
  stroke: currentColor; stroke-width: 5; stroke-linecap: round; stroke-linejoin: round; }}
.vf-c--flow--portrait .vf-flow-edge {{ stroke-width: 8; stroke-opacity: 1; }}
.vf-c--flow--portrait .vf-flow-edge-label {{ fill-opacity: 1; font-weight: 500; }}
.vf-flow-callout--portrait {{ top: 64px; left: 24px; right: 24px; max-width: none; }}
"""


def _ktext_css() -> str:
    return f"""\
.vf-c--ktext {{ flex-direction: column; justify-content: center; align-items: flex-start; }}
.vf-c--ktext--extra {{ justify-content: flex-end; align-items: center; }}
.vf-ktext-lines {{ display: flex; flex-direction: column; gap: 20px; max-width: 100%; }}
.vf-ktext-line {{ font-size: {TYPE['display']}px; font-weight: 600; letter-spacing: -0.03em;
  line-height: 1.28; color: {COLORS['text']}; }}
.vf-ktext-line:last-child {{ color: {COLORS['accent']}; }}
.vf-ktext--n1 .vf-ktext-line {{ font-size: {TYPE['display']}px; }}
.vf-ktext--n2 .vf-ktext-line {{ font-size: 104px; }}
.vf-ktext--n3 .vf-ktext-line {{ font-size: 84px; }}
.vf-ktext-word {{ display: inline-block; }}
"""


def caption_layout_for(frame: Frame | None = None) -> CaptionLayout:
    """The preset's caption profile for this canvas (landscape unless portrait)."""
    frame = frame or Frame()
    loaded = load_preset()
    return loaded.caption_layout(loaded.profile_for(frame.width, frame.height))


def _wrap(text: str, layout: CaptionLayout) -> tuple[str, ...]:
    from ..audio.phrases import layout_lines

    lines = layout_lines(text, layout.max_chars_per_line, layout.max_lines)
    if lines is None:
        raise ValueError(
            f"caption text cannot be laid out in {layout.max_lines} lines of "
            f"{layout.max_chars_per_line} characters: {text!r}"
        )
    return lines


def _caption_css(layout: CaptionLayout | None = None, frame: Frame | None = None) -> str:
    """The caption band, pinned to the composition's own safe box.

    The band is a direct child of the composition root (``.vf-layer--caption``
    is ``inset: 0``); its left/width/bottom/height are absolute composition
    coordinates, so no content layer can drag it into the diagram.
    """
    frame = frame or Frame()
    layout = layout or caption_layout_for(frame)
    x0, y0, x1, y1 = layout.safe_box
    width = x1 - x0
    height = y1 - y0
    bottom = frame.height - y1
    plate = layout.plate
    line_px = layout.font_px * layout.line_height
    text_height = round(line_px * layout.max_lines, 1)
    if height < text_height + plate.pad_y * 2:
        raise ValueError(
            f"caption safe box is {height}px tall; {layout.max_lines} lines plus padding "
            f"need {text_height + plate.pad_y * 2:.1f}px"
        )
    return f"""\
/* Caption band — composition coordinates, safe box x {x0}..{x1}, y {y0}..{y1}. */
.vf-caption {{
  position: absolute; left: {x0}px; width: {width}px;
  bottom: {bottom}px; height: {height}px;
  display: flex; align-items: flex-end; justify-content: center;
  pointer-events: none;
}}
.vf-cue {{
  position: absolute; left: 50%; bottom: 0; transform: translateX(-50%);
  width: max-content; max-width: 100%;
  padding: {plate.pad_y}px {plate.pad_x}px;
  border-radius: {plate.radius}px;
  background: {rgba(plate.fill, plate.opacity)};
  opacity: 0; visibility: hidden;
  text-align: center;
}}
.vf-cue-text {{
  display: -webkit-box; -webkit-box-orient: vertical;
  -webkit-line-clamp: {layout.max_lines};
  overflow: hidden; max-height: {text_height}px;
}}
.vf-cue-line {{
  display: block; white-space: nowrap;
  font-size: {layout.font_px}px; font-weight: {layout.weight}; line-height: {layout.line_height};
  color: {layout.text_color};
}}
"""


# --- TerminalPanel --------------------------------------------------------


def terminal_panel(props: Mapping, ctx: RenderContext) -> Rendered:
    lines = props["lines"]
    counter = props["counter"]
    target = int(counter["to"])
    window_id = ctx.eid("window")
    aside_id = ctx.eid("aside")
    counter_id = ctx.eid("counter")

    digits = len(str(target))
    # the label sits directly above the counter: the number is sized so its glyph box
    # never climbs into the label's line box (measured by the collision gate)
    counter_size = 160 if digits <= 3 else (124 if digits == 4 else 96)

    body = []
    for position, line in enumerate(lines):
        body.append(
            f'          <div class="vf-term-line" id="{ctx.eid(f"line-{position}")}" '
            f'data-kind="{esc(line["kind"])}">\n'
            f'            <span class="vf-term-time">{esc(line["time"])}</span>\n'
            f'            <span class="vf-term-mark"></span>\n'
            f'            <span class="vf-term-text">{esc(line["text"])}</span>\n'
            f"          </div>"
        )

    markup = f"""\
      <div class="vf-c vf-c--term" id="{ctx.eid('root')}" data-component="TerminalPanel">
        <div class="vf-term-window" id="{window_id}">
          <div class="vf-term-bar">
            <span class="vf-term-dots"><i></i><i></i><i></i></span>
            <span class="vf-term-title">{esc(props['title'])}</span>
            <span class="vf-term-shell">bash</span>
          </div>
          <div class="vf-term-body">
{chr(10).join(body)}
          </div>
        </div>
        <div class="vf-term-aside" id="{aside_id}">
          <div class="vf-term-counter-label">{esc(counter['label'])}</div>
          <span class="vf-term-counter" id="{counter_id}" data-counter-to="{target}"
            style="font-size: {counter_size}px">{target}</span>
          <div class="vf-term-counter-rule"></div>
        </div>
      </div>"""

    stagger = min(0.22, max(0.08, (ctx.duration_s - 1.0) / max(1, len(lines))))
    count_duration = max(0.6, min(1.6, ctx.duration_s - 0.8))
    variable = ctx.js_name("counter")

    statements = [
        f'tl.from("#{window_id}", {{ y: 26, duration: 0.55, ease: "power3.out" }}, '
        f"{ctx.at(0.05)});",
        f'tl.from("#{aside_id}", {{ y: 18, duration: 0.55, ease: "power3.out" }}, '
        f"{ctx.at(0.15)});",
    ]
    for position in range(len(lines)):
        statements.append(
            _enter(
                ctx,
                f'"#{ctx.eid(f"line-{position}")}"',
                "y: 16",
                duration=0.45,
                ease="power3.out",
                at=0.30 + position * stagger,
            )
        )
    statements.append(
        f"var {variable} = {{ v: 0 }};"
    )
    statements.append(
        f"tl.fromTo({variable}, {{ v: 0 }}, {{ v: {target}, duration: {num(count_duration)}, "
        f'ease: "power2.out", onUpdate: function () {{ '
        f'document.getElementById("{counter_id}").textContent = '
        f'String(Math.round({variable}.v)); }} }}, {ctx.at(0.45)});'
    )

    for pulse_s in (props.get("reveal") or {}).get("pulses") or ():
        statements.append(
            f'tl.to("#{counter_id}", {{ scale: 1.06, duration: 0.2, ease: "power2.out" }}, '
            f"{ctx.at(float(pulse_s))});"
        )
        statements.append(
            f'tl.to("#{counter_id}", {{ scale: 1, duration: 0.28, ease: "power2.inOut" }}, '
            f"{ctx.at(float(pulse_s) + 0.2)});"
        )

    return Rendered(
        component="TerminalPanel",
        html=markup,
        css=_terminal_css(),
        js="\n".join(statements),
        element_ids=tuple(
            [window_id, aside_id, counter_id]
            + [ctx.eid(f"line-{position}") for position in range(len(lines))]
        ),
    )


# --- MetricLineChart ------------------------------------------------------

CHART_VIEW_WIDTH = 1728
CHART_VIEW_HEIGHT = 520
CHART_PAD_LEFT = 96
CHART_PAD_RIGHT = 190
CHART_PAD_TOP = 46
CHART_PAD_BOTTOM = 30


def _format_value(value: float) -> str:
    return f"{float(value):.1f}"


def _axis(series: Sequence[Mapping]) -> tuple[float, float]:
    values = [float(point) for item in series for point in item["points"]]
    low, high = min(values), max(values)
    if high - low < 1e-9:
        high = low + 1.0
    padding = (high - low) * 0.14
    low, high = low - padding, high + padding
    if min(values) >= 0.0 and low < 0.0:
        # a cost or count axis never reads negative at the origin
        low = 0.0
    return low, high


def _polyline(points: Sequence[float], low: float, high: float) -> tuple[str, float, tuple[float, float]]:
    count = len(points)
    width = CHART_VIEW_WIDTH - CHART_PAD_LEFT - CHART_PAD_RIGHT
    height = CHART_VIEW_HEIGHT - CHART_PAD_TOP - CHART_PAD_BOTTOM
    coords: list[tuple[float, float]] = []
    for index, value in enumerate(points):
        x = CHART_PAD_LEFT + width * (index / (count - 1) if count > 1 else 0.5)
        y = CHART_PAD_TOP + height * (1.0 - (float(value) - low) / (high - low))
        coords.append((x, y))
    length = sum(
        math.dist(coords[index], coords[index + 1]) for index in range(len(coords) - 1)
    )
    path = " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)
    return path, length, coords[-1]


def metric_line_chart(props: Mapping, ctx: RenderContext) -> Rendered:
    series = props["series"]
    # A chart that draws every series in the first second and then holds for twenty
    # is the definition of a static scene. ``reveal`` lets the beat planner spread
    # the argument across the scene: one series per beat, values, then a highlight.
    reveal = props.get("reveal") or {}
    series_times = [float(t) for t in reveal.get("series") or ()]

    def _reveal_time(key: str, default: float) -> float:
        try:
            return float(reveal[key])
        except (KeyError, TypeError, ValueError):
            return default
    low, high = _axis(series)
    rule_ids = [ctx.eid(f"rule-{index}") for index in range(4)]

    rules = []
    for index in range(4):
        y = CHART_PAD_TOP + (CHART_VIEW_HEIGHT - CHART_PAD_TOP - CHART_PAD_BOTTOM) * index / 3
        value = high - (high - low) * index / 3
        rules.append(
            f'          <line class="vf-chart-rule" x1="{CHART_PAD_LEFT}" y1="{y:.2f}" '
            f'x2="{CHART_VIEW_WIDTH - CHART_PAD_RIGHT}" y2="{y:.2f}" />\n'
            f'          <text class="vf-chart-tick" x="{CHART_PAD_LEFT - 24}" y="{y + 8:.2f}" '
            f'text-anchor="end">{_format_value(value)}</text>'
        )

    legend = []
    lines = []
    values = []
    statements = []
    title_id = ctx.eid("title")
    if _opening(ctx):
        statements.append(
            _enter(ctx, f'"#{title_id}"', "y: 14", duration=0.5, ease="power3.out", at=0.0)
        )
    for index, item in enumerate(series):
        color = SERIES_COLORS[item["color_key"]]
        path, length, (last_x, last_y) = _polyline(item["points"], low, high)
        line_id = ctx.eid(f"line-{index}")
        value_id = ctx.eid(f"value-{index}")
        variable = ctx.js_name(f"value_{index}")
        target = float(item["points"][-1])

        legend.append(
            f'        <li class="vf-chart-key" data-key="{index}" '
            f'style="color: {COLORS["muted"]}"><i style="background: {color}"></i>'
            f"{esc(item['name'])}</li>"
        )
        lines.append(
            f'          <polyline class="vf-chart-line" id="{line_id}" data-series="{index}" '
            f'points="{path}" fill="none" stroke="{color}" stroke-width="8" '
            f'stroke-linecap="round" stroke-linejoin="round" '
            f'stroke-dasharray="{length:.2f}" stroke-dashoffset="{length:.2f}" />'
        )
        values.append(
            f'          <text class="vf-chart-value" id="{value_id}" x="{last_x + 26:.2f}" '
            f'y="{last_y + 12:.2f}" fill="{color}" text-anchor="start">'
            f"{_format_value(target)}</text>"
        )

        draw_at = series_times[index] if index < len(series_times) else 0.35 + index * 0.18
        statements.append(
            f'tl.fromTo("#{line_id}", {{ strokeDashoffset: {length:.2f} }}, '
            f'{{ strokeDashoffset: 0, duration: 0.9, ease: "power2.inOut" }}, '
            f"{ctx.at(draw_at)});"
        )
        statements.append(f"var {variable} = {{ v: 0 }};")
        statements.append(
            f"tl.fromTo({variable}, {{ v: 0 }}, {{ v: {num(target)}, duration: 0.9, "
            f'ease: "power2.out", onUpdate: function () {{ '
            f'document.getElementById("{value_id}").textContent = '
            f'({variable}.v).toFixed(1); }} }}, '
            f"{ctx.at(_reveal_time('values', 0.35 + index * 0.18))});"
        )

    highlight_markup = ""
    if "highlight" in reveal:
        band_id = ctx.eid("band")
        x0 = float(reveal.get("highlight_from", 0.60)) * CHART_VIEW_WIDTH
        x1 = float(reveal.get("highlight_to", 0.94)) * CHART_VIEW_WIDTH
        band_label = str(reveal.get("highlight_label") or "")
        highlight_markup = (
            f'          <g class="vf-chart-band" id="{band_id}">\n'
            f'            <rect x="{x0:.2f}" y="{CHART_PAD_TOP}" width="{x1 - x0:.2f}" '
            f'height="{CHART_VIEW_HEIGHT - CHART_PAD_TOP - CHART_PAD_BOTTOM}" rx="10" />\n'
            + (f'            <text class="vf-chart-band-label" x="{x0 + 22:.2f}" '
               f'y="{CHART_VIEW_HEIGHT - CHART_PAD_BOTTOM - 18:.2f}" text-anchor="start">'
               f'{esc(band_label)}</text>\n' if band_label else "")
            + '          </g>\n'
        )
        statements.append(
            f'tl.fromTo("#{band_id}", {{ opacity: 0, immediateRender: true }}, '
            f'{{ opacity: 1, duration: 0.32, ease: "power2.out" }}, '
            f"{ctx.at(float(reveal['highlight']))});"
        )

    markup = f"""\
      <div class="vf-c vf-c--chart" id="{ctx.eid('root')}" data-component="MetricLineChart">
        <div class="vf-chart-head">
          <div class="vf-chart-titles">
            <h2 class="vf-chart-title" id="{title_id}">{esc(props['title'])}</h2>
            <span class="vf-chart-note" id="{ctx.eid('note')}">{esc(props['note'])}</span>
          </div>
          <ul class="vf-chart-legend">
{chr(10).join(legend)}
          </ul>
        </div>
        <div class="vf-chart-body">
          <svg class="vf-chart-svg" viewBox="0 0 {CHART_VIEW_WIDTH} {CHART_VIEW_HEIGHT}"
            preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false">
{chr(10).join(rules)}
{chr(10).join(lines)}
{chr(10).join(values)}
{highlight_markup}          </svg>
        </div>
        <div class="vf-chart-foot">
          <span class="vf-chart-x">{esc(props['x_label'])}</span>
        </div>
      </div>"""

    element_ids = tuple(
        [ctx.eid("root"), ctx.eid("note"), title_id]
        + [ctx.eid(f"line-{index}") for index in range(len(series))]
        + [ctx.eid(f"value-{index}") for index in range(len(series))]
        + rule_ids
    )
    return Rendered(
        component="MetricLineChart",
        html=markup,
        css=_chart_css(),
        js="\n".join(statements),
        element_ids=element_ids,
    )


# --- FlowDiagram ----------------------------------------------------------


def _cubic(p0, p1, p2, p3, t: float) -> tuple[float, float]:
    u = 1.0 - t
    x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0]
    y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]
    return x, y


def _cubic_length(p0, p1, p2, p3, samples: int = 40) -> float:
    points = [_cubic(p0, p1, p2, p3, step / samples) for step in range(samples + 1)]
    return sum(math.dist(points[index], points[index + 1]) for index in range(samples))


def _opening(ctx: RenderContext) -> bool:
    return ctx.start_s <= 1e-6


def _enter(
    ctx: RenderContext,
    selector: str,
    motion: str,
    *,
    duration: float,
    ease: str,
    at: float,
    extra: str = "",
) -> str:
    if _opening(ctx):
        return (
            f"tl.fromTo({selector}, {{ {motion}, opacity: 0.9 }}, "
            f'{{ y: 0, opacity: 1, duration: {num(duration)}, ease: "{ease}"{extra} }}, '
            f"{ctx.at(at)});"
        )
    return (
        f"tl.from({selector}, {{ {motion}, opacity: 0, duration: {num(duration)}, "
        f'ease: "{ease}"{extra} }}, {ctx.at(at)});'
    )


def _terminal_node(nodes: Sequence[Mapping], edges: Sequence[Mapping], explicit) -> str:
    if explicit:
        return explicit
    sources = {edge["from"] for edge in edges}
    sinks = [node["id"] for node in nodes if node["id"] not in sources]
    if sinks:
        return sinks[-1]
    return nodes[-1]["id"]


_STOP_WORDS = ("stop", "halt", "fail", "escalat", "abort", "block", "reject", "error", "dead end")


def _stop_semantic(node: Mapping) -> bool:
    text = f"{node['id']} {node['label']}".lower()
    return any(word in text for word in _STOP_WORDS)


_SYMBOL_RULES = (
    ("neighbour", "neighbours"),
    ("neighbor", "neighbours"),
    ("router", "router"),
    ("channel", "channel"),
    ("queue", "queue"),
    ("stream", "play"),
    ("listen", "listen"),
    ("silence", "pause"),
    ("wait", "pause"),
    ("talk", "voice"),
    ("phone", "phone"),
    ("device", "device"),
    ("bandwidth", "pipe"),
    ("pipe", "pipe"),
    ("speed", "gauge"),
    ("signal", "signal"),
    ("radio", "signal"),
    ("stop", "stop"),
    ("fail", "stop"),
    ("block", "stop"),
)

_SYMBOLS: dict[str, str] = {
    "router": (
        '<rect x="22" y="52" width="52" height="24" rx="7"/>'
        '<path d="M48 52 V36"/>'
        '<path d="M34 27 a19 19 0 0 1 28 0"/>'
        '<path d="M27 18 a29 29 0 0 1 42 0"/>'
        '<circle cx="33" cy="64" r="2.6" fill="currentColor" stroke="none"/>'
    ),
    "neighbours": (
        '<rect x="12" y="47" width="27" height="29" rx="6"/>'
        '<rect x="57" y="47" width="27" height="29" rx="6"/>'
        '<path d="M25.5 47 V33"/><path d="M70.5 47 V33"/>'
        '<path d="M19 26 a10 10 0 0 1 13 0"/>'
        '<path d="M64 26 a10 10 0 0 1 13 0"/>'
        '<circle cx="25.5" cy="63" r="2.6" fill="currentColor" stroke="none"/>'
        '<circle cx="70.5" cy="63" r="2.6" fill="currentColor" stroke="none"/>'
    ),
    "channel": (
        '<rect x="14" y="40" width="68" height="22" rx="11"/>'
        '<path d="M26 51 H70" stroke-dasharray="7 7"/>'
        '<path d="M22 30 V22"/><path d="M48 30 V18"/><path d="M74 30 V22"/>'
    ),
    "queue": (
        '<rect x="18" y="21" width="60" height="14" rx="7"/>'
        '<rect x="18" y="41" width="48" height="14" rx="7"/>'
        '<rect x="18" y="61" width="36" height="14" rx="7"/>'
    ),
    "play": (
        '<circle cx="48" cy="48" r="30"/>'
        '<path d="M42 36 L62 48 L42 60 Z"/>'
    ),
    "listen": (
        '<circle cx="32" cy="48" r="7"/>'
        '<path d="M46 34 a17 17 0 0 1 0 28"/>'
        '<path d="M57 26 a29 29 0 0 1 0 44"/>'
        '<path d="M68 18 a41 41 0 0 1 0 60"/>'
    ),
    "pause": (
        '<rect x="32" y="26" width="10" height="44" rx="5"/>'
        '<rect x="54" y="26" width="10" height="44" rx="5"/>'
    ),
    "voice": (
        '<path d="M22 24 h40 a10 10 0 0 1 10 10 v18 a10 10 0 0 1 -10 10 h-24 l-14 12 v-12 h-2 a10 10 0 0 1 -10 -10 v-18 a10 10 0 0 1 10 -10 z"/>'
        '<path d="M34 44 h18"/>'
    ),
    "phone": (
        '<rect x="35" y="14" width="26" height="68" rx="7"/>'
        '<path d="M43 21 h10"/>'
        '<circle cx="48" cy="74" r="2.6" fill="currentColor" stroke="none"/>'
    ),
    "device": (
        '<rect x="20" y="26" width="56" height="42" rx="6"/>'
        '<path d="M40 78 h16"/>'
        '<path d="M48 68 V78"/>'
    ),
    "pipe": (
        '<rect x="12" y="36" width="72" height="24" rx="12"/>'
        '<path d="M26 48 H66"/>'
        '<path d="M58 42 l8 6 -8 6"/>'
    ),
    "gauge": (
        '<path d="M20 68 a28 28 0 0 1 56 0"/>'
        '<path d="M48 68 L66 40"/>'
        '<circle cx="48" cy="68" r="4" fill="currentColor" stroke="none"/>'
        '<path d="M20 76 H76"/>'
    ),
    "signal": (
        '<circle cx="48" cy="70" r="5" fill="currentColor" stroke="none"/>'
        '<path d="M33 55 a21 21 0 0 1 30 0"/>'
        '<path d="M25 44 a33 33 0 0 1 46 0"/>'
        '<path d="M17 33 a45 45 0 0 1 62 0"/>'
    ),
    "stop": (
        '<path d="M33 20 h30 l15 15 v26 l-15 15 h-30 l-15 -15 v-26 z"/>'
        '<path d="M34 48 H62"/>'
    ),
    "stage": (
        '<path d="M48 18 L80 48 L48 78 L16 48 Z"/>'
        '<circle cx="48" cy="48" r="7" fill="currentColor" stroke="none"/>'
    ),
}


def _symbol_for(node: Mapping) -> tuple[str, str]:
    text = f"{node['id']} {node['label']}".lower()
    for needle, name in _SYMBOL_RULES:
        if needle in text:
            return name, _SYMBOLS[name]
    return "stage", _SYMBOLS["stage"]


FLOW_LAYER_BOTTOM = 250


def _portrait_flow(props: Mapping, ctx: RenderContext, nodes: Sequence[Mapping], edges: Sequence[Mapping], terminal: str) -> Rendered:
    content_w = ctx.frame.content_width
    layer_h = ctx.frame.height - ctx.frame.margin - FLOW_LAYER_BOTTOM
    gap = 88.0
    card_h = min(300.0, (layer_h - gap * (len(nodes) - 1)) / len(nodes))
    top = max(0.0, (layer_h - (card_h * len(nodes) + gap * (len(nodes) - 1))) / 2)
    centre_x = content_w / 2
    rows = {node["id"]: top + index * (card_h + gap) for index, node in enumerate(nodes)}
    bottoms = {node_id: y + card_h for node_id, y in rows.items()}
    order = {node["id"]: index for index, node in enumerate(nodes)}

    node_times = [float(t) for t in (props.get("reveal") or {}).get("nodes") or ()]
    node_step = min(0.12, max(0.04, (ctx.duration_s - 0.9) / max(1, len(nodes))))
    node_len = 0.40
    connectors_at = 0.06 + node_step * (len(nodes) - 1) + node_len + 0.04
    edge_step = min(0.18, max(0.06, (ctx.duration_s - connectors_at - 0.55) / max(1, len(edges))))

    callouts = [(float(t), str(text)) for t, text in (props.get("reveal") or {}).get("callouts") or ()]
    callout_ids = [ctx.eid(f"callout-{i}") for i in range(len(callouts))]
    callout_boxes = [
        f'        <div class="vf-flow-callout vf-flow-callout--portrait" id="{callout_ids[i]}" '
        f'style="opacity: 0; visibility: hidden">'
        f'<span class="vf-flow-callout-text">{esc(text)}</span></div>'
        for i, (_when, text) in enumerate(callouts)
    ]

    boxes = []
    statements = []
    for position, node in enumerate(nodes):
        y = rows[node["id"]]
        marked = node["id"] == terminal and (
            _stop_semantic(node) or props.get("terminal") == node["id"]
        )
        modifier = " vf-flow-node--terminal" if marked else ""
        badge = (
            '\n            <span class="vf-flow-badge">stop</span>'
            if node["id"] == terminal and _stop_semantic(node)
            else ""
        )
        symbol_name, symbol = _symbol_for(node)
        boxes.append(
            f'        <div class="vf-flow-node vf-flow-node--portrait{modifier}" '
            f'id="{ctx.eid(f"node-{position}")}" data-node="{esc(node["id"])}" '
            f'data-symbol="{symbol_name}" '
            f'style="left: 0.00px; top: {y:.2f}px; width: {content_w:.2f}px; height: {card_h:.2f}px; '
            f'padding: 20px 24px">\n'
            f'          <div class="vf-flow-symbol" style="height: 190.00px; width: 190.00px">\n'
            f'            <svg viewBox="0 0 96 96" aria-hidden="true" focusable="false">{symbol}</svg>\n'
            f"          </div>\n"
            f'          <div class="vf-flow-text">\n'
            f'            <span class="vf-flow-index" style="font-size: 28px">{position + 1:02d}</span>\n'
            f'            <span class="vf-flow-label" style="font-size: 44px">{esc(node["label"])}</span>{badge}\n'
            f"          </div>\n"
            f"        </div>"
        )
        when = node_times[position] if position < len(node_times) else 0.06 + position * node_step
        statements.append(
            _enter(
                ctx,
                f'"#{ctx.eid(f"node-{position}")}"',
                "y: 18",
                duration=node_len,
                ease="power3.out",
                at=when,
            )
        )

    for index, (when, _text) in enumerate(callouts):
        callout_id = callout_ids[index]
        statements.append(
            f'tl.fromTo("#{callout_id}", {{ autoAlpha: 0, y: 14 }}, '
            f'{{ autoAlpha: 1, y: 0, duration: 0.32, ease: "power2.out" }}, {ctx.at(when)});'
        )
        next_at = callouts[index + 1][0] if index + 1 < len(callouts) else ctx.duration_s
        hold = max(0.45, min(2.4, next_at - when - 0.32))
        statements.append(
            f'tl.to("#{callout_id}", {{ autoAlpha: 0, duration: 0.22 }}, {ctx.at(when + 0.32 + hold)});'
        )

    statements.append(
        f'tl.set("#{ctx.eid("connectors")}", {{ autoAlpha: 1 }}, '
        f'{ctx.at((props.get("reveal") or {}).get("connectors", connectors_at))});'
    )

    paths = []
    labels = []
    packets = []
    for position, edge in enumerate(edges):
        source = edge["from"]
        target = edge["to"]
        forward = order[target] > order[source]
        adjacent = abs(order[target] - order[source]) == 1

        if forward:
            start = (centre_x if adjacent else content_w - 30, bottoms[source])
            end = (centre_x if adjacent else content_w - 30, rows[target])
            bow = 70 if adjacent else 24
            p1 = (start[0] + bow, start[1] + 34)
            p2 = (end[0] + bow, end[1] - 34)
            label_x = centre_x + 88 if adjacent else content_w - 14
            anchor = "start" if adjacent else "end"
        else:
            start = (centre_x if adjacent else 30, rows[source])
            end = (centre_x if adjacent else 30, bottoms[target])
            bow = 70 if adjacent else 24
            p1 = (start[0] - bow, start[1] - 34)
            p2 = (end[0] - bow, end[1] + 34)
            label_x = centre_x - 88 if adjacent else 14
            anchor = "end" if adjacent else "start"

        label_y = (start[1] + end[1]) / 2 + 12
        edge_id = ctx.eid(f"edge-{position}")
        label_id = ctx.eid(f"edge-label-{position}")
        packet_id = ctx.eid(f"packet-{position}")
        path = (
            f"M {start[0]:.2f} {start[1]:.2f} C {p1[0]:.2f} {p1[1]:.2f}, "
            f"{p2[0]:.2f} {p2[1]:.2f}, {end[0]:.2f} {end[1]:.2f}"
        )
        length = _cubic_length(start, p1, p2, end)
        paths.append(
            f'          <path class="vf-flow-edge" id="{edge_id}" d="{path}" '
            f'marker-end="url(#{ctx.eid("arrow")})" stroke-dasharray="{length:.2f}" '
            f'stroke-dashoffset="{length:.2f}" />'
        )
        packets.append(
            f'          <circle class="vf-flow-packet" id="{packet_id}" '
            f'cx="{start[0]:.2f}" cy="{start[1]:.2f}" r="9" />'
        )
        labels.append(
            f'          <text class="vf-flow-edge-label" id="{label_id}" x="{label_x:.2f}" '
            f'y="{label_y:.2f}" text-anchor="{anchor}" style="font-size: 30px">'
            f'{esc(edge["label"])}</text>'
            if str(edge["label"]).strip()
            else ""
        )
        statements.append(
            f'tl.fromTo("#{edge_id}", {{ strokeDashoffset: {length:.2f} }}, '
            f'{{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, '
            f"{ctx.at(connectors_at + 0.06 + position * edge_step)});"
        )
        statements.append(
            _enter(
                ctx,
                f'"#{label_id}"',
                "y: 10",
                duration=0.3,
                ease="power2.out",
                at=connectors_at + 0.10 + position * edge_step,
            )
        )
        packet_at = connectors_at + 0.35 + position * edge_step
        if packet_at < ctx.duration_s - 0.2:
            travel = max(0.9, min(1.6, ctx.duration_s * 0.22))
            cycles = max(0, int((ctx.duration_s - packet_at) / travel) - 1)
            variable = ctx.js_name(f"packet_{position}")
            statements.append(f"var {variable} = {{ p: 0 }};")
            statements.append(f'tl.set("#{packet_id}", {{ autoAlpha: 1 }}, {ctx.at(packet_at)});')
            statements.append(
                f"tl.fromTo({variable}, {{ p: 0 }}, {{ p: 1, duration: {num(travel)}, ease: \"none\", "
                f"repeat: {cycles}, onUpdate: function () {{ "
                f"var p = {variable}.p, u = 1 - p; "
                f"var x = u*u*u*{num(start[0])} + 3*u*u*p*{num(p1[0])} + 3*u*p*p*{num(p2[0])} + p*p*p*{num(end[0])}; "
                f"var y = u*u*u*{num(start[1])} + 3*u*u*p*{num(p1[1])} + 3*u*p*p*{num(p2[1])} + p*p*p*{num(end[1])}; "
                f'var dot = document.getElementById("{packet_id}"); '
                f'dot.setAttribute("cx", x.toFixed(2)); dot.setAttribute("cy", y.toFixed(2)); }} }}, '
                f"{ctx.at(packet_at)});"
            )

    focus_times = [float(t) for t in (props.get("reveal") or {}).get("focus") or ()]
    if focus_times and nodes:
        node_ids = [ctx.eid(f"node-{position}") for position in range(len(nodes))]
        for index, time_s in enumerate(focus_times):
            focused = index % len(node_ids)
            hold_until = focus_times[index + 1] if index + 1 < len(focus_times) else ctx.duration_s
            others = [f"#{node_id}" for node_id in node_ids if node_id != node_ids[focused]]
            others_sel = others[0] if len(others) == 1 else ",".join(others)
            statements.append(
                f'tl.to("{others_sel}", {{ opacity: 0.35, duration: 0.28, ease: "power1.out" }}, '
                f"{ctx.at(time_s)});"
            )
            statements.append(
                f'tl.to("#{node_ids[focused]}", {{ scale: 1.02, duration: 0.28, ease: "power2.out" }}, '
                f"{ctx.at(time_s)});"
            )
            statements.append(
                f'tl.to("{others_sel}", {{ opacity: 1, duration: 0.3 }}, {ctx.at(hold_until - 0.3)});'
            )
            statements.append(
                f'tl.to("#{node_ids[focused]}", {{ scale: 1, duration: 0.3 }}, {ctx.at(hold_until - 0.3)});'
            )

    markup = f"""\
      <div class="vf-c vf-c--flow vf-c--flow--portrait" id="{ctx.eid('root')}" data-component="FlowDiagram"
        data-terminal="{esc(terminal)}">
        <svg class="vf-flow-svg" viewBox="0 0 {content_w} {num(layer_h)}"
          preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false">
          <defs>
            <marker id="{ctx.eid('arrow')}" markerWidth="16" markerHeight="16" refX="12" refY="7"
              orient="auto" markerUnits="userSpaceOnUse">
              <path d="M 0 0 L 14 7 L 0 14 z" fill="{EDGE}" />
            </marker>
          </defs>
          <g class="vf-flow-connectors" id="{ctx.eid('connectors')}">
{chr(10).join(paths)}
{chr(10).join(labels)}
{chr(10).join(packets)}
          </g>
        </svg>
{chr(10).join(boxes)}
{chr(10).join(callout_boxes)}
      </div>"""

    element_ids = tuple(
        [ctx.eid("root"), ctx.eid("connectors")]
        + callout_ids
        + [ctx.eid(f"node-{position}") for position in range(len(nodes))]
        + [ctx.eid(f"edge-{position}") for position in range(len(edges))]
        + [ctx.eid(f"edge-label-{position}") for position in range(len(edges))]
        + [ctx.eid(f"packet-{position}") for position in range(len(edges))]
    )
    return Rendered(
        component="FlowDiagram",
        html=markup,
        css=_flow_css(),
        js="\n".join(statements),
        element_ids=element_ids,
    )


def flow_diagram(props: Mapping, ctx: RenderContext) -> Rendered:
    nodes = props["nodes"]
    edges = props["edges"]
    terminal = _terminal_node(nodes, edges, props.get("terminal"))

    content_w = ctx.frame.content_width
    content_h = ctx.frame.content_height
    portrait = ctx.frame.width < ctx.frame.height
    if portrait:
        return _portrait_flow(props, ctx, nodes, edges, terminal)
    label_px = 28 if portrait else TYPE["body"]
    gap = 40.0 if portrait else 80.0
    box_w = (content_w - gap * (len(nodes) - 1)) / len(nodes)
    box_h = 190.0 if portrait else 176.0
    centre_y = content_h * 0.42
    top = centre_y - box_h / 2

    positions = {node["id"]: (index * (box_w + gap), top) for index, node in enumerate(nodes)}
    order = {node["id"]: index for index, node in enumerate(nodes)}

    node_times = [float(t) for t in (props.get("reveal") or {}).get("nodes") or ()]

    node_step = min(0.12, max(0.04, (ctx.duration_s - 0.9) / max(1, len(nodes))))
    node_len = 0.40
    connectors_at = 0.06 + node_step * (len(nodes) - 1) + node_len + 0.04
    edge_step = min(0.18, max(0.06, (ctx.duration_s - connectors_at - 0.55) / max(1, len(edges))))

    callouts = [(float(t), str(text)) for t, text in (props.get("reveal") or {}).get("callouts") or ()]
    callout_ids = [ctx.eid(f"callout-{i}") for i in range(len(callouts))]

    callout_boxes = [
        f'        <div class="vf-flow-callout" id="{callout_ids[i]}" '
        f'style="opacity: 0; visibility: hidden">'
        f'<span class="vf-flow-callout-text">{esc(text)}</span></div>'
        for i, (_when, text) in enumerate(callouts)
    ]

    boxes = []
    statements = []
    for position, node in enumerate(nodes):
        x, y = positions[node["id"]]
        marked = node["id"] == terminal and (
            _stop_semantic(node) or props.get("terminal") == node["id"]
        )
        modifier = " vf-flow-node--terminal" if marked else ""
        badge = (
            '\n            <span class="vf-flow-badge">stop</span>'
            if node["id"] == terminal and _stop_semantic(node)
            else ""
        )
        boxes.append(
            f'        <div class="vf-flow-node{modifier}" id="{ctx.eid(f"node-{position}")}" '
            f'data-node="{esc(node["id"])}" '
            f'style="left: {x:.2f}px; top: {y:.2f}px; width: {box_w:.2f}px; height: {box_h:.2f}px; '
            f'padding: {"14px 16px" if portrait else "18px 24px"}">\n'
            f'          <span class="vf-flow-index">{position + 1:02d}</span>\n'
            f'          <span class="vf-flow-label" style="font-size: {label_px}px">{esc(node["label"])}</span>{badge}\n'
            f"        </div>"
        )
        statements.append(
            _enter(
                ctx,
                f'"#{ctx.eid(f"node-{position}")}"',
                "y: 26",
                duration=node_len,
                ease="power3.out",
                at=node_times[position] if position < len(node_times) else 0.06 + position * node_step,
            )
        )

    # A new statement every beat: each plate carries one proposition from the narration,
    # appears in free space under the diagram, and NEVER coexists with the previous plate.
    for index, (when, _text) in enumerate(callouts):
        ident = callout_ids[index]
        statements.append(
            f'tl.fromTo("#{ident}", {{ autoAlpha: 0, y: 14 }}, '
            f'{{ autoAlpha: 1, y: 0, duration: 0.32, ease: "power2.out" }}, {ctx.at(when)});'
        )
        # A plate lives ~2.4 s and always leaves: an unbounded last plate collided with the
        # closing kinetic type (measured 21,899 px²) because it never faded.
        next_at = callouts[index + 1][0] if index + 1 < len(callouts) else ctx.duration_s
        hold = max(0.45, min(2.4, next_at - when - 0.32))
        statements.append(
            f'tl.to("#{ident}", {{ autoAlpha: 0, duration: 0.22 }}, {ctx.at(when + 0.32 + hold)});'
        )

    # The connector layer stays hidden until every node is on screen: an arrow
    # must never be drawn to a box the viewer cannot see yet.
    statements.append(
        f'tl.set("#{ctx.eid("connectors")}", {{ autoAlpha: 1 }}, '
        f'{ctx.at((props.get("reveal") or {}).get("connectors", connectors_at))});'
    )

    paths = []
    labels = []
    for position, edge in enumerate(edges):
        source_index = order[edge["from"]]
        target_index = order[edge["to"]]
        sx, sy = positions[edge["from"]]
        tx, ty = positions[edge["to"]]
        near = abs(source_index - target_index) == 1

        if near and target_index > source_index:
            start = (sx + box_w, centre_y)
            end = (tx, centre_y)
            p0, p1, p2, p3 = start, (start[0] + 24, centre_y - 44), (end[0] - 24, centre_y - 44), end
            label_x, label_y = (start[0] + end[0]) / 2, top - 40
        elif near:
            start = (sx, centre_y)
            end = (tx + box_w, centre_y)
            p0, p1, p2, p3 = start, (start[0] - 24, centre_y - 44), (end[0] + 24, centre_y - 44), end
            label_x, label_y = (start[0] + end[0]) / 2, top - 40
        elif target_index > source_index:
            start = (sx + box_w / 2, top)
            end = (tx + box_w / 2, top)
            lift = top - 96
            p0, p1, p2, p3 = start, (start[0], lift), (end[0], lift), end
            label_x, label_y = (start[0] + end[0]) / 2, lift - 12
        else:
            start = (sx + box_w / 2, top + box_h)
            end = (tx + box_w / 2, top + box_h)
            drop = top + box_h + 96
            p0, p1, p2, p3 = start, (start[0], drop), (end[0], drop), end
            label_x, label_y = (start[0] + end[0]) / 2, drop - 14

        length = _cubic_length(p0, p1, p2, p3)
        edge_id = ctx.eid(f"edge-{position}")
        label_id = ctx.eid(f"edge-label-{position}")
        path = (
            f"M {p0[0]:.2f} {p0[1]:.2f} C {p1[0]:.2f} {p1[1]:.2f}, "
            f"{p2[0]:.2f} {p2[1]:.2f}, {p3[0]:.2f} {p3[1]:.2f}"
        )
        paths.append(
            f'          <path class="vf-flow-edge" id="{edge_id}" d="{path}" '
            f'marker-end="url(#{ctx.eid("arrow")})" stroke-dasharray="{length:.2f}" '
            f'stroke-dashoffset="{length:.2f}" />'
        )
        paths.append(
            f'          <path class="vf-flow-pulse" id="{ctx.eid(f"flow-{position}")}" d="{path}" '
            f'stroke-dasharray="12 16" stroke-dashoffset="0" />'
        )
        labels.append(
            f'          <text class="vf-flow-edge-label" id="{label_id}" x="{label_x:.2f}" '
            f'y="{label_y:.2f}" text-anchor="middle">{esc(edge["label"])}</text>'
            if str(edge["label"]).strip() else ""
        )
        statements.append(
            f'tl.fromTo("#{edge_id}", {{ strokeDashoffset: {length:.2f} }}, '
            f'{{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, '
            f"{ctx.at(connectors_at + 0.06 + position * edge_step)});"
        )
        statements.append(
            _enter(
                ctx,
                f'"#{label_id}"',
                "y: 10",
                duration=0.3,
                ease="power2.out",
                at=connectors_at + 0.10 + position * edge_step,
            )
        )
        # A drawn arrow is a still arrow. A dashed overlay travelling along the same
        # path keeps the pipeline visibly running for the rest of the scene.
        flow_id = ctx.eid(f"flow-{position}")
        statements.append(
            f'tl.set("#{flow_id}", {{ autoAlpha: 1 }}, '
            f"{ctx.at(connectors_at + 0.30 + position * edge_step)});"
        )
        flow_start = connectors_at + 0.30 + position * edge_step
        cycles = max(0, int((ctx.duration_s - flow_start) / 1.5) - 1)
        statements.append(
            f'tl.to("#{flow_id}", {{ strokeDashoffset: "-={2 * (12 + 16):.2f}", '
            f'duration: 1.5, ease: "none", repeat: {cycles} }}, '
            f"{ctx.at(flow_start)});"
        )

    focus_times = [float(t) for t in (props.get("reveal") or {}).get("focus") or ()]
    if focus_times and nodes:
        node_ids = [ctx.eid(f"node-{position}") for position in range(len(nodes))]
        for index, time_s in enumerate(focus_times):
            focused = index % len(node_ids)
            # The focus HOLDS until the next beat: reverting after a second leaves the
            # frame identical to its neighbours and the scene reads as a still.
            hold_until = focus_times[index + 1] if index + 1 < len(focus_times) else ctx.duration_s
            others = [f"#{nid}" for nid in node_ids if nid != node_ids[focused]]
            others_sel = others[0] if len(others) == 1 else ",".join(others)
            statements.append(
                f'tl.to("{others_sel}", {{ opacity: 0.35, duration: 0.28, ease: "power1.out" }}, '
                f"{ctx.at(time_s)});"
            )
            statements.append(
                f'tl.to("#{node_ids[focused]}", {{ scale: 1.035, duration: 0.28, ease: "power2.out" }}, '
                f"{ctx.at(time_s)});"
            )
            statements.append(
                f'tl.to("{others_sel}", {{ opacity: 1, duration: 0.3 }}, {ctx.at(hold_until - 0.3)});'
            )
            statements.append(
                f'tl.to("#{node_ids[focused]}", {{ scale: 1, duration: 0.3 }}, {ctx.at(hold_until - 0.3)});'
            )

    markup = f"""\
      <div class="vf-c vf-c--flow" id="{ctx.eid('root')}" data-component="FlowDiagram"
        data-terminal="{esc(terminal)}">
        <svg class="vf-flow-svg" viewBox="0 0 {content_w} {content_h}"
          preserveAspectRatio="xMidYMid meet" aria-hidden="true" focusable="false">
          <defs>
            <marker id="{ctx.eid('arrow')}" markerWidth="14" markerHeight="14" refX="11" refY="6"
              orient="auto" markerUnits="userSpaceOnUse">
              <path d="M 0 0 L 12 6 L 0 12 z" fill="{EDGE}" />
            </marker>
          </defs>
          <g class="vf-flow-connectors" id="{ctx.eid('connectors')}">
{chr(10).join(paths)}
{chr(10).join(labels)}
          </g>
        </svg>
{chr(10).join(boxes)}
{chr(10).join(callout_boxes)}
      </div>"""

    element_ids = tuple(
        [ctx.eid("root"), ctx.eid("connectors")]
        + callout_ids
        + [ctx.eid(f"node-{position}") for position in range(len(nodes))]
        + [ctx.eid(f"edge-{position}") for position in range(len(edges))]
        + [ctx.eid(f"edge-label-{position}") for position in range(len(edges))]
    )
    return Rendered(
        component="FlowDiagram",
        html=markup,
        css=_flow_css(),
        js="\n".join(statements),
        element_ids=element_ids,
    )


# --- KineticText ----------------------------------------------------------


def kinetic_text(props: Mapping, ctx: RenderContext) -> Rendered:
    lines = props["lines"]
    count = len(lines)
    modifier = " vf-c--ktext--extra" if ctx.role == "extra" else ""

    rendered_lines = []
    for position, line in enumerate(lines):
        words = " ".join(
            f'<span class="vf-ktext-word">{esc(word)}</span>' for word in str(line).split()
        )
        rendered_lines.append(
            f'          <div class="vf-ktext-line" id="{ctx.eid(f"line-{position}")}" '
            f'aria-label="{esc(line)}">{words}</div>'
        )

    markup = f"""\
      <div class="vf-c vf-c--ktext vf-ktext--n{count}{modifier}" id="{ctx.eid('root')}"
        data-component="KineticText">
        <div class="vf-ktext-lines">
{chr(10).join(rendered_lines)}
        </div>
      </div>"""

    statements = []
    for position in range(count):
        statements.append(
            _enter(
                ctx,
                f'"#{ctx.eid(f"line-{position}")} .vf-ktext-word"',
                "y: 34",
                duration=0.5,
                ease="power4.out",
                at=0.12 + position * 0.34,
                extra=", stagger: 0.07",
            )
        )

    element_ids = tuple(
        [ctx.eid("root")] + [ctx.eid(f"line-{position}") for position in range(count)]
    )
    return Rendered(
        component="KineticText",
        html=markup,
        css=_ktext_css(),
        js="\n".join(statements),
        element_ids=element_ids,
    )


# --- CaptionOverlay -------------------------------------------------------


def caption_overlay(
    cues: Sequence[Cue],
    ctx: RenderContext,
    layout: CaptionLayout | None = None,
) -> Rendered:
    """One plate per phrase cue: up to two lines, no per-word treatment.

    The cue appears and disappears as a unit (a hard cut, which is the safest
    reading of "no per-word animation" and keeps Q14 flicker checks exact).
    """
    cues = tuple(cues)
    if not cues:
        return Rendered(component="CaptionOverlay", html="", css="", js="")

    layout = layout or caption_layout_for(ctx.frame)
    blocks = []
    statements = []
    for position, cue in enumerate(cues):
        cue_id = ctx.eid(f"cue-{position}")
        lines = tuple(cue.lines) if cue.lines else _wrap(cue.text, layout)
        if len(lines) > layout.max_lines:
            raise ValueError(
                f"cue {cue_id} has {len(lines)} lines, over the {layout.max_lines}-line limit"
            )
        rendered = "\n".join(
            f'            <span class="vf-cue-line">{esc(line)}</span>' for line in lines
        )
        blocks.append(
            f'        <div class="vf-cue" id="{cue_id}">\n'
            f'          <div class="vf-cue-text">\n'
            f"{rendered}\n"
            f"          </div>\n"
            f"        </div>"
        )
        statements.append(
            f'tl.set("#{cue_id}", {{ autoAlpha: 1 }}, {ctx.at(cue.start_s)});'
        )
        statements.append(
            f'tl.set("#{cue_id}", {{ autoAlpha: 0 }}, {ctx.at(cue.end_s)});'
        )

    markup = (
        f'      <div class="vf-caption" id="{ctx.eid("caption")}">\n'
        + "\n".join(blocks)
        + "\n      </div>"
    )

    return Rendered(
        component="CaptionOverlay",
        html=markup,
        css=_caption_css(layout, ctx.frame),
        js="\n".join(statements),
        element_ids=tuple(
            [ctx.eid("caption")] + [ctx.eid(f"cue-{position}") for position in range(len(cues))]
        ),
    )


# --- registry -------------------------------------------------------------

RENDERERS: dict[str, Callable[[Mapping, RenderContext], Rendered]] = {
    "TerminalPanel": terminal_panel,
    "MetricLineChart": metric_line_chart,
    "FlowDiagram": flow_diagram,
    "KineticText": kinetic_text,
}


def render_component(component: str, props: Mapping, ctx: RenderContext) -> Rendered:
    try:
        renderer = RENDERERS[component]
    except KeyError:
        raise KeyError(f"no renderer for component {component!r}; known: {', '.join(RENDERERS)}") from None
    return renderer(props, ctx)


def stylesheet(frame: Frame | None = None) -> str:
    """The whole stylesheet: tokens + every component + the caption layer."""
    frame = frame or Frame()
    blocks = [
        _terminal_css(),
        _chart_css(),
        _flow_css(),
        _ktext_css(),
        _caption_css(frame=frame),
    ]
    return base_css(frame) + "\n" + "\n".join(blocks)


def component_css(component: str) -> str:
    return {
        "TerminalPanel": _terminal_css,
        "MetricLineChart": _chart_css,
        "FlowDiagram": _flow_css,
        "KineticText": _ktext_css,
        "CaptionOverlay": _caption_css,
    }[component]()


__all__ = [
    "Cue",
    "Frame",
    "Rendered",
    "RenderContext",
    "RENDERERS",
    "caption_layout_for",
    "caption_overlay",
    "component_css",
    "flow_diagram",
    "kinetic_text",
    "metric_line_chart",
    "render_component",
    "stylesheet",
    "terminal_panel",
    "esc",
    "num",
    "BODY_MIN_PX",
    "TYPE",
    "FONT_MONO",
    "FONT_PROSE",
]
