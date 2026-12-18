import hashlib
import json

import pytest
import yaml

from contentfactory import publish, youtube
from contentfactory.contracts import CredentialError, PolicyError

VIDEO = b"youtube-private-video-bytes"
VIDEO_SHA = hashlib.sha256(VIDEO).hexdigest()
TITLE = "Why your Wi-Fi slows down"
HOOK = "Your Wi-Fi is not slow. It is waiting its turn."
CHANNEL_ID = "UC" + "a" * 22
OTHER_ID = "UC" + "b" * 22
VIDEO_ID = "vid12345678"
SESSION = (
    "https://www.googleapis.com/upload/youtube/v3/videos"
    "?uploadType=resumable&upload_id=SESSION_SECRET"
)
TOKEN = "ya29.secret-token"
ENV = {
    "YOUTUBE_CLIENT_ID": "client-id",
    "YOUTUBE_CLIENT_SECRET": "client-secret",
    "YOUTUBE_REFRESH_TOKEN": "refresh-token",
}
EPISODE = {"slug": "wifi-airtime", "channel": "tech-explainers", "topic": "wifi airtime"}
CONFIG = {"publish": {"enabled": True, "require_approval": True}}


class Resp:
    def __init__(self, status, body=None, headers=None):
        self.status = status
        self.headers = headers or {}
        if body is None:
            self.body = b""
        elif isinstance(body, bytes):
            self.body = body
        else:
            self.body = json.dumps(body).encode()

    def json(self):
        return json.loads(self.body.decode())

    def header(self, name):
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return None


class Transport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        if callable(item):
            item = item()
        return item


def header(request, name):
    for key, value in request.headers.items():
        if key.lower() == name.lower():
            return value
    return None


def write_json(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in list(ENV):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv("YT_" + name, raising=False)


def set_env(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)


def channel(
    enabled=True,
    require_approval=True,
    credentials=None,
    channel_id=CHANNEL_ID,
    category_id="27",
    platforms=("youtube",),
):
    if credentials is None:
        credentials = {
            "client_id": "YOUTUBE_CLIENT_ID",
            "client_secret": "YOUTUBE_CLIENT_SECRET",
            "refresh_token": "YOUTUBE_REFRESH_TOKEN",
        }
    return {
        "slug": "tech-explainers",
        "publish": {
            "enabled": enabled,
            "require_approval": require_approval,
            "platforms": list(platforms),
            "credentials": credentials,
        },
        "youtube": {"channel_id": channel_id, "category_id": category_id},
    }


def make_episode(tmp_path):
    episode_dir = tmp_path / "wifi-airtime"
    (episode_dir / "artifacts").mkdir(parents=True)
    (episode_dir / "artifacts" / "final.mp4").write_bytes(VIDEO)
    write_json(
        episode_dir / "script.json",
        {"title": TITLE, "hook": HOOK, "duration_s": 41.5},
    )
    write_json(
        episode_dir / "qa" / "report.json",
        {"overall": "pass", "video_sha256": VIDEO_SHA, "file": "artifacts/final.mp4"},
    )
    write_json(
        episode_dir / "factcheck.json",
        {
            "pass": True,
            "claims": [
                {
                    "id": "claim-01",
                    "text": "Wi-Fi shares airtime.",
                    "verdict": "supported",
                    "sources": ["https://example.com/airtime"],
                }
            ],
        },
    )
    write_json(
        episode_dir / "approval" / "decision.json",
        {
            "status": "approved",
            "slug": "wifi-airtime",
            "video_sha256": VIDEO_SHA,
            "title": TITLE,
            "note": "ship it",
            "decided_at": "2026-12-12T12:00:00+00:00",
        },
    )
    return episode_dir


def add_release(episode_dir, ch, **overrides):
    plan = publish.plan(episode_dir, EPISODE, ch, CONFIG)
    metadata = youtube.build_metadata(plan, ch)
    digest = youtube.metadata_sha256(metadata)
    release = {
        "status": "released",
        "confirmed_by": "Varesh Patel",
        "confirmed_at": "2026-12-12T13:00:00+00:00",
        "video_sha256": plan["video_sha256"],
        "metadata_sha256": digest,
        "channel_id": ch["youtube"]["channel_id"],
        "title": plan["title"],
        "privacy": "private",
    }
    release.update(overrides)
    write_json(episode_dir / "youtube" / "release.json", release)
    return digest


def ready_episode(tmp_path, ch=None):
    ch = ch or channel()
    episode_dir = make_episode(tmp_path)
    digest = add_release(episode_dir, ch)
    return episode_dir, ch, digest


def stored_state(digest, **overrides):
    state = {
        "status": "ambiguous",
        "session_uri": SESSION,
        "privacy": "private",
        "channel_id": CHANNEL_ID,
        "video_sha256": VIDEO_SHA,
        "metadata_sha256": digest,
        "bytes_total": len(VIDEO),
        "bytes_sent": 10,
        "title": TITLE,
        "started_at": "2026-12-12T13:01:00+00:00",
    }
    state.update(overrides)
    return state


def set_decision(episode_dir, status):
    decision = read_json(episode_dir / "approval" / "decision.json")
    decision["status"] = status
    write_json(episode_dir / "approval" / "decision.json", decision)


def resume_transport():
    return Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": "bytes=0-9"}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )


def success_transport():
    return Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )


def test_preflight_refuses_when_factory_publish_disabled(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(
            episode_dir,
            EPISODE,
            channel(),
            {"publish": {"enabled": False, "require_approval": True}},
        )
    assert str(excinfo.value).startswith("SKIPPED_BY_POLICY")


def test_preflight_refuses_when_channel_publish_disabled(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(enabled=False), CONFIG)
    assert str(excinfo.value).startswith("SKIPPED_BY_POLICY")


def test_preflight_refuses_when_channel_approval_switch_is_off(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(require_approval=False), CONFIG)
    assert str(excinfo.value).startswith("APPROVAL_POLICY_DISABLED")


def test_preflight_refuses_when_factory_approval_switch_is_off(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(
            episode_dir,
            EPISODE,
            channel(),
            {"publish": {"enabled": True, "require_approval": False}},
        )
    assert str(excinfo.value).startswith("APPROVAL_POLICY_DISABLED")


def test_preflight_refuses_without_human_approval(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    (episode_dir / "approval" / "decision.json").unlink()
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"


def test_preflight_refuses_when_video_changed_after_approval(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    with (episode_dir / "artifacts" / "final.mp4").open("ab") as handle:
        handle.write(b"re-rendered")
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value) == "APPROVAL_STALE"


def test_preflight_requires_credentials_in_the_environment(tmp_path, monkeypatch):
    set_env(monkeypatch)
    monkeypatch.delenv("YOUTUBE_REFRESH_TOKEN")
    episode_dir = make_episode(tmp_path)
    with pytest.raises(CredentialError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert "YOUTUBE_REFRESH_TOKEN" in str(excinfo.value)


def test_preflight_rejects_inline_secret_values_as_credentials(tmp_path, monkeypatch):
    episode_dir = make_episode(tmp_path)
    ch = channel(
        credentials={
            "client_id": "real-client-id",
            "client_secret": "real-client-secret",
            "refresh_token": "real-refresh-token",
        }
    )
    with pytest.raises(CredentialError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert "real-client-id" in str(excinfo.value)


def test_preflight_requires_three_named_credential_env_vars(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel(credentials=["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"])
    with pytest.raises(CredentialError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert "exactly 3" in str(excinfo.value)


def test_preflight_refuses_without_a_qa_report(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    (episode_dir / "qa" / "report.json").unlink()
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("QA_NOT_PASSED")


def test_preflight_refuses_qa_pass_with_skips(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    report = read_json(episode_dir / "qa" / "report.json")
    report["overall"] = "pass_with_skips"
    write_json(episode_dir / "qa" / "report.json", report)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("QA_NOT_PASSED")


def test_preflight_refuses_qa_hash_mismatch(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    report = read_json(episode_dir / "qa" / "report.json")
    report["video_sha256"] = "0" * 64
    write_json(episode_dir / "qa" / "report.json", report)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("QA_STALE")


def test_preflight_refuses_unsupported_fact_check(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    factcheck = read_json(episode_dir / "factcheck.json")
    factcheck["claims"][0]["verdict"] = "unsupported"
    write_json(episode_dir / "factcheck.json", factcheck)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("FACTCHECK_NOT_CLEAN")


def test_preflight_refuses_claim_without_citations(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    factcheck = read_json(episode_dir / "factcheck.json")
    factcheck["claims"][0]["sources"] = []
    write_json(episode_dir / "factcheck.json", factcheck)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("FACTCHECK_NOT_CLEAN")


def test_preflight_refuses_missing_fact_check(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    (episode_dir / "factcheck.json").unlink()
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, channel(), CONFIG)
    assert str(excinfo.value).startswith("FACTCHECK_REQUIRED")


def test_preflight_requires_release_confirmation(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    plan = publish.plan(episode_dir, EPISODE, ch, CONFIG)
    digest = youtube.metadata_sha256(youtube.build_metadata(plan, ch))
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_REQUIRED")
    assert str(digest) in str(excinfo.value)


def test_preflight_refuses_unreleased_confirmation(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    add_release(episode_dir, ch, status="draft")
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_REQUIRED")


def test_preflight_refuses_stale_release_video_hash(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    add_release(episode_dir, ch, video_sha256="f" * 64)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_STALE")


def test_preflight_refuses_release_metadata_mismatch(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    add_release(episode_dir, ch, metadata_sha256="f" * 64)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_STALE")


def test_preflight_refuses_release_for_another_channel(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    add_release(episode_dir, ch, channel_id=OTHER_ID)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_CHANNEL_MISMATCH")


def test_preflight_refuses_release_older_than_approval(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()
    add_release(episode_dir, ch, confirmed_at="2026-12-12T11:00:00+00:00")
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("RELEASE_STALE")


def test_preflight_ready_binds_private_metadata_and_digest(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    result = youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert result["status"] == "READY_FOR_UPLOAD"
    assert result["privacy"] == "private"
    assert result["channel_id"] == CHANNEL_ID
    assert result["video_sha256"] == VIDEO_SHA
    assert result["metadata_sha256"] == digest
    assert result["metadata"]["status"] == {"privacyStatus": "private"}
    serialized = json.dumps(result)
    assert "publishAt" not in serialized
    assert "notifySubscribers" not in serialized
    assert result["credentials"]["refresh_token"] == "YOUTUBE_REFRESH_TOKEN"
    assert "client-secret" not in serialized
    assert not (episode_dir / "youtube" / "state.json").exists()


def test_preflight_makes_no_network_request(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    monkeypatch.setattr(
        youtube, "_urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network"))
    )
    assert youtube.preflight(episode_dir, EPISODE, ch, CONFIG)["status"] == "READY_FOR_UPLOAD"


def test_upload_is_idempotent_when_a_verified_receipt_exists(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "receipt.json",
        {
            "status": "verified",
            "video_id": VIDEO_ID,
            "channel_id": CHANNEL_ID,
            "privacy_status": "private",
            "video_sha256": VIDEO_SHA,
        },
    )
    transport = Transport([])
    result = youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert result["status"] == "ALREADY_UPLOADED"
    assert result["video_id"] == VIDEO_ID
    assert transport.requests == []


def test_upload_refuses_when_the_episode_lock_exists(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    (episode_dir / "youtube").mkdir(exist_ok=True)
    (episode_dir / "youtube" / "upload.lock").write_text("held", encoding="utf-8")
    transport = Transport([])
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_LOCKED")
    assert transport.requests == []


def test_upload_verifies_channel_then_uploads_private_and_reads_back(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = success_transport()
    logs = []
    result = youtube.upload(
        episode_dir, EPISODE, ch, CONFIG, transport=transport, log=logs.append
    )
    assert result["status"] == "VERIFIED"
    assert result["video_id"] == VIDEO_ID
    assert result["channel_id"] == CHANNEL_ID
    assert result["privacy"] == "private"
    assert len(transport.requests) == 5
    assert transport.requests[0].full_url.startswith("https://oauth2.googleapis.com/token")
    assert "channels" in transport.requests[1].full_url
    assert "uploadType=resumable" in transport.requests[2].full_url
    assert "notifySubscribers=false" in transport.requests[2].full_url
    metadata = json.loads(transport.requests[2].data.decode())
    assert metadata["status"] == {"privacyStatus": "private"}
    assert "publishAt" not in json.dumps(metadata)
    assert "notifySubscribers" not in json.dumps(metadata)
    assert transport.requests[2].method == "POST"
    assert transport.requests[3].method == "PUT"
    assert transport.requests[3].data == VIDEO
    assert header(transport.requests[3], "Content-Range") == f"bytes 0-{len(VIDEO)-1}/{len(VIDEO)}"
    assert header(transport.requests[3], "Authorization") == f"Bearer {TOKEN}"
    assert "/videos?part=" in transport.requests[4].full_url
    assert VIDEO_ID in transport.requests[4].full_url
    assert all(header(request, "Authorization") for request in transport.requests[1:])
    receipt = read_json(episode_dir / "youtube" / "receipt.json")
    assert receipt["status"] == "verified"
    assert receipt["video_id"] == VIDEO_ID
    assert receipt["channel_id"] == CHANNEL_ID
    assert receipt["privacy_status"] == "private"
    assert receipt["video_sha256"] == VIDEO_SHA
    assert logs


def test_upload_never_sends_bytes_to_an_untrusted_session_host(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": "https://evil.example/upload?upload_id=x"}),
        ]
    )
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UNTRUSTED_UPLOAD_HOST")
    assert len(transport.requests) == 3
    assert not (episode_dir / "youtube" / "state.json").exists()
    assert all("evil.example" not in request.full_url for request in transport.requests)


def test_upload_refuses_a_different_authenticated_channel_before_bytes(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": OTHER_ID}]}),
        ]
    )
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("CHANNEL_MISMATCH")
    assert len(transport.requests) == 2
    assert not (episode_dir / "youtube" / "state.json").exists()


def test_upload_marks_network_failure_ambiguous_and_never_blindly_retries(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    first = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            OSError("connection reset"),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=first)
    assert str(excinfo.value).startswith("UPLOAD_AMBIGUOUS")
    assert "SESSION_SECRET" not in str(excinfo.value)
    state = read_json(episode_dir / "youtube" / "state.json")
    assert state["status"] == "ambiguous"
    assert state["session_uri"] == SESSION
    assert not (episode_dir / "youtube" / "receipt.json").exists()
    second = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(404),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=second)
    assert str(excinfo.value).startswith("UPLOAD_SESSION_LOST")
    assert sum(
        "uploadType=resumable" in r.full_url and "upload_id=" not in r.full_url
        for r in first.requests
    ) == 1
    assert sum(
        "uploadType=resumable" in r.full_url and "upload_id=" not in r.full_url
        for r in second.requests
    ) == 0
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_resumes_the_recorded_session_without_a_second_initiate(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": "bytes=0-9"}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    result = youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert result["status"] == "VERIFIED"
    assert len(transport.requests) == 5
    assert all(
        not (
            "uploadType=resumable" in r.full_url and "upload_id=" not in r.full_url
        )
        for r in transport.requests
    )
    assert header(transport.requests[2], "Content-Range") == f"bytes */{len(VIDEO)}"
    assert transport.requests[2].data in (None, b"")
    assert header(transport.requests[3], "Content-Range") == (
        f"bytes 10-{len(VIDEO)-1}/{len(VIDEO)}"
    )
    assert transport.requests[3].data == VIDEO[10:]
    assert read_json(episode_dir / "youtube" / "receipt.json")["video_id"] == VIDEO_ID


def test_upload_refuses_when_all_bytes_are_committed_without_a_video_id(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, bytes_sent=len(VIDEO)),
    )
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": f"bytes=0-{len(VIDEO)-1}"}),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_COMPLETE_UNCONFIRMED")
    assert len(transport.requests) == 3
    assert not (episode_dir / "youtube" / "receipt.json").exists()
    assert not (episode_dir / "youtube" / "upload.lock").exists()


def test_upload_readback_mismatch_is_unverified_and_never_reuploads(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    first = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "public"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=first)
    assert str(excinfo.value).startswith("READBACK_MISMATCH")
    state = read_json(episode_dir / "youtube" / "state.json")
    assert state["status"] == "unverified"
    assert state["video_id"] == VIDEO_ID
    assert not (episode_dir / "youtube" / "receipt.json").exists()
    assert not (episode_dir / "youtube" / "upload.lock").exists()
    second = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    result = youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=second)
    assert result["status"] == "VERIFIED"
    assert len(second.requests) == 3
    assert all(
        not (
            "uploadType=resumable" in r.full_url and "upload_id=" not in r.full_url
        )
        for r in second.requests
    )
    assert read_json(episode_dir / "youtube" / "receipt.json")["status"] == "verified"


def test_upload_rejects_a_malformed_video_id(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            Resp(200, {"id": "short"}),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_RESPONSE_INVALID")
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_token_failure_is_a_safe_error(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport([Resp(400, {"error": "invalid_grant"})])
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    message = str(excinfo.value)
    assert message.startswith("TOKEN_EXCHANGE_FAILED")
    assert "client-secret" not in message
    assert "refresh-token" not in message
    assert len(transport.requests) == 1


def test_upload_never_logs_credentials_or_the_session_uri(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = success_transport()
    logs = []
    result = youtube.upload(
        episode_dir, EPISODE, ch, CONFIG, transport=transport, log=logs.append
    )
    output = "\n".join(logs) + json.dumps(result) + json.dumps(read_json(episode_dir / "youtube" / "receipt.json"))
    for secret in (TOKEN, "client-secret", "refresh-token", "SESSION_SECRET"):
        assert secret not in output


def test_second_upload_after_success_is_idempotent(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    first = success_transport()
    youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=first)
    second = Transport([])
    result = youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=second)
    assert result["status"] == "ALREADY_UPLOADED"
    assert second.requests == []


def test_publish_stage_does_not_dispatch_youtube(tmp_path, monkeypatch):
    from contentfactory.contracts import StageContext
    from contentfactory.stages import publish as stage

    set_env(monkeypatch)
    episode_dir = make_episode(tmp_path)
    ch = channel()

    def boom(*args, **kwargs):
        raise AssertionError("youtube dispatched")

    monkeypatch.setattr(youtube, "preflight", boom)
    monkeypatch.setattr(youtube, "upload", boom)
    ctx = StageContext(
        episode_dir=episode_dir,
        slug="wifi-airtime",
        channel=ch,
        config=CONFIG,
        stage="publish",
        log=lambda _line: None,
    )
    result = stage.run(ctx)
    assert result.metrics["status"] == "READY"


def test_publish_upload_stub_is_still_unimplemented():
    with pytest.raises(NotImplementedError):
        publish.upload({"status": "READY"})


def edit_project_for_cli(project, monkeypatch):
    config_path = project / "config" / "content_factory.yaml"
    config_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config_data["publish"] = {"enabled": True, "require_approval": True}
    config_path.write_text(yaml.safe_dump(config_data, sort_keys=False), encoding="utf-8")
    channel_path = project / "config" / "channels" / "tech-explainers.yaml"
    channel_data = yaml.safe_load(channel_path.read_text(encoding="utf-8"))
    channel_data["publish"] = {
        "enabled": True,
        "require_approval": True,
        "platforms": ["youtube"],
        "credentials": {
            "client_id": "YOUTUBE_CLIENT_ID",
            "client_secret": "YOUTUBE_CLIENT_SECRET",
            "refresh_token": "YOUTUBE_REFRESH_TOKEN",
        },
    }
    channel_data["youtube"] = {"channel_id": CHANNEL_ID, "category_id": "27"}
    channel_path.write_text(yaml.safe_dump(channel_data, sort_keys=False), encoding="utf-8")
    episode_dir = project / "episodes" / "wifi-airtime"
    (episode_dir / "artifacts").mkdir(parents=True)
    (episode_dir / "artifacts" / "final.mp4").write_bytes(VIDEO)
    write_json(episode_dir / "episode.json", {"slug": "wifi-airtime", "channel": "tech-explainers"})
    write_json(episode_dir / "script.json", {"title": TITLE, "hook": HOOK})
    write_json(
        episode_dir / "qa" / "report.json",
        {"overall": "pass", "video_sha256": VIDEO_SHA},
    )
    write_json(
        episode_dir / "factcheck.json",
        {"pass": True, "claims": [{"id": "c1", "verdict": "supported", "sources": ["https://example.com"]}]},
    )
    write_json(
        episode_dir / "approval" / "decision.json",
        {
            "status": "approved",
            "video_sha256": VIDEO_SHA,
            "title": TITLE,
            "decided_at": "2026-12-12T12:00:00+00:00",
        },
    )
    set_env(monkeypatch)
    from contentfactory.config import load, load_channel

    load(project)
    ch = load_channel("tech-explainers", project)
    add_release(episode_dir, ch)
    return episode_dir


def test_cli_preflight_prints_ready_plan_without_uploading(
    project, monkeypatch, capsys
):
    episode_dir = edit_project_for_cli(project, monkeypatch)
    code = youtube.main([str(episode_dir), "--root", str(project), "--preflight"])
    captured = capsys.readouterr()
    assert code == 0
    document = json.loads(captured.out)
    assert document["status"] == "READY_FOR_UPLOAD"
    assert document["privacy"] == "private"
    assert document["metadata_sha256"]
    assert not (episode_dir / "youtube" / "state.json").exists()
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_cli_refusal_is_exit_two_with_the_exact_reason(project, monkeypatch, capsys):
    episode_dir = edit_project_for_cli(project, monkeypatch)
    config_path = project / "config" / "content_factory.yaml"
    config_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config_data["publish"]["enabled"] = False
    config_path.write_text(yaml.safe_dump(config_data, sort_keys=False), encoding="utf-8")
    code = youtube.main([str(episode_dir), "--root", str(project), "--preflight"])
    captured = capsys.readouterr()
    assert code == 2
    assert "refused: SKIPPED_BY_POLICY: factory publish.enabled is not true" in captured.err


def test_upload_refuses_a_stored_session_when_approval_was_revision_requested(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    set_decision(episode_dir, "revision_requested")
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_refuses_a_stored_session_without_a_release_confirmation(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    (episode_dir / "youtube" / "release.json").unlink()
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("RELEASE_REQUIRED")
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_refuses_a_stored_session_when_qa_is_stale(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    report = read_json(episode_dir / "qa" / "report.json")
    report["video_sha256"] = "0" * 64
    write_json(episode_dir / "qa" / "report.json", report)
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("QA_STALE")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_when_factcheck_failed(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    factcheck = read_json(episode_dir / "factcheck.json")
    factcheck["claims"][0]["verdict"] = "unsupported"
    write_json(episode_dir / "factcheck.json", factcheck)
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("FACTCHECK_NOT_CLEAN")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_when_publish_switches_are_off(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    disabled = channel(enabled=False)
    disabled["youtube"] = ch["youtube"]
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, disabled, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("SKIPPED_BY_POLICY")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_with_a_stale_metadata_digest(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, metadata_sha256="d" * 64),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("APPROVAL_STALE")
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_refuses_a_stored_session_for_a_changed_channel(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, channel_id=OTHER_ID),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("CHANNEL_MISMATCH")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_with_a_changed_title(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, title="A different approved title"),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("APPROVAL_STALE")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_with_a_changed_size(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, bytes_total=len(VIDEO) + 1),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("APPROVAL_STALE")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_that_is_not_private(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, privacy="public"),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_STATE_INVALID")
    assert transport.requests == []


def test_upload_refuses_an_untrusted_stored_session_before_credentials(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, session_uri="https://evil.example/upload?upload_id=x"),
    )
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UNTRUSTED_UPLOAD_HOST")
    assert transport.requests == []


def test_upload_refuses_a_stored_session_when_the_approved_video_changed(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    reworked = VIDEO + b"-v2"
    new_sha = hashlib.sha256(reworked).hexdigest()
    (episode_dir / "artifacts" / "final.mp4").write_bytes(reworked)
    decision = read_json(episode_dir / "approval" / "decision.json")
    decision["video_sha256"] = new_sha
    write_json(episode_dir / "approval" / "decision.json", decision)
    report = read_json(episode_dir / "qa" / "report.json")
    report["video_sha256"] = new_sha
    write_json(episode_dir / "qa" / "report.json", report)
    add_release(episode_dir, ch)
    transport = resume_transport()
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("APPROVAL_STALE")
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_never_starts_a_new_session_when_state_is_empty_json(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    (episode_dir / "youtube").mkdir(parents=True, exist_ok=True)
    (episode_dir / "youtube" / "state.json").write_text("{}", encoding="utf-8")
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("STATE_UNREADABLE")
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_never_starts_a_new_session_when_state_is_null(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    (episode_dir / "youtube").mkdir(parents=True, exist_ok=True)
    (episode_dir / "youtube" / "state.json").write_text("null", encoding="utf-8")
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("STATE_UNREADABLE")
    assert transport.requests == []


def test_upload_never_starts_a_new_session_on_a_partial_state(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        {"status": "session_started", "channel_id": CHANNEL_ID},
    )
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("STATE_UNREADABLE")
    assert transport.requests == []
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_never_starts_a_new_session_when_unverified_state_lacks_a_video_id(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", {"status": "unverified"})
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("STATE_UNREADABLE")
    assert transport.requests == []


def test_upload_refuses_a_null_receipt(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    (episode_dir / "youtube").mkdir(parents=True, exist_ok=True)
    (episode_dir / "youtube" / "receipt.json").write_text("null", encoding="utf-8")
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("RECEIPT_UNREADABLE")
    assert transport.requests == []


def test_upload_refuses_a_partial_verified_receipt(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "receipt.json",
        {"status": "verified", "video_id": VIDEO_ID, "channel_id": CHANNEL_ID},
    )
    transport = success_transport()
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("RECEIPT_UNREADABLE")
    assert transport.requests == []


def test_upload_rechecks_before_bytes_when_approval_changes_during_token_exchange(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)

    def revoke():
        set_decision(episode_dir, "revision_requested")
        return Resp(200, {"access_token": TOKEN})

    transport = Transport(
        [
            revoke,
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"
    assert len(transport.requests) == 2
    assert all(request.method != "PUT" for request in transport.requests)
    assert not (episode_dir / "youtube" / "state.json").exists()
    assert not (episode_dir / "youtube" / "receipt.json").exists()
    assert not (episode_dir / "youtube" / "upload.lock").exists()


def test_upload_rechecks_before_bytes_when_approval_changes_during_reconciliation(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))

    def revoke():
        set_decision(episode_dir, "revision_requested")
        return Resp(308, headers={"Range": "bytes=0-9"})

    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            revoke,
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value) == "APPROVAL_REQUIRED"
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)
    state = read_json(episode_dir / "youtube" / "state.json")
    assert state["status"] == "ambiguous"
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_rejects_a_non_contiguous_committed_range_on_resume(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": "bytes=0-9,20-29"}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_STALLED")
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_rejects_a_committed_range_that_does_not_start_at_zero(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": "bytes=5-9"}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_STALLED")
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)


def test_upload_rejects_a_regressing_committed_range_on_resume(tmp_path, monkeypatch):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(
        episode_dir / "youtube" / "state.json",
        stored_state(digest, bytes_sent=15),
    )
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308, headers={"Range": "bytes=0-9"}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_STATE_INVALID")
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)
    assert not (episode_dir / "youtube" / "receipt.json").exists()


def test_upload_refuses_a_status_query_without_a_range_when_bytes_were_recorded(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, digest = ready_episode(tmp_path)
    write_json(episode_dir / "youtube" / "state.json", stored_state(digest))
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(308),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UPLOAD_STATE_INVALID")
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)


@pytest.mark.parametrize(
    "location",
    [
        "https://user:pass@www.googleapis.com/upload/youtube/v3/videos?upload_id=x",
        "https://www.googleapis.com:8443/upload/youtube/v3/videos?upload_id=x",
        "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=x#fragment",
        "https://www.googleapis.com/elsewhere?upload_id=x",
    ],
)
def test_upload_refuses_a_session_uri_that_is_not_a_youtube_upload_endpoint(
    tmp_path, monkeypatch, location
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": location}),
            Resp(200, {"id": VIDEO_ID}),
            Resp(
                200,
                {
                    "items": [
                        {
                            "id": VIDEO_ID,
                            "snippet": {"channelId": CHANNEL_ID},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            ),
        ]
    )
    with pytest.raises(PolicyError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    assert str(excinfo.value).startswith("UNTRUSTED_UPLOAD_HOST")
    assert len(transport.requests) == 3
    assert all(not (request.method == "PUT" and request.data) for request in transport.requests)
    assert not (episode_dir / "youtube" / "state.json").exists()


def test_upload_transport_error_does_not_leak_the_access_token_or_session_uri(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    episode_dir, ch, _digest = ready_episode(tmp_path)
    transport = Transport(
        [
            Resp(200, {"access_token": TOKEN}),
            Resp(200, {"items": [{"id": CHANNEL_ID}]}),
            Resp(200, headers={"Location": SESSION}),
            OSError(f"connection reset while posting with {TOKEN} to {SESSION}"),
        ]
    )
    with pytest.raises(youtube.UploadError) as excinfo:
        youtube.upload(episode_dir, EPISODE, ch, CONFIG, transport=transport)
    message = str(excinfo.value)
    assert message.startswith("UPLOAD_AMBIGUOUS")
    assert TOKEN not in message
    assert "SESSION_SECRET" not in message
    assert read_json(episode_dir / "youtube" / "state.json")["status"] == "ambiguous"


def test_preflight_refuses_a_channel_whose_platforms_do_not_include_youtube(
    tmp_path, monkeypatch
):
    set_env(monkeypatch)
    ch = channel(platforms=["tiktok"])
    episode_dir, ch, _digest = ready_episode(tmp_path, ch)
    with pytest.raises(PolicyError) as excinfo:
        youtube.preflight(episode_dir, EPISODE, ch, CONFIG)
    assert str(excinfo.value).startswith("PLATFORM_NOT_ENABLED")
