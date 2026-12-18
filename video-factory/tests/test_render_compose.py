"""G4 module C — compose an episode into a HyperFrames project.

The fixture is a three-scene, six-second episode. The assertions are the ones a
render would otherwise discover the hard way: one clip per scene, a single paused
timeline on `window.__timelines["main"]` at absolute times, the authoritative
duration from timings.json, offline vendor assets, and every caption cue present.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from videofactory.render import compose
from render_fixtures import (
    captions_document,
    spec_document,
    timings_document,
    write_episode,
)


@pytest.fixture
def project(tmp_path):
    episode = write_episode(tmp_path)
    return compose.compose_episode(episode)


def html(project) -> str:
    return project.index_html.read_text(encoding="utf-8")


def attr(html_text: str, name: str) -> list[str]:
    return re.findall(rf'{name}="([^"]*)"', html_text)


def clip_markup(text: str, scene_id: str) -> str:
    return text.split(f'id="clip-{scene_id}"', 1)[1].split("</section>", 1)[0]


# --- project shape --------------------------------------------------------


def test_compose_emits_the_project_files(project):
    assert project.out_dir.is_dir()
    for name in ("index.html", "hyperframes.json", "package.json"):
        assert (project.out_dir / name).is_file(), name
    assert (project.out_dir / "vendor" / "gsap.min.js").is_file()
    assert (project.out_dir / "vendor" / "fonts" / "local.css").is_file()
    assert (project.out_dir / "vendor" / "fonts" / "Inter-latin.woff2").is_file()


def test_package_pins_the_hyperframes_cli(project):
    package = json.loads(project.package_json.read_text(encoding="utf-8"))
    assert package["devDependencies"]["hyperframes"] == "0.7.63"
    text = project.package_json.read_text(encoding="utf-8")
    assert "hyperframes@0.7.63" in text
    assert package["private"] is True


def test_hyperframes_project_file_has_no_registry(project):
    document = json.loads(project.hyperframes_json.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    assert "http" not in project.hyperframes_json.read_text(encoding="utf-8")


# --- root -----------------------------------------------------------------


def test_root_is_sized_and_owns_the_duration(project):
    text = html(project)
    root = re.search(r'<div id="root"[^>]*>', text).group(0)
    assert 'data-composition-id="main"' in root
    assert 'data-start="0"' in root
    assert 'data-width="1920"' in root
    assert 'data-height="1080"' in root

    duration = float(re.search(r'data-duration="([\d.]+)"', root).group(1))
    assert duration == pytest.approx(180 / 30, abs=1e-6)
    assert project.duration_s == pytest.approx(6.0)


def test_one_clip_per_scene_on_its_own_track(project):
    text = html(project)
    clips = re.findall(r'<section [^>]*class="clip"[^>]*>', text)
    assert len(clips) == 3
    assert [int(value) for value in re.findall(r'<section [^>]*data-track-index="(\d+)"', text)] == [1, 2, 3]


def test_clip_windows_follow_the_timings(project):
    text = html(project)
    windows = [
        (float(re.search(r'data-start="([\d.]+)"', clip).group(1)),
         float(re.search(r'data-duration="([\d.]+)"', clip).group(1)))
        for clip in re.findall(r"<section[^>]*>", text)
    ]
    assert windows == [(0.0, 2.0), (2.0, 2.0), (4.0, 2.0)]


def test_total_duration_matches_the_timings_total(project):
    text = html(project)
    root_duration = float(
        re.search(r'data-composition-id="main"[^>]*data-duration="([\d.]+)"', text).group(1)
    )
    assert root_duration == pytest.approx(project.timings["total_frames"] / project.timings["fps"])


# --- offline / determinism ------------------------------------------------


def test_generated_documents_contain_no_http(project):
    for path in (project.index_html, project.package_json, project.hyperframes_json):
        text = path.read_text(encoding="utf-8")
        assert "http" not in text.lower(), f"remote reference in {path.name}"


def test_the_only_http_in_the_output_is_the_vendored_gsap_licence(project):
    offenders = set()
    for path in sorted(project.out_dir.rglob("*")):
        if path.is_file() and path.suffix in {".html", ".json", ".css", ".js"}:
            if "http" in path.read_text(encoding="utf-8", errors="replace").lower():
                offenders.add(str(path.relative_to(project.out_dir)))
    assert offenders == {"vendor/gsap.min.js"}


def test_html_has_no_remote_tags(project):
    text = html(project)
    assert 'src="http' not in text
    assert 'href="http' not in text
    assert "//cdn" not in text


def test_output_has_no_nondeterministic_calls(project):
    text = html(project)
    for banned in ("Date.now", "performance.now", "Math.random", "repeat: -1", "requestAnimationFrame"):
        assert banned not in text


def test_vendor_files_are_byte_identical_copies(project):
    source = compose.templates_dir()
    for name in ("gsap.min.js", "fonts/local.css", "fonts/Inter-latin.woff2"):
        assert (project.out_dir / "vendor" / name).read_bytes() == (source / name).read_bytes()


def test_compose_is_byte_deterministic(tmp_path):
    episode = write_episode(tmp_path / "run")
    first = compose.compose_episode(episode)
    snapshot = first.index_html.read_bytes()
    second = compose.compose_episode(episode)
    assert second.index_html.read_bytes() == snapshot


# --- timeline -------------------------------------------------------------


def test_single_paused_timeline_registered_on_main(project):
    text = html(project)
    assert text.count("gsap.timeline(") == 1
    assert "paused: true" in text
    assert text.count('window.__timelines["main"]') == 1
    assert 'window.__timelines["main"] = tl;' in text


def test_every_tween_lands_on_the_main_timeline(project):
    text = html(project)
    statements = re.findall(r"^\s*tl\.[a-zA-Z]+\(", text, re.M)
    assert len(statements) >= 12
    assert "gsap.to(" not in text and "gsap.from(" not in text


def test_tween_times_are_offset_by_the_scene_start(project):
    text = html(project)
    clip = clip_markup(text, "scene-03")
    ids = re.findall(r'id="(scene-03-[^"]+)"', clip)
    assert ids
    times: list[float] = []
    for element_id in ids:
        pattern = rf'#{re.escape(element_id)}",[^;]*?, ([\d.]+)\);'
        times.extend(float(value) for value in re.findall(pattern, text))
    assert times, "scene 3 tweens must be present on the timeline"
    assert min(times) >= 4.0
    assert max(times) <= 6.0


# --- captions -------------------------------------------------------------


def test_every_cue_appears_in_the_output(project):
    text = html(project)
    for scene in project.captions["scenes"]:
        for cue in scene["cues"]:
            assert cue["text"] in text, cue["text"]


def test_cue_boundaries_are_absolute_video_time(project):
    text = html(project)
    shown = sorted(
        float(value)
        for value in re.findall(r'tl\.set\("#[^"]*-cue-\d+", \{ autoAlpha: 1 \}, ([\d.]+)\);', text)
    )
    expected = sorted(
        float(cue["start_s"]) for scene in project.captions["scenes"] for cue in scene["cues"]
    )
    assert len(shown) == len(expected)
    assert shown == pytest.approx(expected)


def test_caption_band_exists_once_per_scene(project):
    assert html(project).count('class="vf-caption"') == 3


# --- scenes and extras ----------------------------------------------------


def test_each_scene_renders_its_component(project):
    text = html(project)
    assert 'data-component="TerminalPanel"' in text
    assert 'data-component="MetricLineChart"' in text
    assert 'data-component="FlowDiagram"' in text
    assert "agent-runner — retry log" in text
    assert "Cost per finished job" in text
    assert "illustrative data — not measured" in text


def test_a_scene_with_an_extra_emits_both_components_and_one_clip(project):
    text = html(project)
    assert text.count('class="clip"') == 3
    clip = clip_markup(text, "scene-03")
    assert 'data-component="FlowDiagram"' in clip
    assert 'data-component="KineticText"' in clip
    assert "Bounded. Visible. Cheap." in clip
    assert clip.index('data-component="FlowDiagram"') < clip.index('data-component="KineticText"')
    assert 'data-vf-layer="1"' in clip


def test_extra_tweens_land_on_the_same_timeline(project):
    text = html(project)
    clip = clip_markup(text, "scene-03")
    line_ids = re.findall(r'id="(scene-03-1-line-\d+)"', clip)
    assert line_ids, "the extra layer must have its own namespaced ids"
    assert text.count("gsap.timeline(") == 1
    for element_id in line_ids:
        assert f'#{element_id}' in text.split("window.__timelines", 1)[1]


def test_caption_is_anchored_to_the_frame_not_to_a_content_layer(project):
    """Regression: the caption used to be nested inside the primary layer, which is
    inset 250 px from the bottom, so subtitles rendered near y=700 in a 1080 px
    frame — visually halfway up the picture."""
    text = html(project)
    clip = clip_markup(text, "scene-01")
    primary_start = clip.index('vf-layer vf-layer--primary')
    caption_start = clip.index('vf-layer vf-layer--caption')
    assert caption_start > primary_start
    # the caption must not sit inside the primary layer's div
    between = clip[primary_start:caption_start]
    assert between.count("<div") == between.count("</div>"), "caption is still nested in a content layer"
    assert 'class="vf-caption"' in clip[caption_start:]


def test_caption_layer_spans_the_whole_frame(project):
    text = html(project)
    rule = re.search(r"\.vf-layer--caption\s*\{[^}]*\}", text).group(0)
    assert re.search(r"inset:\s*0", rule)
    assert re.search(r"z-index:\s*3", rule)


# --- failures -------------------------------------------------------------


def test_invalid_spec_is_rejected_before_anything_is_written(tmp_path):
    spec = copy.deepcopy(spec_document())
    spec["scenes"][1]["props"].pop("series")
    episode = write_episode(tmp_path, spec=spec, timings=timings_document())
    out = episode / "build" / "composition"
    with pytest.raises(compose.SceneSpecError):
        compose.compose_episode(episode)
    assert not out.exists(), "a rejected spec must not leave a half-built composition"


def test_scene_list_must_match_the_timings(tmp_path):
    episode = write_episode(tmp_path, timings=timings_document(("scene-01", "scene-02")))
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "scene-03" in str(excinfo.value)


def test_missing_timings_are_reported(tmp_path):
    episode = write_episode(tmp_path)
    (episode / "build" / "timings.json").unlink()
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "timings" in str(excinfo.value)


def test_missing_captions_are_reported(tmp_path):
    episode = write_episode(tmp_path)
    (episode / "build" / "captions.json").unlink()
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "captions" in str(excinfo.value)


def test_timings_fps_must_match_the_spec(tmp_path):
    timings = timings_document()
    timings["fps"] = 24
    episode = write_episode(tmp_path, spec=spec_document(), timings=timings)
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "fps" in str(excinfo.value)


def test_cue_outside_its_scene_is_rejected(tmp_path):
    timings = timings_document()
    captions = captions_document(timings)
    captions["scenes"][1]["cues"][0]["start_s"] = 1.5
    captions["scenes"][1]["cues"][0]["start_frame"] = 45
    episode = write_episode(tmp_path, timings=timings, captions=captions)
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "scene-02" in str(excinfo.value)


def test_phrase_lines_render_as_a_two_line_plate(tmp_path):
    timings = timings_document()
    captions = captions_document(timings)
    cue = captions["scenes"][0]["cues"][0]
    cue["text"] = "Nothing in the loop checks whether retrying can succeed."
    cue["lines"] = ["Nothing in the loop checks", "whether retrying can succeed."]
    captions["scenes"][0]["cues"] = [cue]
    episode = write_episode(tmp_path, timings=timings, captions=captions)
    project = compose.compose_episode(episode)
    text = html(project)
    assert "Nothing in the loop checks" in text
    assert "whether retrying can succeed." in text
    # one span per line; the cue is never split into words
    assert clip_markup(text, "scene-01").count('<span class="vf-cue-line">') == 2
    assert "vf-cue-word" not in text


def test_a_three_line_caption_is_rejected_at_compose_time(tmp_path):
    timings = timings_document()
    captions = captions_document(timings)
    captions["scenes"][0]["cues"][0]["lines"] = ["one", "two", "three"]
    episode = write_episode(tmp_path, timings=timings, captions=captions)
    with pytest.raises(compose.ComposeError) as excinfo:
        compose.compose_episode(episode)
    assert "two" in str(excinfo.value) or "lines" in str(excinfo.value)


def test_nine_by_sixteen_uses_a_portrait_root(tmp_path):
    spec = spec_document()
    spec["aspect"] = "9:16"
    episode = write_episode(tmp_path, spec=spec, timings=timings_document())
    project = compose.compose_episode(episode)
    text = project.index_html.read_text(encoding="utf-8")
    root = re.search(r'<div id="root"[^>]*>', text).group(0)
    assert 'data-width="1080"' in root
    assert 'data-height="1920"' in root
    # the timeline still owns the authoritative duration
    assert float(re.search(r'data-duration="([\d.]+)"', root).group(1)) == pytest.approx(6.0)
