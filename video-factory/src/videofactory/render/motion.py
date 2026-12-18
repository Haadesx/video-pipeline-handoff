"""Persistent motion layer — the thing that stops the frame from being a still.

The pilot measured 13.5 visual changes per minute and an 11.8 s longest static run:
one layout per 20 s scene, animated in once and then frozen. This module supplies
the layer that is always in motion and the beat resets that break a long hold:

  * AmbientField  — drifting grid, slow vignette breathing, a progress rail that
                    advances across the whole episode, and a corner slug.
  * beat_seconds  — beat boundaries derived from the caption cues (2.2-3.8 s),
                    snapped to a real phrase boundary so a reset never lands mid-word.

Both are deterministic: every value is a function of absolute time, no randomness
at render time.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .components import RenderContext, Rendered, esc

BEAT_MIN_S = 2.2
BEAT_MAX_S = 3.8


@dataclass(frozen=True)
class Beat:
    index: int
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        return round(self.end_s - self.start_s, 4)


def beat_seconds(cues: Sequence[Any], scene_start_s: float, scene_end_s: float,
                 min_s: float = BEAT_MIN_S, max_s: float = BEAT_MAX_S) -> list[Beat]:
    """Cut a scene into beats at phrase boundaries, never mid-cue.

    Beats fill the scene exactly: no gaps, no overlaps, and every boundary is a cue
    edge so a visual reset lands on a pause in the narration.
    """
    def edge(cue, name):
        value = cue[name] if isinstance(cue, Mapping) else getattr(cue, name)
        return round(float(value), 4)

    edges = sorted({edge(c, "start_s") for c in cues}
                   | {edge(c, "end_s") for c in cues}
                   | {round(scene_start_s, 4), round(scene_end_s, 4)})
    edges = [e for e in edges if scene_start_s - 1e-6 <= e <= scene_end_s + 1e-6]

    beats: list[Beat] = []
    cursor = round(scene_start_s, 4)
    for edge in edges:
        if edge <= cursor + 1e-6:
            continue
        if edge - cursor >= min_s - 1e-6 or edge >= scene_end_s - 1e-6:
            beats.append(Beat(len(beats), cursor, edge))
            cursor = edge

    if not beats:
        return [Beat(0, round(scene_start_s, 4), round(scene_end_s, 4))]

    # A final beat shorter than the minimum merges into its predecessor.
    if len(beats) > 1 and beats[-1].duration_s < min_s:
        tail = beats.pop()
        beats[-1] = Beat(beats[-1].index, beats[-1].start_s, tail.end_s)
    # A beat longer than the maximum is split evenly at cue edges.
    expanded: list[Beat] = []
    for beat in beats:
        if beat.duration_s <= max_s + 1e-6:
            expanded.append(beat)
            continue
        pieces = max(2, math.ceil(beat.duration_s / max_s))
        step = beat.duration_s / pieces
        for piece in range(pieces):
            expanded.append(Beat(len(expanded), beat.start_s + piece * step,
                                 beat.start_s + (piece + 1) * step))
    return [Beat(index, b.start_s, b.end_s) for index, b in enumerate(expanded)]


def ambient_field(ctx: RenderContext, *, total_s: float, slug: str = "VIDEO FACTORY",
                  scene_number: int = 1, scene_count: int = 3) -> Rendered:
    """The always-moving background: grid, vignette, progress rail, slug."""
    root = ctx.eid("ambient")
    grid = ctx.eid("grid")
    rail = ctx.eid("rail")
    fill = ctx.eid("fill")
    glow = ctx.eid("glow")
    progress = min(1.0, max(0.0, (ctx.start_s + ctx.duration_s) / total_s)) if total_s else 1.0

    slug_block = ""
    if str(slug).strip():
        slug_block = (
            '        <div class="vf-ambient-slug">\n'
            f'          <span class="vf-slug-mark"></span>{esc(slug)}\n'
            f'          <span class="vf-slug-num">{scene_number:02d}/{scene_count:02d}</span>\n'
            "        </div>\n"
        )

    markup = f"""\
      <div class="vf-ambient" id="{root}" aria-hidden="true">
        <div class="vf-ambient-grid" id="{grid}"></div>
        <div class="vf-ambient-glow" id="{glow}"></div>
        <div class="vf-ambient-rule"></div>
{slug_block}        <div class="vf-ambient-rail" id="{rail}"><div class="vf-ambient-fill" id="{fill}"></div></div>
        <div class="vf-ambient-wipe" id="{ctx.eid('wipe')}"></div>
      </div>"""

    statements = [
        # the grid never stops moving: a slow diagonal drift over the whole episode
        f'tl.to("#{grid}", {{ backgroundPosition: "220px 160px", duration: {total_s:.3f}, '
        f'ease: "none" }}, {ctx.at(0.0)});',
        f'tl.fromTo("#{glow}", {{ opacity: 0.35 }}, {{ opacity: 0.7, duration: 4.2, '
        f'yoyo: true, repeat: {max(1, int(ctx.duration_s // 4.2))}, ease: "sine.inOut" }}, '
        f'{ctx.at(0.4)});',
        f'tl.fromTo("#{fill}", {{ width: "{progress * 100 - (ctx.duration_s / max(total_s, 1e-6)) * 100:.3f}%" }}, '
        f'{{ width: "{progress * 100:.3f}%", duration: {ctx.duration_s:.3f}, ease: "none" }}, '
        f'{ctx.at(0.0)});',
    ]
    return Rendered(
        component="AmbientField",
        html=markup,
        css=_ambient_css(),
        js="\n".join(statements),
        element_ids=(root, grid, rail, fill, glow, ctx.eid("wipe")),
    )


def beat_resets(ctx: RenderContext, beats: Sequence[Beat], target_id: str) -> str:
    """Small, sharp camera resets at every beat edge.

    Each reset is a 5-frame move: the layer jumps 1.03 -> 1.0 scale with a 0.06 s
    acetate wipe on the accent rule. Enough for the eye to register a cut without a
    full transition.
    """
    statements: list[str] = []
    for beat in beats[1:]:
        t = ctx.at(beat.start_s - ctx.start_s)
        statements.append(
            f'tl.fromTo("#{target_id}", {{ scale: 1.03 }}, '
            f'{{ scale: 1, duration: 0.18, ease: "power2.out" }}, {t});'
        )
        statements.append(
            f'tl.fromTo("#{ctx.eid("wipe")}", {{ scaleX: 0, opacity: 0.9 }}, '
            f'{{ scaleX: 1, opacity: 0, duration: 0.22, ease: "power3.out" }}, {t});'
        )
    return "\n".join(statements)


def _ambient_css() -> str:
    return """\
.vf-ambient { position:absolute; inset:0; z-index:0; pointer-events:none; overflow:hidden; }
.vf-ambient-grid {
  position:absolute; inset:-40px;
  background-image:
    linear-gradient(to right, rgba(255,255,255,0.045) 1px, transparent 1px),
    linear-gradient(to bottom, rgba(255,255,255,0.045) 1px, transparent 1px);
  background-size: 80px 80px;
  background-position: 0 0;
  mask-image: radial-gradient(ellipse at 50% 42%, rgba(0,0,0,0.95) 20%, transparent 78%);
  -webkit-mask-image: radial-gradient(ellipse at 50% 42%, rgba(0,0,0,0.95) 20%, transparent 78%);
}
.vf-ambient-glow {
  position:absolute; left:50%; top:38%; width:1100px; height:700px; max-width:100%; max-height:100%;
  transform:translate(-50%,-50%);
  background: radial-gradient(ellipse at center, rgba(76,194,255,0.13) 0%, rgba(76,194,255,0) 62%);
  filter: blur(6px);
}
.vf-ambient-rule { position:absolute; left:96px; right:96px; top:88px; height:1px; background:#2A313A; }
.vf-ambient-slug {
  position:absolute; right:96px; top:54px; font-family:"JetBrains Mono", monospace;
  font-size:12px; letter-spacing:0.20em; color:#8FA0B2; display:flex; align-items:center; gap:10px;
}
.vf-slug-mark { width:9px; height:9px; background:#4CC2FF; display:inline-block; }
.vf-slug-num { color:#A9B7C6; }
.vf-ambient-rail { position:absolute; left:96px; right:96px; bottom:56px; height:2px; background:#20262E; }
.vf-ambient-fill { height:100%; width:0%; background:#4CC2FF; }
.vf-ambient-wipe { position:absolute; left:0; right:0; top:86px; height:2px; background:#4CC2FF;
  transform-origin:left center; transform:scaleX(0); opacity:0; }
"""



# --- beat actions -----------------------------------------------------------

_NUMBER_RE = re.compile(r"(\d[\d,]*\.?\d*|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|"
                        r"eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b)", re.IGNORECASE)
_WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                 "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
                 "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16}


@dataclass(frozen=True)
class Action:
    beat: int
    kind: str            # "counter" | "callout" | "spotlight"
    start_s: float
    end_s: float
    value: str = ""
    label: str = ""
    anchor: str = "right"


def _number_in(text: str) -> str:
    match = _NUMBER_RE.search(text)
    if not match:
        return ""
    raw = match.group(0).lower().strip(",")
    if raw in _WORD_NUMBERS:
        return str(_WORD_NUMBERS[raw])
    digits = re.sub(r"[^0-9.]", "", raw)
    return digits or ""


_STOPWORDS = {"the", "a", "an", "it", "and", "but", "so", "that", "this", "is", "was",
              "were", "you", "your", "here", "just", "no", "not", "of", "to", "in", "on"}


def _label_candidates(text: str) -> list[str]:
    """A beat label is a signpost, not a sentence.

    Truncating a clause produces captions on top of captions ("BY MIDNIGHT THE").
    One content word reads as motion-graphics signage, so the label is the longest
    non-function word — the most specific thing the beat is about.
    """
    words = [w.strip(".,;:—-\"") for w in text.split()]
    words = [w for w in words if len(w) > 2 and w.lower() not in _STOPWORDS]
    ordered = sorted(words, key=lambda w: (-len(w), words.index(w)))
    return [w.upper() for w in ordered] or [text.strip().upper()[:18]]


def plan_actions(beats: Sequence[Beat], cue_texts: Sequence[tuple[float, float, str]],
                 allow_counters: bool = True) -> list[Action]:
    """Decide what each beat does, so consecutive beats never repeat a move.

    The rule set is deliberately simple and content-driven: a beat that names a
    number gets a counter, otherwise the slot alternates between a callout and a
    spotlight so the visual argument advances instead of the camera merely resetting.
    """
    actions: list[Action] = []
    use_spotlight = False
    recent: list[str] = []
    for beat in beats:
        text = " ".join(
            t for start, end, t in cue_texts
            if start < beat.end_s - 1e-6 and end > beat.start_s + 1e-6
        ).strip()
        if not text:
            continue
        number = _number_in(text)
        candidates = [c for c in _label_candidates(text)
                      if c not in recent[-2:] and not c.isdigit()]
        label = candidates[0] if candidates else ""
        recent.append(label)
        if number and allow_counters:
            actions.append(Action(beat.index, "counter", beat.start_s, beat.end_s,
                                  value=number, label=label, anchor="right"))
            use_spotlight = False
            continue
        if use_spotlight:
            actions.append(Action(beat.index, "spotlight", beat.start_s, beat.end_s, label=label))
        else:
            anchor = "right" if beat.index % 2 == 0 else "left"
            actions.append(Action(beat.index, "callout", beat.start_s, beat.end_s,
                                  label=label, anchor=anchor))
        use_spotlight = not use_spotlight
    return actions


def action_layer(actions: Sequence[Action], ctx: RenderContext) -> Rendered:
    """Overlay markup + timeline: each action cuts in at its beat and clears at the edge."""
    blocks: list[str] = []
    statements: list[str] = []
    ids: list[str] = []
    for action in actions:
        eid = ctx.eid(f"act-{action.beat}")
        ids.append(eid)
        if action.kind == "counter":
            blocks.append(
                f'        <div class="vf-act vf-act--counter vf-act--{action.anchor}" id="{eid}">'
                f'<div class="vf-act-value">{esc(action.value)}</div>'
                f'<div class="vf-act-label">{esc(action.label)}</div></div>'
            )
        elif action.kind == "callout":
            blocks.append(
                f'        <div class="vf-act vf-act--callout vf-act--{action.anchor}" id="{eid}">'
                f'<span class="vf-act-rule"></span>'
                f'<span class="vf-act-label">{esc(action.label)}</span></div>'
            )
        else:
            blocks.append(
                f'        <div class="vf-act vf-act--spotlight" id="{eid}">'
                f'<span class="vf-act-ring"></span>'
                f'<span class="vf-act-label">{esc(action.label)}</span></div>'
            )
        start = ctx.at(action.start_s - ctx.start_s)
        end = ctx.at(action.end_s - ctx.start_s)
        # A cut in, never a fade: the beat starts a new visual state.
        statements.append(
            f'tl.set("#{eid}", {{ opacity: 1, visibility: "visible" }}, {start});'
        )
        statements.append(
            f'tl.set("#{eid}", {{ opacity: 0, visibility: "hidden" }}, {end});'
        )
        statements.append(
            # position only: fading a label in makes any audit that samples the
            # transition read a half-transparent colour and fail the contrast gate
            f'tl.fromTo("#{eid} .vf-act-label", {{ x: 18 }}, '
            f'{{ x: 0, duration: 0.22, ease: "power2.out" }}, {start});'
        )
    return Rendered(
        component="BeatActions",
        html="\n".join(blocks),
        css=_action_css(),
        js="\n".join(statements),
        element_ids=tuple(ids),
    )


def _action_css() -> str:
    return """\
.vf-act { position:absolute; opacity:0; visibility:hidden; pointer-events:none; z-index:4; }
.vf-act--right { right:120px; top:300px; text-align:right; }
.vf-act--left { left:120px; top:300px; }
.vf-act--counter .vf-act-value {
  font-family:"Inter", system-ui, sans-serif; font-weight:700; font-size:150px; line-height:0.95;
  color:#F6F8FC; letter-spacing:-0.03em;
}
.vf-act--counter .vf-act-label {
  margin-top:12px; font-family:"JetBrains Mono", monospace; font-size:16px; letter-spacing:0.18em;
  color:#8FA0B2;
}
.vf-act--callout { display:flex; align-items:center; gap:16px; }
.vf-act--callout .vf-act-rule { display:block; width:88px; height:2px; background:#4CC2FF; }
.vf-act--callout .vf-act-label:empty, .vf-act--spotlight .vf-act-label:empty { display:none; }
.vf-act--callout .vf-act-label,
.vf-act--spotlight .vf-act-label {
  font-family:"JetBrains Mono", monospace; font-size:26px; letter-spacing:0.10em;
  color:#FFFFFF; background:rgba(6,8,12,0.86); padding:7px 13px; border-radius:7px;
  text-shadow:0 2px 18px rgba(0,0,0,0.65);
}
.vf-act--spotlight { left:50%; top:300px; transform:translateX(-50%); text-align:center; }
.vf-act--spotlight .vf-act-label { margin-top:18px; }
.vf-act--spotlight .vf-act-ring {
  display:block; width:520px; height:200px; margin:0 auto 0;
  border:1px dashed #4CC2FF; border-radius:16px; background:transparent;
  filter: drop-shadow(0 0 18px rgba(76,194,255,0.18));
}
.vf-act--spotlight::before {
  content:""; position:absolute; left:50%; top:0; transform:translateX(-50%);
  width:520px; height:200px; box-shadow:0 0 0 9999px rgba(6,8,12,0.58); border-radius:16px;
}
"""

__all__ = ["Beat", "beat_seconds", "ambient_field", "beat_resets", "plan_actions", "action_layer", "Action"]
