"""Directed TTS — per-chunk speed, exact inserted silence, content cache.

Every test injects a stub engine, so nothing here shells out to npx. The stub
writes a constant-amplitude block per chunk (optionally zero-padded), which
lets the assertions read the assembled WAV sample by sample.
"""

from __future__ import annotations

import array
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from videofactory.audio import directed as dr

RATE = 48000
REPO = Path(__file__).resolve().parents[1]


# --- helpers --------------------------------------------------------------


def write_wav(path, samples, rate: int = RATE) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    values = array.array("h", samples)
    if sys.byteorder == "big":
        values.byteswap()
    with wave.open(str(target), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(values.tobytes())
    return target


def read_samples(path) -> array.array:
    with wave.open(str(path), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() == RATE
        raw = handle.readframes(handle.getnframes())
    values = array.array("h")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    return values


class StubEngine:
    """Deterministic engine: one constant block per text, optional zero pad."""

    def __init__(
        self,
        *,
        ms_by_text: dict[str, float] | None = None,
        default_ms: float = 400.0,
        levels: dict[str, int] | None = None,
        pad_before_ms: float = 0.0,
        pad_after_ms: float = 0.0,
    ) -> None:
        self.ms_by_text = dict(ms_by_text or {})
        self.default_ms = default_ms
        self.levels = dict(levels or {})
        self.pad_before_ms = pad_before_ms
        self.pad_after_ms = pad_after_ms
        self.calls: list[dict] = []

    def __call__(self, text: str, *, voice: str, speed: float, output_path) -> None:
        self.calls.append(
            {"text": text, "voice": voice, "speed": speed, "output_path": str(output_path)}
        )
        milliseconds = self.ms_by_text.get(text, self.default_ms)
        level = self.levels.get(text, 4000)
        body = int(round(milliseconds * RATE / 1000.0))
        head = int(round(self.pad_before_ms * RATE / 1000.0))
        tail = int(round(self.pad_after_ms * RATE / 1000.0))
        write_wav(output_path, [0] * head + [level] * body + [0] * tail)


def chunk(text: str, speed: float = 1.0, before: int = 0, after: int = 0) -> dict:
    return {"text": text, "speed": speed, "pause_before_ms": before, "pause_after_ms": after}


def performance(scenes, *, voice: str = "af_heart", sample_rate: int = RATE) -> dict:
    return {"voice": voice, "sample_rate": sample_rate, "scenes": scenes}


def run(tmp_path, spec, engine=None, **kwargs):
    """Write a performance.json, then synthesise it with an injected engine."""
    episode = tmp_path / "episode"
    episode.mkdir(exist_ok=True)
    path = episode / "performance.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    cache = tmp_path / "cache"
    document = dr.synthesize(
        dr.load_performance(path),
        episode,
        engine=engine,
        cache_dir=cache,
        **kwargs,
    )
    return episode, cache, document


ALPHA = "Alpha beta gamma"
DELTA = "Delta epsilon zeta"
ETA = "Eta theta iota"


@pytest.fixture
def three_chunks():
    return performance(
        [
            {
                "scene_id": "scene-01",
                "chunks": [chunk(ALPHA, 0.95), chunk(DELTA, 1.05), chunk(ETA, 1.0)],
            }
        ]
    )


@pytest.fixture
def three_chunk_engine():
    return StubEngine(
        ms_by_text={ALPHA: 100.0, DELTA: 200.0, ETA: 300.0},
        levels={ALPHA: 1000, DELTA: 2000, ETA: 3000},
    )


# --- concatenation --------------------------------------------------------


def test_chunks_are_concatenated_in_order(tmp_path, three_chunks, three_chunk_engine):
    episode, _cache, document = run(tmp_path, three_chunks, three_chunk_engine)

    samples = read_samples(episode / "artifacts" / "scene-01.wav")
    assert list(samples) == [1000] * 4800 + [2000] * 9600 + [3000] * 14400
    assert [c["text"] for c in document["scenes"][0]["chunks"]] == [ALPHA, DELTA, ETA]
    assert [c["index"] for c in document["scenes"][0]["chunks"]] == [0, 1, 2]


def test_pauses_are_inserted_to_the_sample(tmp_path):
    spec = performance(
        [
            {
                "scene_id": "scene-01",
                "chunks": [
                    chunk(ALPHA, after=170),
                    chunk(DELTA),
                    chunk(ETA, before=250),
                ],
            }
        ]
    )
    engine = StubEngine(
        ms_by_text={ALPHA: 100.0, DELTA: 200.0, ETA: 300.0},
        levels={ALPHA: 1000, DELTA: 2000, ETA: 3000},
    )
    episode, _cache, _document = run(tmp_path, spec, engine)

    samples = read_samples(episode / "artifacts" / "scene-01.wav")
    # 100 ms speech + 170 ms pause + 200 ms speech + 250 ms pause + 300 ms speech
    assert len(samples) == 4800 + 8160 + 9600 + 12000 + 14400 == 48960
    assert samples[4799] == 1000 and samples[4800] == 0
    assert samples[12959] == 0 and samples[12960] == 2000
    assert samples[22559] == 2000 and samples[34560] == 3000
    assert samples[22560:34560] == array.array("h", [0] * 12000)


def test_leading_pause_before_first_chunk_is_honoured(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, before=40)]}])
    engine = StubEngine(ms_by_text={ALPHA: 100.0}, levels={ALPHA: 1000})
    episode, _cache, document = run(tmp_path, spec, engine)

    samples = read_samples(episode / "artifacts" / "scene-01.wav")
    assert len(samples) == 1920 + 4800
    assert samples[0:1920] == array.array("h", [0] * 1920)
    assert document["scenes"][0]["chunks"][0]["start_s"] == pytest.approx(0.040, abs=1e-6)


# --- engine contract ------------------------------------------------------


def test_speed_and_voice_are_passed_to_the_engine(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=0.94)]}])
    engine = StubEngine()
    episode, _cache, _doc = run(tmp_path, spec, engine)

    assert [call["voice"] for call in engine.calls] == ["af_heart"]
    assert [call["speed"] for call in engine.calls] == [0.94]


def test_build_command_matches_the_pinned_cli_contract():
    command = dr.build_command(
        "Retries need jitter.",
        voice="af_heart",
        speed=1.06,
        output_path=Path("/tmp/chunk.wav"),
        engine_pin="0.7.63",
    )
    assert command == [
        "npx",
        "--yes",
        "hyperframes@0.7.63",
        "tts",
        "Retries need jitter.",
        "--output",
        "/tmp/chunk.wav",
        "--voice",
        "af_heart",
        "--speed",
        "1.06",
        "--json",
    ]


def test_engine_environment_drops_pythonpath(monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/opt/hermes/python3.14/site-packages")
    monkeypatch.setenv("HYPERFRAMES_PYTHON", "/repo/.venvs/tts/bin/python")
    monkeypatch.setenv("HYPERFRAMES_CACHE_DIR", "/repo/.cache/hyperframes")

    env = dr.engine_env()

    assert "PYTHONPATH" not in env
    assert env["HYPERFRAMES_PYTHON"] == "/repo/.venvs/tts/bin/python"
    assert env["HYPERFRAMES_CACHE_DIR"] == "/repo/.cache/hyperframes"


# --- cache ----------------------------------------------------------------


def test_cache_hit_skips_the_engine_and_speed_change_misses(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=1.0)]}])
    episode = tmp_path / "episode"
    episode.mkdir()
    path = episode / "performance.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    cache = tmp_path / "cache"
    engine = StubEngine()

    first = dr.synthesize(dr.load_performance(path), episode, engine=engine, cache_dir=cache)
    assert len(engine.calls) == 1
    assert first["scenes"][0]["chunks"][0]["cache_hit"] is False
    assert first["totals"]["cache_misses"] == 1

    second = dr.synthesize(dr.load_performance(path), episode, engine=engine, cache_dir=cache)
    assert len(engine.calls) == 1, "a cache hit must not invoke the engine"
    assert second["scenes"][0]["chunks"][0]["cache_hit"] is True
    assert second["totals"]["cache_hits"] == 1

    sped_up = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=1.05)]}])
    path.write_text(json.dumps(sped_up), encoding="utf-8")
    third = dr.synthesize(dr.load_performance(path), episode, engine=engine, cache_dir=cache)
    assert len(engine.calls) == 2
    assert third["scenes"][0]["chunks"][0]["cache_hit"] is False
    assert len(list(cache.glob("*.wav"))) == 2


def test_cache_key_is_order_independent_and_changes_with_voice():
    base = dr.cache_key(voice="af_heart", speed=1.06, text=ALPHA, engine_pin="0.7.63")
    assert base == dr.cache_key(voice="af_heart", speed=1.06, text=ALPHA, engine_pin="0.7.63")
    assert base != dr.cache_key(voice="am_michael", speed=1.06, text=ALPHA, engine_pin="0.7.63")
    assert base != dr.cache_key(voice="af_heart", speed=1.06, text=ALPHA, engine_pin="0.7.64")
    assert len(base) == 64


def test_force_resynthesises(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}])
    episode = tmp_path / "episode"
    episode.mkdir()
    path = episode / "performance.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    cache = tmp_path / "cache"
    engine = StubEngine()

    dr.synthesize(dr.load_performance(path), episode, engine=engine, cache_dir=cache)
    forced = dr.synthesize(
        dr.load_performance(path), episode, engine=engine, cache_dir=cache, force=True
    )

    assert len(engine.calls) == 2
    assert forced["scenes"][0]["chunks"][0]["cache_hit"] is False


# --- manifest arithmetic --------------------------------------------------


def test_manifest_arithmetic_matches_the_wav(tmp_path):
    spec = performance(
        [
            {
                "scene_id": "scene-01",
                "chunks": [
                    chunk(ALPHA, speed=0.98, before=30, after=170),
                    chunk(DELTA, speed=1.02, after=90),
                    chunk(ETA, speed=1.0, before=40),
                ],
            },
            {"scene_id": "scene-02", "chunks": [chunk(ETA, speed=1.1, after=250)]},
        ]
    )
    engine = StubEngine(
        ms_by_text={ALPHA: 100.0, DELTA: 200.0, ETA: 300.0},
        levels={ALPHA: 1000, DELTA: 2000, ETA: 3000},
    )
    episode, _cache, document = run(tmp_path, spec, engine)

    for scene in document["scenes"]:
        wav = episode / scene["wav"]
        samples = read_samples(wav)
        assert scene["samples"] == len(samples)
        assert scene["duration_s"] == pytest.approx(len(samples) / RATE, abs=1e-6)
        assert len(samples) * 1000 / RATE == pytest.approx(scene["duration_s"] * 1000, abs=1.0)

        previous_end = 0.0
        for record in scene["chunks"]:
            assert record["start_s"] == pytest.approx(
                previous_end + record["pause_before_ms"] / 1000.0, abs=1e-6
            )
            assert record["end_s"] - record["start_s"] == pytest.approx(
                record["audio_seconds"], abs=1e-6
            )
            assert record["audio_seconds"] * RATE == pytest.approx(
                round(record["audio_seconds"] * RATE), abs=1e-6
            )
            previous_end = record["end_s"] + record["pause_after_ms"] / 1000.0

        # the final chunk's trailing pause lands exactly on the file duration
        assert (previous_end - scene["duration_s"]) * 1000 == pytest.approx(0.0, abs=1.0)


def test_scene_totals_sum_the_chunks(tmp_path, three_chunks, three_chunk_engine):
    _episode, _cache, document = run(tmp_path, three_chunks, three_chunk_engine)
    scene = document["scenes"][0]

    assert scene["speech_seconds"] == pytest.approx(sum(c["audio_seconds"] for c in scene["chunks"]))
    assert scene["silence_seconds"] == pytest.approx(0.0)
    assert document["totals"]["chunks"] == 3
    assert document["totals"]["scenes"] == 1
    assert document["timeline_scenes"][0]["scene_id"] == "scene-01"
    assert document["timeline_scenes"][0]["wav_path"] == str(
        _episode / "artifacts" / "scene-01.wav"
    )


def test_manifest_feeds_the_existing_timeline(tmp_path, three_chunks, three_chunk_engine):
    """timeline_scenes is a drop-in scene list for build_timeline."""
    from videofactory.audio.timeline import build_timeline

    episode, _cache, document = run(tmp_path, three_chunks, three_chunk_engine)
    timings = build_timeline(document["timeline_scenes"], tmp_path / "build")

    assert [scene["scene_id"] for scene in timings["scenes"]] == ["scene-01"]
    assert timings["scenes"][0]["audio_samples"] == document["scenes"][0]["samples"]
    assert timings["scenes"][0]["script"] == " ".join([ALPHA, DELTA, ETA])
    assert timings["total_frames"] == 18, "28,800 samples / 1,600 per frame = 18"
    assert (episode / "artifacts" / "scene-01.wav").is_file()


def test_engine_registry_dispatch(tmp_path):
    engine = StubEngine()
    dr.register_engine("stub-test", engine)
    try:
        spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}])
        _episode, _cache, document = run(tmp_path, spec, engine="stub-test")
    finally:
        dr.ENGINES.pop("stub-test", None)

    assert len(engine.calls) == 1
    assert document["engine"] == "stub-test"


# --- validation -----------------------------------------------------------


@pytest.mark.parametrize("speed", [1.5, 1.21, 0.79, 0.5])
def test_speed_outside_range_is_rejected(tmp_path, speed):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=speed)]}])
    path = tmp_path / "performance.json"
    path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(dr.PerformanceError) as caught:
        dr.load_performance(path)

    message = str(caught.value)
    assert "scene-01" in message and "chunk 0" in message
    assert "0.80" in message and "1.20" in message


def test_pause_outside_range_is_rejected(tmp_path):
    for field in ("pause_before_ms", "pause_after_ms"):
        payload = chunk(ALPHA)
        payload[field] = 901
        path = tmp_path / f"{field}.json"
        path.write_text(json.dumps(performance([{"scene_id": "scene-01", "chunks": [payload]}])))
        with pytest.raises(dr.PerformanceError) as caught:
            dr.load_performance(path)
        assert "901" in str(caught.value)


def test_41_word_chunk_is_rejected(tmp_path):
    long_text = " ".join(f"word{index}" for index in range(41))
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(long_text)]}])
    path = tmp_path / "performance.json"
    path.write_text(json.dumps(spec), encoding="utf-8")

    with pytest.raises(dr.PerformanceError) as caught:
        dr.load_performance(path)

    assert "41 words" in str(caught.value)
    assert "40" in str(caught.value)


def test_word_counts_outside_preferred_range_warn(tmp_path):
    short = " ".join(f"w{i}" for i in range(5))
    long = " ".join(f"w{i}" for i in range(30))
    spec = performance(
        [
            {
                "scene_id": "scene-01",
                "chunks": [chunk(short), chunk(long), chunk(" ".join(f"o{i}" for i in range(10)))],
            }
        ]
    )
    loaded = dr.load_performance(_write_spec(tmp_path, spec))

    joined = " | ".join(loaded.warnings)
    assert "chunk 0" in joined and "5 words" in joined
    assert "chunk 1" in joined and "30 words" in joined
    assert "chunk 2" not in joined


def test_short_punch_chunk_is_warned_not_rejected(tmp_path):
    """Two-word beats are legitimate direction; they warn, they do not block."""
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk("And again.", 0.95)]}])
    loaded = dr.load_performance(_write_spec(tmp_path, spec))

    assert len(loaded.scenes[0].chunks) == 1
    assert any("chunk 0" in warning and "2 words" in warning for warning in loaded.warnings)


def test_short_scene_and_duplicate_ids_are_rejected(tmp_path):
    duplicate = performance(
        [
            {"scene_id": "scene-01", "chunks": [chunk(ALPHA)]},
            {"scene_id": "scene-01", "chunks": [chunk(DELTA)]},
        ]
    )
    with pytest.raises(dr.PerformanceError):
        dr.load_performance(_write_spec(tmp_path, duplicate))

    empty = performance([{"scene_id": "scene-01", "chunks": []}])
    with pytest.raises(dr.PerformanceError):
        dr.load_performance(_write_spec(tmp_path, empty, name="empty.json"))


def test_sample_rate_must_be_48000(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}], sample_rate=44100)
    with pytest.raises(dr.PerformanceError) as caught:
        dr.load_performance(_write_spec(tmp_path, spec))
    assert "48000" in str(caught.value)


# --- trimming -------------------------------------------------------------


def test_trimming_removes_synthetic_120ms_pads_and_records_them(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}])
    engine = StubEngine(ms_by_text={ALPHA: 500.0}, levels={ALPHA: 1000},
                        pad_before_ms=120.0, pad_after_ms=120.0)
    episode, _cache, document = run(tmp_path, spec, engine)

    record = document["scenes"][0]["chunks"][0]
    assert record["trimmed_leading_ms"] == pytest.approx(120.0, abs=1e-3)
    assert record["trimmed_trailing_ms"] == pytest.approx(120.0, abs=1e-3)
    assert record["audio_seconds"] == pytest.approx(0.5, abs=1e-6)

    samples = read_samples(episode / "artifacts" / "scene-01.wav")
    assert len(samples) == 24000
    assert samples[0] == 1000 and samples[-1] == 1000


# --- dry run / selection --------------------------------------------------


def test_dry_run_writes_nothing_and_prints_exact_commands(tmp_path):
    spec = performance(
        [{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=1.06), chunk(DELTA)]}]
    )
    engine = StubEngine()
    episode, cache, plan = run(tmp_path, spec, engine, dry_run=True)

    assert engine.calls == []
    assert plan["dry_run"] is True
    assert len(plan["commands"]) == 2
    assert plan["commands"][0].startswith("npx --yes hyperframes@")
    assert "tts" in plan["commands"][0]
    assert "--speed 1.06" in plan["commands"][0]
    assert "--voice af_heart" in plan["commands"][0]
    assert plan["scenes"][0]["chunks"][0]["cache_hit"] is False

    assert not (episode / "artifacts").exists()
    assert not (episode / "build").exists()
    assert not cache.exists()


def test_only_limits_work_to_one_scene(tmp_path):
    spec = performance(
        [
            {"scene_id": "scene-01", "chunks": [chunk(ALPHA)]},
            {"scene_id": "scene-02", "chunks": [chunk(DELTA)]},
        ]
    )
    engine = StubEngine()
    episode, _cache, document = run(tmp_path, spec, engine, only="scene-02")

    assert [call["text"] for call in engine.calls] == [DELTA]
    assert [scene["scene_id"] for scene in document["scenes"]] == ["scene-02"]
    assert (episode / "artifacts" / "scene-02.wav").is_file()
    assert not (episode / "artifacts" / "scene-01.wav").exists()


def test_unknown_only_scene_is_rejected(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}])
    with pytest.raises(dr.DirectedError) as caught:
        run(tmp_path, spec, StubEngine(), only="scene-99")
    assert "scene-99" in str(caught.value)


# --- artifact safety ------------------------------------------------------


def test_existing_unmanaged_artifact_is_not_clobbered_without_force(tmp_path):
    episode = tmp_path / "episode"
    (episode / "artifacts").mkdir(parents=True)
    legacy = episode / "artifacts" / "scene-01.wav"
    write_wav(legacy, [7] * 100)
    (episode / "performance.json").write_text(
        json.dumps(performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA)]}])),
        encoding="utf-8",
    )

    with pytest.raises(dr.SynthesisError) as caught:
        dr.synthesize(
            dr.load_performance(episode / "performance.json"),
            episode,
            engine=StubEngine(),
            cache_dir=tmp_path / "cache",
        )
    assert "--force" in str(caught.value)
    assert read_samples(legacy)[:4] == array.array("h", [7, 7, 7, 7])

    dr.synthesize(
        dr.load_performance(episode / "performance.json"),
        episode,
        engine=StubEngine(),
        cache_dir=tmp_path / "cache",
        force=True,
    )
    assert read_samples(legacy)[0] == 4000


# --- CLI ------------------------------------------------------------------


def test_cli_help():
    completed = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "tts_directed.py"), "--help"],
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
    )
    assert completed.returncode == 0, completed.stderr
    assert "performance.json" in completed.stdout
    assert "--dry-run" in completed.stdout


def test_cli_dry_run(tmp_path):
    spec = performance([{"scene_id": "scene-01", "chunks": [chunk(ALPHA, speed=1.06)]}])
    episode = tmp_path / "episode"
    episode.mkdir()
    (episode / "performance.json").write_text(json.dumps(spec), encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts" / "tts_directed.py"),
            str(episode),
            "--dry-run",
        ],
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
    )

    assert completed.returncode == 0, completed.stderr
    assert "DRY RUN" in completed.stdout
    assert "npx --yes hyperframes@" in completed.stdout
    assert "--speed 1.06" in completed.stdout
    assert not (episode / "artifacts").exists()
    assert not (episode / "build").exists()


# --- fixture plumbing ----------------------------------------------------


def _write_spec(tmp_path, spec, *, name: str = "performance.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path
