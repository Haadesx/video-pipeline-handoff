"""Content-factory performance builder: chunk maths, pauses, speed, validation.

The builder turns each scene's narration into directed-TTS chunks. The output
must satisfy ``videofactory.audio.directed.load_performance`` exactly — that
module owns synthesis and rejects a malformed manifest before any audio exists.
"""

from __future__ import annotations

import json

import pytest

from contentfactory.performance import (
    PerformanceBuildError,
    build_performance,
    validate_performance,
)
from videofactory.audio.directed import PerformanceError, load_performance


def write_episode(tmp_path, narrations):
    episode = tmp_path / "episode"
    (episode / "scenes").mkdir(parents=True)
    document = {"schema": 1, "episode": "episode", "aspect": "16:9", "fps": 30, "scenes": []}
    for number, text in enumerate(narrations, start=1):
        scene_id = f"scene-{number:02d}"
        (episode / "scenes" / f"{scene_id}.txt").write_text(text, encoding="utf-8")
        document["scenes"].append(
            {
                "id": scene_id,
                "component": "KineticText",
                "narration": f"scenes/{scene_id}.txt",
                "props": {"lines": ["placeholder"]},
            }
        )
    (episode / "scenes.json").write_text(json.dumps(document), encoding="utf-8")
    return episode, document


def test_one_chunk_per_sentence_with_hook_speed_and_pauses(tmp_path):
    episode, document = write_episode(
        tmp_path,
        ["One sentence here. A second sentence follows. A third one ends it."],
    )

    built = build_performance(document, "af_heart", episode_dir=episode)

    assert set(built) == {"schema", "voice", "sample_rate", "scenes"}
    assert built["schema"] == 1
    assert built["voice"] == "af_heart"
    assert built["sample_rate"] == 48000

    chunks = built["scenes"][0]["chunks"]
    assert [chunk["text"] for chunk in chunks] == [
        "One sentence here.",
        "A second sentence follows.",
        "A third one ends it.",
    ]
    # the hook scene speaks marginally faster; every later scene is neutral
    assert [chunk["speed"] for chunk in chunks] == [1.04, 1.04, 1.04]
    # no leading silence: the scene WAV starts on the frame grid
    assert [chunk["pause_before_ms"] for chunk in chunks] == [0, 120, 120]
    # every chunk here ends a sentence
    assert [chunk["pause_after_ms"] for chunk in chunks] == [260, 260, 260]


def test_hook_speed_applies_only_to_the_first_scene(tmp_path):
    episode, document = write_episode(
        tmp_path,
        ["The first scene opens. It has two sentences.", "The second scene answers. It also has two."],
    )

    built = build_performance(document, "af_heart", episode_dir=episode)

    assert built["scenes"][0]["chunks"][0]["speed"] == pytest.approx(1.04)
    assert all(
        chunk["speed"] == pytest.approx(1.0) for chunk in built["scenes"][1]["chunks"]
    )
    assert built["scenes"][1]["chunks"][0]["pause_before_ms"] == 0


def test_short_sentences_merge_and_long_sentences_split_inside_the_contract(tmp_path):
    long_sentence = " ".join(f"word{index}" for index in range(55)) + "."
    episode, document = write_episode(tmp_path, [f"Short. {long_sentence}"])

    built = build_performance(document, "af_heart", episode_dir=episode)
    chunks = built["scenes"][0]["chunks"]

    # 1 short + 55 long words: the lone "Short." merges instead of becoming a 1-word chunk
    assert sum(len(chunk["text"].split()) for chunk in chunks) == 56
    assert all(3 <= len(chunk["text"].split()) <= 40 for chunk in chunks)
    assert len(chunks) == 2  # ceil(56 / 40)
    # the interior seam is a mid-sentence break, the tail closes the sentence
    assert chunks[0]["pause_after_ms"] == 80
    assert chunks[-1]["pause_after_ms"] == 260
    assert chunks[-1]["text"].endswith(".")
    assert chunks[1]["pause_before_ms"] == 120


def test_writes_performance_json_that_directed_accepts(tmp_path):
    episode, document = write_episode(
        tmp_path,
        ["Three rules change the outcome. A budget stops the loop."],
    )

    built = build_performance(document, "af_heart", episode_dir=episode)
    path = episode / "performance.json"

    assert path.is_file()
    assert json.loads(path.read_text(encoding="utf-8")) == built

    spec = load_performance(path)
    assert spec.voice == "af_heart"
    assert spec.sample_rate == 48000
    assert [scene.scene_id for scene in spec.scenes] == ["scene-01"]
    assert len(spec.scenes[0].chunks) == 2
    assert spec.scenes[0].chunks[0].text == "Three rules change the outcome."


def test_accepts_a_scenes_json_path(tmp_path):
    episode, _document = write_episode(
        tmp_path,
        ["A path works as well. It resolves narration beside the file."],
    )

    built = build_performance(episode / "scenes.json", "af_heart")

    assert built["scenes"][0]["chunks"][0]["text"] == "A path works as well."
    assert (episode / "performance.json").is_file()


def test_validate_rejects_speed_pause_and_word_count_violations():
    document = {
        "schema": 1,
        "voice": "af_heart",
        "sample_rate": 48000,
        "scenes": [
            {
                "scene_id": "scene-01",
                "chunks": [
                    {"text": "one two three", "speed": 1.5, "pause_before_ms": 0, "pause_after_ms": 100},
                    {"text": "one two", "speed": 1.0, "pause_before_ms": 0, "pause_after_ms": 100},
                    {"text": "one two three", "speed": 1.0, "pause_before_ms": 0, "pause_after_ms": 1200},
                ],
            }
        ],
    }

    with pytest.raises(PerformanceBuildError) as error:
        validate_performance(document)
    message = str(error.value)
    assert "speed" in message.lower()
    assert "2 words" in message or "below" in message.lower()
    assert "pause" in message.lower()


def test_validate_rejects_missing_scenes_and_bad_sample_rate():
    with pytest.raises(PerformanceBuildError):
        validate_performance({"schema": 1, "voice": "", "sample_rate": 48000, "scenes": []})

    with pytest.raises(PerformanceBuildError):
        validate_performance(
            {
                "schema": 1,
                "voice": "af_heart",
                "sample_rate": 44100,
                "scenes": [{"scene_id": "s", "chunks": [{"text": "a b c", "speed": 1.0}]}],
            }
        )


def test_invalid_built_manifest_is_refused_by_directed(tmp_path):
    episode, document = write_episode(tmp_path, ["One sentence is enough here."])
    built = build_performance(document, "af_heart", episode_dir=episode)
    built["scenes"][0]["chunks"][0]["speed"] = 1.9
    path = episode / "broken.json"
    path.write_text(json.dumps(built), encoding="utf-8")

    with pytest.raises(PerformanceError):
        load_performance(path)


def test_missing_narration_file_fails_closed(tmp_path):
    episode, document = write_episode(tmp_path, ["This file will vanish."])
    (episode / "scenes" / "scene-01.txt").unlink()

    with pytest.raises(PerformanceBuildError) as error:
        build_performance(document, "af_heart", episode_dir=episode)
    assert "scene-01" in str(error.value)
