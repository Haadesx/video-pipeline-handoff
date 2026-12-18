"""The production preset loader: every consumed number comes from config.

A missing key must fail loudly with the dotted path -- a silent default is how
a 44 px caption and a 630 px plate survived a review.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from videofactory.render import preset as pp

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_loads_the_shipped_preset():
    loaded = pp.load_preset()
    assert loaded.version == "1.0"
    assert loaded.fps == 30
    assert loaded.captions.default_mode == "phrase"
    assert loaded.captions.karaoke_enabled is False

    landscape = loaded.captions.landscape
    assert landscape.font_px == 48
    assert landscape.weight == 600
    # the collision gate measured glyph-box intersection at 1.18; the preset must
    # keep enough leading that a two-line cue never overlaps itself
    assert landscape.line_height >= 1.30
    assert landscape.max_lines == 2
    assert landscape.max_chars_per_line == 36
    assert landscape.plate_fill == "#080D18"
    assert landscape.plate_opacity == 0.88
    assert landscape.plate_radius == 14
    assert landscape.pad_x == 24
    assert landscape.pad_y == 16
    assert landscape.text_color == "#F6F8FC"
    assert landscape.safe_box == (240, 820, 1680, 984)


def test_segmentation_rules_are_typed():
    rules = pp.load_preset().captions.segmentation
    assert rules.preferred_words == (4, 9)
    assert rules.max_words == 11
    assert rules.min_duration_s == 0.9
    assert rules.preferred_duration_s == (1.4, 3.8)
    assert rules.max_duration_s == 5.0
    assert rules.max_chars_per_second == 20
    assert rules.max_single_word_ratio == 0.05
    assert rules.start_lead_ms == 80
    assert rules.end_pad_ms == 160


def test_portrait_profile_is_separate():
    portrait = pp.load_preset().captions.portrait
    assert portrait.font_px == 52
    assert portrait.safe_box == (96, 1270, 872, 1530)
    assert portrait.max_chars_per_line == 23


def test_caption_layout_selects_by_aspect():
    loaded = pp.load_preset()
    assert loaded.caption_layout("landscape").font_px == 48
    assert loaded.caption_layout("portrait").font_px == 52
    with pytest.raises(pp.PresetError):
        loaded.caption_layout("square")


def test_a_missing_key_fails_loudly_with_its_dotted_path(tmp_path):
    root = tmp_path / "factory"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    path = root / "config" / "production.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    del data["captions"]["landscape"]["font_px"]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    with pytest.raises(pp.PresetError) as excinfo:
        pp.load_preset(path)
    assert "captions.landscape.font_px" in str(excinfo.value)


def test_a_wrong_type_fails_loudly(tmp_path):
    root = tmp_path / "factory"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    path = root / "config" / "production.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["captions"]["segmentation"]["max_words"] = "eleven"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    with pytest.raises(pp.PresetError) as excinfo:
        pp.load_preset(path)
    assert "captions.segmentation.max_words" in str(excinfo.value)


def test_unknown_caption_mode_fails_loudly(tmp_path):
    root = tmp_path / "factory"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    path = root / "config" / "production.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["captions"]["default_mode"] = "karaoke"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    with pytest.raises(pp.PresetError) as excinfo:
        pp.load_preset(path)
    assert "default_mode" in str(excinfo.value)


def test_safe_box_must_be_ordered(tmp_path):
    root = tmp_path / "factory"
    shutil.copytree(REPO_ROOT / "config", root / "config")
    path = root / "config" / "production.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["captions"]["landscape"]["safe_box"] = [1680, 984, 240, 820]
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    with pytest.raises(pp.PresetError) as excinfo:
        pp.load_preset(path)
    assert "safe_box" in str(excinfo.value)


def test_a_missing_file_fails_loudly(tmp_path):
    with pytest.raises(pp.PresetError):
        pp.load_preset(tmp_path / "nope.yaml")
