"""Storyboard stage: choose a component per beat and emit a validated ``scenes.json``.

The real scene schema is the gate: every scene is validated before anything is
written, a rejected props object gets exactly one corrective retry, and the
assembled document is re-loaded through ``videofactory.render.spec`` before the
stage reports success. A renderer never sees a half-valid spec.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from contentfactory.contracts import StageContext, StageError, StageResult

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"

SRC = Path(__file__).resolve().parents[2]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from videofactory.render.spec import (  # noqa: E402
    ASPECTS,
    SpecError,
    load_scene_spec,
    validate_scene_spec,
)

COMPONENT_SCHEMAS: dict[str, dict[str, Any]] = {
    "TerminalPanel": {
        "required": ["title", "lines", "counter"],
        "types": {"title": "string", "lines": "array", "counter": "object"},
    },
    "MetricLineChart": {
        "required": ["title", "x_label", "series", "note"],
        "types": {
            "title": "string",
            "x_label": "string",
            "series": "array",
            "note": "string",
        },
    },
    "FlowDiagram": {
        "required": ["nodes", "edges"],
        "types": {"nodes": "array", "edges": "array"},
    },
    "KineticText": {
        "required": ["lines"],
        "types": {"lines": "array"},
    },
    "MotionScene": {
        "required": ["title", "grid", "subjects", "steps"],
        "types": {"title": "string", "grid": "object", "subjects": "array", "steps": "array"},
    },
}

CONTRACTS: dict[str, str] = {
    "TerminalPanel": (
        "TerminalPanel — title: string; lines: 1–8 of "
        '{time: string, kind: "ok"|"fail"|"warn"|"info", text: string}; '
        "counter: {label: string, to: integer 0–999999}"
    ),
    "MetricLineChart": (
        "MetricLineChart — title, x_label, note: strings; series: exactly 2 of "
        '{name: string, color_key: "accent"|"danger"|"success"|"muted", '
        "points: 2–64 numbers}, and both series must have the same point count"
    ),
    "FlowDiagram": (
        "FlowDiagram — nodes: 3–5 of {id: lowercase slug, label: string}; "
        "edges: 1–10 of {from: node id, to: node id, label: string}"
    ),
    "KineticText": "KineticText — lines: 1–3 strings",
    "MotionScene": (
        "MotionScene — title: short string; grid: {rows: 1–6, cols: 2–8}; "
        "subjects: 1–12 of {id: lowercase slug, label: 1–16 chars, "
        'glyph: "tile"|"dot"|"bar"|"packet"|"check"|"cross", row, col, '
        'tone: "idle"|"accent"|"success"|"danger"|"warn"}; optional cursor '
        "{label, row, col}; steps: 1–8 ordered changes of kind "
        '"cursor" (to: subject id), "move" (subject: id, to_cell: [row, col]) '
        'or "tone" (subject: id, tone), each with an optional scene-relative '
        "at: seconds. Use rows of tiles with a cursor trail that stops on the "
        "changed tile, or packets moving into a shared lane."
    ),
}


def _render_prompt(name: str, **values: str) -> str:
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _temperature(ctx: StageContext, stage: str, default: float) -> float:
    llm_config = ctx.config.get("llm") if isinstance(ctx.config, Mapping) else None
    temperatures = (llm_config or {}).get("temperature") or {}
    try:
        return float(temperatures.get(stage, default))
    except (TypeError, ValueError):
        return default


def _slug(value: Any, fallback: str = "episode") -> str:
    text = re.sub(r"[^a-z0-9-]+", "-", str(value or "").lower()).strip("-")
    return text[:64] or fallback


def _fps(value: Any) -> int:
    if isinstance(value, bool):
        return 30
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 30
    return number if 1 <= number <= 120 else 30


def _unwrap_props(document: Any) -> dict[str, Any]:
    if not isinstance(document, Mapping):
        raise StageError("storyboard: model did not return a props object")
    if "props" in document and isinstance(document["props"], Mapping) and set(document) <= {"component", "props"}:
        return dict(document["props"])
    return dict(document)


def _scene_error(scene: Mapping[str, Any], slug: str, aspect: str, fps: int) -> str | None:
    document = {
        "schema": 1,
        "episode": slug,
        "aspect": aspect,
        "fps": fps,
        "scenes": [dict(scene)],
    }
    try:
        validate_scene_spec(document)
    except SpecError as exc:
        return str(exc)
    return None


def _portrait_error(props: Mapping[str, Any], aspect: str, component: str) -> str | None:
    """A grid or diagram that cannot stay legible on a 1080x1920 canvas."""
    if aspect != "9:16":
        return None
    if component == "MotionScene":
        grid = props.get("grid")
        if isinstance(grid, Mapping):
            cols = grid.get("cols")
            rows = grid.get("rows")
            if isinstance(cols, int) and cols > 5:
                return (
                    f"portrait MotionScene supports at most 5 columns (got {cols}); "
                    "fewer, wider tiles keep every label readable"
                )
            if isinstance(rows, int) and rows > 4:
                return (
                    f"portrait MotionScene supports at most 4 rows (got {rows}); "
                    "fewer, taller rows keep every label readable"
                )
        for subject in props.get("subjects") or ():
            if isinstance(subject, Mapping):
                label = str(subject.get("label") or "")
                if len(label) > 10:
                    return (
                        f"portrait MotionScene label {label!r} is {len(label)} characters; "
                        "keep every tile label at 10 characters or fewer"
                    )
        cursor = props.get("cursor")
        if isinstance(cursor, Mapping):
            label = str(cursor.get("label") or "")
            if len(label) > 10:
                return (
                    f"portrait MotionScene cursor label {label!r} is {len(label)} characters; "
                    "keep it at 10 characters or fewer"
                )
        return None
    if component != "FlowDiagram":
        return None
    nodes = props.get("nodes")
    if isinstance(nodes, list) and len(nodes) > 3:
        return (
            f"portrait FlowDiagram must use 3 nodes (got {len(nodes)}); "
            "consolidate the diagram so each label fits"
        )
    for node in nodes or ():
        if not isinstance(node, Mapping):
            continue
        label = str(node.get("label") or "")
        if len(label) > 18:
            return (
                f"portrait FlowDiagram node label {label!r} is {len(label)} characters; "
                "keep every node label at 18 characters or fewer"
            )
    return None


MAX_DISPLAY_WORDS = 8


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", str(text)))


def _unsupported_number(text: str, narration: str) -> str | None:
    allowed = _numbers(narration)
    for token in re.findall(r"\d+", str(text)):
        if token not in allowed:
            return token
    return None


def _display_error(component: str, props: Mapping, narration: str, grounded: bool = False) -> str | None:
    texts: list[str] = []
    if component == "MotionScene":
        title = str(props.get("title") or "")
        if len(title.split()) > MAX_DISPLAY_WORDS:
            return (
                f"MotionScene title {title!r} is {len(title.split())} words; "
                f"keep it to {MAX_DISPLAY_WORDS} words or fewer"
            )
        texts.append(title)
        for subject in props.get("subjects") or ():
            if not isinstance(subject, Mapping):
                continue
            label = str(subject.get("label") or "")
            if len(label.split()) > MAX_DISPLAY_WORDS:
                return (
                    f"MotionScene label {label!r} is {len(label.split())} words; "
                    f"keep every subject label to {MAX_DISPLAY_WORDS} words or fewer"
                )
            texts.append(label)
        cursor = props.get("cursor")
        if isinstance(cursor, Mapping):
            label = str(cursor.get("label") or "")
            if len(label.split()) > MAX_DISPLAY_WORDS:
                return (
                    f"MotionScene cursor label {label!r} is {len(label.split())} words; "
                    f"keep it to {MAX_DISPLAY_WORDS} words or fewer"
                )
            texts.append(label)
    elif component == "KineticText":
        lines = [str(line) for line in props.get("lines") or ()]
        for line in lines:
            if len(line.split()) > MAX_DISPLAY_WORDS:
                return (
                    f"KineticText line {line!r} is {len(line.split())} words; it must be a display "
                    f"phrase of at most {MAX_DISPLAY_WORDS} words, never a narration sentence"
                )
        joined = " ".join(lines)
        normalized = " ".join(re.findall(r"[a-z0-9]+", joined.lower()))
        spoken = " ".join(re.findall(r"[a-z0-9]+", narration.lower()))
        if len(spoken.split()) > MAX_DISPLAY_WORDS and normalized == spoken:
            return (
                "KineticText repeats the whole narration; use 1-3 short display phrases "
                "that state the meaning instead of duplicating the paragraph"
            )
        texts = lines
    elif component == "FlowDiagram":
        for node in props.get("nodes") or ():
            if isinstance(node, Mapping):
                texts.append(str(node.get("label") or ""))
        for edge in props.get("edges") or ():
            if isinstance(edge, Mapping):
                texts.append(str(edge.get("label") or ""))
        for text in texts:
            if len(text.split()) > MAX_DISPLAY_WORDS:
                return (
                    f"FlowDiagram label {text!r} is {len(text.split())} words; "
                    f"keep every label to {MAX_DISPLAY_WORDS} words or fewer"
                )
    elif grounded and component == "TerminalPanel":
        counter = props.get("counter")
        if isinstance(counter, Mapping):
            texts.append(f"counter {counter.get('to')}")
            texts.append(str(counter.get("label") or ""))
        for line in props.get("lines") or ():
            if isinstance(line, Mapping):
                texts.append(str(line.get("text") or ""))
    elif grounded and component == "MetricLineChart":
        for key in ("title", "x_label", "note"):
            texts.append(str(props.get(key) or ""))
        for series in props.get("series") or ():
            if isinstance(series, Mapping):
                texts.append(str(series.get("name") or ""))
                for point in series.get("points") or ():
                    texts.append(f"chart point {point:g}" if isinstance(point, (int, float)) else str(point))
    for text in texts:
        token = _unsupported_number(text, narration)
        if token:
            return (
                f"display text {text!r} invents the number {token!r}, which is not in the "
                "narration; never invent a statistic"
            )
    return None


def _visual_direction(beat: Mapping, position: int, total: int, research: Mapping) -> str:
    lines: list[str] = []
    on_screen = str(beat.get("on_screen") or "").strip()
    visual = str(beat.get("visual") or "").strip()
    if on_screen:
        lines.append(f"On screen: {on_screen}")
    if visual:
        lines.append(f"Planned visual: {visual}")
    if position == 1:
        opening = str((research or {}).get("opening_visual") or "").strip()
        if opening:
            lines.append(f"Opening visual, on screen from the first frame: {opening}")
        hook = str((research or {}).get("hook") or "").strip()
        if hook:
            lines.append(f"Spoken hook, never copied as display text: {hook}")
        lines.append("First frame rule: frame one must already be legible — no blank opening frame.")
    if position == total:
        payoff = str((research or {}).get("payoff") or "").strip()
        if payoff:
            lines.append(f"Payoff the last scene lands: {payoff}")
    return "\n".join(lines)


def _component_from(choice, allowed: list[str], scene_id: str, renderer: str) -> str:
    component = choice.get("component") if isinstance(choice, Mapping) else None
    component = component.strip() if isinstance(component, str) else ""
    if component not in allowed:
        raise StageError(
            f"storyboard: scene {scene_id!r} — component {component or choice!r} is not "
            f"supported by renderer {renderer!r}; choose one of: {', '.join(allowed)}"
        )
    return component


def _unique_id(candidate: str, used: set[str]) -> str:
    base = _slug(candidate, "scene")[:48] or "scene"
    value = base
    suffix = 2
    while value in used:
        tail = f"-{suffix}"
        value = base[: 48 - len(tail)] + tail
        suffix += 1
    used.add(value)
    return value


def run(ctx: StageContext) -> StageResult:
    script = ctx.require("script.json")
    strategy = ctx.require("strategy.json")
    if not isinstance(script, Mapping):
        raise StageError("storyboard: script.json is not an object")
    if not isinstance(strategy, Mapping):
        raise StageError("storyboard: strategy.json is not an object")

    renderer = strategy.get("renderer")
    if not isinstance(renderer, str) or not renderer.strip():
        raise StageError("storyboard: strategy.json has no renderer")
    renderer = renderer.strip()

    capabilities = (ctx.channel.get("renderers") or {}).get("capabilities") or {}
    declared = capabilities.get(renderer)
    if not isinstance(declared, list) or not declared:
        raise StageError(
            f"storyboard: renderer {renderer!r} is not configured for this channel; "
            f"configured: {', '.join(sorted(capabilities)) or 'none'}"
        )
    allowed = [component for component in declared if component in COMPONENT_SCHEMAS]
    if not allowed:
        raise StageError(
            f"storyboard: renderer {renderer!r} supports no known component "
            f"(declared: {', '.join(map(str, declared))})"
        )

    beats = script.get("beats")
    if not isinstance(beats, list) or not beats:
        raise StageError("storyboard: script.json has no beats")

    research = ctx.read_json("research.json")
    if not isinstance(research, Mapping):
        research = {}
    total_beats = len(beats)

    fmt = ctx.channel.get("format") or {}
    aspect = str(fmt.get("aspect") or "9:16")
    if aspect not in ASPECTS:
        aspect = "9:16"
    fps = _fps(fmt.get("fps", 30))
    slug = _slug(ctx.slug)
    contracts = "\n".join(f"- {CONTRACTS[component]}" for component in allowed)
    if aspect == "9:16":
        contracts += (
            "\n- Portrait rule: a FlowDiagram must use exactly 3 nodes; "
            "keep every node label at 18 characters or fewer. A MotionScene grid "
            "fits at most 5 columns by 4 rows and every tile label at most 10 characters."
        )
    system = _render_prompt(
        "storyboard",
        renderer=renderer,
        aspect=aspect,
        fps=str(fps),
        components=", ".join(allowed),
        contracts=contracts,
    )

    scenes: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    chosen: list[str] = []
    for index, beat in enumerate(beats, start=1):
        if not isinstance(beat, Mapping):
            raise StageError(f"storyboard: beat {index} is not an object")
        raw_id = str(beat.get("id") or f"beat-{index:02d}")
        scene_id = _unique_id(raw_id, used_ids)
        narration = str(beat.get("narration") or "").strip()
        if not narration:
            raise StageError(f"storyboard: beat {index} has empty narration")

        direction = _visual_direction(beat, index, total_beats, research)
        choice_prompt = f"Beat {scene_id} narration:\n{narration}\n"
        if direction:
            choice_prompt += direction + "\n"
        choice_prompt += (
            "The visual direction decides the props too: show what the narration means, "
            "do not restate it. "
            f"Choose one component from: {', '.join(allowed)}."
        )
        if "MotionScene" in allowed:
            choice_prompt += (
                "\nAction rule: when the beat shows something scanning, moving, or changing "
                "state in order, choose MotionScene — it is the only component that can show "
                "an action instead of a static card."
            )
        vary = len(allowed) > 1 and len(chosen) >= 2 and chosen[-1] == chosen[-2]
        if vary:
            alternatives = [name for name in allowed if name != chosen[-1]]
            choice_prompt += (
                f"\nVariation rule: the previous two scenes both used {chosen[-1]}. "
                f"Choose a different component ({', '.join(alternatives)}) — "
                "three identical scenes in a row are rejected."
            )
        choice = ctx.llm.json(
            stage="storyboard",
            system=system,
            prompt=choice_prompt,
            schema={"required": ["component"], "types": {"component": "string"}},
            temperature=_temperature(ctx, "storyboard", 0.4),
            max_tokens=400,
        )
        component = _component_from(choice, allowed, scene_id, renderer)
        if vary and component == chosen[-1]:
            strict_prompt = (
                choice_prompt
                + f"\nYou must choose a different component from {chosen[-1]}. "
                'Return {"component": "<name>"} only.'
            )
            choice = ctx.llm.json(
                stage="storyboard",
                system=system,
                prompt=strict_prompt,
                schema={"required": ["component"], "types": {"component": "string"}},
                temperature=_temperature(ctx, "storyboard", 0.4),
                max_tokens=400,
            )
            component = _component_from(choice, allowed, scene_id, renderer)
            if component == chosen[-1]:
                raise StageError(
                    f"storyboard: three consecutive {component} scenes; "
                    "vary the component so the visuals do not repeat"
                )
        chosen.append(component)

        props_prompt = f"Beat {scene_id} ({component}) narration:\n{narration}\n\n"
        if direction:
            props_prompt += (
                "Visual direction the props must realise, not merely name:\n"
                f"{direction}\n\n"
            )
        props_prompt += (
            "Display rule: KineticText lines are short display phrases of at most "
            f"{MAX_DISPLAY_WORDS} words, never a narration sentence or paragraph; FlowDiagram labels "
            "stay to a few words. Every number must come from the narration — never invent a "
            "statistic.\n"
            f"Return the props object for {component}. Required keys: "
            f"{', '.join(COMPONENT_SCHEMAS[component]['required'])}."
        )
        if component == "MotionScene":
            props_prompt += (
                "\nMotion rule: subjects persist across the scene; steps are ordered changes. "
                "Use kind 'cursor' with a subject id to move the scanner and light its trail, "
                "'move' with subject + to_cell for packets entering a shared lane, and 'tone' "
                "for a pure state change. Omit 'at' on every step to let caption beats schedule "
                "them; if you use 'at', keep the last change at least 0.6 s before the scene ends."
            )
            example = {
                "title": "Token check",
                "grid": {"rows": 2, "cols": 4},
                "subjects": [
                    {"id": "t1", "label": "GET", "glyph": "tile", "row": 0, "col": 0, "tone": "idle"},
                    {"id": "t5", "label": "GOT", "glyph": "tile", "row": 1, "col": 3, "tone": "idle"},
                ],
                "cursor": {"label": "scan", "row": 0, "col": 0},
                "steps": [
                    {"kind": "cursor", "to": "t1", "at": 0.3},
                    {"kind": "cursor", "to": "t5", "at": 0.9, "tone": "danger"},
                ],
            }
            props_prompt += (
                "\nCoordinate rule (zero-based): a grid is rows first, cols second. For a grid "
                "with rows R and cols C, row is 0..rows-1 and col is 0..cols-1; a position equal "
                "to rows or cols is out of range. The cursor's row/col and every to_cell "
                "[row, col] use the same bounds. Tiny valid example on a 2x4 grid "
                "(row 0..1, col 0..3):\n"
                "```json\n"
                + json.dumps(example, ensure_ascii=False)
                + "\n```"
            )
        props = _unwrap_props(
            ctx.llm.json(
                stage="storyboard",
                system=system,
                prompt=props_prompt,
                schema=COMPONENT_SCHEMAS[component],
                temperature=_temperature(ctx, "storyboard", 0.4),
                max_tokens=1800,
            )
        )
        scene = {
            "id": scene_id,
            "component": component,
            "narration": f"scenes/{scene_id}.txt",
            "props": props,
        }
        error = (
            _scene_error(scene, slug, aspect, fps)
            or _portrait_error(props, aspect, component)
            or _display_error(component, props, narration, grounded=bool(research))
        )
        if error:
            retry_prompt = (
                props_prompt
                + "\n\nYour previous props were rejected: "
                + json.dumps(props, ensure_ascii=False)
                + f"\nError: {error}\nReturn corrected props only."
            )
            props = _unwrap_props(
                ctx.llm.json(
                    stage="storyboard",
                    system=system,
                    prompt=retry_prompt,
                    schema=COMPONENT_SCHEMAS[component],
                    temperature=_temperature(ctx, "storyboard", 0.4),
                    max_tokens=1800,
                )
            )
            scene["props"] = props
            error = (
                _scene_error(scene, slug, aspect, fps)
                or _portrait_error(props, aspect, component)
                or _display_error(component, props, narration, grounded=bool(research))
            )
            if error:
                raise StageError(
                    f"storyboard: scene {scene_id!r} ({component}) violates "
                    f"the scene contract: {error}"
                )
        scenes.append(scene)

    document = {
        "schema": 1,
        "episode": slug,
        "aspect": aspect,
        "fps": fps,
        "scenes": scenes,
    }

    scenes_dir = ctx.episode_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    for beat, scene in zip(beats, scenes):
        (scenes_dir / f"{scene['id']}.txt").write_text(
            str(beat["narration"]).strip() + "\n", encoding="utf-8"
        )

    ctx.write_json("scenes.json", document)
    target = ctx.episode_dir / "scenes.json"
    try:
        load_scene_spec(target)
    except SpecError as exc:
        target.unlink(missing_ok=True)
        raise StageError(f"storyboard: assembled scenes.json is invalid: {exc}") from exc

    components: list[str] = []
    for scene in scenes:
        if scene["component"] not in components:
            components.append(scene["component"])
    ctx.log(f"storyboard: {len(scenes)} scenes via {renderer}")
    return StageResult(
        artifact="scenes.json",
        cost_usd=0.0,
        metrics={"scenes": len(scenes), "components": components},
    )
