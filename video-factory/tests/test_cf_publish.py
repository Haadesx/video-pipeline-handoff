"""Publish policy gates in refusal order, stale receipts, and analytics statuses."""

from __future__ import annotations

import json

import pytest

from contentfactory import analytics, approval, publish
from contentfactory.contracts import CredentialError, PolicyError, StageContext

VIDEO_BYTES = b"publish-gate-video"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (
        "CF_TELEGRAM_BOT_TOKEN",
        "CF_TELEGRAM_CHAT_ID",
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REFRESH_TOKEN",
        "YT_CLIENT_ID",
    ):
        monkeypatch.delenv(name, raising=False)


def make_episode(tmp_path, slug="wifi-airtime"):
    episode_dir = tmp_path / slug
    (episode_dir / "artifacts").mkdir(parents=True)
    (episode_dir / "artifacts" / "final.mp4").write_bytes(VIDEO_BYTES)
    (episode_dir / "script.json").write_text(
        json.dumps(
            {
                "title": "Why your Wi-Fi slows down",
                "hook": "Your Wi-Fi is not slow. It is waiting its turn.",
                "duration_s": 41.5,
            }
        )
    )
    return episode_dir


def approve(episode_dir, slug="wifi-airtime"):
    approval.request(
        episode_dir,
        {"slug": slug},
        {
            "title": "Why your Wi-Fi slows down",
            "hook": "Your Wi-Fi is not slow. It is waiting its turn.",
            "duration_s": 41.5,
        },
        {"pass": True},
    )
    return approval.decide(episode_dir, True, note="ship it")


def channel(enabled=True, credentials=("YT_CLIENT_ID",), platforms=("youtube",)):
    return {
        "slug": "tech-explainers",
        "publish": {
            "enabled": enabled,
            "platforms": list(platforms),
            "require_approval": True,
            "credentials": list(credentials),
        },
    }


CONFIG = {"publish": {"enabled": False, "require_approval": True}}
EPISODE = {"slug": "wifi-airtime", "topic": "wifi airtime", "channel": "tech-explainers"}


def test_policy_disabled_refuses_before_approval_or_credentials(tmp_path):
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        publish.plan(episode_dir, EPISODE, channel(enabled=False, credentials=()), CONFIG)
    assert str(excinfo.value).startswith("SKIPPED_BY_POLICY")


def test_approval_required_precedes_missing_credentials(tmp_path):
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        publish.plan(episode_dir, EPISODE, channel(credentials=()), CONFIG)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"


def test_rejected_decision_is_approval_required(tmp_path):
    episode_dir = make_episode(tmp_path)
    approval.request(
        episode_dir,
        {"slug": "wifi-airtime"},
        {"title": "t", "hook": "h", "duration_s": 40},
        {"pass": True},
    )
    approval.decide(episode_dir, False, note="no")
    with pytest.raises(PolicyError) as excinfo:
        publish.plan(episode_dir, EPISODE, channel(credentials=()), CONFIG)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"


def test_approved_without_declared_credentials_is_a_credential_error(tmp_path):
    episode_dir = make_episode(tmp_path)
    approve(episode_dir)
    with pytest.raises(CredentialError):
        publish.plan(episode_dir, EPISODE, channel(credentials=()), CONFIG)


def test_approved_with_missing_env_credentials_is_a_credential_error(tmp_path):
    episode_dir = make_episode(tmp_path)
    approve(episode_dir)
    with pytest.raises(CredentialError) as excinfo:
        publish.plan(episode_dir, EPISODE, channel(), CONFIG)
    assert "YT_CLIENT_ID" in str(excinfo.value)


def test_changed_video_after_approval_is_stale(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    approve(episode_dir)
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")
    with (episode_dir / "artifacts" / "final.mp4").open("ab") as handle:
        handle.write(b"re-rendered")

    with pytest.raises(PolicyError) as excinfo:
        publish.plan(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value) == "APPROVAL_STALE"


def test_approved_fresh_video_and_credentials_yields_an_upload_plan(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    receipt = approve(episode_dir)
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")

    plan = publish.plan(episode_dir, EPISODE, channel(), CONFIG)

    assert plan["status"] == "READY"
    assert plan["video_sha256"] == receipt["video_sha256"]
    assert plan["platforms"] == ["youtube"]
    assert plan["credentials"] == ["YT_CLIENT_ID"]
    assert plan["title"] == "Why your Wi-Fi slows down"
    assert plan["upload"] is False


def test_plan_never_calls_upload(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    approve(episode_dir)
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")
    monkeypatch.setattr(
        publish, "upload", lambda *a, **k: (_ for _ in ()).throw(AssertionError("uploaded"))
    )
    publish.plan(episode_dir, EPISODE, channel(), CONFIG)


def test_upload_is_present_but_unimplemented():
    with pytest.raises(NotImplementedError):
        publish.upload({"status": "READY"})


def test_stage_publish_skips_by_policy_and_writes_the_reason(tmp_path):
    from contentfactory.stages import publish as stage

    episode_dir = make_episode(tmp_path)
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel=channel(enabled=False),
        config=CONFIG,
        stage="publish",
        log=lambda _line: None,
    )

    result = stage.run(ctx)

    assert result.skipped == "SKIPPED_BY_POLICY"
    assert result.artifact == "publish/plan.json"
    plan = json.loads((episode_dir / "publish" / "plan.json").read_text())
    assert plan["status"] == "SKIPPED_BY_POLICY"
    assert "publishing disabled" in plan["reason"]


def test_stage_publish_reports_approval_required(tmp_path):
    from contentfactory.stages import publish as stage

    episode_dir = make_episode(tmp_path)
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel=channel(),
        config=CONFIG,
        stage="publish",
        log=lambda _line: None,
    )

    result = stage.run(ctx)

    assert result.skipped == "APPROVAL_REQUIRED"
    plan = json.loads((episode_dir / "publish" / "plan.json").read_text())
    assert plan["status"] == "APPROVAL_REQUIRED"


def test_stage_publish_writes_ready_plan_without_uploading(tmp_path, monkeypatch):
    from contentfactory.stages import publish as stage

    episode_dir = make_episode(tmp_path)
    approve(episode_dir)
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")
    monkeypatch.setattr(
        publish, "upload", lambda *a, **k: (_ for _ in ()).throw(AssertionError("uploaded"))
    )
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel=channel(),
        config=CONFIG,
        stage="publish",
        log=lambda _line: None,
    )

    result = stage.run(ctx)

    assert result.skipped is None
    assert result.artifact == "publish/plan.json"
    assert result.metrics["status"] == "READY"
    assert json.loads((episode_dir / "publish" / "plan.json").read_text())[
        "status"
    ] == "READY"


# --- analytics -------------------------------------------------------------


def analytics_channel(enabled=True, credentials=("YT_CLIENT_ID",)):
    return {
        "slug": "tech-explainers",
        "analytics": {"enabled": enabled, "credentials": list(credentials)},
    }


def test_analytics_without_published_ids_does_not_write(tmp_path):
    episode_dir = make_episode(tmp_path)
    result = analytics.collect(episode_dir, EPISODE, analytics_channel(), {})
    assert result == {"status": "NO_PUBLISHED_VIDEOS"}
    assert not (episode_dir / "analytics").exists()


def test_analytics_with_ids_but_no_credentials_reports_missing(tmp_path):
    episode_dir = make_episode(tmp_path)
    episode = dict(EPISODE, published_videos=[{"video_id": "abc123"}])
    result = analytics.collect(episode_dir, episode, analytics_channel(credentials=()), {})
    assert result["status"] == "CREDENTIALS_MISSING"
    assert not (episode_dir / "analytics").exists()


def test_analytics_disabled_does_not_write(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    episode = dict(EPISODE, published_videos=[{"video_id": "abc123"}])
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")
    result = analytics.collect(
        episode_dir, episode, analytics_channel(enabled=False), {}
    )
    assert result["status"] == "ANALYTICS_DISABLED"


def test_analytics_reads_public_stats_and_writes_report(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    episode = dict(
        EPISODE,
        published_videos=[{"video_id": "abc123"}, {"video_id": "def456"}],
    )
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")
    calls = []

    def fake_probe(video_id):
        calls.append(video_id)
        return {
            "video_id": video_id,
            "view_count": 1000 if video_id == "abc123" else 250,
            "like_count": 10,
            "comment_count": 2,
            "title": f"video {video_id}",
            "duration_s": 41.0,
        }

    monkeypatch.setattr(analytics, "_probe_video", fake_probe)

    report = analytics.collect(episode_dir, episode, analytics_channel(), {})

    assert calls == ["abc123", "def456"]
    assert report["status"] == "OK"
    assert report["totals"]["views"] == 1250
    saved = json.loads((episode_dir / "analytics" / "report.json").read_text())
    assert saved["totals"]["views"] == 1250
    assert len(saved["videos"]) == 2


def test_analytics_all_probes_failing_does_not_write(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    episode = dict(EPISODE, published_videos=[{"video_id": "abc123"}])
    monkeypatch.setenv("YT_CLIENT_ID", "client-id")

    def failing_probe(video_id):
        raise RuntimeError("yt-dlp says no")

    monkeypatch.setattr(analytics, "_probe_video", failing_probe)

    result = analytics.collect(episode_dir, episode, analytics_channel(), {})

    assert result["status"] == "NO_DATA"
    assert not (episode_dir / "analytics").exists()


def test_stage_analytics_returns_skipped_status(tmp_path):
    from contentfactory.stages import analytics as stage

    episode_dir = make_episode(tmp_path)
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel=analytics_channel(),
        config={},
        stage="analytics",
        log=lambda _line: None,
    )

    result = stage.run(ctx)

    assert result.skipped == "NO_PUBLISHED_VIDEOS"
