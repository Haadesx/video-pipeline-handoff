"""Compose an episode into a runnable HyperFrames project.

Inputs, all from disk: ``episodes/<slug>/scenes.json`` (validated first),
``build/timings.json`` (G3 timeline) and ``build/captions.json`` (G3 captions).
Output: ``build/composition/{index.html, hyperframes.json, package.json}`` plus
the vendored GSAP and fonts — no network, no clock, no randomness.

The composition is monolithic on purpose: every scene is one ``.clip`` section
directly under the root, and *all* motion (components, extras and captions) is
added to the single paused timeline at ``window.__timelines["main"]`` at absolute
video time. Clip timing comes only from ``timings.json``.
"""

from __future__ import annotations

import json
import shutil
import textwrap
from videofactory import shotplan
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from types import SimpleNamespace

from . import components as comp
from . import motion
from . import motion_scene
from . import spec as scene_spec
from .tokens import Frame, frame_for

SCENE_SPEC_NAME = "scenes.json"
TIMINGS_NAME = "timings.json"
CAPTIONS_NAME = "captions.json"
COMPOSITION_DIR = "composition"
HYPERFRAMES_VERSION = "0.7.63"
TOLERANCE_S = 1e-6

DEFAULT_TEMPLATES = Path(__file__).resolve().parents[3] / "templates" / "vendor"


class ComposeError(Exception):
    """The episode cannot be composed; the message names what is wrong."""


# A spec rejection keeps its own type so callers can tell "bad input" from
# "missing artefact" without catching a bare Exception.
SceneSpecError = scene_spec.SpecError


@dataclass(frozen=True)
class ComposeResult:
    out_dir: Path
    index_html: Path
    hyperframes_json: Path
    package_json: Path
    scene_count: int
    duration_s: float
    spec: dict
    timings: dict
    captions: dict
    files: tuple[Path, ...]


# --- paths ----------------------------------------------------------------


def templates_dir(root: str | Path | None = None) -> Path:
    """The vendored runtime (gsap + fonts) that gets copied into every project."""
    return Path(root) if root is not None else DEFAULT_TEMPLATES


def project_dir(episode, build_dir=None) -> Path:
    return Path(build_dir or Path(episode) / "build") / COMPOSITION_DIR


# --- io -------------------------------------------------------------------


def _read_json(path: Path, label: str) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ComposeError(f"{label} not found: {path} (run the narration/audio stages first)") from None
    except json.JSONDecodeError as exc:
        raise ComposeError(f"{label} is not valid JSON: {path} (line {exc.lineno}: {exc.msg})") from exc
    if not isinstance(document, dict):
        raise ComposeError(f"{label} must be a JSON object: {path}")
    return document


# --- validation -----------------------------------------------------------


def _check_timings(timings: dict, fps: int, label: str = "build/timings.json") -> None:
    if timings.get("fps") != fps:
        raise ComposeError(
            f"scenes.json fps {fps} does not match {label} fps {timings.get('fps')!r}"
        )
    total = timings.get("total_frames")
    if not isinstance(total, int) or total <= 0:
        raise ComposeError(f"{label} has no positive total_frames ({total!r})")
    scenes = timings.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ComposeError(f"{label} has no scenes")


def _check_scene_alignment(spec: dict, timings: dict) -> None:
    spec_ids = [scene["id"] for scene in spec["scenes"]]
    timing_ids = [scene.get("scene_id") for scene in timings["scenes"]]
    if spec_ids != timing_ids:
        missing = [scene_id for scene_id in spec_ids if scene_id not in timing_ids]
        extra = [scene_id for scene_id in timing_ids if scene_id not in spec_ids]
        if missing:
            detail = f"timings is missing {', '.join(missing)}"
        elif extra:
            detail = f"timings has scenes the spec does not declare: {', '.join(map(str, extra))}"
        else:
            detail = "the scene order differs"
        raise ComposeError(
            f"scenes.json and build/timings.json disagree: {detail} "
            f"(spec {spec_ids}, timings {timing_ids})"
        )
    for scene in timings["scenes"]:
        if not isinstance(scene.get("start_frame"), int) or not isinstance(scene.get("duration_frames"), int):
            raise ComposeError(
                f"build/timings.json: scene {scene.get('scene_id')!r} lacks integer start_frame/duration_frames"
            )
        if scene["duration_frames"] <= 0:
            raise ComposeError(
                f"build/timings.json: scene {scene.get('scene_id')!r} has no duration"
            )


def _cues_for(entry: dict, timing: dict, fps: float) -> tuple[comp.Cue, ...]:
    scene_id = timing["scene_id"]
    start_s = timing["start_frame"] / fps
    end_s = (timing["start_frame"] + timing["duration_frames"]) / fps
    cues: list[comp.Cue] = []
    for position, cue in enumerate(entry.get("cues") or ()):
        try:
            cue_start = float(cue["start_s"])
            cue_end = float(cue["end_s"])
        except (KeyError, TypeError, ValueError):
            raise ComposeError(
                f"build/captions.json: scene {scene_id!r} cue {position} lacks numeric start_s/end_s"
            ) from None
        if cue_end <= cue_start:
            raise ComposeError(
                f"build/captions.json: scene {scene_id!r} cue {position} ends before it starts"
            )
        if cue_start < start_s - TOLERANCE_S or cue_end > end_s + TOLERANCE_S:
            raise ComposeError(
                f"build/captions.json: scene {scene_id!r} cue {position} "
                f"[{cue_start:.3f}, {cue_end:.3f}]s falls outside the scene [{start_s:.3f}, {end_s:.3f}]s"
            )
        lines = cue.get("lines") or ()
        if lines and (not isinstance(lines, (list, tuple)) or len(lines) > 2):
            raise ComposeError(
                f"build/captions.json: scene {scene_id!r} cue {position} has "
                f"{len(lines)} lines; the caption plate holds at most two"
            )
        cues.append(
            comp.Cue(
                start_s=cue_start - start_s,
                end_s=cue_end - start_s,
                text=str(cue["text"]),
                lines=tuple(str(line) for line in lines),
            )
        )
    return tuple(cues)


# --- composition ----------------------------------------------------------


# Deterministic camera states, cycled per shot. A shot changes how you are looking at the
# picture, not what is in it: nothing is added or removed, so no collision can be introduced.
_CAMERA_CYCLE = (
    (1.000, 0.0, 0.0),
    (1.035, 1.4, -1.0),
    (0.982, -1.4, 1.0),
    (1.020, -1.0, -1.4),
    (1.030, 1.0, 1.2),
)


def _camera_js(scene_id: str, shots, ctx) -> str:
    """Emit one framing transition per shot, anchored at the shot's own start time."""
    if not shots:
        return ""
    target = f'#clip-{scene_id} .vf-layer--primary'
    out = [
        f'tl.set("{target}", {{ transformOrigin: "50% 50%" }}, {ctx.at(0.0)});'
    ]
    previous = (1.0, 0.0, 0.0)
    for index, shot in enumerate(shots):
        scale, x_pct, y_pct = _CAMERA_CYCLE[index % len(_CAMERA_CYCLE)] if index else (1.0, 0.0, 0.0)
        move_s = round(min(0.55, max(0.25, shot.duration_s * 0.35)), 3)
        out.append(
            f'tl.fromTo("{target}", '
            f'{{ scale: {previous[0]}, xPercent: {previous[1]}, yPercent: {previous[2]} }}, '
            f'{{ scale: {scale}, xPercent: {x_pct}, yPercent: {y_pct}, '
            f'duration: {move_s}, ease: "power2.out" }}, {ctx.at(shot.start_s)});'
        )
        previous = (scale, x_pct, y_pct)
    return "\n        ".join(out)



def _callout_text(text: str) -> str:
    """Compress a spoken cue into a plate: 2-6 words, the proposition's own words."""
    words = [w.strip(".,;:!?") for w in (text or "").split()]
    words = [w for w in words if w]
    if not words:
        return ""
    if len(words) <= 6:
        return " ".join(words).capitalize()
    # keep the clause that carries the number or the verb
    for start in range(len(words) - 5):
        window = words[start:start + 6]
        if any(ch.isdigit() for ch in " ".join(window)):
            return " ".join(window).capitalize()
    return " ".join(words[:6]).capitalize()

def _indent(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line.strip() else line for line in textwrap.dedent(text).splitlines())


def _render_layer(component: str, props: Mapping, ctx, *, beats=()):
    """Dispatch one scene layer; MotionScene keeps its HyperFrames-only contract."""
    if component == "MotionScene":
        local = dict(props)
        try:
            motion_scene.step_times(
                local, duration_s=ctx.duration_s, beats=tuple(beats)
            )
        except motion_scene.MotionSceneError as exc:
            raise ComposeError(f"scene {ctx.scene_id!r} MotionScene: {exc}") from exc
        return motion_scene.render(local, ctx, beats=tuple(beats))
    return comp.render_component(component, props, ctx)


def _document(spec: dict, timings: dict, captions: dict, *, slug: str | None = None) -> tuple[str, dict]:
    frame = frame_for(spec["aspect"])
    fps = float(timings["fps"])
    total_frames = int(timings["total_frames"])
    duration_s = total_frames / fps
    caption_scenes = {entry.get("scene_id"): entry for entry in captions.get("scenes") or ()}

    sections: list[str] = []
    statements: list[str] = []
    for track, (scene, timing) in enumerate(zip(spec["scenes"], timings["scenes"]), start=1):
        start_s = timing["start_frame"] / fps
        scene_duration = timing["duration_frames"] / fps
        ctx = comp.RenderContext(
            scene_id=scene["id"],
            start_s=start_s,
            duration_s=scene_duration,
            frame=frame,
            index=0,
        )
        cues = _cues_for(caption_scenes.get(scene["id"], {}), timing, fps)
        caption = comp.caption_overlay(cues, ctx)
        # captions.json stores per-scene times for scenes after the first: beat
        # planning and actions both need absolute composition time
        absolute = [
            SimpleNamespace(start_s=start_s + cue.start_s, end_s=start_s + cue.end_s, text=cue.text)
            for cue in cues
        ]
        beats = motion.beat_seconds(absolute, start_s, start_s + scene_duration)
        shots = shotplan.build_plan(absolute, start_s, start_s + scene_duration)
        relative_beats = tuple(round(beat.start_s - start_s + 0.2, 3) for beat in beats)
        # Overlay beat labels are gone. Measured over the pilot they produced 131 text
        # collisions (a counter "3" landing on the flow's "stop & escalate" at 70% of
        # that card's area). The components stage their own beats instead.
        actions: list[motion.Action] = []
        props = dict(scene["props"])
        if scene["component"] == "FlowDiagram" and len(beats) >= 5:
            relative = [round(beat.start_s - start_s + 0.2, 3) for beat in beats]
            props["reveal"] = {
                "nodes": relative[:5],
                "connectors": relative[5] if len(relative) > 5 else relative[-1],
                # after the diagram is complete the beats walk a focus across the cards,
                # so the last third of the scene is never a still frame
                "focus": relative[5:],
                # one proposition per later beat, taken from the narration itself so the
                # plate can never contradict what is being said
                "callouts": [
                    (round(c.start_s - start_s + 0.25, 3), _callout_text(c.text))
                    for c in absolute
                    if beats[5].start_s <= c.start_s <= start_s + scene_duration - 14.0
                    and _callout_text(c.text)
                ][:4],
            }
        if scene["component"] == "TerminalPanel" and len(beats) > 3:
            props["reveal"] = {"pulses": [round(b.start_s - start_s + 0.2, 3) for b in beats[3:]]}
        if scene["component"] == "MetricLineChart" and len(beats) >= 3:
            relative = [round(beat.start_s - start_s + 0.25, 3) for beat in beats]
            props["reveal"] = {
                "series": relative[:2],
                "values": relative[2],
                "highlight": relative[3] if len(relative) > 3 else relative[-1],
                "highlight_from": 0.70,
                "highlight_to": 0.90,
                "highlight_label": "where the money went",
            }
        primary = _render_layer(scene["component"], props, ctx, beats=relative_beats)

        action_ctx = comp.RenderContext(
            scene_id=scene["id"], start_s=start_s, duration_s=scene_duration,
            frame=frame, index=90, role="action",
        )
        acts = motion.action_layer(actions, action_ctx)
        ambient = motion.ambient_field(
            comp.RenderContext(
                scene_id=scene["id"], start_s=start_s, duration_s=scene_duration,
                frame=frame, index=0, role="ambient",
            ),
            total_s=duration_s, scene_number=track, scene_count=len(spec["scenes"]),
            slug="VIDEO FACTORY" if slug is None else slug,
        )

        layers = [
            f'        <div class="vf-layer vf-layer--ambient" data-vf-layer="ambient">',
            _indent(ambient.html, 10),
            "        </div>",

            f'        <div class="vf-layer vf-layer--primary" data-vf-layer="0">',
            _indent(primary.html, 10),
            "        </div>",
        ]

        for position, extra in enumerate(scene.get("extras") or (), start=1):
            extra_ctx = comp.RenderContext(
                scene_id=scene["id"],
                start_s=start_s,
                duration_s=scene_duration,
                frame=frame,
                index=position,
                role="extra",
            )
            rendered = _render_layer(
                extra["component"], extra["props"], extra_ctx, beats=relative_beats
            )
            layers.append(f'        <div class="vf-layer vf-layer--extra" data-vf-layer="{position}">')
            layers.append(_indent(rendered.html, 10))
            layers.append("        </div>")

        if caption.html:
            # The caption is anchored to the composition frame, never to a content
            # layer: a layer inset would drag the subtitle band up into the middle
            # of the picture.
            layers.append('        <div class="vf-layer vf-layer--caption">')
            layers.append(_indent(caption.html, 10))
            layers.append("        </div>")

        statements.extend(
            [ambient.js, _camera_js(scene["id"], shots, ctx),
             motion.beat_resets(ctx, beats, primary.element_ids[0]),
             acts.js, primary.js, caption.js] + [
                _render_layer(
                    extra["component"],
                    extra["props"],
                    comp.RenderContext(
                        scene_id=scene["id"],
                        start_s=start_s,
                        duration_s=scene_duration,
                        frame=frame,
                        index=position,
                        role="extra",
                    ),
                    beats=relative_beats,
                ).js
                for position, extra in enumerate(scene.get("extras") or (), start=1)
            ]
        )

        sections.append(
            f'      <section id="clip-{scene["id"]}" class="clip" '
            f'data-start="{comp.num(start_s)}" data-duration="{comp.num(scene_duration)}" '
            f'data-track-index="{track}">\n'
            f'        <div class="vf-bg"></div>\n'
            + "\n".join(layers)
            + "\n      </section>"
        )

    timeline = "\n".join(
        _indent(block, 8) for block in statements if block and block.strip()
    )

    stylesheet = comp.stylesheet(frame) + motion._ambient_css() + motion_scene.motion_css(frame)
    document = f"""\
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width={frame.width}, height={frame.height}" />
    <title>{comp.esc(spec['episode'])}</title>
    <link rel="stylesheet" href="./vendor/fonts/local.css" />
    <script src="./vendor/gsap.min.js"></script>
    <style>
{stylesheet}    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-width="{frame.width}"
      data-height="{frame.height}" data-duration="{comp.num(duration_s)}" data-fps="{timings['fps']}">
{chr(10).join(sections)}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      (function () {{
        var tl = gsap.timeline({{ paused: true }});

{timeline}

        window.__timelines["main"] = tl;
      }})();
    </script>
  </body>
</html>
"""
    return document, {"duration_s": duration_s, "frame": frame}


def _package_json(slug: str) -> str:
    document = {
        "name": f"vf-{slug}",
        "version": "0.1.0",
        "private": True,
        "type": "module",
        "description": "Generated by Video Factory — do not edit by hand",
        "scripts": {
            "check": f"npx --yes hyperframes@{HYPERFRAMES_VERSION} check",
            "render": f"npx --yes hyperframes@{HYPERFRAMES_VERSION} render",
            "preview": f"npx --yes hyperframes@{HYPERFRAMES_VERSION} preview",
        },
        "devDependencies": {"hyperframes": HYPERFRAMES_VERSION},
    }
    return json.dumps(document, indent=2) + "\n"


def _hyperframes_json() -> str:
    document = {
        "paths": {
            "blocks": "compositions",
            "components": "compositions/components",
            "assets": "assets",
        },
        "media": {"autoProxy": True},
    }
    return json.dumps(document, indent=2) + "\n"


def _vendor(templates: Path) -> dict[str, Path]:
    files = {"gsap.min.js": templates / "gsap.min.js"}
    fonts = templates / "fonts"
    if not fonts.is_dir():
        raise ComposeError(f"vendored fonts are missing: {fonts}")
    for path in sorted(fonts.rglob("*")):
        # google.css is the remote-origin sheet kept for provenance; the
        # composition only ever loads local.css, and the output must not carry
        # a remote reference.
        if path.is_file() and path.name != "google.css":
            files[f"fonts/{path.relative_to(fonts).as_posix()}"] = path
    missing = [str(path) for path in files.values() if not path.is_file()]
    if missing:
        raise ComposeError(f"vendored runtime is incomplete: {', '.join(missing)}")
    return files


# --- entry point ----------------------------------------------------------


def compose_episode(
    episode,
    *,
    build_dir=None,
    out_dir=None,
    templates_dir: str | Path | None = None,
    spec_path=None,
    slug: str | None = None,
) -> ComposeResult:
    """Validate, then emit the HyperFrames project. Nothing is written before validation."""
    episode = Path(episode)
    build = Path(build_dir) if build_dir is not None else episode / "build"
    spec_file = Path(spec_path) if spec_path is not None else episode / SCENE_SPEC_NAME

    spec = scene_spec.load_scene_spec(spec_file)
    timings = _read_json(build / TIMINGS_NAME, "build/timings.json")
    captions = _read_json(build / CAPTIONS_NAME, "build/captions.json")
    _check_timings(timings, int(spec["fps"]))
    _check_scene_alignment(spec, timings)

    document, meta = _document(spec, timings, captions, slug=slug)
    templates = templates_dir(templates_dir) if templates_dir is not None else DEFAULT_TEMPLATES
    vendor = _vendor(templates)

    out = Path(out_dir) if out_dir is not None else build / COMPOSITION_DIR
    out.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    index_path = out / "index.html"
    index_path.write_text(document, encoding="utf-8")
    written.append(index_path)

    package_path = out / "package.json"
    package_path.write_text(_package_json(spec["episode"]), encoding="utf-8")
    written.append(package_path)

    hyperframes_path = out / "hyperframes.json"
    hyperframes_path.write_text(_hyperframes_json(), encoding="utf-8")
    written.append(hyperframes_path)

    for relative, source in vendor.items():
        target = out / "vendor" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        written.append(target)

    return ComposeResult(
        out_dir=out,
        index_html=index_path,
        hyperframes_json=hyperframes_path,
        package_json=package_path,
        scene_count=len(spec["scenes"]),
        duration_s=float(meta["duration_s"]),
        spec=spec,
        timings=timings,
        captions=captions,
        files=tuple(written),
    )


__all__ = [
    "ComposeError",
    "ComposeResult",
    "SceneSpecError",
    "compose_episode",
    "project_dir",
    "templates_dir",
    "HYPERFRAMES_VERSION",
]
