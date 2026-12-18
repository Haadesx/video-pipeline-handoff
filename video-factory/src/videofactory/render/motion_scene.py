"""HyperFrames-only MotionScene — authored change, not another sentence.

A MotionScene is a small, bounded board: persistent subjects on a grid, an
optional cursor and an ordered list of changes. The model writes only this
declarative vocabulary (never HTML, CSS, JS, paths or URLs); this module turns
it into the same kind of pure ``Rendered`` value as the classic components:

* every element id is namespaced by scene and layer (``ctx.eid``);
* every timeline statement carries **absolute** video time (``ctx.at``), so the
  scene composes into the one paused timeline at any nonzero offset;
* the visible opening state is in the markup — frame one is already legible;
* the last change is scheduled before the scene ends, so the final state holds.

Two representative shapes are intentionally supported by the same contract:
rows of tiles with a cursor whose highlighted trail stops on the changed tile,
and packets moving into a shared lane. No random, clock, network or DOM access.
"""

from __future__ import annotations

import math
from typing import Mapping, Sequence

from .components import RenderContext, Rendered, esc, ident, num
from .tokens import COLORS, FONT_MONO, FONT_PROSE, TYPE

GLYPHS = ("tile", "dot", "bar", "packet", "check", "cross")
TONES = ("idle", "accent", "success", "danger", "warn")
HOLD_S = 0.6
CURSOR_MOVE_S = 0.35
SUBJECT_MOVE_S = 0.6
TONE_CHANGE_S = 0.18

TONE_FILL = {
    "idle": ("rgba(20,24,29,0.92)", COLORS["hairline"]),
    "accent": ("rgba(76,194,255,0.18)", COLORS["accent"]),
    "success": ("rgba(84,214,160,0.18)", COLORS["success"]),
    "danger": ("rgba(255,107,107,0.20)", COLORS["danger"]),
    "warn": ("rgba(255,180,84,0.18)", COLORS["warn"]),
}

_GLYPH_MARKUP = {
    "tile": '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/>'
            '<path d="M7.5 9.5h9M7.5 14.5h6"/>',
    "dot": '<circle cx="12" cy="12" r="6.5"/>',
    "bar": '<path d="M4 12h16"/><path d="M8 8.5v7M16 8.5v7"/>',
    "packet": '<rect x="3" y="7" width="12" height="10" rx="2"/>'
              '<path d="M15 12h6M18 9l3 3-3 3"/>',
    "check": '<path d="M4.5 12.5l5 5L20 6.5"/>',
    "cross": '<path d="M6 6l12 12M18 6L6 18"/>',
}


class MotionSceneError(ValueError):
    """A MotionScene cannot be scheduled inside its scene window."""


# --- geometry -------------------------------------------------------------


def _cell_centre(cols: int, rows: int, row: int, col: int) -> tuple[str, str]:
    x = (col + 0.5) / cols * 100.0
    y = (row + 0.5) / rows * 100.0
    return num(x), num(y)


def _board_content_size(frame) -> tuple[float, float]:
    """Pixel content box of the motion board, matching base_css + motion_css.

    The layer keeps the caption band (250 px) clear and the frame margin; the
    motion root spends one title line plus the 22 px flex gap before the board,
    and the board's 1 px border is inside its box. Percentage child positions
    resolve against the padding box, so the border is removed here.
    """
    content_width = frame.width - 2 * frame.margin
    layer_height = frame.height - frame.margin - 250
    title_height = frame.px(TYPE["h2"]) * 1.1
    board_height = layer_height - title_height - 22
    return float(content_width - 2), float(board_height - 2)


def _cell_offset(
    frame, cols: int, rows: int, origin: tuple[int, int], target: tuple[int, int]
) -> tuple[float, float]:
    """Pixel displacement from one cell centre to another (transform x/y)."""
    width, height = _board_content_size(frame)
    return (
        (target[1] - origin[1]) / cols * width,
        (target[0] - origin[0]) / rows * height,
    )


def _hold_for(duration_s: float) -> float:
    return min(HOLD_S, max(0.2, duration_s * 0.3))


def _cue_times(count: int, duration_s: float, beats: Sequence[float]) -> list[float]:
    """Pick ordered times from caption beats, or spread them across the scene."""
    limit = max(0.05, duration_s - _hold_for(duration_s))
    usable = sorted(
        {
            round(float(beat), 3)
            for beat in beats
            if isinstance(beat, (int, float)) and not isinstance(beat, bool)
            and 0.0 <= float(beat) <= limit
        }
    )
    if usable:
        if len(usable) >= count:
            if count == 1:
                picks = [usable[0]]
            else:
                indexes = [round(index * (len(usable) - 1) / (count - 1)) for index in range(count)]
                picks = [usable[index] for index in indexes]
        else:
            picks = list(usable)
            remaining = count - len(picks)
            start = picks[-1]
            span = max(0.2, limit - start)
            for position in range(1, remaining + 1):
                picks.append(min(limit, start + span * position / (remaining + 1)))
    elif count == 1:
        picks = [min(0.12, limit)]
    else:
        start, end = 0.12, limit
        picks = [start + (end - start) * index / (count - 1) for index in range(count)]

    picks = sorted(round(float(value), 3) for value in picks)
    for index in range(1, len(picks)):
        if picks[index] <= picks[index - 1] + 1e-9:
            picks[index] = round(picks[index - 1] + 0.05, 3)
    if picks[-1] > limit + 1e-9:
        raise MotionSceneError(
            f"{count} keyframes do not fit before {limit:.3f}s in a {duration_s:.3f}s scene"
        )
    return picks


def step_times(
    props: Mapping,
    *,
    duration_s: float,
    beats: Sequence[float] = (),
) -> list[float]:
    """Scene-relative seconds for every step; validates the scene window."""
    steps = props["steps"]
    if not steps:
        raise MotionSceneError("MotionScene needs at least one step")
    if all("at" in step for step in steps):
        times = [float(step["at"]) for step in steps]
    else:
        times = _cue_times(len(steps), duration_s, beats)

    hold = _hold_for(duration_s)
    limit = duration_s - hold
    previous = None
    for position, value in enumerate(times):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise MotionSceneError(f"step {position} time is not a finite number")
        if value < -1e-9:
            raise MotionSceneError(f"step {position} starts before the scene ({value:g}s)")
        if previous is not None and value <= previous + 1e-9:
            raise MotionSceneError(
                f"step {position} at {value:g}s is not after step {position - 1} at {previous:g}s"
            )
        previous = value
    if times[-1] > limit + 1e-9:
        raise MotionSceneError(
            f"the last change at {times[-1]:g}s leaves no hold in a {duration_s:.3f}s scene "
            f"(latest {limit:.3f}s)"
        )
    return [round(float(value), 3) for value in times]


def _reveal_beats(props: Mapping, beats: Sequence[float]) -> tuple[float, ...]:
    if beats:
        return tuple(float(beat) for beat in beats)
    reveal = props.get("reveal")
    if isinstance(reveal, Mapping):
        values = reveal.get("beats")
        if isinstance(values, (list, tuple)):
            return tuple(float(value) for value in values if isinstance(value, (int, float)))
    return ()


# --- markup ---------------------------------------------------------------


def _tone_class(tone: str) -> str:
    return f"vf-motion-tone-{tone}"


def _subject_markup(subject: Mapping, ctx: RenderContext, cols: int, rows: int) -> str:
    subject_id = ident(str(subject["id"]))
    x, y = _cell_centre(cols, rows, int(subject["row"]), int(subject["col"]))
    tone = str(subject["tone"])
    glyph = _GLYPH_MARKUP[str(subject["glyph"])]
    label = str(subject["label"])
    return (
        f'        <div class="vf-motion-subject {_tone_class(tone)}" '
        f'id="{ctx.eid(f"subject-{subject_id}")}" data-subject="{esc(subject_id)}" '
        f'data-tone="{esc(tone)}" style="left: {x}%; top: {y}%" '
        f'aria-label="{esc(label)}">\n'
        f'          <span class="vf-motion-fill"></span>\n'
        f'          <svg class="vf-motion-glyph" viewBox="0 0 24 24" aria-hidden="true">'
        f"{glyph}</svg>\n"
        f'          <span class="vf-motion-label">{esc(label)}</span>\n'
        f"        </div>"
    )


def _cursor_markup(cursor: Mapping, ctx: RenderContext, cols: int, rows: int) -> str:
    x, y = _cell_centre(cols, rows, int(cursor["row"]), int(cursor["col"]))
    label = str(cursor["label"])
    return (
        f'        <div class="vf-motion-cursor" id="{ctx.eid("cursor")}" '
        f'style="left: {x}%; top: {y}%" aria-hidden="true">\n'
        f'          <span class="vf-motion-cursor-label">{esc(label)}</span>\n'
        f"        </div>"
    )


def motion_css(frame=None) -> str:
    """The stylesheet for MotionScene; no values come from the model."""
    from .tokens import Frame

    frame = frame or Frame()
    h2 = frame.px(TYPE["h2"])
    label_px = max(24, frame.px(TYPE["label"]))
    cursor_label = max(18, frame.px(22))
    tone_rules = "\n".join(
        f".{_tone_class(tone)} .vf-motion-fill {{ background: {fill}; border-color: {stroke}; }}"
        for tone, (fill, stroke) in TONE_FILL.items()
    )
    return f"""\
.vf-c--motion {{ flex-direction: column; gap: 22px; }}
.vf-motion-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 28px; }}
.vf-motion-title {{ font-family: {FONT_PROSE}; font-size: {h2}px; font-weight: 600;
  letter-spacing: -0.02em; line-height: 1.1; color: {COLORS['text']};
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }}
.vf-motion-board {{
  position: relative; flex: 1 1 auto; min-height: 0; overflow: hidden;
  border: 1px solid {COLORS['hairline']}; border-radius: 22px;
  background-color: rgba(20,24,29,0.55);
  background-image:
    linear-gradient(to right, rgba(42,49,58,0.55) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(42,49,58,0.55) 1px, transparent 1px);
  background-size: calc(100% / var(--cols)) calc(100% / var(--rows));
}}
.vf-motion-subject {{
  position: absolute; z-index: 2; transform: translate(-50%, -50%);
  width: calc(100% / var(--cols) - 18px); height: calc(100% / var(--rows) - 18px);
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 10px; text-align: center;
}}
.vf-motion-fill {{
  position: absolute; inset: 0; border: 2px solid {COLORS['hairline']};
  border-radius: 16px; background: rgba(20,24,29,0.92);
}}
{tone_rules}
.vf-motion-glyph {{
  position: relative; z-index: 1; width: {max(28, frame.px(44))}px; height: {max(28, frame.px(44))}px;
  fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round;
  stroke-linejoin: round; color: {COLORS['muted']};
}}
.vf-motion-tone-accent .vf-motion-glyph {{ color: {COLORS['accent']}; }}
.vf-motion-tone-success .vf-motion-glyph {{ color: {COLORS['success']}; }}
.vf-motion-tone-danger .vf-motion-glyph {{ color: {COLORS['danger']}; }}
.vf-motion-tone-warn .vf-motion-glyph {{ color: {COLORS['warn']}; }}
.vf-motion-label {{
  position: relative; z-index: 1; max-width: 92%; font-family: {FONT_MONO};
  font-size: {label_px}px; font-weight: 600; letter-spacing: -0.01em;
  color: {COLORS['text']}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}
.vf-motion-cursor {{
  position: absolute; z-index: 4; transform: translate(-50%, -50%);
  width: calc(100% / var(--cols) - 10px); height: calc(100% / var(--rows) - 10px);
  border: 3px solid {COLORS['accent']}; border-radius: 18px;
  background: rgba(76,194,255,0.06);
  box-shadow: 0 0 0 8px rgba(76,194,255,0.10);
  pointer-events: none;
}}
.vf-motion-cursor-label {{
  position: absolute; top: 6px; left: 8px;
  padding: 2px 8px; border-radius: 6px; background: {COLORS['accent']};
  color: {COLORS['bg']}; font-family: {FONT_MONO}; font-size: {cursor_label}px;
  font-weight: 600; letter-spacing: 0.08em; white-space: nowrap;
}}
"""


# --- renderer -------------------------------------------------------------


def _tone_statements(ctx: RenderContext, subject_id: str, tone: str, when: str) -> list[str]:
    fill, stroke = TONE_FILL[tone]
    target = ctx.eid(f"subject-{subject_id}")
    return [
        f'tl.to("#{target} .vf-motion-fill", '
        f'{{ backgroundColor: "{fill}", borderColor: "{stroke}", '
        f'duration: {num(TONE_CHANGE_S)}, ease: "power1.out" }}, {when});',
        f'tl.to("#{target} .vf-motion-glyph", '
        f'{{ color: "{stroke}", duration: {num(TONE_CHANGE_S)}, ease: "power1.out" }}, {when});',
    ]


def render(props: Mapping, ctx: RenderContext, beats: Sequence[float] = ()) -> Rendered:
    """Render one validated MotionScene into HTML, CSS and absolute-time GSAP."""
    grid = props["grid"]
    rows = int(grid["rows"])
    cols = int(grid["cols"])
    subjects = props["subjects"]
    steps = props["steps"]
    times = step_times(props, duration_s=ctx.duration_s, beats=_reveal_beats(props, beats))

    subject_markup = "\n".join(_subject_markup(subject, ctx, cols, rows) for subject in subjects)
    cursor = props.get("cursor")
    cursor_markup = ""
    if cursor is not None:
        cursor_markup = "\n" + _cursor_markup(cursor, ctx, cols, rows)

    markup = (
        f'      <div class="vf-c vf-c--motion" id="{ctx.eid("root")}" data-component="MotionScene">\n'
        f'        <div class="vf-motion-head">\n'
        f'          <div class="vf-motion-title" id="{ctx.eid("title")}">{esc(props["title"])}</div>\n'
        f"        </div>\n"
        f'        <div class="vf-motion-board" id="{ctx.eid("board")}" '
        f'style="--cols: {cols}; --rows: {rows}">\n'
        f"{subject_markup}{cursor_markup}\n"
        f"        </div>\n"
        f"      </div>"
    )

    statements: list[str] = []
    initial_cells = {
        ident(str(subject["id"])): (int(subject["row"]), int(subject["col"]))
        for subject in subjects
    }
    current_cells = dict(initial_cells)
    cursor_origin = None
    if cursor is not None:
        cursor_origin = (int(cursor["row"]), int(cursor["col"]))
        statements.append(
            f'tl.set("#{ctx.eid("cursor")}", {{ xPercent: -50, yPercent: -50 }}, {ctx.at(0)});'
        )
    for subject_id in initial_cells:
        statements.append(
            f'tl.set("#{ctx.eid(f"subject-{subject_id}")}", '
            f'{{ xPercent: -50, yPercent: -50 }}, {ctx.at(0)});'
        )

    for step, at in zip(steps, times):
        kind = str(step["kind"])
        when = ctx.at(at)
        if kind == "cursor":
            target_id = ident(str(step["to"]))
            if cursor_origin is None:
                raise MotionSceneError("a cursor step requires props.cursor")
            target_cell = current_cells[target_id]
            x, y = _cell_offset(ctx.frame, cols, rows, cursor_origin, target_cell)
            statements.append(
                f'tl.to("#{ctx.eid("cursor")}", {{ x: {num(x)}, y: {num(y)}, '
                f'duration: {num(CURSOR_MOVE_S)}, ease: "power2.inOut" }}, {when});'
            )
            tone = str(step.get("tone") or "accent")
            statements.extend(_tone_statements(ctx, target_id, tone, when))
        elif kind == "move":
            subject_id = ident(str(step["subject"]))
            target_cell = (int(step["to_cell"][0]), int(step["to_cell"][1]))
            x, y = _cell_offset(ctx.frame, cols, rows, initial_cells[subject_id], target_cell)
            statements.append(
                f'tl.to("#{ctx.eid(f"subject-{subject_id}")}", '
                f"{{ x: {num(x)}, y: {num(y)}, duration: {num(SUBJECT_MOVE_S)}, "
                f'ease: "power2.inOut" }}, {when});'
            )
            current_cells[subject_id] = target_cell
            if "tone" in step:
                statements.extend(
                    _tone_statements(ctx, subject_id, str(step["tone"]), when)
                )
        else:  # tone
            subject_id = ident(str(step["subject"]))
            statements.extend(
                _tone_statements(ctx, subject_id, str(step["tone"]), when)
            )

    element_ids = tuple(
        [ctx.eid("root"), ctx.eid("title"), ctx.eid("board")]
        + [ctx.eid(f"subject-{ident(str(subject['id']))}") for subject in subjects]
        + ([ctx.eid("cursor")] if cursor is not None else [])
    )
    return Rendered(
        component="MotionScene",
        html=markup,
        css=motion_css(ctx.frame),
        js="\n".join(statements),
        element_ids=element_ids,
    )


__all__ = [
    "GLYPHS",
    "TONES",
    "MotionSceneError",
    "motion_css",
    "render",
    "step_times",
]
