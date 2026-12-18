"""Write-side tests for the content-factory strategy, script and storyboard stages.

Every test uses a FakeLLM returning canned JSON: no network, no provider key.
The storyboard happy path validates the produced scenes.json with the real
`videofactory.render.spec.load_scene_spec`, but renders nothing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from contentfactory.contracts import StageContext, StageError
from contentfactory.stages import script as script_stage
from contentfactory.stages import storyboard as storyboard_stage
from contentfactory.stages import strategy as strategy_stage

CHANNEL = yaml.safe_load(
    (REPO_ROOT / "config" / "channels" / "tech-explainers.yaml").read_text(encoding="utf-8")
)


class FakeLLM:
    """Replays canned JSON responses in order and records every call."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def json(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise AssertionError(f"FakeLLM ran out of responses (stage={kwargs.get('stage')!r})")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def text(self, **kwargs):  # pragma: no cover - the stages never call text()
        raise AssertionError("text() is not used by these stages")


def make_ctx(tmp_path, llm, slug="pilot-episode", stage="strategy", channel=None):
    episode_dir = tmp_path / "episodes" / slug
    episode_dir.mkdir(parents=True, exist_ok=True)
    return StageContext(
        episode_dir=episode_dir,
        slug=slug,
        channel=channel or CHANNEL,
        config={},
        stage=stage,
        llm=llm,
    )


def strategy_doc(**overrides):
    doc = {
        "topic": "Why your phone battery lies about 1%",
        "angle": "the last percent is a reserve, not a measurement",
        "tension": "That 1% looks like a warning, but it is the phone spending your time to protect its own hardware.",
        "why": "Everyone has watched a phone die at 3% and blamed themselves.",
        "renderer": "hyperframes",
    }
    doc.update(overrides)
    return doc


def write_strategy(ctx, renderer="hyperframes"):
    ctx.write_json(
        "strategy.json",
        {
            "schema": 1,
            "topic": "Why your phone battery lies about 1%",
            "angle": "the last percent is a reserve",
            "tension": "It looks like a warning, but it is a hardware-protection budget.",
            "why": "Everyone has been burned by a 1% phone.",
            "renderer": renderer,
            "topic_key": "why your phone battery lies about 1",
        },
    )


def write_script(ctx, beats, claims=None, **extra):
    document = {
        "schema": 1,
        "title": "The 1% lie",
        "hook": "Your phone's last percent is not a measurement.",
        "beats": beats,
        "claims": claims or [],
        "total_words": sum(len(beat["narration"].split()) for beat in beats),
    }
    document.update(extra)
    ctx.write_json("script.json", document)


def beat(narration, beat_id="beat-01"):
    return {
        "id": beat_id,
        "narration": narration,
        "on_screen": "1%",
        "visual": "terminal",
        "seconds_estimate": 7.0,
    }


# --- strategy -------------------------------------------------------------


def test_strategy_writes_a_validated_strategy(tmp_path):
    llm = FakeLLM([strategy_doc()])
    ctx = make_ctx(tmp_path, llm)

    result = strategy_stage.run(ctx)

    assert result.artifact == "strategy.json"
    assert result.cost_usd == 0.0
    document = json.loads((ctx.episode_dir / "strategy.json").read_text(encoding="utf-8"))
    assert document["topic"] == "Why your phone battery lies about 1%"
    assert document["topic_key"] == "why your phone battery lies about 1"
    assert document["renderer"] == "hyperframes"

    call = llm.calls[0]
    assert call["stage"] == "strategy"
    assert "curious people" in call["system"]
    assert "hyperframes" in call["system"]


def test_strategy_includes_measured_trend_evidence(tmp_path):
    llm = FakeLLM([strategy_doc()])
    ctx = make_ctx(tmp_path, llm)
    ctx.write_json(
        "trend.json",
        {
            "channels_checked": 4,
            "outliers": [
                {
                    "title": "Phone dies at 3% — here is why",
                    "views": 910000,
                    "multiple": 4.2,
                    "url": "https://example.test/short/abc",
                }
            ],
        },
    )

    strategy_stage.run(ctx)

    system = llm.calls[0]["system"]
    assert "channels_checked: 4" in system
    assert "Phone dies at 3%" in system
    assert "910000" in system


def test_strategy_refuses_a_duplicate_past_topic(tmp_path):
    older = tmp_path / "episodes" / "older"
    older.mkdir(parents=True)
    (older / "episode.json").write_text(
        json.dumps({"slug": "older", "topic": "Why your phone battery lies about 1%"}),
        encoding="utf-8",
    )
    llm = FakeLLM([strategy_doc(topic="why your PHONE battery lies about 1")])
    ctx = make_ctx(tmp_path, llm)

    with pytest.raises(StageError) as exc:
        strategy_stage.run(ctx)

    message = str(exc.value)
    assert "duplicate" in message.lower()
    assert "older" in message
    assert not (ctx.episode_dir / "strategy.json").exists()


def test_strategy_keeps_a_pinned_episode_topic(tmp_path):
    llm = FakeLLM(
        [
            strategy_doc(
                topic="a completely different topic the model invented",
                angle="still generated",
            )
        ]
    )
    ctx = make_ctx(tmp_path, llm)
    (ctx.episode_dir / "episode.json").write_text(
        json.dumps({"slug": "pilot-episode", "topic": "The real cost of auto-playing video"}),
        encoding="utf-8",
    )

    strategy_stage.run(ctx)

    document = json.loads((ctx.episode_dir / "strategy.json").read_text(encoding="utf-8"))
    assert document["topic"] == "The real cost of auto-playing video"
    assert document["topic_key"] == "the real cost of auto playing video"
    assert document["angle"] == "still generated"
    prompt = llm.calls[0]["system"] + llm.calls[0]["prompt"]
    assert "The real cost of auto-playing video" in prompt


def test_strategy_keeps_a_pinned_episode_renderer(tmp_path):
    llm = FakeLLM([strategy_doc(renderer="hyperframes")])
    ctx = make_ctx(tmp_path, llm)
    (ctx.episode_dir / "episode.json").write_text(
        json.dumps(
            {
                "slug": "pilot-episode",
                "topic": "How one IP address can be in 1900 places at once",
                "renderer": "ffmpeg",
            }
        ),
        encoding="utf-8",
    )

    strategy_stage.run(ctx)

    document = json.loads((ctx.episode_dir / "strategy.json").read_text(encoding="utf-8"))
    assert document["renderer"] == "ffmpeg", "the episode's renderer is pinned; the model must not switch it"


# --- script ---------------------------------------------------------------


def test_script_rejects_a_word_count_outside_the_channel_window(tmp_path):
    llm = FakeLLM(
        [
            {
                "title": "Too short",
                "hook": "One sentence.",
                "beats": [beat("Too few words here.", f"beat-0{i}") for i in range(1, 5)],
                "claims": [],
            }
        ]
    )
    ctx = make_ctx(tmp_path, llm, stage="script")
    write_strategy(ctx)

    with pytest.raises(StageError) as exc:
        script_stage.run(ctx)

    message = str(exc.value)
    assert "words" in message
    assert "16" in message
    assert "86" in message and "157" in message
    assert not (ctx.episode_dir / "script.json").exists()


def test_script_happy_path_writes_beats_and_claims(tmp_path):
    beats = [
        beat(" ".join(["battery"] * 19) + ".", f"beat-0{i}") for i in range(1, 6)
    ]
    llm = FakeLLM(
        [
            {
                "title": "The 1% lie",
                "hook": "Your phone's last percent is not a measurement.",
                "beats": beats,
                "claims": [
                    {"text": "A phone can sit at 1% for 20 minutes.", "kind": "number"},
                    {"text": "The gauge estimates charge from voltage.", "kind": "mechanism"},
                ],
            }
        ]
    )
    ctx = make_ctx(tmp_path, llm, stage="script")
    write_strategy(ctx)

    result = script_stage.run(ctx)

    assert result.artifact == "script.json"
    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert documents_beats(document) == ["beat-01", "beat-02", "beat-03", "beat-04", "beat-05"]
    assert document["total_words"] == 95
    assert len(document["claims"]) == 2
    assert document["claims"][0]["id"] == "claim-01"
    assert all(set(claim) == {"id", "text", "kind"} for claim in document["claims"])
    assert result.metrics["words"] == 95


def documents_beats(document):
    return [item["id"] for item in document["beats"]]


def test_script_revision_changes_only_flagged_items(tmp_path):
    previous_beats = [
        beat(" ".join(["old"] * 20) + ".", f"beat-0{i}") for i in range(1, 6)
    ]
    write_script(
        make_ctx(tmp_path, FakeLLM([]), stage="script"),
        previous_beats,
        claims=[
            {"id": "claim-01", "text": "Retries cost 14 attempts.", "kind": "number"},
            {"id": "claim-02", "text": "Backoff doubles each try.", "kind": "mechanism"},
        ],
    )
    ctx = make_ctx(tmp_path, FakeLLM([]), stage="script")  # same dir
    write_strategy(ctx)

    revised_beats = [
        beat(" ".join(["new"] * 20) + ".", f"beat-0{i}") for i in range(1, 6)
    ]
    llm = FakeLLM(
        [
            {
                "title": "The 1% lie, corrected",
                "hook": "Your phone's last percent is not a measurement.",
                "beats": revised_beats,
                "claims": [
                    {"id": "claim-01", "text": "Retries cost 99 attempts.", "kind": "number"},
                    {"id": "claim-02", "text": "Backoff triples each try.", "kind": "mechanism"},
                ],
            }
        ]
    )
    ctx.llm = llm
    ctx.write_json(
        "factcheck.feedback.json",
        {
            "revision": 1,
            "claims": [{"id": "claim-02", "verdict": "contradicted", "note": "doubles, not triples"}],
            "lines": [{"id": "beat-01", "note": "lead must carry the corrected number"}],
        },
    )

    script_stage.run(ctx)

    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert document["revision"] == 2
    assert document["claims"][0]["text"] == "Retries cost 14 attempts."
    assert document["claims"][1]["text"] == "Backoff triples each try."
    assert document["beats"][0]["narration"].startswith("new")
    assert document["beats"][1]["narration"].startswith("old")


def test_script_revision_resolves_pipeline_flag_text(tmp_path):
    previous_beats = [
        beat(" ".join(["old"] * 20) + ".", f"beat-0{i}") for i in range(1, 6)
    ]
    ctx = make_ctx(tmp_path, FakeLLM([]), stage="script")
    write_script(
        ctx,
        previous_beats,
        claims=[
            {"id": "claim-01", "text": "Retries cost 14 attempts.", "kind": "number"},
            {"id": "claim-02", "text": "Backoff doubles each try.", "kind": "mechanism"},
        ],
    )
    write_strategy(ctx)
    ctx.write_json(
        "factcheck.feedback.json",
        {
            "round": 1,
            "pass": False,
            "flags": [{"claim": "Backoff doubles each try.", "issue": "unsupported"}],
        },
    )
    ctx.llm = FakeLLM(
        [
            {
                "title": "The 1% lie, corrected",
                "hook": "Your phone's last percent is not a measurement.",
                "beats": [
                    beat(" ".join(["fresh"] * 20) + ".", f"beat-0{i}") for i in range(1, 6)
                ],
                "claims": [
                    {"id": "claim-01", "text": "Retries cost 99 attempts.", "kind": "number"},
                    {"id": "claim-02", "text": "Backoff triples each try.", "kind": "mechanism"},
                ],
            }
        ]
    )

    script_stage.run(ctx)

    document = json.loads((ctx.episode_dir / "script.json").read_text(encoding="utf-8"))
    assert document["revision"] == 2
    assert document["claims"][0]["text"] == "Retries cost 14 attempts."
    assert document["claims"][1]["text"] == "Backoff triples each try."
    assert all(item["narration"].startswith("old") for item in document["beats"])


# --- storyboard -----------------------------------------------------------


TERMINAL_PROPS = {
    "title": "battery.log",
    "lines": [{"time": "09:00", "kind": "fail", "text": "gauge reads 1%"}],
    "counter": {"label": "minutes left", "to": 20},
}
METRIC_PROPS = {
    "title": "reported vs actual charge",
    "x_label": "minutes",
    "note": "illustrative data, not a measured run",
    "series": [
        {"name": "reported", "color_key": "danger", "points": [1, 1, 1, 1]},
        {"name": "actual", "color_key": "muted", "points": [4, 3, 2, 1]},
    ],
}
KINETIC_PROPS = {"lines": ["Not a measurement.", "A reserve."]}


def three_beat_script(ctx):
    write_script(
        ctx,
        [
            beat("The last percent is a reserve, not a reading.", "beat-01"),
            beat("The gauge estimates charge from voltage.", "beat-02"),
            beat("So the phone spends your time to protect itself.", "beat-03"),
        ],
    )


def test_storyboard_refuses_an_unsupported_component(tmp_path):
    llm = FakeLLM([{"component": "PieChart"}])
    ctx = make_ctx(tmp_path, llm, stage="storyboard")
    write_strategy(ctx)
    three_beat_script(ctx)

    with pytest.raises(StageError) as exc:
        storyboard_stage.run(ctx)

    message = str(exc.value)
    assert "beat-01" in message
    assert "PieChart" in message
    assert "TerminalPanel" in message
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_storyboard_retries_once_then_names_the_violation(tmp_path):
    llm = FakeLLM(
        [
            {"component": "TerminalPanel"},
            {"title": "only a title"},
            {"title": "still only a title"},
        ]
    )
    ctx = make_ctx(tmp_path, llm, stage="storyboard")
    write_strategy(ctx)
    write_script(ctx, [beat("The last percent is a reserve.", "beat-01")])

    with pytest.raises(StageError) as exc:
        storyboard_stage.run(ctx)

    assert "beat-01" in str(exc.value)
    assert "lines" in str(exc.value)
    assert len(llm.calls) == 3
    assert "missing" in llm.calls[2]["prompt"]
    assert not (ctx.episode_dir / "scenes.json").exists()


def test_storyboard_happy_path_validates_against_the_real_schema(tmp_path):
    llm = FakeLLM(
        [
            {"component": "TerminalPanel"},
            TERMINAL_PROPS,
            {"component": "MetricLineChart"},
            METRIC_PROPS,
            {"component": "KineticText"},
            KINETIC_PROPS,
        ]
    )
    ctx = make_ctx(tmp_path, llm, stage="storyboard")
    write_strategy(ctx)
    three_beat_script(ctx)

    result = storyboard_stage.run(ctx)

    from videofactory.render.spec import load_scene_spec

    document = load_scene_spec(ctx.episode_dir / "scenes.json")
    assert document["episode"] == "pilot-episode"
    assert document["aspect"] == "9:16"
    assert document["fps"] == 30
    assert [scene["id"] for scene in document["scenes"]] == ["beat-01", "beat-02", "beat-03"]
    assert [scene["component"] for scene in document["scenes"]] == [
        "TerminalPanel",
        "MetricLineChart",
        "KineticText",
    ]
    for scene in document["scenes"]:
        assert (ctx.episode_dir / scene["narration"]).is_file()
    assert (ctx.episode_dir / "scenes" / "beat-02.txt").read_text(encoding="utf-8").strip() == (
        "The gauge estimates charge from voltage."
    )
    assert result.artifact == "scenes.json"
    assert result.metrics == {
        "scenes": 3,
        "components": ["TerminalPanel", "MetricLineChart", "KineticText"],
    }
