from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
INPUT_FILES = ("build/timings.json", "factcheck.json", "qa/report.json", "scenes.json", "script.json")
REQUIRED_CHECKS = (
    "duration",
    "resolution",
    "fps",
    "audio_stream",
    "loudness",
    "true_peak",
    "av_offset",
    "black_frames",
    "caption_coverage",
    "text_collisions",
)


def have_ffmpeg():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


pytestmark = pytest.mark.skipif(not have_ffmpeg(), reason="ffmpeg and ffprobe are required")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(episode):
    lines = []
    for rel in INPUT_FILES:
        path = episode / rel
        value = sha256_file(path) if path.is_file() else "missing"
        lines.append(f"{rel}\t{value}")
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def png_size(path):
    data = path.read_bytes()[:33]
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def make_clip(path, *, seconds=2.4, width=1080, height=1920, fps=30, lead_black=0.0, audio=True, lufs=-14.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-v", "error", "-y"]
    if lead_black > 0:
        command += [
            "-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}:d={lead_black}",
            "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}:d={seconds - lead_black}",
        ]
        chain = "[0:v][1:v]concat=n=2:v=1:a=0[v]"
    else:
        command += ["-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}:d={seconds}"]
        chain = "[0:v]null[v]"
    if audio:
        command += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}"]
        audio_index = 2 if lead_black > 0 else 1
        chain += f";[{audio_index}:a]loudnorm=I={lufs}:TP=-2:LRA=11[a]"
        command += ["-filter_complex", chain, "-map", "[v]", "-map", "[a]"]
    else:
        command += ["-filter_complex", chain, "-map", "[v]", "-an"]
    command += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32",
        "-pix_fmt", "yuv420p", "-g", str(fps),
    ]
    if audio:
        command += ["-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-shortest"]
    command += [str(path)]
    subprocess.run(command, check=True, capture_output=True)
    return path


def probe(path):
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(completed.stdout)
    video = next(s for s in payload["streams"] if s.get("codec_type") == "video")
    audio = next((s for s in payload["streams"] if s.get("codec_type") == "audio"), None)
    numerator, _, denominator = str(video.get("r_frame_rate") or "0/1").partition("/")
    fps = float(numerator) / float(denominator or 1)
    return {
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": round(fps, 3),
        "duration": round(float(payload["format"].get("duration") or 0.0), 3),
        "video_duration": round(float(video.get("duration") or 0.0), 3),
        "audio_duration": round(float((audio or {}).get("duration") or 0.0), 3),
        "has_audio": audio is not None,
    }


def beat_documents(count=3, frames=24, fps=30, aspect="9:16"):
    beats = [
        {
            "id": f"beat-{index:02d}",
            "narration": f"narration for beat {index}",
            "on_screen": f"Beat {index} on screen",
            "visual": f"intended visual for beat {index}",
            "seconds_estimate": frames / fps,
        }
        for index in range(1, count + 1)
    ]
    scenes = {
        "schema": 1,
        "episode": "cut-fixture",
        "aspect": aspect,
        "fps": fps,
        "scenes": [
            {
                "id": beat["id"],
                "component": "KineticText",
                "narration": f"scenes/{beat['id']}.txt",
                "props": {"lines": [f"line {beat['id']}"]},
            }
            for beat in beats
        ],
    }
    timings = {
        "schema": 1,
        "sample_rate": 48000,
        "samples_per_frame": 1600,
        "fps": fps,
        "total_frames": count * frames,
        "scenes": [
            {
                "scene_id": beat["id"],
                "script": beat["narration"],
                "start_frame": index * frames,
                "duration_frames": frames,
            }
            for index, beat in enumerate(beats)
        ],
    }
    return beats, scenes, timings


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_qa(episode, *, statuses=None, skipped=(), measured=None):
    info = probe(episode / "artifacts" / "final.mp4")
    status = {name: "pass" for name in REQUIRED_CHECKS}
    for name in skipped:
        status[name] = "skipped"
    status.update(statuses or {})
    measured_values = {
        "duration_s": info["duration"],
        "video_duration_s": info["video_duration"],
        "audio_duration_s": info["audio_duration"],
        "width": info["width"],
        "height": info["height"],
        "fps": info["fps"],
        "audio_sample_rate": 48000,
    }
    measured_values.update(measured or {})
    checks = [
        {"name": name, "threshold": "fixture", "measured": None, "status": status[name], "detail": ""}
        for name in REQUIRED_CHECKS
    ]
    failed = [name for name in REQUIRED_CHECKS if status[name] == "fail"]
    skipped_names = [name for name in REQUIRED_CHECKS if status[name] == "skipped"]
    overall = "fail" if failed else ("pass_with_skips" if skipped_names else "pass")
    report = {
        "schema": 1,
        "stage": "verify",
        "episode": "cut-fixture",
        "file": "artifacts/final.mp4",
        "video_sha256": sha256_file(episode / "artifacts" / "final.mp4"),
        "generated_at": "2026-12-12T00:00:00+00:00",
        "overall": overall,
        "thresholds": {
            "min_seconds": 1.0,
            "max_seconds": 10.0,
            "width": info["width"],
            "height": info["height"],
            "fps": info["fps"],
            "integrated_lufs": -14.0,
            "lufs_tolerance": 1.0,
            "true_peak_dbtp": -1.0,
            "av_offset_s": 0.1,
            "caption_coverage": 0.9,
            "black_frame_max_s": 0.5,
        },
        "measured": measured_values,
        "checks": checks,
        "failed": failed,
        "skipped": skipped_names,
    }
    write_json(episode / "qa" / "report.json", report)
    return report


def build_review(episode, beat_ids, *, verdict="pass", drop=(), extra=None, hashes=None):
    payload = {
        "schema": 1,
        "reviewer": "independent-reviewer",
        "reviewed_at": "2026-12-12T17:00:00+00:00",
        "video_sha256": sha256_file(episode / "artifacts" / "final.mp4"),
        "inputs_sha256": fingerprint(episode),
        "opening_hook": "the hook is visible in the first half second",
        "payoff": "the closing beat lands the stated consequence",
        "beats": [
            {
                "id": beat_id,
                "subject": f"subject of {beat_id}",
                "action": f"action of {beat_id}",
                "consequence": f"consequence of {beat_id}",
                "phone_legibility": "two words at thumbnail size, readable on a phone",
                "sync": "motion matches the narration beat",
                "verdict": verdict,
            }
            for beat_id in beat_ids
            if beat_id not in drop
        ],
    }
    payload.update(extra or {})
    payload.update(hashes or {})
    return payload


def write_episode(root, clip, *, count=3, frames=24, fps=30, aspect="9:16", spec=(1080, 1920),
                  narration_files=False, timings_mutate=None, scenes_mutate=None):
    episode = root / "episode"
    (episode / "artifacts").mkdir(parents=True)
    (episode / "qa").mkdir()
    shutil.copy2(clip, episode / "artifacts" / "final.mp4")
    beats, scenes, timings = beat_documents(count=count, frames=frames, fps=fps, aspect=aspect)
    if scenes_mutate is not None:
        scenes_mutate(scenes)
    if timings_mutate is not None:
        timings_mutate(timings)
    if narration_files:
        for entry in timings["scenes"]:
            entry["resampled_wav"] = f"resampled/{entry['scene_id']}.wav"
    write_json(episode / "script.json", {"schema": 1, "title": "fixture", "hook": "hook", "beats": beats, "claims": []})
    write_json(episode / "scenes.json", scenes)
    write_json(episode / "build" / "timings.json", timings)
    write_json(episode / "factcheck.json", {
        "pass": True,
        "claims": [{"id": "claim-01", "text": "a claim", "verdict": "supported", "sources": ["fixture"]}],
        "sources": ["fixture"],
    })
    write_json(episode / "episode.json", {
        "slug": "cut-fixture",
        "renderer": "remotion",
        "spec": {"aspect": aspect, "fps": fps, "width": spec[0], "height": spec[1], "min_seconds": 1, "max_seconds": 10},
    })
    build_qa(episode)
    return episode, [beat["id"] for beat in beats]


def run_cli(episode, review=None, *, extra_env=None, timeout=180):
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra_env or {})
    command = [sys.executable, "-m", "contentfactory.cut_review", str(episode)]
    if review is not None:
        command += ["--review", str(review)]
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env)


def load_report(episode):
    return json.loads((episode / "qa" / "cut-review.json").read_text(encoding="utf-8"))


def codes(report):
    technical = {issue["code"] for issue in report["technical"]["issues"]}
    editorial = {issue["code"] for issue in report["editorial"]["issues"]}
    return technical | editorial


@pytest.fixture(scope="session")
def base_clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("cut-review-clip") / "final.mp4"
    make_clip(path)
    return path


@pytest.fixture()
def cleared(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    return episode, beat_ids, review_path


def test_clear_case_writes_report_sheets_and_exits_zero(cleared):
    episode, beat_ids, review_path = cleared
    completed = run_cli(episode, review_path)
    assert completed.returncode == 0, completed.stderr
    assert "verdict: clear_for_human_review" in completed.stdout
    report = load_report(episode)
    assert report["verdict"] == "clear_for_human_review"
    assert report["exit_code"] == 0
    assert report["technical"]["status"] == "pass", report["technical"]
    assert report["editorial"]["status"] == "pass", report["editorial"]
    assert report["review"]["status"] == "accepted"
    assert [beat["id"] for beat in report["beats"]] == beat_ids
    full = episode / report["sheets"]["full"]["path"]
    muted = episode / report["sheets"]["muted"]["path"]
    for sheet in (full, muted):
        assert sheet.is_file() and sheet.stat().st_size > 10_000
        width, height = png_size(sheet)
        assert 900 <= width <= 1100
        assert height > 3 * 300
    assert report["video"]["sha256"] == sha256_file(episode / "artifacts" / "final.mp4")


def test_beat_table_attaches_script_visual_and_narration(cleared):
    episode, beat_ids, review_path = cleared
    completed = run_cli(episode, review_path)
    assert completed.returncode == 0, completed.stderr
    report = load_report(episode)
    first = report["beats"][0]
    assert first["visual"] == "intended visual for beat 1"
    assert first["narration"] == "narration for beat 1"
    assert first["on_screen"] == "Beat 1 on screen"
    assert first["start_s"] == 0.0
    assert first["end_s"] == pytest.approx(0.8)
    assert first["frames"]["early_s"] < first["frames"]["mid_s"] < first["frames"]["settled_s"]
    assert 0.0 <= first["metrics"]["motion"] <= 1.0
    assert first["metrics"]["words_per_second"] > 0


def test_missing_review_file_holds_and_exits_two(cleared):
    episode, beat_ids, review_path = cleared
    review_path.unlink()
    completed = run_cli(episode)
    assert completed.returncode == 2, completed.stderr
    assert "review_missing" in codes(load_report(episode))


def test_default_review_location_is_honoured(cleared):
    episode, beat_ids, review_path = cleared
    shutil.move(review_path, episode / "qa" / "cut-review-review.json")
    completed = run_cli(episode)
    assert completed.returncode == 0, completed.stderr
    assert load_report(episode)["review"]["status"] == "accepted"


def test_malformed_review_json_holds(cleared):
    episode, beat_ids, review_path = cleared
    review_path.write_text('{"schema": 1, "beats": [', encoding="utf-8")
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "review_malformed" in codes(load_report(episode))


def test_partial_review_missing_a_beat_holds(cleared):
    episode, beat_ids, review_path = cleared
    write_json(review_path, build_review(episode, beat_ids, drop=("beat-02",)))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    report = load_report(episode)
    assert "review_partial" in codes(report)
    assert report["editorial"]["status"] == "hold"


def test_review_bound_to_other_video_bytes_holds(cleared):
    episode, beat_ids, review_path = cleared
    payload = build_review(episode, beat_ids)
    payload["video_sha256"] = "0" * 64
    write_json(review_path, payload)
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "review_stale_video" in codes(load_report(episode))


def test_review_bound_to_other_inputs_holds(cleared):
    episode, beat_ids, review_path = cleared
    payload = build_review(episode, beat_ids)
    payload["inputs_sha256"] = "f" * 64
    write_json(review_path, payload)
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "review_stale_inputs" in codes(load_report(episode))


def test_reviewer_hold_verdict_holds(cleared):
    episode, beat_ids, review_path = cleared
    write_json(review_path, build_review(episode, beat_ids, verdict="hold"))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "reviewer_hold" in codes(load_report(episode))


def test_replaced_video_after_qa_holds(tmp_path, cleared):
    episode, beat_ids, review_path = cleared
    make_clip(episode / "artifacts" / "final.mp4", seconds=2.4, lufs=-13.0)
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    found = codes(load_report(episode))
    assert "video_changed_since_qa" in found
    assert "review_stale_video" in found


def test_failed_required_qa_check_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    build_qa(episode, statuses={"loudness": "fail"})
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "qa_check_failed" in codes(load_report(episode))


def test_collision_skip_with_verified_compose_evidence_is_accepted(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    build_qa(episode, skipped=("text_collisions",))
    write_json(episode / "qa" / "collision-gate.json", {
        "gate": "collision", "status": "PASS", "samples": 120,
        "max_text_fragments": 26, "failures": [],
    })
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 0, completed.stderr
    assert load_report(episode)["technical"]["status"] == "pass"


def test_collision_skip_without_evidence_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    build_qa(episode, skipped=("text_collisions",))
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "qa_check_skipped_unverified" in codes(load_report(episode))


def test_failed_fact_holds_but_stays_editorial(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    write_json(episode / "factcheck.json", {
        "pass": False,
        "claims": [{"id": "claim-01", "text": "a claim", "verdict": "unsupported"}],
        "sources": [],
    })
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    report = load_report(episode)
    assert "factcheck_failed" in codes(report)
    assert report["technical"]["status"] == "pass"
    assert report["editorial"]["status"] == "hold"


def test_misaligned_timings_hold(tmp_path, base_clip):
    def mutate(timings):
        timings["scenes"][1]["start_frame"] = 25

    episode, beat_ids = write_episode(tmp_path, base_clip, timings_mutate=mutate)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "timing_misaligned" in codes(load_report(episode))


def test_scene_without_script_beat_holds(tmp_path, base_clip):
    def mutate(scenes):
        scenes["scenes"].append({
            "id": "beat-04",
            "component": "KineticText",
            "narration": "scenes/beat-04.txt",
            "props": {"lines": ["stray"]},
        })

    episode, beat_ids = write_episode(tmp_path, base_clip, scenes_mutate=mutate)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "scene_beat_mismatch" in codes(load_report(episode))


def test_missing_factcheck_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    (episode / "factcheck.json").unlink()
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "missing_input" in codes(load_report(episode))


def test_missing_narration_audio_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip, narration_files=True)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "missing_narration_audio" in codes(load_report(episode))


def test_wrong_aspect_holds(tmp_path):
    clip = make_clip(tmp_path / "landscape.mp4", width=480, height=270)
    episode, beat_ids = write_episode(tmp_path, clip)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "wrong_aspect" in codes(load_report(episode))


def test_wrong_declared_size_holds(tmp_path):
    clip = make_clip(tmp_path / "small-portrait.mp4", width=540, height=960)
    episode, beat_ids = write_episode(tmp_path, clip, spec=(1080, 1920))
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "wrong_aspect" in codes(load_report(episode))


def test_wrong_fps_holds(tmp_path, base_clip):
    clip = make_clip(tmp_path / "fps24.mp4", fps=24)
    episode, beat_ids = write_episode(tmp_path, clip, fps=30)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "wrong_fps" in codes(load_report(episode))


def test_missing_audio_holds(tmp_path, base_clip):
    clip = make_clip(tmp_path / "silent.mp4", audio=False)
    episode, beat_ids = write_episode(tmp_path, clip)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "missing_audio" in codes(load_report(episode))


def test_blank_opening_holds(tmp_path):
    clip = make_clip(tmp_path / "black-lead.mp4", lead_black=0.5)
    episode, beat_ids = write_episode(tmp_path, clip)
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "blank_opening" in codes(load_report(episode))


def test_qa_measurement_mismatch_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    build_qa(episode, measured={"fps": 24.0, "width": 720})
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "qa_measurement_mismatch" in codes(load_report(episode))


def test_unsupported_aspect_value_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip, aspect="4:3")
    review_path = episode / "qa" / "review.json"
    write_json(review_path, build_review(episode, beat_ids))
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "unsupported_aspect" in codes(load_report(episode))


def test_empty_episode_dir_holds_with_missing_evidence(tmp_path):
    episode = tmp_path / "empty"
    episode.mkdir()
    completed = run_cli(episode)
    assert completed.returncode == 2
    report = load_report(episode)
    assert report["verdict"] == "hold"
    assert "missing_input" in codes(report)


def test_invalid_json_input_holds(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    (episode / "build" / "timings.json").write_text("{not json", encoding="utf-8")
    review_path = episode / "qa" / "review.json"
    review_path.write_text("{}", encoding="utf-8")
    completed = run_cli(episode, review_path)
    assert completed.returncode == 2
    assert "malformed_input" in codes(load_report(episode))


def test_muted_sheet_masks_caption_band(cleared):
    episode, beat_ids, review_path = cleared
    completed = run_cli(episode, review_path)
    assert completed.returncode == 0, completed.stderr
    report = load_report(episode)
    full = episode / report["sheets"]["full"]["path"]
    muted = episode / report["sheets"]["muted"]["path"]
    assert png_size(full) == png_size(muted)
    assert full.read_bytes() != muted.read_bytes()
    region = report["caption_region"]
    assert 0.0 < region["y0"] < region["y1"] <= 1.0
    assert 0.05 <= region["y1"] - region["y0"] <= 0.4


def test_unknown_argument_is_tool_failure(tmp_path, base_clip):
    episode, beat_ids = write_episode(tmp_path, base_clip)
    completed = subprocess.run(
        [sys.executable, "-m", "contentfactory.cut_review", str(episode), "--nonsense"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert completed.returncode == 1
    assert not (episode / "qa" / "cut-review.json").exists()


def test_missing_episode_dir_is_tool_failure(tmp_path):
    completed = run_cli(tmp_path / "absent")
    assert completed.returncode == 1


def test_missing_ffmpeg_is_tool_failure(cleared):
    episode, beat_ids, review_path = cleared
    completed = run_cli(episode, review_path, extra_env={"PATH": "/usr/bin:/bin"})
    assert completed.returncode == 1


def test_unwritable_qa_dir_is_tool_failure(cleared):
    episode, beat_ids, review_path = cleared
    qa_dir = episode / "qa"
    qa_dir.chmod(0o500)
    try:
        completed = run_cli(episode, review_path)
    finally:
        qa_dir.chmod(0o755)
    assert completed.returncode == 1
