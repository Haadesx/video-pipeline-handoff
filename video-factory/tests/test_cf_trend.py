"""Unit tests for contentfactory.trend (all network mocked via fixtures)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

from contentfactory import trend
from contentfactory.contracts import StageContext
from contentfactory.stages import trend as trend_stage

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cf"


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _channel_config(**overrides) -> dict:
    trend_cfg = {
        "queries": ["alpha query"],
        "last_n": 25,
        "outlier_multiple": 3,
        "shorts_only": True,
        "max_seconds": 90,
        "max_channels": 5,
    }
    trend_cfg.update(overrides)
    return {"slug": "test-channel", "trend": trend_cfg}


class FakeYtdlp:
    """Deterministic stand-in for the yt-dlp subprocess boundary."""

    def __init__(self, fail_channels: bool = False):
        self.calls: list[list[str]] = []
        self.fail_channels = fail_channels

    def __call__(self, args, timeout_s=120):
        self.calls.append(list(args))
        target = args[-1]
        if target.startswith("ytsearch"):
            return _fixture("ytsearch_alpha.json")
        if self.fail_channels:
            raise trend.TrendError("simulated channel fetch failure")
        if target.endswith("/shorts"):
            return _fixture("channel_shorts_empty.json")
        if "UCalpha" in target:
            return _fixture("channel_alpha.json")
        if "UCbeta" in target:
            return _fixture("channel_beta.json")
        raise AssertionError(f"unexpected yt-dlp target: {target}")

    def search_calls(self) -> list[list[str]]:
        return [call for call in self.calls if call[-1].startswith("ytsearch")]

    def channel_calls(self) -> list[list[str]]:
        return [call for call in self.calls if not call[-1].startswith("ytsearch")]


@pytest.fixture
def fake_ytdlp(monkeypatch):
    fake = FakeYtdlp()
    monkeypatch.setattr(trend, "_ytdlp_json", fake)
    return fake


def test_search_command_shape(fake_ytdlp, tmp_path):
    trend.discover(_channel_config(), tmp_path, lambda _message: None)

    search_calls = fake_ytdlp.search_calls()
    assert len(search_calls) == 1
    assert search_calls[0] == [
        "--flat-playlist",
        "-J",
        "--no-warnings",
        "ytsearch25:alpha query",
    ]

    video_calls = [call for call in fake_ytdlp.channel_calls() if call[-1].endswith("/videos")]
    assert video_calls
    assert video_calls[0] == [
        "--flat-playlist",
        "-J",
        "--no-warnings",
        "--playlist-end",
        "25",
        "https://www.youtube.com/channel/UCalpha00000000000000001/videos",
    ]
    # shorts_only also probes the channel's Shorts tab.
    assert any(call[-1].endswith("/shorts") for call in fake_ytdlp.channel_calls())


def test_median_and_outlier_math_on_fixtures(fake_ytdlp, tmp_path):
    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert document["queries"] == ["alpha query"]
    assert document["captured_at"]
    assert document["errors"] == []

    checked = {item["handle"]: item for item in document["channels_checked"]}
    assert checked["Alpha Lab"]["median"] == 1200
    assert checked["Alpha Lab"]["videos_seen"] == 5
    # Even-count median: (300 + 400) / 2.
    assert checked["Beta Bits"]["median"] == 350
    assert checked["Beta Bits"]["videos_seen"] == 4

    assert len(document["outliers"]) == 1
    outlier = document["outliers"][0]
    assert outlier["id"] == "vidA5"
    assert outlier["channel"] == "Alpha Lab"
    assert outlier["views"] == 5000
    assert outlier["channel_median"] == 1200
    assert outlier["multiple"] == pytest.approx(4.17, abs=0.01)
    assert outlier["duration"] == 50.0
    assert outlier["url"] == "https://www.youtube.com/watch?v=vidA5"
    assert outlier["title"] == "Airtime, measured"


def test_duration_filter_excludes_long_and_unknown_videos(fake_ytdlp, tmp_path):
    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    ids = {item["id"] for item in document["outliers"]}
    assert "vidAlong" not in ids
    assert "vidAnull" not in ids
    assert all(item["duration"] <= 90 for item in document["outliers"])

    checked = {item["handle"]: item for item in document["channels_checked"]}
    # 7 uploads minus the 300 s video and the null-duration live stream.
    assert checked["Alpha Lab"]["videos_seen"] == 5


def test_shorts_only_excludes_long_and_unknown_search_entries(fake_ytdlp, tmp_path):
    trend.discover(_channel_config(), tmp_path, lambda _message: None)

    targets = [call[-1] for call in fake_ytdlp.channel_calls()]
    assert not any("UCgamma" in target for target in targets)
    assert not any("UCdelta" in target for target in targets)


def test_failed_channel_fetch_records_errors_and_fabricates_nothing(monkeypatch, tmp_path):
    fake = FakeYtdlp(fail_channels=True)
    monkeypatch.setattr(trend, "_ytdlp_json", fake)

    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert document["outliers"] == []
    assert document["channels_checked"] == []
    assert document["errors"]
    assert any("UCalpha" in error or "Alpha Lab" in error for error in document["errors"])


def test_short_side_failure_keeps_videos_but_reports_error(monkeypatch, tmp_path):
    def run(args, timeout_s=120):
        target = args[-1]
        if target.startswith("ytsearch"):
            return _fixture("ytsearch_alpha.json")
        if target.endswith("/shorts"):
            raise trend.TrendError("shorts tab unavailable")
        if "UCalpha" in target:
            return _fixture("channel_alpha.json")
        return _fixture("channel_beta.json")

    monkeypatch.setattr(trend, "_ytdlp_json", run)

    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert document["errors"]
    assert {item["id"] for item in document["outliers"]} == {"vidA5"}
    assert {item["handle"] for item in document["channels_checked"]} == {"Alpha Lab", "Beta Bits"}


def test_max_channels_limits_channel_fetches(fake_ytdlp, tmp_path):
    document = trend.discover(_channel_config(max_channels=1), tmp_path, lambda _message: None)

    assert [item["handle"] for item in document["channels_checked"]] == ["Alpha Lab"]
    targets = [call[-1] for call in fake_ytdlp.channel_calls()]
    assert targets
    assert all("UCalpha" in target for target in targets)
    assert not any("UCbeta" in target for target in targets)


def test_cache_is_reused_within_ttl(monkeypatch, tmp_path):
    fake = FakeYtdlp()
    monkeypatch.setattr(trend, "_ytdlp_json", fake)

    first = trend.discover(_channel_config(), tmp_path, lambda _message: None)
    second = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert first["outliers"] == second["outliers"]
    assert len(fake.search_calls()) == 1

    cache_files = list((tmp_path / "cf-trend").glob("*.json"))
    assert len(cache_files) == 1
    assert json.loads(cache_files[0].read_text(encoding="utf-8"))["entries"]


def test_stale_cache_is_refetched(monkeypatch, tmp_path):
    fake = FakeYtdlp()
    monkeypatch.setattr(trend, "_ytdlp_json", fake)

    trend.discover(_channel_config(), tmp_path, lambda _message: None)
    cache_file = next((tmp_path / "cf-trend").glob("*.json"))
    old = time.time() - (13 * 3600)
    os.utime(cache_file, (old, old))

    trend.discover(_channel_config(), tmp_path, lambda _message: None)
    assert len(fake.search_calls()) == 2


def test_corrupt_cache_is_refetched(monkeypatch, tmp_path):
    fake = FakeYtdlp()
    monkeypatch.setattr(trend, "_ytdlp_json", fake)

    trend.discover(_channel_config(), tmp_path, lambda _message: None)
    cache_file = next((tmp_path / "cf-trend").glob("*.json"))
    cache_file.write_text("{not json", encoding="utf-8")

    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)
    assert document["outliers"]
    assert len(fake.search_calls()) == 2


def test_outlier_threshold_is_inclusive():
    assert trend._is_outlier(3600, 1200, 3) is True
    assert trend._is_outlier(3599, 1200, 3) is False
    assert trend._is_outlier(5000, 0, 3) is False


def test_no_queries_returns_empty_with_error(fake_ytdlp, tmp_path):
    document = trend.discover(_channel_config(queries=[]), tmp_path, lambda _message: None)

    assert document["queries"] == []
    assert document["outliers"] == []
    assert document["errors"]
    assert fake_ytdlp.calls == []


def test_degraded_search_response_is_reported_and_not_cached(monkeypatch, tmp_path):
    calls: list[list[str]] = []

    def run(args, timeout_s=120):
        calls.append(list(args))
        return _fixture("ytsearch_degraded.json")

    monkeypatch.setattr(trend, "_ytdlp_json", run)

    first = trend.discover(_channel_config(), tmp_path, lambda _message: None)
    second = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert first["outliers"] == [] and second["outliers"] == []
    assert first["errors"]
    assert any("missing channel metadata" in error for error in first["errors"])
    # A degraded payload must not be reused for 12 hours.
    assert len([call for call in calls if call[-1].startswith("ytsearch")]) == 2
    assert not list((tmp_path / "cf-trend").glob("*.json"))


def test_zero_usable_results_is_reported_as_an_error(monkeypatch, tmp_path):
    def run(args, timeout_s=120):
        return {
            "entries": [
                {
                    "id": "long1",
                    "title": "A long video",
                    "url": "https://www.youtube.com/watch?v=long1",
                    "channel": "Longform",
                    "channel_id": "UClong0000000000000000001",
                    "duration": 300.0,
                    "view_count": 100,
                }
            ]
        }

    monkeypatch.setattr(trend, "_ytdlp_json", run)

    document = trend.discover(_channel_config(), tmp_path, lambda _message: None)

    assert document["outliers"] == []
    assert document["channels_checked"] == []
    assert document["errors"]


def _stage_context(tmp_path: Path, channel) -> StageContext:
    episode_dir = tmp_path / "episodes" / "demo"
    episode_dir.mkdir(parents=True, exist_ok=True)
    return StageContext(
        episode_dir=episode_dir,
        slug="demo",
        channel=channel,
        config={},
        stage="trend",
        log=lambda _message: None,
    )


def test_stage_writes_trend_json_and_metrics(tmp_path, monkeypatch):
    document = {
        "captured_at": "2026-12-02T12:00:00+00:00",
        "queries": ["alpha query"],
        "channels_checked": [{"handle": "Alpha Lab", "median": 1200, "videos_seen": 5}],
        "outliers": [{"id": "vidA5"}, {"id": "vidA6"}],
        "errors": [],
    }
    monkeypatch.setattr(trend_stage.trend, "discover", lambda cfg, cache, log: dict(document))
    ctx = _stage_context(tmp_path, _channel_config())

    result = trend_stage.run(ctx)

    assert result.skipped is None
    assert result.artifact == "trend.json"
    assert result.metrics == {"outliers": 2, "errors": 0}
    written = json.loads(ctx.path("trend.json").read_text(encoding="utf-8"))
    assert written["outliers"] == [{"id": "vidA5"}, {"id": "vidA6"}]


def test_stage_skips_no_data_without_failing(tmp_path, monkeypatch):
    document = {
        "captured_at": "2026-12-02T12:00:00+00:00",
        "queries": ["alpha query"],
        "channels_checked": [],
        "outliers": [],
        "errors": ["query 'alpha query': yt-dlp timed out after 120s"],
    }
    monkeypatch.setattr(trend_stage.trend, "discover", lambda cfg, cache, log: dict(document))
    ctx = _stage_context(tmp_path, _channel_config())

    result = trend_stage.run(ctx)

    assert result.skipped == "NO_DATA"
    assert result.artifact == "trend.json"
    assert result.metrics == {"outliers": 0, "errors": 1}
    assert ctx.path("trend.json").is_file()


def test_stage_skips_when_channel_has_no_queries(tmp_path, monkeypatch):
    def boom(cfg, cache, log):
        raise AssertionError("discover must not run without queries")

    monkeypatch.setattr(trend_stage.trend, "discover", boom)
    ctx = _stage_context(tmp_path, {"slug": "test-channel", "trend": {"queries": []}})

    result = trend_stage.run(ctx)

    assert result.skipped == "NO_TREND_CONFIG"
    assert not ctx.path("trend.json").exists()
