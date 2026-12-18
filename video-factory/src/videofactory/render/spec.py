"""Scene-spec validation — the gate between a storyboard and a render.

`schemas/scenes.schema.json` is the published contract. This module enforces it
with a small JSON-Schema interpreter (the project may not take a dependency on
`jsonschema`), then adds the checks a schema cannot express: two series with
agreeing point counts, edges whose endpoints resolve, unique scene ids.

Everything fails **before** a composition is written, and every failure is
typed and names the scene it came from — a renderer never sees a half-valid spec.

Contract::

    {"schema": 1, "episode": "<slug>", "aspect": "16:9" | "9:16", "fps": 30,
     "scenes": [{"id": "scene-01", "component": "TerminalPanel",
                 "narration": "narration/scene-01.txt", "props": {...},
                 "extras": [{"component": "KineticText", "props": {...}}]}]}
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Mapping, Sequence

SCHEMA_VERSION = 1
SCHEMA_NAME = Path("schemas") / "scenes.schema.json"
DEFAULT_SCHEMA = Path(__file__).resolve().parents[3] / SCHEMA_NAME

# The registry is code-owned: the storyboard stage may only emit these ids.
COMPONENTS = (
    "TerminalPanel",
    "MetricLineChart",
    "FlowDiagram",
    "KineticText",
)

# Layers are composition furniture, not scene components: they are rendered by
# the composer and may not be named as a scene's primary component.
LAYERS = ("CaptionOverlay",)

# Required props per component. The schema file must agree (tests enforce it).
REQUIRED: dict[str, tuple[str, ...]] = {
    "TerminalPanel": ("title", "lines", "counter"),
    "MetricLineChart": ("title", "x_label", "series", "note"),
    "FlowDiagram": ("nodes", "edges"),
    "KineticText": ("lines",),
}

PROP_DEFS: dict[str, str] = {
    "TerminalPanel": "terminalPanelProps",
    "MetricLineChart": "metricLineChartProps",
    "FlowDiagram": "flowDiagramProps",
    "KineticText": "kineticTextProps",
}

# MotionScene is HyperFrames-only: the storyboard exposes it through the
# renderer capability list, and the shared component registry above stays the
# classic four so every other renderer keeps its existing contract.
MOTION_COMPONENTS = ("MotionScene",)
KNOWN_COMPONENTS = COMPONENTS + MOTION_COMPONENTS

MOTION_REQUIRED: dict[str, tuple[str, ...]] = {
    "MotionScene": ("title", "grid", "subjects", "steps"),
}
MOTION_PROP_DEFS: dict[str, str] = {
    "MotionScene": "motionSceneProps",
}
MOTION_TONES = ("idle", "accent", "success", "danger", "warn")
MOTION_GLYPHS = ("tile", "dot", "bar", "packet", "check", "cross")
MOTION_STEP_KINDS = ("cursor", "move", "tone")
MAX_MOTION_STEPS = 8
MAX_MOTION_SUBJECTS = 12
MOTION_TEXT_LIMITS = {"title": 48, "label": 16, "cursor": 16}
_MOTION_TEXT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._%+:-]*\Z")
_MOTION_BANNED_TEXT = (
    "<", ">", "{", "}", "//", "\\", "`",
    "http:", "https:", "javascript:", "data:", "vbscript:", "file:",
)

ASPECTS = ("16:9", "9:16")
MAX_EXTRAS = 2


# --- errors ---------------------------------------------------------------


class SpecError(Exception):
    """A scenes.json that must not be rendered."""

    def __init__(
        self,
        message: str,
        *,
        scene_id: str | None = None,
        key: str | None = None,
        component: str | None = None,
        extra_index: int | None = None,
    ) -> None:
        super().__init__(message)
        self.scene_id = scene_id
        self.key = key
        self.component = component
        self.extra_index = extra_index

    @property
    def where(self) -> str:
        if self.scene_id is None:
            return "scenes.json"
        if self.extra_index is None:
            return f"scene {self.scene_id!r}"
        return f"scene {self.scene_id!r} extra[{self.extra_index}]"


class UnknownComponent(SpecError):
    """A component id that is not in the registry."""


class MissingProp(SpecError):
    """A required prop is absent (the key is on the error and in the message)."""


class InvalidProp(SpecError):
    """A prop is present but wrong, or violates a cross-field rule."""


# --- loading --------------------------------------------------------------


def schema_path(root: str | Path | None = None) -> Path:
    if root is None:
        return DEFAULT_SCHEMA
    return Path(root) / SCHEMA_NAME


def load_scene_schema(path: str | Path | None = None) -> dict:
    target = Path(path) if path is not None else DEFAULT_SCHEMA
    try:
        schema = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SpecError(f"scene schema not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise SpecError(f"scene schema is not valid JSON: {target} (line {exc.lineno}: {exc.msg})") from exc
    if not isinstance(schema, dict) or not isinstance(schema.get("$defs"), dict):
        raise SpecError(f"scene schema must be a JSON object with $defs: {target}")
    return schema


def load_scene_spec(path: str | Path, *, schema: dict | None = None) -> dict:
    target = Path(path)
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SpecError(f"scene spec not found: {target}") from None
    except json.JSONDecodeError as exc:
        raise SpecError(f"scene spec is not valid JSON: {target} (line {exc.lineno}: {exc.msg})") from exc
    return validate_scene_spec(document, schema=schema)


# --- JSON Schema subset ---------------------------------------------------

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "null": type(None),
}


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _type_ok(value, name: str) -> bool:
    if name == "integer":
        return _is_int(value)
    if name == "number":
        return _is_number(value)
    expected = _TYPES.get(name)
    if expected is None:
        raise SpecError(f"scene schema declares an unsupported type {name!r}")
    return isinstance(value, expected)


def _resolve(node: Mapping, root: Mapping) -> Mapping:
    ref = node.get("$ref")
    if ref is None:
        return node
    if not isinstance(ref, str) or not ref.startswith("#/"):
        raise SpecError(f"scene schema declares an unsupported $ref {ref!r}")
    target: object = root
    for part in ref[2:].split("/"):
        if not isinstance(target, Mapping) or part not in target:
            raise SpecError(f"scene schema has an unresolvable $ref {ref!r}")
        target = target[part]
    if not isinstance(target, Mapping):
        raise SpecError(f"scene schema $ref {ref!r} does not point at a schema object")
    return target  # type: ignore[return-value]


def _errors(value, node: Mapping, root: Mapping, path: str) -> list[str]:
    """Validate against the JSON Schema subset the scene schema uses."""
    node = _resolve(node, root)
    errors: list[str] = []

    for sub in node.get("allOf") or []:
        errors.extend(_errors(value, sub, root, path))

    if isinstance(node.get("if"), Mapping):
        if not _errors(value, node["if"], root, path):
            errors.extend(_errors(value, node.get("then") or {}, root, path))

    declared = node.get("type")
    if declared is not None:
        names = declared if isinstance(declared, list) else [declared]
        if not any(_type_ok(value, name) for name in names):
            got = "null" if value is None else type(value).__name__
            return errors + [f"{path}: expected {'/'.join(names)}, got {got}"]

    if "const" in node and value != node["const"]:
        errors.append(f"{path}: expected constant {node['const']!r}, got {value!r}")
    if "enum" in node and value not in node["enum"]:
        errors.append(f"{path}: {value!r} is not one of {node['enum']}")

    if isinstance(value, str):
        if "minLength" in node and len(value) < node["minLength"]:
            errors.append(f"{path}: shorter than {node['minLength']} characters")
        pattern = node.get("pattern")
        if pattern and re.search(pattern, value) is None:
            errors.append(f"{path}: {value!r} does not match {pattern!r}")
    elif _is_number(value):
        if "minimum" in node and value < node["minimum"]:
            errors.append(f"{path}: {value!r} is below the minimum {node['minimum']!r}")
        if "maximum" in node and value > node["maximum"]:
            errors.append(f"{path}: {value!r} is above the maximum {node['maximum']!r}")
    elif isinstance(value, dict):
        for key in node.get("required") or []:
            if key not in value:
                errors.append(f"{path}: missing required key {key!r}")
        properties = node.get("properties") or {}
        for key, sub in properties.items():
            if key in value:
                errors.extend(_errors(value[key], sub, root, f"{path}.{key}"))
        extra = sorted(set(value) - set(properties))
        additional = node.get("additionalProperties", True)
        if additional is False and extra:
            errors.append(f"{path}: unexpected key(s) {extra}")
        elif isinstance(additional, Mapping):
            for key in extra:
                errors.extend(_errors(value[key], additional, root, f"{path}.{key}"))
    elif isinstance(value, list):
        items = node.get("items")
        if isinstance(items, Mapping):
            for index, item in enumerate(value):
                errors.extend(_errors(item, items, root, f"{path}[{index}]"))
        if "minItems" in node and len(value) < node["minItems"]:
            errors.append(f"{path}: needs at least {node['minItems']} item(s), got {len(value)}")
        if "maxItems" in node and len(value) > node["maxItems"]:
            errors.append(f"{path}: allows at most {node['maxItems']} item(s), got {len(value)}")

    return errors


# --- validation -----------------------------------------------------------


def validate_scene_spec(document, *, schema: dict | None = None) -> dict:
    """Validate and return the document unchanged; raises :class:`SpecError`."""
    schema = schema if schema is not None else load_scene_schema()
    if not isinstance(document, Mapping):
        raise SpecError("scenes.json must be a JSON object")
    document = dict(document)

    _check_envelope(document, schema)

    seen: set[str] = set()
    for index, scene in enumerate(document["scenes"]):
        _check_scene(scene, index, seen, schema)

    _check_document(document, schema)
    return document


def _check_envelope(document: Mapping, schema: Mapping) -> None:
    for key in ("schema", "episode", "aspect", "fps", "scenes"):
        if key not in document:
            raise SpecError(f"scenes.json: missing required key {key!r}")

    if document["schema"] != SCHEMA_VERSION:
        raise SpecError(f"scenes.json: schema must be {SCHEMA_VERSION}, got {document['schema']!r}")
    if not isinstance(document["episode"], str) or not document["episode"].strip():
        raise SpecError("scenes.json: 'episode' must be a non-empty string")
    if document["aspect"] not in ASPECTS:
        raise SpecError(f"scenes.json: aspect must be one of {list(ASPECTS)}, got {document['aspect']!r}")
    if not _is_int(document["fps"]) or not 1 <= document["fps"] <= 120:
        raise SpecError(f"scenes.json: fps must be an integer between 1 and 120, got {document['fps']!r}")
    if not isinstance(document["scenes"], list) or not document["scenes"]:
        raise SpecError("scenes.json: 'scenes' must be a non-empty list")


def _check_scene(scene, index: int, seen: set[str], schema: Mapping) -> None:
    if not isinstance(scene, Mapping):
        raise SpecError(f"scenes.json: scenes[{index}] must be an object")

    scene_id = scene.get("id")
    if not isinstance(scene_id, str) or not scene_id.strip():
        raise SpecError(f"scenes.json: scenes[{index}] needs a non-empty 'id'")
    if scene_id in seen:
        raise SpecError(f"scenes.json: duplicate scene id {scene_id!r}", scene_id=scene_id)
    seen.add(scene_id)

    for key in ("id", "component", "narration", "props"):
        if key not in scene:
            raise SpecError(f"scene {scene_id!r}: missing required key {key!r}", scene_id=scene_id)
    if not isinstance(scene["narration"], str) or not scene["narration"].strip():
        raise SpecError(f"scene {scene_id!r}: 'narration' must be a path string", scene_id=scene_id)

    component = scene["component"]
    if component not in KNOWN_COMPONENTS:
        raise UnknownComponent(
            f"scene {scene_id!r}: unknown component {component!r}; "
            f"known components: {', '.join(KNOWN_COMPONENTS)}",
            scene_id=scene_id,
            component=component if isinstance(component, str) else None,
        )

    props = scene["props"]
    if not isinstance(props, Mapping):
        raise SpecError(f"scene {scene_id!r}: 'props' must be an object", scene_id=scene_id)
    _check_props(component, props, scene_id=scene_id, extra_index=None, schema=schema)

    extras = scene.get("extras")
    if extras is None:
        extras = []
    if not isinstance(extras, list):
        raise SpecError(f"scene {scene_id!r}: 'extras' must be a list", scene_id=scene_id)
    if len(extras) > MAX_EXTRAS:
        raise SpecError(
            f"scene {scene_id!r}: at most {MAX_EXTRAS} extras per scene, got {len(extras)}",
            scene_id=scene_id,
        )
    used = {component}
    for position, extra in enumerate(extras):
        if not isinstance(extra, Mapping):
            raise SpecError(f"scene {scene_id!r} extra[{position}]: must be an object", scene_id=scene_id,
                            extra_index=position)
        extra_component = extra.get("component")
        if extra_component not in KNOWN_COMPONENTS:
            raise UnknownComponent(
                f"scene {scene_id!r} extra[{position}]: unknown component {extra_component!r}; "
                f"known components: {', '.join(KNOWN_COMPONENTS)}",
                scene_id=scene_id,
                component=extra_component if isinstance(extra_component, str) else None,
                extra_index=position,
            )
        if extra_component == "MotionScene":
            raise InvalidProp(
                f"scene {scene_id!r} extra[{position}]: MotionScene is a primary component; "
                "it cannot be an extra layer",
                scene_id=scene_id,
                component=extra_component,
                extra_index=position,
            )
        if extra_component in used:
            raise InvalidProp(
                f"scene {scene_id!r} extra[{position}]: {extra_component!r} is already the primary "
                f"component of this scene",
                scene_id=scene_id,
                component=extra_component,
                extra_index=position,
            )
        used.add(extra_component)
        extra_props = extra.get("props")
        if not isinstance(extra_props, Mapping):
            raise SpecError(
                f"scene {scene_id!r} extra[{position}]: 'props' must be an object",
                scene_id=scene_id,
                extra_index=position,
            )
        _check_props(extra_component, extra_props, scene_id=scene_id, extra_index=position, schema=schema)


def _label(scene_id: str, component: str, extra_index: int | None) -> str:
    where = f"scene {scene_id!r}"
    if extra_index is not None:
        where += f" extra[{extra_index}]"
    return f"{where} ({component})"


def _check_props(
    component: str,
    props: Mapping,
    *,
    scene_id: str,
    extra_index: int | None,
    schema: Mapping,
) -> None:
    label = _label(scene_id, component, extra_index)

    required = MOTION_REQUIRED.get(component) or REQUIRED[component]
    prop_def = MOTION_PROP_DEFS.get(component) or PROP_DEFS[component]

    for key in required:
        if key not in props:
            raise MissingProp(
                f"{label}: missing required prop {key!r}",
                scene_id=scene_id,
                key=key,
                component=component,
                extra_index=extra_index,
            )

    if component == "MetricLineChart":
        series = props.get("series")
        if isinstance(series, list) and len(series) != 2:
            raise InvalidProp(
                f"{label}: props.series must contain exactly 2 series, got {len(series)}",
                scene_id=scene_id,
                component=component,
                extra_index=extra_index,
            )

    node = _resolve({"$ref": f"#/$defs/{prop_def}"}, schema)
    errors = _errors(dict(props), node, schema, "props")
    if errors:
        raise InvalidProp(
            f"{label}: {errors[0]}",
            scene_id=scene_id,
            component=component,
            extra_index=extra_index,
        )

    if component == "MotionScene":
        _check_motion_semantics(
            props, scene_id=scene_id, extra_index=extra_index, label=label
        )
    else:
        _check_semantics(component, props, scene_id=scene_id, extra_index=extra_index, label=label)


def _semantic_error(label: str, message: str, *, scene_id: str, component: str,
                    extra_index: int | None) -> InvalidProp:
    return InvalidProp(
        f"{label}: {message}",
        scene_id=scene_id,
        component=component,
        extra_index=extra_index,
    )


def _check_semantics(
    component: str,
    props: Mapping,
    *,
    scene_id: str,
    extra_index: int | None,
    label: str,
) -> None:
    if component == "MetricLineChart":
        series = props["series"]
        if len(series) != 2:
            raise _semantic_error(
                label,
                f"props.series must contain exactly 2 series, got {len(series)}",
                scene_id=scene_id,
                component=component,
                extra_index=extra_index,
            )
        counts = [len(item["points"]) for item in series]
        if counts[0] != counts[1]:
            raise _semantic_error(
                label,
                f"props.series point counts must match, got {counts[0]} and {counts[1]}",
                scene_id=scene_id,
                component=component,
                extra_index=extra_index,
            )

    elif component == "FlowDiagram":
        nodes = props["nodes"]
        ids = [node["id"] for node in nodes]
        if len(set(ids)) != len(ids):
            raise _semantic_error(
                label,
                f"props.nodes repeat a node id: {sorted({node_id for node_id in ids if ids.count(node_id) > 1})}",
                scene_id=scene_id,
                component=component,
                extra_index=extra_index,
            )
        known = set(ids)
        for position, edge in enumerate(props["edges"]):
            for endpoint in ("from", "to"):
                if edge[endpoint] not in known:
                    raise _semantic_error(
                        label,
                        f"props.edges[{position}] {endpoint} {edge[endpoint]!r} is an unknown node "
                        f"(known: {', '.join(sorted(known))})",
                        scene_id=scene_id,
                        component=component,
                        extra_index=extra_index,
                    )
        terminal = props.get("terminal")
        if terminal is not None and terminal not in known:
            raise _semantic_error(
                label,
                f"props.terminal {terminal!r} is an unknown node (known: {', '.join(sorted(known))})",
                scene_id=scene_id,
                component=component,
                extra_index=extra_index,
            )


def _motion_error(label: str, message: str, *, scene_id: str, extra_index: int | None):
    return InvalidProp(
        f"{label}: {message}",
        scene_id=scene_id,
        component="MotionScene",
        extra_index=extra_index,
    )


def _check_motion_text(
    value: str,
    kind: str,
    *,
    scene_id: str,
    extra_index: int | None,
    label: str,
    where: str,
) -> None:
    limit = MOTION_TEXT_LIMITS[kind]
    if len(value) > limit:
        raise _motion_error(
            label,
            f"{where} is {len(value)} characters; the limit is {limit}",
            scene_id=scene_id,
            extra_index=extra_index,
        )
    if _MOTION_TEXT_RE.match(value) is None:
        raise _motion_error(
            label,
            f"{where} {value!r} contains characters outside letters, digits, space and ._%+:-; "
            "model HTML, CSS, paths and URLs are not accepted",
            scene_id=scene_id,
            extra_index=extra_index,
        )
    lowered = value.casefold()
    for banned in _MOTION_BANNED_TEXT:
        if banned in lowered:
            raise _motion_error(
                label,
                f"unsafe text in {where}: {banned!r} is not allowed",
                scene_id=scene_id,
                extra_index=extra_index,
            )


def _check_motion_semantics(
    props: Mapping,
    *,
    scene_id: str,
    extra_index: int | None,
    label: str,
) -> None:
    """Cross-field checks the JSON Schema cannot express for a MotionScene."""
    grid = props["grid"]
    rows = int(grid["rows"])
    cols = int(grid["cols"])
    subjects = props["subjects"]
    steps = props["steps"]

    if len(subjects) > MAX_MOTION_SUBJECTS:
        raise _motion_error(
            label,
            f"props.subjects allows at most {MAX_MOTION_SUBJECTS} objects, got {len(subjects)}",
            scene_id=scene_id,
            extra_index=extra_index,
        )
    if len(steps) > MAX_MOTION_STEPS:
        raise _motion_error(
            label,
            f"props.steps allows at most {MAX_MOTION_STEPS} keyframes, got {len(steps)}",
            scene_id=scene_id,
            extra_index=extra_index,
        )

    _check_motion_text(
        str(props["title"]), "title", scene_id=scene_id, extra_index=extra_index,
        label=label, where="props.title",
    )

    state: dict[str, dict] = {}
    cells: dict[tuple[int, int], str] = {}
    for position, subject in enumerate(subjects):
        subject_id = str(subject["id"])
        if subject_id in state:
            raise _motion_error(
                label,
                f"props.subjects repeat the id {subject_id!r}",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        _check_motion_text(
            str(subject["label"]), "label", scene_id=scene_id, extra_index=extra_index,
            label=label, where=f"props.subjects[{position}].label",
        )
        if subject["glyph"] not in MOTION_GLYPHS:
            raise _motion_error(
                label,
                f"props.subjects[{position}].glyph {subject['glyph']!r} is not one of "
                f"{list(MOTION_GLYPHS)}",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        row = int(subject["row"])
        col = int(subject["col"])
        if not (0 <= row < rows and 0 <= col < cols):
            raise _motion_error(
                label,
                f"subject {subject_id!r} at ({row}, {col}) is outside the "
                f"{cols}-column/{rows}-row grid",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        cell = (row, col)
        if cell in cells:
            raise _motion_error(
                label,
                f"subjects {cells[cell]!r} and {subject_id!r} occupy the same cell "
                f"({row}, {col})",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        cells[cell] = subject_id
        tone = str(subject["tone"])
        if tone not in MOTION_TONES:
            raise _motion_error(
                label,
                f"props.subjects[{position}].tone {tone!r} is not one of {list(MOTION_TONES)}",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        state[subject_id] = {"row": row, "col": col, "tone": tone}

    cursor = props.get("cursor")
    cursor_cell: tuple[int, int] | None = None
    if cursor is not None:
        _check_motion_text(
            str(cursor["label"]), "cursor", scene_id=scene_id, extra_index=extra_index,
            label=label, where="props.cursor.label",
        )
        cursor_cell = (int(cursor["row"]), int(cursor["col"]))
        if not (0 <= cursor_cell[0] < rows and 0 <= cursor_cell[1] < cols):
            raise _motion_error(
                label,
                f"props.cursor at {cursor_cell} is outside the {cols}-column/{rows}-row grid",
                scene_id=scene_id,
                extra_index=extra_index,
            )

    has_cursor_step = any(step.get("kind") == "cursor" for step in steps)
    if has_cursor_step and cursor is None:
        raise _motion_error(
            label,
            "props.steps contain a 'cursor' action but props.cursor is missing",
            scene_id=scene_id,
            extra_index=extra_index,
        )

    all_at = all("at" in step for step in steps)
    if any("at" in step for step in steps) and not all_at:
        raise _motion_error(
            label,
            "props.steps must all specify 'at' or all omit it (cue-driven timing)",
            scene_id=scene_id,
            extra_index=extra_index,
        )

    previous_at: float | None = None
    for position, step in enumerate(steps):
        kind = str(step.get("kind"))
        if kind not in MOTION_STEP_KINDS:
            raise _motion_error(
                label,
                f"props.steps[{position}].kind {kind!r} is not one of {list(MOTION_STEP_KINDS)}",
                scene_id=scene_id,
                extra_index=extra_index,
            )
        allowed = {"kind"}
        if all_at:
            allowed.add("at")
        if kind == "cursor":
            allowed.update({"to", "tone"})
        elif kind == "move":
            allowed.update({"subject", "to_cell", "tone"})
        else:
            allowed.update({"subject", "tone"})
        unexpected = sorted(set(step) - allowed)
        if unexpected:
            raise _motion_error(
                label,
                f"props.steps[{position}] ({kind}) does not accept {unexpected}",
                scene_id=scene_id,
                extra_index=extra_index,
            )

        if all_at:
            value = step["at"]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise _motion_error(
                    label,
                    f"props.steps[{position}].at must be a number of seconds",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            at = float(value)
            if at < 0:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].at must be >= 0",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            if previous_at is not None and at <= previous_at:
                raise _motion_error(
                    label,
                    f"props.steps must be in strictly increasing time order; "
                    f"step {position} at {at:g}s follows {previous_at:g}s",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            previous_at = at

        if kind == "cursor":
            target_id = step.get("to")
            if not isinstance(target_id, str) or target_id not in state:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].to {target_id!r} is an unknown subject "
                    f"(known: {', '.join(sorted(state))})",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            target = state[target_id]
            new_cell = (target["row"], target["col"])
            new_tone = str(step.get("tone") or "accent")
            if new_tone not in MOTION_TONES:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].tone {new_tone!r} is not one of {list(MOTION_TONES)}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            changed = False
            if cursor_cell != new_cell:
                cursor_cell = new_cell
                changed = True
            if target["tone"] != new_tone:
                target["tone"] = new_tone
                changed = True
            if not changed:
                raise _motion_error(
                    label,
                    f"props.steps[{position}] changes nothing: the cursor is already on "
                    f"{target_id!r} with tone {new_tone!r}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
        elif kind == "move":
            subject_id = step.get("subject")
            if not isinstance(subject_id, str) or subject_id not in state:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].subject {subject_id!r} is an unknown subject "
                    f"(known: {', '.join(sorted(state))})",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            cell_value = step.get("to_cell")
            if (
                not isinstance(cell_value, list)
                or len(cell_value) != 2
                or any(isinstance(value, bool) or not isinstance(value, int) for value in cell_value)
            ):
                raise _motion_error(
                    label,
                    f"props.steps[{position}].to_cell must be [row, col] integers",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            target_cell = (cell_value[0], cell_value[1])
            if not (0 <= target_cell[0] < rows and 0 <= target_cell[1] < cols):
                raise _motion_error(
                    label,
                    f"props.steps[{position}].to_cell {target_cell} is outside the "
                    f"{cols}-column/{rows}-row grid",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            occupant = cells.get(target_cell)
            if occupant is not None and occupant != subject_id:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].to_cell {target_cell} is occupied by "
                    f"{occupant!r}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            subject = state[subject_id]
            moved = (subject["row"], subject["col"]) != target_cell
            tone_changed = False
            if "tone" in step:
                new_tone = str(step["tone"])
                if new_tone not in MOTION_TONES:
                    raise _motion_error(
                        label,
                        f"props.steps[{position}].tone {new_tone!r} is not one of "
                        f"{list(MOTION_TONES)}",
                        scene_id=scene_id,
                        extra_index=extra_index,
                    )
                tone_changed = subject["tone"] != new_tone
                subject["tone"] = new_tone
            if not moved and not tone_changed:
                raise _motion_error(
                    label,
                    f"props.steps[{position}] changes nothing: {subject_id!r} is already "
                    f"at {target_cell}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            if moved:
                del cells[(subject["row"], subject["col"])]
                subject["row"], subject["col"] = target_cell
                cells[target_cell] = subject_id
        else:  # tone
            subject_id = step.get("subject")
            if not isinstance(subject_id, str) or subject_id not in state:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].subject {subject_id!r} is an unknown subject "
                    f"(known: {', '.join(sorted(state))})",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            if "tone" not in step:
                raise _motion_error(
                    label,
                    f"props.steps[{position}] (tone) requires a 'tone'",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            new_tone = str(step["tone"])
            if new_tone not in MOTION_TONES:
                raise _motion_error(
                    label,
                    f"props.steps[{position}].tone {new_tone!r} is not one of {list(MOTION_TONES)}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            if state[subject_id]["tone"] == new_tone:
                raise _motion_error(
                    label,
                    f"props.steps[{position}] changes nothing: {subject_id!r} already has "
                    f"tone {new_tone!r}",
                    scene_id=scene_id,
                    extra_index=extra_index,
                )
            state[subject_id]["tone"] = new_tone


def _check_document(document: Mapping, schema: Mapping) -> None:
    """Backstop: the whole document against the schema file, if the typed pass let it through."""
    errors = _errors(dict(document), schema, schema, "$")
    if errors:
        shown = "; ".join(errors[:3])
        more = "" if len(errors) <= 3 else f" (+{len(errors) - 3} more)"
        raise SpecError(f"scenes.json does not match {SCHEMA_NAME.as_posix()}: {shown}{more}")


# --- helpers for downstream stages ---------------------------------------


def scene_components(scene: Mapping) -> list[tuple[str, Mapping, int | None]]:
    """Every component in a validated scene: primary first, then extras in order."""
    layers: list[tuple[str, Mapping, int | None]] = [(scene["component"], scene["props"], None)]
    for position, extra in enumerate(scene.get("extras") or ()):
        layers.append((extra["component"], extra["props"], position))
    return layers


def iter_components(document: Mapping) -> Sequence[tuple[str, str, Mapping, int | None]]:
    """(scene_id, component, props, extra_index) for the whole validated document."""
    out = []
    for scene in document["scenes"]:
        for component, props, extra_index in scene_components(scene):
            out.append((scene["id"], component, props, extra_index))
    return tuple(out)
