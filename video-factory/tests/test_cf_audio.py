"""Content-factory captions stage: whisper command, ASR fixture, captions doc.

The stage shells out to ``whisper-cli``; the unit test replaces only that seam
(``run_whisper``) with a fixture writer, then runs the *real* timeline and
caption reconciliation over a generated 48 kHz WAV. No TTS and no render run.
"""

from __future__ import annotations

import array
import json
import math
import os
import subprocess
import wave
from pathlib import Path

import pytest

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import captions as stage
from contentfactory.stages import narrate as narrate_stage
from videofactory.audio.directed import load_performance

SCRIPT = "Retries are not progress. Your budget can stop them."
WORDS = ["Retries", "are", "not", "progress.", "Your", "budget", "can", "stop", "them."]
SECONDS = 3.6


def write_sine(path: Path, seconds: float = SECONDS, rate: int = 48000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    samples = int(round(seconds * rate))
    buffer = array.array(
        "h", (int(9000 * math.sin(2 * math.pi * 220 * index / rate)) for index in range(samples))
    )
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(buffer.tobytes())
    return path


def make_asr(words: list[str], *, per_word_ms: int = 380) -> dict:
    tokens = []
    for index, word in enumerate(words):
        start = index * per_word_ms
        tokens.append(
            {
                "text": f" {word}",
                "offsets": {"from": start, "to": start + per_word_ms - 40},
            }
        )
    return {"systeminfo": "fixture", "transcription": tokens}


def make_episode(tmp_path: Path) -> tuple[Path, dict]:
    episode = tmp_path / "episode"
    (episode / "scenes").mkdir(parents=True)
    (episode / "artifacts").mkdir()
    (episode / "scenes" / "scene-01.txt").write_text(SCRIPT, encoding="utf-8")
    write_sine(episode / "artifacts" / "scene-01.wav")
    document = {
        "schema": 1,
        "episode": "episode",
        "aspect": "16:9",
        "fps": 30,
        "scenes": [
            {
                "id": "scene-01",
                "component": "KineticText",
                "narration": "scenes/scene-01.txt",
                "props": {"lines": ["placeholder"]},
            }
        ],
    }
    (episode / "scenes.json").write_text(json.dumps(document), encoding="utf-8")
    return episode, document


def context(episode: Path, **overrides) -> StageContext:
    values = {
        "episode_dir": episode,
        "slug": "episode",
        "channel": {"voice": "af_heart", "format": {"fps": 30}},
        "config": {"render": {"default": "hyperframes"}},
        "stage": "captions",
    }
    values.update(overrides)
    return StageContext(**values)


def test_whisper_command_is_exact(monkeypatch, tmp_path):
    monkeypatch.delenv("WHISPER_BIN", raising=False)
    command = stage.whisper_command(
        model=Path("/models/ggml-base.en.bin"),
        wav=tmp_path / "artifacts" / "scene-01.wav",
        out_prefix=tmp_path / "artifacts" / "asr" / "scene-01",
        prompt="Retries are not progress.",
    )

    assert command == [
        "whisper-cli",
        "-m",
        "/models/ggml-base.en.bin",
        "-f",
        str(tmp_path / "artifacts" / "scene-01.wav"),
        "-oj",
        "-of",
        str(tmp_path / "artifacts" / "asr" / "scene-01"),
        "-ml",
        "1",
        "--no-prints",
        "--prompt",
        "Retries are not progress.",
    ]


def test_model_resolution_prefers_the_repo_cache(monkeypatch, tmp_path):
    monkeypatch.delenv("WHISPER_MODEL", raising=False)
    monkeypatch.setattr(stage, "REPO_ROOT", tmp_path)
    cache_model = tmp_path / ".cache" / "whisper" / "ggml-base.en.bin"
    cache_model.parent.mkdir(parents=True)
    cache_model.write_bytes(b"model")

    assert stage.whisper_model() == cache_model

    monkeypatch.setenv("WHISPER_MODEL", "/explicit/model.bin")
    assert stage.whisper_model() == Path("/explicit/model.bin")


def test_captions_stage_runs_whisper_then_the_real_timeline(monkeypatch, tmp_path):
    episode, _document = make_episode(tmp_path)
    seen: list[list[str]] = []

    def fake_whisper(command, timeout=600):
        seen.append(list(command))
        prefix = Path(command[command.index("-of") + 1])
        prefix.parent.mkdir(parents=True, exist_ok=True)
        prefix.with_suffix(".json").write_text(json.dumps(make_asr(WORDS)), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(stage, "run_whisper", fake_whisper)
    monkeypatch.setattr(stage, "whisper_model", lambda: Path("/models/ggml-base.en.bin"))

    result = stage.run(context(episode))

    assert result.artifact == "build/captions.json"
    assert (episode / "build" / "timings.json").is_file()
    assert (episode / "build" / "captions.json").is_file()
    assert (episode / "artifacts" / "asr" / "scene-01.json").is_file()

    assert len(seen) == 1
    command = seen[0]
    assert command[command.index("--prompt") + 1] == SCRIPT
    assert command[command.index("-ml") + 1] == "1"

    captions = json.loads((episode / "build" / "captions.json").read_text(encoding="utf-8"))
    assert captions["fps"] == 30
    assert captions["scenes"][0]["coverage"] == pytest.approx(1.0)
    assert captions["scenes"][0]["diagnostics"]["unmatched_script"] == 0
    assert len(captions["scenes"][0]["cues"]) >= 1

    assert result.metrics["scenes"] == 1
    assert result.metrics["coverage"] == pytest.approx(1.0)
    assert result.metrics["text_coverage"] == pytest.approx(1.0)
    assert result.metrics["cues"] >= 1


def test_captions_stage_fails_on_whisper_error(monkeypatch, tmp_path):
    episode, _document = make_episode(tmp_path)
    monkeypatch.setattr(stage, "whisper_model", lambda: Path("/models/ggml-base.en.bin"))
    monkeypatch.setattr(
        stage,
        "run_whisper",
        lambda command, timeout=600: subprocess.CompletedProcess(command, 1, "", "model load failed"),
    )

    with pytest.raises(StageError) as error:
        stage.run(context(episode))
    assert "whisper" in str(error.value).lower()
    assert "model load failed" in str(error.value)


def test_captions_stage_requires_narration_audio(monkeypatch, tmp_path):
    episode, _document = make_episode(tmp_path)
    (episode / "artifacts" / "scene-01.wav").unlink()
    monkeypatch.setattr(stage, "whisper_model", lambda: Path("/models/ggml-base.en.bin"))

    with pytest.raises(StageError) as error:
        stage.run(context(episode))
    assert "narrate" in str(error.value).lower()


# --- narrate stage ---------------------------------------------------------


def make_narrate_episode(tmp_path: Path) -> Path:
    episode = tmp_path / "narrate-episode"
    (episode / "scenes").mkdir(parents=True)
    (episode / "scenes" / "scene-01.txt").write_text(SCRIPT, encoding="utf-8")
    document = {
        "schema": 1,
        "episode": "narrate-episode",
        "aspect": "16:9",
        "fps": 30,
        "scenes": [
            {
                "id": "scene-01",
                "component": "KineticText",
                "narration": "scenes/scene-01.txt",
                "props": {"lines": ["placeholder"]},
            }
        ],
    }
    (episode / "scenes.json").write_text(json.dumps(document), encoding="utf-8")
    return episode


def test_narrate_pins_the_engine_and_scrubs_pythonpath(monkeypatch, tmp_path):
    episode = make_narrate_episode(tmp_path)
    calls: list[dict] = []

    def fake_synthesize(performance, episode_dir, *, engine=None, cache_dir=None,
                        force=False, dry_run=False, only=None, engine_pin=None):
        calls.append(
            {
                "performance": Path(performance),
                "episode_dir": Path(episode_dir),
                "force": force,
                "pin": engine_pin,
                "python": os.environ.get("HYPERFRAMES_PYTHON"),
                "cache": os.environ.get("HYPERFRAMES_CACHE_DIR"),
                "pythonpath": os.environ.get("PYTHONPATH"),
            }
        )
        wav = Path(episode_dir) / "artifacts" / "scene-01.wav"
        write_sine(wav, 1.0)
        manifest = {
            "schema": 1,
            "scenes": [
                {
                    "scene_id": "scene-01",
                    "wav": "artifacts/scene-01.wav",
                    "samples": 48000,
                    "duration_s": 1.0,
                }
            ],
            "totals": {
                "scenes": 1,
                "chunks": 2,
                "total_seconds": 1.0,
                "speech_seconds": 1.0,
                "cache_hits": 0,
                "cache_misses": 2,
            },
        }
        build = Path(episode_dir) / "build"
        build.mkdir(parents=True, exist_ok=True)
        (build / "directed-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    monkeypatch.setattr(narrate_stage.directed, "synthesize", fake_synthesize)
    monkeypatch.setenv("PYTHONPATH", "/poisoned/site-packages")
    monkeypatch.delenv("HYPERFRAMES_PYTHON", raising=False)
    monkeypatch.delenv("HYPERFRAMES_CACHE_DIR", raising=False)

    result = narrate_stage.run(
        StageContext(
            episode_dir=episode,
            slug="narrate-episode",
            channel={"voice": "af_heart", "format": {"fps": 30}},
            config={"render": {"default": "hyperframes"}},
            stage="narrate",
            force=True,
        )
    )

    assert result.artifact == "build/directed-manifest.json"
    assert result.outputs == ("artifacts/scene-01.wav",)
    assert result.metrics["scenes"] == 1
    assert result.metrics["chunks"] == 2
    assert result.metrics["audio_seconds"] == pytest.approx(1.0)

    assert len(calls) == 1
    call = calls[0]
    assert call["performance"] == episode / "performance.json"
    assert call["pin"] == "0.7.63"
    assert call["force"] is True
    assert call["pythonpath"] is None, "PYTHONPATH must not reach the TTS venv"
    assert call["python"].endswith("/.venvs/tts/bin/python")
    assert call["cache"].endswith("/.cache/hyperframes")

    spec = load_performance(episode / "performance.json")
    assert [chunk.text for chunk in spec.scenes[0].chunks][0] == "Retries are not progress."

    # the stage restores the caller's environment
    assert os.environ["PYTHONPATH"] == "/poisoned/site-packages"
    assert "HYPERFRAMES_PYTHON" not in os.environ
    assert "HYPERFRAMES_CACHE_DIR" not in os.environ


def test_narrate_fails_when_a_scene_wav_is_missing(monkeypatch, tmp_path):
    episode = make_narrate_episode(tmp_path)

    def fake_synthesize(performance, episode_dir, **_kwargs):
        manifest = {
            "schema": 1,
            "scenes": [{"scene_id": "scene-01", "wav": "artifacts/scene-01.wav"}],
            "totals": {"scenes": 1, "chunks": 2, "total_seconds": 1.0},
        }
        build = Path(episode_dir) / "build"
        build.mkdir(parents=True, exist_ok=True)
        (build / "directed-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    monkeypatch.setattr(narrate_stage.directed, "synthesize", fake_synthesize)

    with pytest.raises(StageError) as error:
        narrate_stage.run(
            StageContext(
                episode_dir=episode,
                slug="narrate-episode",
                channel={"voice": "af_heart", "format": {"fps": 30}},
                config={},
                stage="narrate",
            )
        )
    assert "scene-01.wav" in str(error.value)
