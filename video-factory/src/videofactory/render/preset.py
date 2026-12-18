"""The production preset — ``config/production.yaml`` read once, typed, validated.

Every number the caption pipeline consumes (safe box, type scale, plate
treatment, segmentation limits) lives in that file. This module is the only
reader: a missing or mistyped key raises :class:`PresetError` naming the dotted
path, so a silent fallback can never resurrect a rejected value.

Values are frozen dataclasses; ``load_preset`` is cached per resolved path, so
a render pass reads the YAML exactly once.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PRESET_FILE = Path("config") / "production.yaml"
PROFILES = ("landscape", "portrait")
CAPTION_MODES = ("phrase", "word")
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class PresetError(Exception):
    """The production preset is missing a key or carries a value we cannot use."""


# --- typed slices ---------------------------------------------------------


@dataclass(frozen=True)
class CaptionPlate:
    fill: str
    opacity: float
    radius: int
    pad_x: int
    pad_y: int


@dataclass(frozen=True)
class CaptionLayout:
    profile: str
    max_lines: int
    max_chars_per_line: int
    font_px: int
    weight: int
    line_height: float
    plate: CaptionPlate
    text_color: str
    safe_box: tuple[int, int, int, int]

    @property
    def width(self) -> int:
        return self.safe_box[2] - self.safe_box[0]

    @property
    def height(self) -> int:
        return self.safe_box[3] - self.safe_box[1]

    @property
    def font_height_px(self) -> float:
        return self.font_px * self.line_height

    # flat accessors: the renderer and the tests read the plate as one object,
    # but most call sites want a single number or colour
    @property
    def plate_fill(self) -> str:
        return self.plate.fill

    @property
    def plate_opacity(self) -> float:
        return self.plate.opacity

    @property
    def plate_radius(self) -> int:
        return self.plate.radius

    @property
    def pad_x(self) -> int:
        return self.plate.pad_x

    @property
    def pad_y(self) -> int:
        return self.plate.pad_y


@dataclass(frozen=True)
class SegmentationRules:
    preferred_words: tuple[int, int]
    max_words: int
    min_duration_s: float
    preferred_duration_s: tuple[float, float]
    max_duration_s: float
    preferred_chars_per_second: tuple[float, float]
    max_chars_per_second: float
    max_single_word_ratio: float
    start_lead_ms: int
    end_pad_ms: int
    max_start_tolerance_ms: int
    max_end_tolerance_ms: int

    @property
    def start_lead_s(self) -> float:
        return self.start_lead_ms / 1000.0

    @property
    def end_pad_s(self) -> float:
        return self.end_pad_ms / 1000.0


@dataclass(frozen=True)
class Captions:
    default_mode: str
    karaoke_enabled: bool
    landscape: CaptionLayout
    portrait: CaptionLayout
    segmentation: SegmentationRules

    def layout(self, profile: str) -> CaptionLayout:
        if profile == "landscape":
            return self.landscape
        if profile == "portrait":
            return self.portrait
        raise PresetError(
            f"unknown caption profile {profile!r}; known profiles: {', '.join(PROFILES)}"
        )


@dataclass(frozen=True)
class ProductionPreset:
    version: str
    fps: int
    video: Mapping[str, tuple[int, int]]
    captions: Captions
    path: Path

    def frame_size(self, profile: str = "landscape") -> tuple[int, int]:
        try:
            return self.video[profile]
        except KeyError:
            raise PresetError(
                f"video.{profile} is not defined; known profiles: {', '.join(sorted(self.video))}"
            ) from None

    def caption_layout(self, profile: str = "landscape") -> CaptionLayout:
        return self.captions.layout(profile)

    def profile_for(self, width: int, height: int) -> str:
        return "portrait" if height > width else "landscape"


# --- tiny validated accessors --------------------------------------------

_MISSING = object()


def _get(node: Any, key: str, path: str) -> Any:
    if not isinstance(node, Mapping):
        raise PresetError(f"{path}: expected a mapping, got {type(node).__name__}")
    value = node.get(key, _MISSING)
    if value is _MISSING:
        raise PresetError(f"{path}.{key} is missing from the production preset")
    return value


def _mapping(node: Any, key: str, path: str) -> Mapping:
    value = _get(node, key, path)
    if not isinstance(value, Mapping):
        raise PresetError(f"{path}.{key} must be a mapping, got {type(value).__name__}")
    return value


def _str(node, key, path: str) -> str:
    value = _get(node, key, path)
    if not isinstance(value, str) or not value.strip():
        raise PresetError(f"{path}.{key} must be a non-empty string, got {value!r}")
    return value


def _int(node, key, path: str, *, minimum: int | None = None, maximum: int | None = None) -> int:
    value = _get(node, key, path)
    if isinstance(value, bool) or not isinstance(value, int):
        raise PresetError(f"{path}.{key} must be an integer, got {value!r}")
    if minimum is not None and value < minimum:
        raise PresetError(f"{path}.{key} must be >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise PresetError(f"{path}.{key} must be <= {maximum}, got {value}")
    return value


def _float(
    node,
    key,
    path: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    value = _get(node, key, path)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PresetError(f"{path}.{key} must be a number, got {value!r}")
    number = float(value)
    if minimum is not None and number < minimum:
        raise PresetError(f"{path}.{key} must be >= {minimum}, got {number}")
    if maximum is not None and number > maximum:
        raise PresetError(f"{path}.{key} must be <= {maximum}, got {number}")
    return number


def _bool(node, key, path: str) -> bool:
    value = _get(node, key, path)
    if not isinstance(value, bool):
        raise PresetError(f"{path}.{key} must be true or false, got {value!r}")
    return value


def _hex(node, key, path: str) -> str:
    value = _str(node, key, path)
    if not _HEX.fullmatch(value):
        raise PresetError(f"{path}.{key} must be a #RRGGBB colour, got {value!r}")
    return value


def _int_pair(node, key, path: str, *, minimum: int = 0) -> tuple[int, int]:
    value = _get(node, key, path)
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise PresetError(f"{path}.{key} must be a two-item list, got {value!r}")
    first = _int({"v": value[0]}, "v", f"{path}.{key}", minimum=minimum)
    second = _int({"v": value[1]}, "v", f"{path}.{key}", minimum=minimum)
    if first >= second:
        raise PresetError(f"{path}.{key} must be ascending, got {[first, second]}")
    return first, second


def _float_pair(node, key, path: str, *, minimum: float = 0.0) -> tuple[float, float]:
    value = _get(node, key, path)
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise PresetError(f"{path}.{key} must be a two-item list, got {value!r}")
    first = _float({"v": value[0]}, "v", f"{path}.{key}", minimum=minimum)
    second = _float({"v": value[1]}, "v", f"{path}.{key}", minimum=minimum)
    if first >= second:
        raise PresetError(f"{path}.{key} must be ascending, got {[first, second]}")
    return first, second


def _int_quad(node, key, path: str) -> tuple[int, int, int, int]:
    value = _get(node, key, path)
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise PresetError(f"{path}.{key} must be a four-item list [x0, y0, x1, y1], got {value!r}")
    numbers = tuple(
        _int({"v": item}, "v", f"{path}.{key}", minimum=0) for item in value
    )
    x0, y0, x1, y1 = numbers
    if not (x0 < x1 and y0 < y1):
        raise PresetError(
            f"{path}.{key} must be ordered [x0 < x1, y0 < y1], got {list(numbers)}"
        )
    return numbers  # type: ignore[return-value]


# --- parsing --------------------------------------------------------------


def _layout(node: Mapping, profile: str, path: str, frame: tuple[int, int]) -> CaptionLayout:
    plate_node = _mapping(node, "plate", path)
    plate = CaptionPlate(
        fill=_hex(plate_node, "fill", f"{path}.plate"),
        opacity=_float(plate_node, "opacity", f"{path}.plate", minimum=0.0, maximum=1.0),
        radius=_int(plate_node, "radius", f"{path}.plate", minimum=0),
        pad_x=_int(plate_node, "pad_x", f"{path}.plate", minimum=0),
        pad_y=_int(plate_node, "pad_y", f"{path}.plate", minimum=0),
    )
    safe_box = _int_quad(node, "safe_box", path)
    width, height = frame
    x0, y0, x1, y1 = safe_box
    if x1 > width or y1 > height:
        raise PresetError(
            f"{path}.safe_box {list(safe_box)} falls outside the {width}x{height} {profile} frame"
        )
    layout = CaptionLayout(
        profile=profile,
        max_lines=_int(node, "max_lines", path, minimum=1, maximum=4),
        max_chars_per_line=_int(node, "max_chars_per_line", path, minimum=8),
        font_px=_int(node, "font_px", path, minimum=8),
        weight=_int(node, "weight", path, minimum=100, maximum=900),
        line_height=_float(node, "line_height", path, minimum=1.0, maximum=2.0),
        plate=plate,
        text_color=_hex(node, "text_color", path),
        safe_box=safe_box,
    )
    if layout.height < layout.font_height_px * layout.max_lines + plate.pad_y * 2:
        raise PresetError(
            f"{path}.safe_box is {layout.height}px tall but {layout.max_lines} lines of "
            f"{layout.font_px}px/{layout.line_height} plus {plate.pad_y * 2}px padding need "
            f"{layout.font_height_px * layout.max_lines + plate.pad_y * 2:.1f}px"
        )
    return layout


def _segmentation(node: Mapping, path: str) -> SegmentationRules:
    preferred_words = _int_pair(node, "preferred_words", path, minimum=1)
    max_words = _int(node, "max_words", path, minimum=1, maximum=40)
    min_duration = _float(node, "min_duration_s", path, minimum=0.1)
    preferred_duration = _float_pair(node, "preferred_duration_s", path, minimum=0.1)
    max_duration = _float(node, "max_duration_s", path, minimum=0.1)
    preferred_cps = _float_pair(node, "preferred_chars_per_second", path, minimum=0.1)
    max_cps = _float(node, "max_chars_per_second", path, minimum=1.0)
    ratio = _float(node, "max_single_word_ratio", path, minimum=0.0, maximum=1.0)

    if max_words < preferred_words[1]:
        raise PresetError(
            f"{path}.max_words {max_words} is below preferred_words[1] {preferred_words[1]}"
        )
    if not (min_duration <= preferred_duration[0] < preferred_duration[1] <= max_duration):
        raise PresetError(
            f"{path}: durations must satisfy min_duration_s <= preferred[0] < preferred[1] "
            f"<= max_duration_s, got {min_duration}, {preferred_duration}, {max_duration}"
        )
    if max_cps < preferred_cps[1]:
        raise PresetError(
            f"{path}.max_chars_per_second {max_cps} is below the preferred ceiling "
            f"{preferred_cps[1]}"
        )

    return SegmentationRules(
        preferred_words=preferred_words,
        max_words=max_words,
        min_duration_s=min_duration,
        preferred_duration_s=preferred_duration,
        max_duration_s=max_duration,
        preferred_chars_per_second=preferred_cps,
        max_chars_per_second=max_cps,
        max_single_word_ratio=ratio,
        start_lead_ms=_int(node, "start_lead_ms", path, minimum=0),
        end_pad_ms=_int(node, "end_pad_ms", path, minimum=0),
        max_start_tolerance_ms=_int(node, "max_start_tolerance_ms", path, minimum=0),
        max_end_tolerance_ms=_int(node, "max_end_tolerance_ms", path, minimum=0),
    )


def _parse(data: Mapping, path: Path) -> ProductionPreset:
    version = _str(data, "production_spec_version", str(path))
    video_node = _mapping(data, "video", str(path))
    fps = _int(video_node, "fps", f"{path}:video", minimum=1, maximum=240)
    video: dict[str, tuple[int, int]] = {}
    frames: dict[str, tuple[int, int]] = {}
    for profile in PROFILES:
        dims = _mapping(video_node, profile, f"{path}:video")
        width = _int(dims, "width", f"{path}:video.{profile}", minimum=16)
        height = _int(dims, "height", f"{path}:video.{profile}", minimum=16)
        video[profile] = (width, height)
        frames[profile] = (width, height)

    captions_node = _mapping(data, "captions", str(path))
    mode = _str(captions_node, "default_mode", f"{path}:captions")
    if mode not in CAPTION_MODES:
        raise PresetError(
            f"captions.default_mode must be one of {list(CAPTION_MODES)}, got {mode!r}"
        )
    segmentation = _segmentation(
        _mapping(captions_node, "segmentation", f"{path}:captions"),
        f"{path}:captions.segmentation",
    )
    captions = Captions(
        default_mode=mode,
        karaoke_enabled=_bool(captions_node, "karaoke_enabled", f"{path}:captions"),
        landscape=_layout(
            _mapping(captions_node, "landscape", f"{path}:captions"),
            "landscape",
            f"{path}:captions.landscape",
            frames["landscape"],
        ),
        portrait=_layout(
            _mapping(captions_node, "portrait", f"{path}:captions"),
            "portrait",
            f"{path}:captions.portrait",
            frames["portrait"],
        ),
        segmentation=segmentation,
    )
    return ProductionPreset(
        version=version, fps=fps, video=video, captions=captions, path=Path(path)
    )


# --- discovery and caching ------------------------------------------------


def preset_path(root: str | Path | None = None) -> Path:
    """Locate ``config/production.yaml``: explicit root, $VF_ROOT, then the tree."""
    if root is not None:
        candidate = Path(root).expanduser().resolve()
        return candidate if candidate.is_file() else candidate / PRESET_FILE
    env = os.environ.get("VF_ROOT", "").strip()
    if env:
        return Path(env).expanduser().resolve() / PRESET_FILE
    here = Path(__file__).resolve().parents[3]
    for candidate in (here, *here.parents):
        if (candidate / PRESET_FILE).is_file():
            return candidate / PRESET_FILE
    raise PresetError(
        "cannot locate config/production.yaml; set VF_ROOT to the project root"
    )


@lru_cache(maxsize=8)
def _load_cached(location: str) -> ProductionPreset:
    path = Path(location)
    if not path.is_file():
        raise PresetError(f"production preset not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PresetError(f"invalid YAML in {path}: {exc}") from exc
    except OSError as exc:
        raise PresetError(f"cannot read production preset {path}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise PresetError(f"{path} must contain a YAML mapping")
    return _parse(data, path)


def load_preset(path: str | Path | None = None) -> ProductionPreset:
    """Read and validate the preset. Cached per resolved path."""
    if path is None:
        location = preset_path()
    else:
        candidate = Path(path).expanduser()
        location = candidate if candidate.is_absolute() else Path.cwd() / candidate
    return _load_cached(str(location.resolve()))


def rgba(color: str, opacity: float) -> str:
    """``#080D18`` at 0.88 -> ``rgba(8, 13, 24, 0.88)`` (CSS-ready)."""
    if not _HEX.fullmatch(color):
        raise PresetError(f"not a #RRGGBB colour: {color!r}")
    red, green, blue = (int(color[index : index + 2], 16) for index in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, {opacity:g})"


__all__ = [
    "CAPTION_MODES",
    "PROFILES",
    "CaptionLayout",
    "CaptionPlate",
    "Captions",
    "PresetError",
    "ProductionPreset",
    "SegmentationRules",
    "load_preset",
    "preset_path",
    "rgba",
]
