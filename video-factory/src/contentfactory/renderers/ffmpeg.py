"""FFmpeg 'field notes' renderer for the content factory.

Design contract
---------------
* Consumes the shared ``scenes.json`` + ``build/timings.json`` +
  ``build/captions.json`` documents (read from ``ctx.episode_dir`` when they
  exist on disk, otherwise from the mappings on the context).
* One frame at a time, composited in Pillow at 1080x1920 logical space,
  streamed as raw RGB24 to ffmpeg stdin. Frames are never written to disk,
  so memory stays at one frame plus a cached paper texture.
* Camera: a deterministic slow push from 1.00 to 1.04 per scene, seeded from
  the scene index. Content is composed on a surface 1.04x live, so the crop
  always has headroom and text inside the 72 px safe margin never leaves it.
* Captions: an ASS file built from ``captions.json`` (52 px face, bottom
  margin 140, max two lines, ASS metacharacters escaped) burned with
  ``subtitles=file.ass`` (libass). If the selected ffmpeg has no libass the
  renderer fails loudly with ``RenderError`` — it never silently skips
  captions. Detection order: ``CONTENTFACTORY_FFMPEG`` env var, then known
  Libass builds under ``~/.hermes/tools``, then ``ffmpeg`` on PATH.
* Audio: by default a silent AAC stream (``anullsrc``, 48 kHz stereo) is
  encoded so the file plays everywhere; the downstream audio stage can mux
  over it (``final.mp4``). Pass ``silent_audio=False`` to render video-only
  when the pipeline wants to mux from scratch instead.
* Output: H.264 (libx264, crf 18, preset medium, yuv420p), 1080x1920, 30 fps.
  No network, no external assets; temporary files live under
  ``<episode>/build/ffmpeg/`` and are removed afterwards.

Supported scene components: ``KineticText``, ``TerminalPanel``,
``MetricLineChart``. Anything else raises ``RenderError`` naming the
component (the storyboard stage is expected to refuse it earlier).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFont

from contentfactory.contracts import RenderContext, RenderError, RenderResult

__all__ = [
    "FIELD_NOTES",
    "SUPPORTED_COMPONENTS",
    "RENDERER",
    "renderer",
    "FieldNotesTheme",
    "Camera",
    "FramePlan",
    "ScenePlan",
    "load_episode",
    "render",
    "ffmpeg_binary",
    "ffmpeg_available",
    "ffmpeg_has_captions",
    "available",
    "load_font",
    "wrap_text",
    "terminal_line_times",
    "chart_points",
    "ass_timestamp",
    "ass_escape",
    "write_ass",
    "camera_at",
    "camera_crop",
    "frame_plan",
    "build_ffmpeg_command",
]

SUPPORTED_COMPONENTS: frozenset[str] = frozenset(
    {"KineticText", "TerminalPanel", "MetricLineChart"}
)

FONT_CANDIDATES: dict[str, tuple[str, ...]] = {
    "serif": (
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Supplemental/Baskerville.ttc",
        "/System/Library/Fonts/Supplemental/Iowan Old Style.ttc",
        "/System/Library/Fonts/NewYork.ttf",
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    ),
    "sans": (
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Geneva.ttf",
    ),
    "mono": (
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Monaco.ttf",
        "/System/Library/Fonts/Supplemental/Courier New.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ),
}

ASS_FONT_FAMILY = "Helvetica Neue"
_ZOOM_STEPS = 9  # discrete camera ladder; 1080->1080*1.04 in nine increments


# ---------------------------------------------------------------------------
# theme
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FieldNotesTheme:
    """Colour + geometry tokens for the 'field notes' look."""

    paper: tuple[int, int, int] = (0xE8, 0xE1, 0xD3)
    paper_deep: tuple[int, int, int] = (0xDF, 0xD6, 0xC4)
    paper_light: tuple[int, int, int] = (0xF2, 0xEC, 0xE0)
    ink: tuple[int, int, int] = (0x1B, 0x4D, 0x3E)
    ink_soft: tuple[int, int, int] = (0x3D, 0x6B, 0x5C)
    accent: tuple[int, int, int] = (0xC2, 0x41, 0x0C)
    danger: tuple[int, int, int] = (0x9A, 0x34, 0x12)
    muted: tuple[int, int, int] = (0x7A, 0x71, 0x5E)
    rule: tuple[int, int, int] = (0x9C, 0x92, 0x7E)
    success: tuple[int, int, int] = (0x2F, 0x6B, 0x3F)
    width: int = 1080
    height: int = 1920
    fps: int = 30
    safe_margin: int = 72
    caption_band: int = 320
    caption_font_size: int = 52
    caption_margin_v: int = 140
    surface_zoom: float = 1.04
    surface_zoom_max: float = 0.04

    def rgb(self, color: Sequence[int]) -> tuple[int, int, int]:
        return (int(color[0]), int(color[1]), int(color[2]))

    def rgba(self, color: Sequence[int], alpha: int = 255) -> tuple[int, int, int, int]:
        return (int(color[0]), int(color[1]), int(color[2]), int(alpha))


FIELD_NOTES = FieldNotesTheme()


# ---------------------------------------------------------------------------
# ffmpeg discovery / capability
# ---------------------------------------------------------------------------

_KNOWN_FFMPEG = (
    "~/.hermes/tools/ffmpeg-9.0.1-darwin-arm64/ffmpeg",
    "~/.hermes/tools/ffmpeg-10.0.0-darwin-arm64/ffmpeg",
    "/opt/homebrew/bin/ffmpeg",
    "/usr/local/bin/ffmpeg",
)


def _platform_binaries() -> list[str]:
    found: list[str] = []
    env = os.environ.get("CONTENTFACTORY_FFMPEG")
    if env:
        found.append(env)
    for candidate in _KNOWN_FFMPEG:
        found.append(os.path.expanduser(candidate))
    which = shutil.which("ffmpeg")
    if which:
        found.append(which)
    seen: set[str] = set()
    unique = []
    for item in found:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def build_help(binary: str | os.PathLike[str]) -> str:
    """Return ``binary -filters`` text, or '' when it cannot run."""
    try:
        proc = subprocess.run(
            [str(binary), "-filters"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout or ""


def ffmpeg_has_captions(binary: str | os.PathLike[str]) -> bool:
    """True when the build carries libass (the ``subtitles``/``ass`` filters)."""
    help_text = build_help(binary)
    return bool(re.search(r"^\s*\S+\s+(?:ass|subtitles)\s", help_text, flags=re.MULTILINE))


def ffmpeg_binary() -> str:
    """Resolve an ffmpeg that can burn ASS captions.

    Prefers a libass-capable build and records the choice; raises
    ``RenderError`` when none exists so the caller never gets a silent
    caption-less render.
    """
    candidates = _platform_binaries()
    for candidate in candidates:
        if Path(candidate).is_file() and ffmpeg_has_captions(candidate):
            return candidate
    raise RenderError(
        "ffmpeg: no libass-capable binary found (tried: "
        + ", ".join(candidates)
        + "). Install a full build (e.g. martin-riedl.de static) or point "
        "CONTENTFACTORY_FFMPEG at one; burned captions require the 'subtitles' filter."
    )


def ffmpeg_available(binary: str | os.PathLike[str] | None = None) -> tuple[bool, str]:
    """(usable, detail) without raising."""
    try:
        chosen = str(binary) if binary else ffmpeg_binary()
    except RenderError as exc:
        return False, str(exc)
    try:
        version = subprocess.run(
            [chosen, "-version"], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{chosen}: cannot execute ({exc})"
    first = (version.stdout or "").splitlines()[0] if version.stdout else "unknown version"
    caps = ffmpeg_has_captions(chosen)
    return caps, f"{chosen} ({first}); libass={'yes' if caps else 'NO'}"


def available() -> tuple[bool, str]:
    """Renderer protocol helper: ffmpeg + Pillow presence."""
    ok, detail = ffmpeg_available()
    try:
        import PIL  # noqa: F401

        pillow = PIL.__version__
    except ImportError as exc:  # pragma: no cover - Pillow is a hard dep here
        return False, f"Pillow missing: {exc}"
    return ok, f"{detail}; Pillow={pillow}"


# ---------------------------------------------------------------------------
# fonts and text
# ---------------------------------------------------------------------------

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_FONT_PATHS: dict[str, str] = {}


def _font_path(kind: str) -> str | None:
    if kind in _FONT_PATHS:
        return _FONT_PATHS[kind]
    for candidate in FONT_CANDIDATES.get(kind, ()):
        if Path(candidate).is_file():
            _FONT_PATHS[kind] = candidate
            return candidate
    _FONT_PATHS[kind] = ""
    return None


def load_font(size: int, kind: str = "serif") -> ImageFont.FreeTypeFont:
    """Load a cached FreeType face for ``serif`` / ``sans`` / ``mono``."""
    key = (kind, int(size))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    path = _font_path(kind)
    if path:
        try:
            face = ImageFont.truetype(path, int(size))
            _FONT_CACHE[key] = face
            return face
        except OSError:
            pass
    face = ImageFont.load_default(int(size))  # last resort, still measurable
    _FONT_CACHE[key] = face
    return face


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> float:
    if not text:
        return 0.0
    return float(draw.textlength(text, font=font))


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    """Greedy word wrap that never breaks a word and hard-splits giant tokens.

    Explicit newlines start a new paragraph. The concatenation of the returned
    lines with single spaces reproduces the input for normal prose.
    """
    if max_width <= 0:
        return [text]
    measurer = ImageDraw.Draw(Image.new("L", (8, 8)))
    out: list[str] = []
    for paragraph in str(text).split("\n"):
        words = paragraph.split()
        if not words:
            continue
        current = ""
        for word in words:
            candidate = word if not current else f"{current} {word}"
            if _text_width(measurer, candidate, font) <= max_width:
                current = candidate
                continue
            if current:
                out.append(current)
                current = ""
            # Word alone is wider than the box: split it by characters.
            while word and _text_width(measurer, word, font) > max_width:
                cut = len(word)
                while cut > 1 and _text_width(measurer, word[:cut], font) > max_width:
                    cut -= 1
                out.append(word[:cut])
                word = word[cut:]
            current = word
        if current:
            out.append(current)
    return out or [""]


def fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: float,
) -> str:
    """Truncate with an ellipsis when the line does not fit."""
    text = str(text)
    if _text_width(draw, text, font) <= max_width:
        return text
    ellipsis = "…"
    cut = len(text)
    while cut > 1 and _text_width(draw, text[:cut] + ellipsis, font) > max_width:
        cut -= 1
    return text[:cut].rstrip() + ellipsis


# ---------------------------------------------------------------------------
# hand-drawn primitives
# ---------------------------------------------------------------------------

def _jitter_line(
    draw: ImageDraw.ImageDraw,
    points: Sequence[tuple[float, float]],
    fill,
    width: float,
    rng: random.Random,
    amplitude: float = 1.2,
    segments: int = 5,
) -> None:
    """Polyline with deterministic sub-pixel jitter: ink rather than vector."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        prev = (x0, y0)
        for step in range(1, segments + 1):
            t = step / segments
            nx0 = x0 + dx * t + (rng.uniform(-amplitude, amplitude) * nx if step != segments else 0)
            ny0 = y0 + dy * t + (rng.uniform(-amplitude, amplitude) * ny if step != segments else 0)
            draw.line([prev, (nx0, ny0)], fill=fill, width=max(1, int(round(width))))
            prev = (nx0, ny0)


def _hand_rule(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y: float,
    x1: float,
    fill,
    width: float,
    rng: random.Random,
) -> None:
    points = [(x0, y)]
    span = x1 - x0
    n = max(3, int(span / 70))
    for i in range(1, n):
        points.append((x0 + span * i / n, y + rng.uniform(-1.6, 1.6)))
    points.append((x1, y + rng.uniform(-0.6, 0.6)))
    _jitter_line(draw, points, fill, width, rng, amplitude=0.8, segments=3)


def _smooth_points(points: Sequence[tuple[float, float]], samples: int = 8) -> list[tuple[float, float]]:
    """Catmull-Rom smoothing so chart lines look drawn, not polygonal."""
    if len(points) < 3:
        return list(points)
    padded = [points[0], *points, points[-1]]
    result: list[tuple[float, float]] = []
    for i in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[i - 1], padded[i], padded[i + 1], padded[i + 2]
        for step in range(samples):
            t = step / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            result.append((x, y))
    result.append(points[-1])
    return result


# ---------------------------------------------------------------------------
# paper texture (seeded, deterministic)
# ---------------------------------------------------------------------------

def _paper_base(width: int, height: int, seed: int) -> Image.Image:
    """Warm paper with fibers, speckles and a soft vignette. Built once."""
    import numpy as np

    rng = random.Random(seed * 7919 + 13)
    base = Image.new("RGB", (width, height), FIELD_NOTES.paper)
    draw = ImageDraw.Draw(base, "RGBA")

    # Fibers: short translucent threads in paper-deep / paper-light.
    for _ in range(2600):
        x = rng.uniform(0, width)
        y = rng.uniform(0, height)
        length = rng.uniform(8, 46)
        angle = rng.uniform(-0.35, 0.35) + (math.pi if rng.random() < 0.5 else 0)
        x2 = x + math.cos(angle) * length
        y2 = y + math.sin(angle) * length
        tone = FIELD_NOTES.paper_deep if rng.random() < 0.6 else FIELD_NOTES.paper_light
        alpha = rng.randint(14, 40)
        draw.line([(x, y), (x2, y2)], fill=(*tone, alpha), width=1)

    # Speckles
    for _ in range(1200):
        x, y = rng.uniform(0, width), rng.uniform(0, height)
        r = rng.uniform(0.4, 1.3)
        alpha = rng.randint(10, 26)
        draw.ellipse([x, y, x + r, y + r], fill=(0x6B, 0x5F, 0x4A, alpha))

    # Vignette: radial multiply, darkest in the corners (~5%).
    yy, xx = np.mgrid[0:height, 0:width]
    cx, cy = width / 2, height / 2
    radius = math.hypot(cx, cy)
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / radius
    vignette = 1.0 - 0.055 * np.clip(dist, 0, 1) ** 1.6
    arr = np.asarray(base, dtype=np.float32) * vignette[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


@dataclass
class PaperStock:
    """Static paper plates cached for one render.

    ``levels[i]`` holds one 1080x1920 plate per scene for zoom step i, so the
    frame loop only crops (never rescales a full frame). ``grain`` is the
    animated grain plate blended cheaply afterwards.
    """

    base: Image.Image
    grain: Image.Image
    levels: list[list[Image.Image]] = field(default_factory=list)


def _paper_stock(surface_w: int, surface_h: int, scenes: int, seed: int) -> PaperStock:
    import numpy as np

    base = _paper_base(surface_w, surface_h, seed)

    # Grain: soft monochrome noise expanded to RGB, pre-tinted toward the
    # paper tone so a low-opacity blend adds texture without washing it out.
    pad = 32
    grain_w = surface_w + pad * 2
    grain_h = surface_h + pad * 2
    small = np.random.default_rng(seed).integers(0, 255, (grain_h // 3, grain_w // 3), dtype=np.uint8)
    grain_small = Image.fromarray(small, "L")
    grain = grain_small.resize((grain_w, grain_h), Image.BILINEAR)
    grain = Image.blend(
        Image.new("RGB", (grain_w, grain_h), FIELD_NOTES.paper),
        Image.merge("RGB", (grain, grain, grain)),
        0.08,
    )

    # Zoom ladder: level i is the page rendered at 1080*zoom x 1920*zoom, so a
    # 1080x1920 window cut from it is exactly the zoom_i camera view.
    levels: list[list[Image.Image]] = []
    for step in range(_ZOOM_STEPS):
        zoom = 1.0 + FIELD_NOTES.surface_zoom_max * step / (_ZOOM_STEPS - 1)
        size = (int(round(FIELD_NOTES.width * zoom)), int(round(FIELD_NOTES.height * zoom)))
        row = []
        for index in range(max(1, scenes)):
            plate = base.copy()
            _draw_field_marks(plate, index, scenes)
            row.append(plate.resize(size, Image.LANCZOS))
        levels.append(row)

    return PaperStock(base=base, grain=grain, levels=levels)


def _draw_field_marks(plate: Image.Image, index: int, total: int) -> None:
    """Margin ticks, registration crosses and page furniture on the paper."""
    rng = random.Random(4200 + index)
    draw = ImageDraw.Draw(plate, "RGBA")
    w, h = plate.size
    scale = w / FIELD_NOTES.width
    margin = FIELD_NOTES.safe_margin
    ink = (*FIELD_NOTES.ink, 120)
    rule = (*FIELD_NOTES.rule, 90)

    # Header label.
    label_font = load_font(max(14, int(23 * scale)), "serif")
    label = "FIELD NOTES"
    draw.text((margin * scale, 54 * scale), label, font=label_font, fill=(*FIELD_NOTES.muted, 190))
    draw.text(
        (w - margin * scale - draw.textlength(label, font=label_font), 54 * scale),
        f"{index + 1:02d} / {total:02d}",
        font=label_font,
        fill=(*FIELD_NOTES.muted, 190),
    )
    _hand_rule(draw, margin * scale, 100 * scale, w - margin * scale, rule, max(1, int(1.2 * scale)), rng)

    # Side margin ticks.
    for y in range(int(220 * scale), int(1760 * scale), int(120 * scale)):
        draw.line([(margin * scale - 14 * scale, y), (margin * scale - 6 * scale, y)], fill=ink, width=1)

    # Registration crosses just outside the safe area corners.
    cross = 9 * scale
    for cx, cy in (
        (margin * scale - 22 * scale, margin * scale),
        (w - margin * scale + 22 * scale, margin * scale),
        (margin * scale - 22 * scale, h - margin * scale),
        (w - margin * scale + 22 * scale, h - margin * scale),
    ):
        draw.line([(cx - cross, cy), (cx + cross, cy)], fill=(*FIELD_NOTES.rule, 120), width=1)
        draw.line([(cx, cy - cross), (cx, cy + cross)], fill=(*FIELD_NOTES.rule, 120), width=1)

    # Footer rule + page number.
    _hand_rule(draw, margin * scale, h - 148 * scale, w - margin * scale, rule, 1, rng)
    page_font = load_font(max(12, int(19 * scale)), "mono")
    draw.text(
        (margin * scale, h - 128 * scale),
        f"p. {index + 1}",
        font=page_font,
        fill=(*FIELD_NOTES.muted, 170),
    )

    # Rotated margin note on the right edge.
    note_font = load_font(max(11, int(16 * scale)), "mono")
    note = Image.new("RGBA", (400, 40), (0, 0, 0, 0))
    ImageDraw.Draw(note).text(
        (0, 0), "retry-loop / evidence plate", font=note_font, fill=(*FIELD_NOTES.muted, 120)
    )
    note = note.rotate(90, expand=True)
    plate.paste(note, (w - int(46 * scale), int(600 * scale)), note)


# ---------------------------------------------------------------------------
# captions (ASS)
# ---------------------------------------------------------------------------

def ass_timestamp(seconds: float) -> str:
    """ASS timestamp: H:MM:SS.cc (centisecond precision, rounded)."""
    value = max(0.0, float(seconds))
    total_cs = int(round(value * 100))
    cs = total_cs % 100
    total_s = total_cs // 100
    s = total_s % 60
    m = (total_s // 60) % 60
    h = total_s // 3600
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_escape(text: str) -> str:
    """Escape ASS payload text; newlines become explicit line breaks."""
    out = str(text).replace("\\", "\\\\")
    out = out.replace("{", "\\{").replace("}", "\\}")
    out = out.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\N")
    return out


def _cue_text(cue: Mapping[str, Any]) -> str:
    if cue.get("lines"):
        return " ".join(str(line) for line in cue["lines"] if str(line).strip())
    return str(cue.get("text", ""))


def _fit_caption_lines(
    text: str, max_width: int = 960, start_size: int = FIELD_NOTES.caption_font_size
) -> tuple[list[str], int]:
    """Shrink 52 -> 38 px until the cue wraps to at most two lines."""
    for size in range(start_size, 37, -2):
        font = load_font(size, "sans")
        lines = wrap_text(text, font, max_width)
        if len(lines) <= 2:
            return lines, size
    font = load_font(38, "sans")
    lines = wrap_text(text, font, max_width)
    if len(lines) > 2:
        # Extremely long cue: keep two lines and ellipsize the second.
        measurer = ImageDraw.Draw(Image.new("L", (8, 8)))
        lines = [lines[0], fit_text(measurer, " ".join(lines[1:]), font, max_width)]
    return lines[:2], 38


def write_ass(
    captions: Mapping[str, Any],
    path: Path,
    fps: int = 30,
    style: Mapping[str, Any] | None = None,
) -> Path:
    """Write an ASS subtitle file from the episode captions document.

    Cue times come from ``start_s``/``end_s`` (or frames when seconds are
    absent); every event is bottom-centre, at most two lines, with ASS
    metacharacters escaped. Raises ``RenderError`` when the document has no
    usable cues — a caption-less burn is never silent.
    """
    style = dict(style or {})
    font_family = str(style.get("font", ASS_FONT_FAMILY))
    base_size = int(style.get("size", FIELD_NOTES.caption_font_size))
    margin_v = int(style.get("margin_v", FIELD_NOTES.caption_margin_v))
    margin_lr = int(style.get("margin_lr", 60))

    events: list[str] = []
    for scene in captions.get("scenes", []) or []:
        if not isinstance(scene, Mapping):
            continue
        scene_start = 0.0
        for cue in scene.get("cues", []) or []:
            if not isinstance(cue, Mapping):
                continue
            start = _cue_start_seconds(cue, fps, scene_start)
            end = _cue_end_seconds(cue, fps, start, scene_start)
            text = _cue_text(cue).strip()
            if not text:
                continue
            lines, size = _fit_caption_lines(text, start_size=base_size)
            body = "\\N".join(ass_escape(line) for line in lines)
            # \an2 bottom-centre; explicit MarginV keeps the cue clear of the
            # bottom 320 px band even if a player ignores the style block.
            payload = (
                f"{{\\an2\\fs{size}\\fad(60,60)}}"
                f"{{\\MarginV{margin_v}}}{body}"
            )
            events.append(
                "Dialogue: 0,{start},{end},FieldNotes,,0,0,0,,{text}".format(
                    start=ass_timestamp(start), end=ass_timestamp(end), text=payload
                )
            )
    if not events:
        raise RenderError("captions: document contains no cues; refusing to render without captions")

    header = f"""[Script Info]
; generated by contentfactory.renderers.ffmpeg
ScriptType: v4.00+
PlayResX: {FIELD_NOTES.width}
PlayResY: {FIELD_NOTES.height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: FieldNotes,{font_family},{base_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,3.0,1.5,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return path


def _cue_start_seconds(cue: Mapping[str, Any], fps: int, scene_start: float) -> float:
    if cue.get("start_s") is not None:
        return max(scene_start, float(cue["start_s"]))
    if cue.get("start_frame") is not None:
        return float(cue["start_frame"]) / max(1, fps)
    return scene_start


def _cue_end_seconds(cue: Mapping[str, Any], fps: int, start: float, scene_start: float) -> float:
    if cue.get("end_s") is not None:
        end = float(cue["end_s"])
    elif cue.get("end_frame") is not None:
        end = float(cue["end_frame"]) / max(1, fps)
    else:
        end = start + 1.0
    return max(end, start + 0.05)


# ---------------------------------------------------------------------------
# camera
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Camera:
    zoom: float
    pan_x: float
    pan_y: float
    scene_index: int
    frame_in_scene: int


def _ease_in_out(t: float) -> float:
    """Cosine ease: slow out of rest, slow into rest."""
    t = min(1.0, max(0.0, float(t)))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def camera_at(scene_index: int, frame_in_scene: int, duration_frames: int) -> Camera:
    """Deterministic 1.00 -> 1.04 push with a gentle per-scene lateral drift."""
    duration = max(1, int(duration_frames))
    t = min(1.0, max(0.0, float(frame_in_scene) / max(1, duration - 1)))
    eased = _ease_in_out(t)
    zoom = 1.0 + 0.04 * eased
    reach = (zoom - 1.0) / 0.04  # 0 at rest, 1 at full push
    phase = (scene_index * 0.7) % (2 * math.pi)
    pan_x = 0.42 * reach * math.sin(phase + t * 2.4)
    pan_y = 0.30 * reach * math.cos(phase * 1.3 + t * 1.9)
    return Camera(zoom=zoom, pan_x=pan_x, pan_y=pan_y, scene_index=int(scene_index), frame_in_scene=int(frame_in_scene))


def camera_crop(camera: Camera, width: int, height: int) -> tuple[tuple[int, int, int, int], tuple[int, int]]:
    """Crop box in a width x height surface, clamped so it never leaves it."""
    zoom = min(1.040001, max(1.0, float(camera.zoom)))
    crop_w = int(round(width / zoom))
    crop_h = int(round(height / zoom))
    crop_w = min(width, max(2, crop_w))
    crop_h = min(height, max(2, crop_h))
    max_dx = (width - crop_w) // 2
    max_dy = (height - crop_h) // 2
    dx = int(round(max_dx * max(-1.0, min(1.0, camera.pan_x))))
    dy = int(round(max_dy * max(-1.0, min(1.0, camera.pan_y))))
    x0 = min(max(0, width // 2 - crop_w // 2 + dx), width - crop_w)
    y0 = min(max(0, height // 2 - crop_h // 2 + dy), height - crop_h)
    return (x0, y0, x0 + crop_w, y0 + crop_h), (width, height)


# ---------------------------------------------------------------------------
# episode loading and frame plan
# ---------------------------------------------------------------------------

def _read_doc(ctx: RenderContext, relative: str, fallback: Any) -> Any:
    path = ctx.episode_dir / relative
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RenderError(f"ffmpeg: cannot parse {path}: {exc}") from exc
    return fallback


def load_episode(ctx: RenderContext) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]]:
    """Read + validate the three episode documents; name unsupported components."""
    scenes = _read_doc(ctx, "scenes.json", ctx.scenes)
    timings = _read_doc(ctx, "build/timings.json", ctx.timings)
    captions = _read_doc(ctx, "build/captions.json", ctx.captions)

    missing = [name for name, doc in (("scenes.json", scenes), ("build/timings.json", timings), ("build/captions.json", captions)) if not doc]
    if missing:
        raise RenderError("ffmpeg: required input missing: " + ", ".join(missing))

    scene_list = scenes.get("scenes") if isinstance(scenes, Mapping) else scenes
    if not isinstance(scene_list, Sequence) or isinstance(scene_list, (str, bytes)) or not scene_list:
        raise RenderError("ffmpeg: scenes.json must contain a non-empty 'scenes' list")

    for scene in scene_list:
        if not isinstance(scene, Mapping):
            raise RenderError(f"ffmpeg: malformed scene entry: {scene!r}")
        component = scene.get("component")
        if component and component not in SUPPORTED_COMPONENTS:
            raise RenderError(
                f"ffmpeg: scene {scene.get('id', '?')} uses unsupported component "
                f"{component!r}; supported: {', '.join(sorted(SUPPORTED_COMPONENTS))}"
            )
        for extra in scene.get("extras", []) or []:
            extra_component = extra.get("component") if isinstance(extra, Mapping) else None
            if extra_component and extra_component not in SUPPORTED_COMPONENTS:
                raise RenderError(
                    f"ffmpeg: scene {scene.get('id', '?')} extra uses unsupported component "
                    f"{extra_component!r}; supported: {', '.join(sorted(SUPPORTED_COMPONENTS))}"
                )
        if not component and not scene.get("extras"):
            raise RenderError(f"ffmpeg: scene {scene.get('id', '?')} has no drawable component")

    if not isinstance(captions, Mapping) or not captions.get("scenes"):
        raise RenderError("ffmpeg: required input missing: build/captions.json (no scenes list)")
    return scenes, timings, captions


@dataclass(frozen=True)
class ScenePlan:
    index: int
    scene_id: str
    component: str
    props: Mapping[str, Any]
    extras: tuple[Mapping[str, Any], ...]
    start_frame: int
    duration_frames: int
    fps: int

    @property
    def end_frame(self) -> int:
        return self.start_frame + self.duration_frames


@dataclass
class FramePlan:
    scenes: list[ScenePlan]
    total_frames: int
    fps: int

    def playhead(self, frame: int) -> tuple[int, int]:
        if frame < 0 or frame >= self.total_frames:
            raise ValueError(f"frame {frame} outside 0..{self.total_frames - 1}")
        for scene in self.scenes:
            if scene.start_frame <= frame < scene.end_frame:
                return scene.index, frame - scene.start_frame
        # Rounding gap fallback: last scene.
        last = self.scenes[-1]
        return last.index, min(frame - last.start_frame, last.duration_frames - 1)


def frame_plan(
    scenes: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    timings: Mapping[str, Any],
    captions: Mapping[str, Any] | None = None,
    fps: int | None = None,
) -> FramePlan:
    """Reconcile scenes.json with timings.json into absolute frame ranges."""
    scene_list = scenes.get("scenes") if isinstance(scenes, Mapping) else scenes
    if not scene_list:
        raise ValueError("frame_plan: no scenes")
    scene_list = [s for s in scene_list if isinstance(s, Mapping)]
    if not scene_list:
        raise ValueError("frame_plan: no scenes")

    timing_scenes = {str(s.get("scene_id")): s for s in (timings.get("scenes") or []) if isinstance(s, Mapping)}
    resolved_fps = int(fps or timings.get("fps") or 30)

    plans: list[ScenePlan] = []
    cursor = 0
    for index, scene in enumerate(scene_list):
        scene_id = str(scene.get("id") or scene.get("scene_id") or f"scene-{index + 1:02d}")
        timing = timing_scenes.get(scene_id)
        start = cursor
        if timing and timing.get("start_frame") is not None:
            start = int(timing["start_frame"])
        duration = None
        if timing and timing.get("duration_frames"):
            duration = int(timing["duration_frames"])
        elif scene.get("duration_frames"):
            duration = int(scene["duration_frames"])
        if not duration or duration <= 0:
            raise ValueError(f"frame_plan: scene {scene_id} has no positive duration")
        if not timing and start is None:
            start = cursor
        plans.append(
            ScenePlan(
                index=index,
                scene_id=scene_id,
                component=str(scene.get("component") or ""),
                props=dict(scene.get("props") or {}),
                extras=tuple(dict(e) for e in (scene.get("extras") or []) if isinstance(e, Mapping)),
                start_frame=start,
                duration_frames=duration,
                fps=resolved_fps,
            )
        )
        cursor = start + duration

    declared = timings.get("total_frames")
    total = max(int(declared), plans[-1].end_frame) if declared else plans[-1].end_frame
    if total <= 0:
        raise ValueError("frame_plan: zero total frames")
    return FramePlan(scenes=plans, total_frames=total, fps=resolved_fps)


# ---------------------------------------------------------------------------
# component timing helpers
# ---------------------------------------------------------------------------

_LOG_TIME = re.compile(r"^\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?:\.(\d+))?\s*$")


def parse_log_time(value: Any) -> float | None:
    """Parse 'HH:MM:SS', 'MM:SS' or a plain seconds number."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = _LOG_TIME.match(str(value))
    if not match:
        return None
    hours, minutes, seconds, fraction = match.groups()
    total = int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
    if fraction:
        total += float("0." + fraction)
    return float(total)


def terminal_line_times(
    scene: Mapping[str, Any],
    start_frame: int,
    duration_frames: int,
    fps: int,
) -> list[int]:
    """Absolute frames at which each log line appears.

    Lines with inline clock stamps (``09:00:01``) are spaced proportionally to
    their stamps, clipped to the scene and forced strictly increasing; lines
    without stamps get even staging across 80% of the scene.
    """
    props = scene.get("props") or {}
    lines = props.get("lines") or []
    count = len(lines)
    if count == 0:
        return []
    duration = max(1, int(duration_frames))
    usable = max(count - 1, int(round(duration * 0.82)))

    stamps = [parse_log_time(line.get("time")) for line in lines if isinstance(line, Mapping)]
    stamps = [s for s in stamps if s is not None]
    fractions: list[float]
    if len(stamps) == count and count > 1:
        low, high = min(stamps), max(stamps)
        span = high - low
        if span >= 1.0:
            fractions = [(s - low) / span for s in stamps]
        else:
            fractions = [i / (count - 1) for i in range(count)]
    else:
        fractions = [i / (count - 1) if count > 1 else 0.0 for i in range(count)]

    times: list[int] = []
    previous = -1
    for i, fraction in enumerate(fractions):
        offset = int(round(fraction * usable))
        offset = max(offset, previous + 1 if i else 0)
        offset = min(offset, duration - 1)
        times.append(int(start_frame) + offset)
        previous = offset
    return times


def chart_points(
    points: Sequence[float],
    width: int,
    height: int,
    padding: int,
) -> list[tuple[int, int]]:
    """Map values into a padded plot box; min sits on the baseline."""
    values = [float(v) for v in points]
    if len(values) < 2:
        raise ValueError("chart_points needs at least two points")
    left, right = float(padding), float(width - padding)
    top, bottom = float(padding), float(height - padding)
    low, high = min(values), max(values)
    span = high - low
    if span <= 0:
        middle = (top + bottom) / 2
        ys = [middle] * len(values)
    else:
        ys = [bottom - (v - low) / span * (bottom - top) for v in values]
    xs = [left + i / (len(values) - 1) * (right - left) for i in range(len(values))]
    return [(int(round(x)), int(round(y))) for x, y in zip(xs, ys)]


# ---------------------------------------------------------------------------
# scene drawing (logical 1080x1920 coordinates)
# ---------------------------------------------------------------------------

@dataclass
class _SceneCanvas:
    image: Image.Image
    draw: ImageDraw.ImageDraw
    theme: FieldNotesTheme
    rng: random.Random
    scene_index: int

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height


def _scale_factor(width: int) -> float:
    """Design space is the 1080-wide frame; scale all logical metrics by this."""
    return width / FIELD_NOTES.width


def _draw_component(canvas: _SceneCanvas, component: str, props: Mapping[str, Any], progress: float, duration_s: float = 1.0) -> None:
    dispatch = {
        "KineticText": _draw_kinetic_text,
        "TerminalPanel": _draw_terminal_panel,
        "MetricLineChart": _draw_line_chart,
    }
    drawer = dispatch.get(component)
    if drawer is None:
        raise RenderError(f"ffmpeg: unsupported component {component!r}")
    if component == "KineticText":
        _draw_kinetic_text(canvas, props, max(0.0, min(1.0, progress)), max(0.1, duration_s))
    else:
        drawer(canvas, props, max(0.0, min(1.0, progress)))


def _draw_kinetic_text(canvas: _SceneCanvas, props: Mapping[str, Any], progress: float, duration_s: float = 1.0) -> None:
    theme = canvas.theme
    s = _scale_factor(canvas.width)
    margin = int(theme.safe_margin * s)
    max_width = canvas.width - 2 * margin
    content_top = int(margin * 1.6 * s)
    content_bottom = canvas.height - int((theme.caption_band + 24) * s)

    raw_lines = props.get("lines") or []
    text = " ".join(str(line) for line in raw_lines if str(line).strip())
    if not text:
        return
    size = int(props.get("size", 104) * s)
    font = load_font(size, "serif")
    lines = wrap_text(text, font, max_width)
    line_height = int(font.size * 1.18)
    block_height = line_height * len(lines)

    # Centre the block between the header and the caption band.
    baseline = content_top + (content_bottom - content_top - block_height) / 2

    # Alpha fade and ink wipe are fixed short beats, not a percentage of the
    # scene: an 11 s KineticText scene must be fully readable inside ~0.6 s.
    scene_time = progress * max(0.1, duration_s)
    alpha = min(1.0, scene_time / 0.25)
    layer = Image.new("RGBA", canvas.image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    ink_progress = max(0.0, min(1.0, (scene_time - 0.15) / 0.40))
    wipe_x = margin + int(max_width * ink_progress) if ink_progress < 1.0 else canvas.width

    y = baseline
    for line in lines:
        draw.text((margin, y), line, font=font, fill=theme.rgba(theme.ink, int(255 * alpha)))
        y += line_height

    # Underline reveal: accent rule that draws itself under the last line.
    underline_progress = max(0.0, min(1.0, (scene_time - 0.35) / 0.45))
    if underline_progress > 0:
        uy = int(baseline + block_height + 34 * s)
        length = int(max_width * 0.72 * underline_progress)
        _hand_rule(draw, margin, uy, margin + length, theme.rgba(theme.accent, 235), max(2, int(4 * s)), canvas.rng)

    if ink_progress < 1.0:
        mask = Image.new("L", canvas.image.size, 0)
        ImageDraw.Draw(mask).rectangle([0, 0, wipe_x, canvas.height], fill=255)
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))

    canvas.image.alpha_composite(layer)


def _draw_terminal_panel(canvas: _SceneCanvas, props: Mapping[str, Any], progress: float) -> None:
    theme = canvas.theme
    s = _scale_factor(canvas.width)
    margin = int(theme.safe_margin * s)
    max_width = canvas.width - 2 * margin

    title = str(props.get("title") or "log")
    lines = [line for line in (props.get("lines") or []) if isinstance(line, Mapping)]
    counter = props.get("counter") or {}
    line_font = load_font(max(12, int(24 * s)), "mono")
    title_font = load_font(max(12, int(26 * s)), "mono")
    small_font = load_font(max(10, int(18 * s)), "mono")

    pad = int(30 * s)
    header_h = int(74 * s)
    row_h = int(46 * s)
    card_h = header_h + pad + row_h * max(1, len(lines)) + int(26 * s)
    x0, y0 = margin, int(190 * s)
    x1, y1 = margin + max_width, y0 + card_h

    layer = Image.new("RGBA", canvas.image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Card body: light paper with a hand-drawn ink border.
    draw.rounded_rectangle(
        [x0 + int(5 * s), y0 + int(7 * s), x1 + int(5 * s), y1 + int(7 * s)],
        radius=int(10 * s),
        fill=(0x4A, 0x40, 0x30, 40),
    )
    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=int(10 * s),
        fill=theme.rgba(theme.paper_light, 246),
        outline=theme.rgba(theme.ink, 210),
        width=max(1, int(2 * s)),
    )
    _hand_rule(draw, x0 + pad, y0 + header_h, x1 - pad, theme.rgba(theme.rule, 200), max(1, int(1.2 * s)), canvas.rng)

    draw.text((x0 + pad, y0 + int(24 * s)), title, font=title_font, fill=theme.rgba(theme.ink_soft, 255))

    # Counter chip on the right of the header.
    if counter:
        target = float(counter.get("to", 0) or 0)
        label = str(counter.get("label", "count"))
        climb = max(0.0, min(1.0, progress / 0.55))
        value = int(round(target * _ease_in_out(climb)))
        label_text = f"{label} {value:g}"
        width_label = draw.textlength(label_text, font=small_font)
        chip = (x1 - pad - width_label - int(20 * s), y0 + int(18 * s), x1 - pad, y0 + int(58 * s))
        draw.rounded_rectangle(chip, radius=int(7 * s), fill=theme.rgba(theme.accent, 26), outline=theme.rgba(theme.accent, 170), width=1)
        draw.text((chip[0] + int(10 * s), chip[1] + int(7 * s)), label_text, font=small_font, fill=theme.rgba(theme.accent, 235))

    times = terminal_line_times(
        {"props": {"lines": list(lines)}},
        start_frame=0,
        duration_frames=998,
        fps=30,
    )
    for i, line in enumerate(lines):
        appear = times[i] / 998 if times else i / max(1, len(lines))
        if progress < appear - 1e-4:
            continue
        local = max(0.0, min(1.0, (progress - appear) / 0.017))
        alpha = int(255 * local)
        y = y0 + header_h + int(16 * s) + i * row_h
        band = theme.paper_deep if i % 2 else theme.paper_light
        draw.rectangle(
            [x0 + pad, y - int(6 * s), x1 - pad, y + row_h - int(10 * s)],
            fill=(*band, int(110 * local)),
        )
        stamp = str(line.get("time") or f"{i:02d}")
        draw.text((x0 + pad + int(6 * s), y), stamp, font=small_font, fill=theme.rgba(theme.muted, alpha))

        kind = str(line.get("kind") or "info")
        dot_color = {"fail": theme.accent, "error": theme.accent, "ok": theme.success, "warn": theme.muted}.get(kind, theme.ink_soft)
        cx = x0 + pad + int(86 * s)
        draw.ellipse([cx, y + int(7 * s), cx + int(9 * s), y + int(16 * s)], fill=theme.rgba(dot_color, alpha))

        text = fit_text(draw, str(line.get("text", "")), line_font, x1 - pad - (cx + int(26 * s)))
        color = theme.ink if kind not in {"fail", "error"} else theme.danger
        draw.text((cx + int(24 * s), y - int(2 * s)), text, font=line_font, fill=theme.rgba(color, alpha))

    # Blinking cursor at the end of the visible block.
    if progress < 0.99 and lines:
        blink = 255 if int(progress * 30) % 2 == 0 else 40
        visible = sum(1 for appear in [t / 998 for t in times] if progress >= appear)
        y = y0 + header_h + int(16 * s) + min(visible, len(lines) - 1) * row_h + int(28 * s)
        draw.rectangle([x0 + pad + int(6 * s), y, x0 + pad + int(20 * s), y + int(22 * s)], fill=theme.rgba(theme.ink, blink))

    canvas.image.alpha_composite(layer)


def _nice_ceiling(value: float) -> float:
    """Round a max value up to a readable axis ceiling (1/2/5 x 10^n)."""
    if value <= 0:
        return 1.0
    magnitude = 10 ** math.floor(math.log10(value))
    for multiple in (1.0, 2.0, 5.0, 10.0):
        if value <= magnitude * multiple:
            return magnitude * multiple
    return magnitude * 10.0


def _draw_line_chart(canvas: _SceneCanvas, props: Mapping[str, Any], progress: float) -> None:
    theme = canvas.theme
    s = _scale_factor(canvas.width)
    margin = int(theme.safe_margin * s)
    max_width = canvas.width - 2 * margin

    title = str(props.get("title") or "chart")
    series = [item for item in (props.get("series") or []) if isinstance(item, Mapping)]
    x_label = str(props.get("x_label") or "")
    note = str(props.get("note") or "")

    title_font = load_font(max(14, int(46 * s)), "serif")
    label_font = load_font(max(10, int(20 * s)), "sans")
    note_font = load_font(max(10, int(19 * s)), "sans")
    tick_font = load_font(max(9, int(17 * s)), "mono")

    layer = Image.new("RGBA", canvas.image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    top = int(150 * s)
    draw.text((margin, top), title, font=title_font, fill=theme.rgba(theme.ink, 255))
    _hand_rule(draw, margin, top + int(72 * s), margin + int(max_width * 0.6), theme.rgba(theme.accent, 230), max(2, int(3 * s)), canvas.rng)

    plot_left = margin + int(86 * s)
    plot_top = top + int(160 * s)
    plot_right = margin + max_width - int(20 * s)
    plot_bottom = plot_top + int(640 * s)

    # Axes and grid.
    _hand_rule(draw, plot_left, plot_bottom, plot_right, theme.rgba(theme.ink, 220), max(1, int(2 * s)), canvas.rng)
    _hand_rule(draw, plot_left, plot_top, plot_left, theme.rgba(theme.ink, 220), max(1, int(2 * s)), canvas.rng)
    for step in range(1, 4):
        y = plot_top + (plot_bottom - plot_top) * step / 4
        for x in range(plot_left, plot_right, int(18 * s)):
            draw.line([(x, y), (min(x + int(7 * s), plot_right), y)], fill=theme.rgba(theme.rule, 80), width=1)

    # Y-axis labels at nice round values (0, half, max of the ceiling) with
    # x-axis ticks at the same fractions.
    values_flat_all = [float(v) for item in series for v in (item.get("points") or [])]
    y_max = max(values_flat_all) if values_flat_all else 1.0
    nice_max = _nice_ceiling(y_max)
    tick_font_small = load_font(max(9, int(16 * s)), "mono")
    for fraction in (0.0, 0.5, 1.0):
        y = plot_bottom - (plot_bottom - plot_top) * fraction
        label = f"{nice_max * fraction:.0f}"
        draw.text(
            (plot_left - int(14 * s) - draw.textlength(label, font=tick_font_small), y - int(9 * s)),
            label,
            font=tick_font_small,
            fill=theme.rgba(theme.muted, 220),
        )
        draw.line([(plot_left - int(8 * s), y), (plot_left, y)], fill=theme.rgba(theme.ink, 200), width=1)
        x = plot_left + (plot_right - plot_left) * fraction
        draw.line([(x, plot_bottom), (x, plot_bottom + int(9 * s))], fill=theme.rgba(theme.ink, 200), width=1)

    if x_label:
        draw.text(
            ((plot_left + plot_right) / 2 - draw.textlength(x_label, font=label_font) / 2, plot_bottom + int(22 * s)),
            x_label,
            font=label_font,
            fill=theme.rgba(theme.muted, 255),
        )

    # Series.
    palette = {0: theme.danger, 1: theme.ink_soft}
    values_flat = [float(v) for item in series for v in (item.get("points") or [])]
    if not values_flat:
        return
    nice_max = _nice_ceiling(max(values_flat))
    for index, item in enumerate(series):
        points = [float(v) for v in (item.get("points") or [])]
        if len(points) < 2:
            continue
        # Map values against 0..nice_max so points sit at the labelled y ticks.
        low = min(0.0, min(values_flat))
        span = max(1e-9, nice_max - low)
        bottom, top = plot_bottom, plot_top
        mapped = [
            (
                plot_left + int(round(i / (len(points) - 1) * (plot_right - plot_left))),
                int(round(bottom - (v - low) / span * (bottom - top))),
            )
            for i, v in enumerate(points)
        ]
        color = palette.get(index, theme.ink)
        if str(item.get("color_key")) == "danger":
            color = theme.danger
        elif str(item.get("color_key")) == "muted":
            color = theme.ink_soft
        smooth = _smooth_points(mapped, samples=6)
        shown = max(2, int(len(smooth) * max(0.05, min(1.0, progress))))
        if len(smooth) >= 2:
            _jitter_line(draw, smooth[:shown], theme.rgba(color, 240), max(2, int(5 * s)), canvas.rng, amplitude=0.9, segments=2)
        for x, y in mapped[: max(1, int(round(len(mapped) * progress)))]:
            radius = int(6 * s)
            draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=theme.rgba(theme.paper_light, 255), outline=theme.rgba(color, 255), width=max(1, int(2 * s)))

    # Legend.
    legend_y = plot_bottom + int(86 * s)
    legend_x = margin
    for index, item in enumerate(series):
        color = palette.get(index, theme.ink)
        if str(item.get("color_key")) == "danger":
            color = theme.danger
        elif str(item.get("color_key")) == "muted":
            color = theme.ink_soft
        draw.line([(legend_x, legend_y + int(9 * s)), (legend_x + int(34 * s), legend_y + int(9 * s))], fill=theme.rgba(color, 255), width=max(2, int(4 * s)))
        name = str(item.get("name", f"series {index + 1}"))
        draw.text((legend_x + int(44 * s), legend_y), name, font=label_font, fill=theme.rgba(theme.ink, 230))
        legend_x += int(44 * s) + draw.textlength(name, font=label_font) + int(40 * s)

    if note:
        draw.text((margin, legend_y + int(46 * s)), fit_text(draw, note, note_font, max_width), font=note_font, fill=theme.rgba(theme.muted, 220))

    canvas.image.alpha_composite(layer)


def _draw_scene_layer(plan: ScenePlan, frame_in_scene: int, width: int, height: int) -> Image.Image:
    """Render one scene's content (no background) at the given surface size."""
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    canvas = _SceneCanvas(image=layer, draw=draw, theme=FIELD_NOTES, rng=random.Random(plan.index * 104729 + 17), scene_index=plan.index)
    if plan.component:
        _draw_component(canvas, plan.component, plan.props, frame_in_scene / max(1, plan.duration_frames - 1), plan.duration_frames / max(1, plan.fps))
    # Extras overlay after the main component (e.g. a KineticText tag line).
    for extra_index, extra in enumerate(plan.extras):
        component = str(extra.get("component") or "")
        # Offset the progress so the tag line appears after the main beat.
        progress = max(0.0, (frame_in_scene / max(1, plan.duration_frames - 1) - 0.35) / 0.65)
        if component:
            _draw_component(canvas, component, extra.get("props") or {}, progress)
    return layer


# ---------------------------------------------------------------------------
# command builder and render loop
# ---------------------------------------------------------------------------

def _escape_filter_path(path: Path) -> str:
    """Escape a path for use inside a lavfi filtergraph value."""
    text = str(path)
    text = text.replace("\\", "\\\\")
    text = text.replace(":", "\\:").replace("'", "\\'")
    text = text.replace(" ", "\\ ")
    return text.replace("[", "\\[").replace("]", "\\]").replace(",", "\\,")


def build_ffmpeg_command(
    *,
    binary: str | os.PathLike[str],
    ass_path: Path,
    out_path: Path,
    width: int,
    height: int,
    fps: int,
    frames: int,
    crf: float,
    preset: str = "medium",
    silent_audio: bool = True,
) -> list[str]:
    """The full ffmpeg argv for a raw-RGB stream -> burned-captions H.264 file."""
    duration = max(1, int(frames)) / max(1, fps)
    args = [
        str(binary),
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-framerate", str(fps),
        "-i", "pipe:0",
    ]
    if silent_audio:
        args += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    args += [
        "-vf", f"subtitles={_escape_filter_path(ass_path)}",
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-movflags", "+faststart",
    ]
    if silent_audio:
        args += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    else:
        args += ["-an"]
    args += ["-t", f"{duration:.6f}", str(out_path)]
    return args


def _surface_size(theme: FieldNotesTheme, width: int, height: int) -> tuple[int, int]:
    return int(round(width * theme.surface_zoom)) + 1, int(round(height * theme.surface_zoom)) + 1


def _render_frame(
    plan: ScenePlan,
    frame_in_scene: int,
    camera: Camera,
    paper: PaperStock,
    surface_w: int,
    surface_h: int,
    out_w: int,
    out_h: int,
    grain_tick: int,
) -> Image.Image:
    # Pick the pre-rendered zoom plate nearest this frame's camera; each level
    # is 1080*zoom x 1920*zoom, so a 1080x1920 window is the camera view.
    step = int(round((camera.zoom - 1.0) / FIELD_NOTES.surface_zoom_max * (_ZOOM_STEPS - 1)))
    step = max(0, min(_ZOOM_STEPS - 1, step))
    plate = paper.levels[step][plan.index]
    lw, lh = plate.size
    max_dx = max(0, (lw - out_w) // 2)
    max_dy = max(0, (lh - out_h) // 2)
    dx = int(round(max_dx * max(-1.0, min(1.0, camera.pan_x))))
    dy = int(round(max_dy * max(-1.0, min(1.0, camera.pan_y))))
    x0 = min(max(0, (lw - out_w) // 2 + dx), max(0, lw - out_w))
    y0 = min(max(0, (lh - out_h) // 2 + dy), max(0, lh - out_h))
    background = plate.crop((x0, y0, x0 + out_w, y0 + out_h)).convert("RGB")

    layer = _draw_scene_layer(plan, frame_in_scene, out_w, out_h)
    background.paste(layer, (0, 0), layer)

    # Animated grain: shift a window inside the oversized, paper-tinted grain
    # plate and blend it down — never a rescale, never a wash-out.
    gx = 8 + (grain_tick * 3) % 32
    gy = 8 + (grain_tick * 5) % 32
    grain = paper.grain.crop((gx - 8, gy - 8, gx - 8 + out_w, gy - 8 + out_h))
    return Image.blend(background, grain, 0.35)


def _fade_window(frame_in_scene: int, duration: int) -> float:
    """1.0 inside, easing to 0 at the very first/last frames of a scene."""
    fade_in = min(5, max(1, duration // 8))
    fade_out = min(8, max(1, duration // 6))
    alpha = 1.0
    if frame_in_scene < fade_in:
        alpha = min(alpha, (frame_in_scene + 1) / (fade_in + 1))
    remaining = duration - 1 - frame_in_scene
    if remaining < fade_out:
        alpha = min(alpha, (remaining + 1) / (fade_out + 1))
    return max(0.0, min(1.0, alpha))


def render(ctx: RenderContext) -> RenderResult:
    """Render the episode to ``ctx.out_path`` (H.264, burned captions, silent AAC)."""
    started = time.monotonic()
    scenes_doc, timings_doc, captions_doc = load_episode(ctx)
    plan = frame_plan(scenes_doc, timings_doc, captions_doc)

    width = int(ctx.__dict__.get("width") or FIELD_NOTES.width)
    height = int(ctx.__dict__.get("height") or FIELD_NOTES.height)
    fps = int(ctx.__dict__.get("fps") or plan.fps or FIELD_NOTES.fps)
    crf = 20 if str(ctx.quality).lower() in {"draft", "low"} else 18
    preset = "veryfast" if str(ctx.quality).lower() in {"draft", "low"} else "medium"
    silent_audio = bool(ctx.__dict__.get("silent_audio", True))

    binary = ffmpeg_binary()
    surface_w, surface_h = _surface_size(FIELD_NOTES, width, height)
    seed = int(hashlib.sha256(str(getattr(ctx, "slug", "episode")).encode()).hexdigest()[:8], 16)

    temp_root = ctx.episode_dir / "build" / "ffmpeg"
    temp_root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="render-", dir=temp_root))
    ass_path = write_ass(captions_doc, work / "captions.ass", fps=fps)
    out_path = Path(ctx.out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = work / "video.mp4"

    command = build_ffmpeg_command(
        binary=binary,
        ass_path=ass_path,
        out_path=part_path,
        width=width,
        height=height,
        fps=fps,
        frames=plan.total_frames,
        crf=crf,
        preset=preset,
        silent_audio=silent_audio,
    )
    ctx.log(
        f"ffmpeg: {plan.total_frames} frames, {len(plan.scenes)} scenes, "
        f"{width}x{height}@{fps}, captions={ass_path.name}, audio={'silent-aac' if silent_audio else 'none'}"
    )

    paper = _paper_stock(surface_w, surface_h, len(plan.scenes), seed)
    dump_dir = os.environ.get("CONTENTFACTORY_FFMPEG_DUMP")
    dump_every = max(1, plan.total_frames // 4) if dump_dir else 0

    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    last_error = ""
    try:
        for frame_index in range(plan.total_frames):
            scene_index, frame_in_scene = plan.playhead(frame_index)
            scene = plan.scenes[scene_index]
            camera = camera_at(scene_index, frame_in_scene, scene.duration_frames)
            image = _render_frame(
                scene, frame_in_scene, camera, paper, surface_w, surface_h, width, height, frame_index
            )
            if dump_dir and (frame_index % dump_every == 0 or frame_index == plan.total_frames - 1):
                Path(dump_dir).mkdir(parents=True, exist_ok=True)
                image.save(Path(dump_dir) / f"frame-{frame_index:04d}.png")
            alpha = _fade_window(frame_in_scene, scene.duration_frames)
            if alpha < 1.0:
                paper_rgb = Image.new("RGB", (width, height), FIELD_NOTES.paper)
                image = Image.blend(paper_rgb, image, alpha)
            try:
                proc.stdin.write(image.tobytes())
            except (BrokenPipeError, ValueError):
                break
            if frame_index and frame_index % max(1, plan.total_frames // 5) == 0:
                ctx.log(f"ffmpeg: frame {frame_index + 1}/{plan.total_frames}")
        try:
            proc.stdin.close()
        except (BrokenPipeError, ValueError):
            pass
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        code = proc.wait()
    except Exception:
        proc.kill()
        proc.wait()
        raise
    finally:
        if proc.poll() is None:
            proc.kill()
        if proc.stderr and not proc.stderr.closed:
            try:
                proc.stderr.close()
            except OSError:
                pass

    if code != 0 or not part_path.is_file() or part_path.stat().st_size == 0:
        tail = "\n".join((stderr or "").strip().splitlines()[-25:])
        raise RenderError(
            "ffmpeg: encode failed (exit {code})\ncommand: {cmd}\n{tail}".format(
                code=code, cmd=" ".join(command), tail=tail or "(no stderr)"
            )
        )

    shutil.move(str(part_path), str(out_path))
    elapsed = time.monotonic() - started
    ctx.log(f"ffmpeg: wrote {out_path} in {elapsed:.2f}s")

    try:
        shutil.rmtree(work)
    except OSError:
        pass

    return RenderResult(
        video=out_path,
        engine="ffmpeg",
        details={
            "frames": plan.total_frames,
            "scenes": len(plan.scenes),
            "encoder": "libx264",
            "width": width,
            "height": height,
            "fps": fps,
            "duration_s": round(plan.total_frames / fps, 3),
            "captions": sum(len(scene.get("cues") or []) for scene in captions_doc.get("scenes", [])),
            "binary": binary,
            "elapsed_s": round(elapsed, 3),
            "audio": "silent-aac" if silent_audio else "none",
            "crf": crf,
        },
    )


class _FFmpegRenderer:
    name = "ffmpeg"

    def available(self) -> tuple[bool, str]:
        return available()

    def render(self, ctx: RenderContext) -> RenderResult:
        return render(ctx)


RENDERER = _FFmpegRenderer()
# Registry convention: renderers/__init__.get() returns ``renderer`` when a
# module declares one, otherwise the module itself. Alias both ways.
renderer = RENDERER
