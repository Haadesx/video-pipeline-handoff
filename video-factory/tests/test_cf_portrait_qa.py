from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys

import pytest

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import verify as stage

SCRIPT = "Retries are not progress and your budget can stop them today"

SRT_BLOCK = re.compile(r"^(\d+)\n(\d\d:\d\d:\d\d,\d\d\d) --> (\d\d:\d\d:\d\d,\d\d\d)\n(.*)$", re.M)


def make_video(path, seconds, width=1080, height=1920, lufs=-14.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=0x304050:s={width}x{height}:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
    ]
    if lufs is not None:
        command += ["-af", f"loudnorm=I={lufs}:TP=-2:LRA=11"]
    command += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", str(path),
    ]
    subprocess.run(command, check=True)
    return path


def make_episode(tmp_path, seconds, width=1080, height=1920):
    episode = tmp_path / "episode"
    (episode / "artifacts").mkdir(parents=True)
    (episode / "build").mkdir()
    make_video(episode / "artifacts" / "final.mp4", seconds=seconds, width=width, height=height)
    return episode


def write_captions(episode, scenes):
    total_frames = max(scene["start_frame"] + scene["duration_frames"] for scene in scenes)
    document = {
        "schema": 1,
        "precision": "phrase",
        "caption_mode": "phrase",
        "layout_profile": "portrait",
        "fps": 30,
        "total_frames": total_frames,
        "max_cue_seconds": 30.0,
        "scenes": [
            {
                "scene_id": scene["scene_id"],
                "coverage": 1.0,
                "precision": "phrase",
                "caption_mode": "phrase",
                "segmentation": "phrase",
                "cues": scene["cues"],
                "word_cues": [],
                "diagnostics": {
                    "unmatched_script": 0,
                    "unmatched_asr": 0,
                    "start_frame": scene["start_frame"],
                    "duration_frames": scene["duration_frames"],
                },
            }
            for scene in scenes
        ],
        "diagnostics": {"scenes": []},
    }
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": 30,
        "total_frames": total_frames,
        "scenes": [
            {
                "scene_id": scene["scene_id"],
                "script": " ".join(cue["text"] for cue in scene["cues"]),
                "start_frame": scene["start_frame"],
                "duration_frames": scene["duration_frames"],
                "audio_samples": scene["duration_frames"] * 1600,
                "sample_rate": 48000,
            }
            for scene in scenes
        ],
    }
    (episode / "build" / "timings.json").write_text(json.dumps(timings), encoding="utf-8")
    (episode / "build" / "captions.json").write_text(json.dumps(document), encoding="utf-8")


def one_scene(seconds):
    frames = int(round(seconds * 30))
    return [
        {
            "scene_id": "scene-01",
            "start_frame": 0,
            "duration_frames": frames,
            "cues": [
                {"start_s": 0.0, "end_s": seconds, "start_frame": 0, "end_frame": frames, "text": SCRIPT}
            ],
        }
    ]


def context(episode, min_seconds=30, max_seconds=60):
    return StageContext(
        episode_dir=episode,
        slug="episode",
        channel={"voice": "af_heart", "format": {"min_seconds": min_seconds, "max_seconds": max_seconds}},
        config={"render": {"default": "hyperframes"}},
        stage="verify",
    )


def report_of(episode):
    return json.loads((episode / "qa" / "report.json").read_text(encoding="utf-8"))


def checks_by_name(report):
    return {check["name"]: check for check in report["checks"]}


def parse_srt(text):
    return [
        {"index": int(index), "start": start, "end": end, "text": body.strip()}
        for index, start, end, body in SRT_BLOCK.findall(text)
    ]


def fake_gate(tmp_path, payload=None, rc=0):
    script = tmp_path / "fake_collision_gate.py"
    body = "import json, sys\nargs = sys.argv[1:]\nout = args[args.index('--out') + 1]\n"
    if payload is None:
        body += "pass\n"
    else:
        body += "open(out, 'w').write(" + repr(json.dumps(payload)) + ")\n"
    body += f"sys.exit({rc})\n"
    script.write_text(body, encoding="utf-8")
    return script


def use_fake_gate(monkeypatch, tmp_path, payload=None, rc=0):
    monkeypatch.setattr(stage, "NODE", sys.executable)
    monkeypatch.setattr(stage, "COLLISION_GATE", fake_gate(tmp_path, payload=payload, rc=rc))


def add_composition(episode):
    composition = episode / "build" / "composition"
    composition.mkdir(parents=True, exist_ok=True)
    (composition / "index.html").write_text("<html><body>composition</body></html>", encoding="utf-8")
    return composition / "index.html"


def test_contact_sheet_renders_tile_on_current_ffmpeg(tmp_path):
    source = make_video(tmp_path / "clip.mp4", seconds=3.0)
    output = tmp_path / "sheet.jpg"

    ok = stage.contact_sheet(source, output, duration=3.0, fps=30.0)

    assert ok is True
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=p=0", str(output)],
        capture_output=True, text=True,
    )
    assert probe.stdout.strip() == "1080,1280"


def test_report_records_video_sha256_of_encoded_file(tmp_path):
    episode = make_episode(tmp_path, seconds=2.0)
    final = episode / "artifacts" / "final.mp4"

    stage.run(context(episode))

    report = report_of(episode)
    assert report["video_sha256"] == hashlib.sha256(final.read_bytes()).hexdigest()
    assert len(report["video_sha256"]) == 64


def test_srt_sidecar_written_from_absolute_frame_offsets(tmp_path):
    episode = make_episode(tmp_path, seconds=30.0)
    write_captions(episode, one_scene(30.0))

    stage.run(context(episode))

    srt = episode / "qa" / "captions.srt"
    assert srt.is_file()
    cues = parse_srt(srt.read_text(encoding="utf-8"))
    assert len(cues) == 1
    assert cues[0]["start"] == "00:00:00,000"
    assert cues[0]["end"] == "00:00:30,000"
    assert cues[0]["text"] == SCRIPT
    assert checks_by_name(report_of(episode))["subtitle_sidecar"]["status"] == "pass"


def test_export_srt_normalizes_scene_relative_cue_offsets(tmp_path):
    episode = make_episode(tmp_path, seconds=20.0)
    write_captions(
        episode,
        [
            {
                "scene_id": "scene-01",
                "start_frame": 0,
                "duration_frames": 300,
                "cues": [{"start_s": 0.0, "end_s": 10.0, "start_frame": 0, "end_frame": 300, "text": "First scene line"}],
            },
            {
                "scene_id": "scene-02",
                "start_frame": 300,
                "duration_frames": 300,
                "cues": [{"start_s": 0.0, "end_s": 10.0, "start_frame": 0, "end_frame": 300, "text": "Second scene line"}],
            },
        ],
    )

    info = stage.export_srt(episode, episode / "qa" / "captions.srt")

    cues = parse_srt((episode / "qa" / "captions.srt").read_text(encoding="utf-8"))
    assert [cue["text"] for cue in cues] == ["First scene line", "Second scene line"]
    assert cues[0]["start"] == "00:00:00,000"
    assert cues[1]["start"] == "00:00:10,000"
    assert cues[1]["end"] == "00:00:20,000"
    assert info["cues"] == 2
    assert info["relative_scenes"] == ["scene-02"]

    for earlier, later in zip(cues, cues[1:]):
        assert later["start"] >= earlier["end"]


def test_export_srt_refuses_inconsistent_frame_and_second_offsets(tmp_path):
    episode = make_episode(tmp_path, seconds=20.0)
    write_captions(
        episode,
        [
            {
                "scene_id": "scene-01",
                "start_frame": 0,
                "duration_frames": 300,
                "cues": [{"start_s": 0.0, "end_s": 10.0, "start_frame": 0, "end_frame": 300, "text": "First scene line"}],
            },
            {
                "scene_id": "scene-02",
                "start_frame": 300,
                "duration_frames": 300,
                "cues": [{"start_s": 0.0, "end_s": 5.0, "start_frame": 300, "end_frame": 450, "text": "Second scene line"}],
            },
        ],
    )

    with pytest.raises(StageError) as error:
        stage.export_srt(episode, episode / "qa" / "captions.srt")
    assert "inconsistent" in str(error.value)
    assert not (episode / "qa" / "captions.srt").exists()


def test_export_srt_refuses_overlapping_cues(tmp_path):
    episode = make_episode(tmp_path, seconds=30.0)
    write_captions(
        episode,
        [
            {
                "scene_id": "scene-01",
                "start_frame": 0,
                "duration_frames": 900,
                "cues": [
                    {"start_s": 0.0, "end_s": 10.0, "start_frame": 0, "end_frame": 300, "text": "first cue"},
                    {"start_s": 9.0, "end_s": 20.0, "start_frame": 270, "end_frame": 600, "text": "second cue"},
                ],
            }
        ],
    )

    with pytest.raises(StageError) as error:
        stage.export_srt(episode, episode / "qa" / "captions.srt")
    assert "overlap" in str(error.value)
    assert not (episode / "qa" / "captions.srt").exists()


def test_stage_fails_and_writes_no_sidecar_on_overlapping_captions(tmp_path):
    episode = make_episode(tmp_path, seconds=2.0)
    write_captions(
        episode,
        [
            {
                "scene_id": "scene-01",
                "start_frame": 0,
                "duration_frames": 900,
                "cues": [
                    {"start_s": 0.0, "end_s": 10.0, "start_frame": 0, "end_frame": 300, "text": "first cue"},
                    {"start_s": 9.0, "end_s": 20.0, "start_frame": 270, "end_frame": 600, "text": "second cue"},
                ],
            }
        ],
    )

    stage.run(context(episode))

    report = report_of(episode)
    assert report["overall"] == "fail"
    assert checks_by_name(report)["subtitle_sidecar"]["status"] == "fail"
    assert not (episode / "qa" / "captions.srt").exists()


def test_collision_gate_absent_composition_is_skipped(tmp_path):
    episode = make_episode(tmp_path, seconds=2.0)

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="ffmpeg")

    assert check["status"] == "skipped"
    assert "no HyperFrames composition" in check["detail"]
    assert "ffmpeg" in check["detail"]


def test_collision_gate_passes_clean_report(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, {
        "gate": "collision", "status": "PASS", "samples": 120,
        "max_text_fragments": 26, "failures": [],
    })

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="hyperframes")

    assert check["status"] == "pass"
    assert check["measured"]["max_text_fragments"] == 26
    assert check["measured"]["samples"] == 120
    assert check["measured"]["result"] == "qa/collision-gate.json"


def test_collision_gate_fails_on_actual_collisions(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, {
        "gate": "collision", "status": "FAIL", "samples": 120, "max_text_fragments": 26,
        "failures": [{"code": "TEXT_OVERLAP", "t": 0.8, "detail": {"a": "At", "b": "freezes"}}],
    }, rc=1)

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="hyperframes")

    assert check["status"] == "fail"
    assert "TEXT_OVERLAP" in check["detail"]


def test_collision_gate_fails_on_empty_coverage(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, {
        "gate": "collision", "status": "PASS", "samples": 120,
        "max_text_fragments": 0, "failures": [],
    })

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="hyperframes")

    assert check["status"] == "fail"
    assert "coverage" in check["detail"]


def test_collision_gate_fails_when_result_is_missing(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, payload=None, rc=0)

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="hyperframes")

    assert check["status"] == "fail"
    assert "no result" in check["detail"]


def test_collision_gate_fails_when_gate_errors(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, payload=None, rc=3)

    check = stage.collision_check(episode, episode / "qa" / "collision-gate.json", renderer="hyperframes")

    assert check["status"] == "fail"


def test_full_stage_fails_when_present_composition_collides(tmp_path, monkeypatch):
    episode = make_episode(tmp_path, seconds=2.0)
    add_composition(episode)
    use_fake_gate(monkeypatch, tmp_path, {
        "gate": "collision", "status": "FAIL", "samples": 120, "max_text_fragments": 26,
        "failures": [{"code": "TEXT_OVERLAP", "t": 0.8, "detail": {"a": "At", "b": "freezes"}}],
    }, rc=1)

    stage.run(context(episode))

    report = report_of(episode)
    assert report["overall"] == "fail"
    assert checks_by_name(report)["text_collisions"]["status"] == "fail"
    assert "text_collisions" in report["failed"]
