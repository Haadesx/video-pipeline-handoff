"""T1 manifest: creation, schema validation, hashing, staleness, events, lock."""

from __future__ import annotations

import json
import os

import pytest

from videofactory import manifest as mf


def _write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_create_episode_creates_dirs_and_schema_valid_manifest(config):
    path, manifest = mf.create_episode(
        config.episodes_dir,
        "demo",
        "retry loops",
        config.stages,
        spec=mf.default_spec(fps=config.fps),
        schema=mf.load_schema(config.schema_path),
    )
    assert (path / mf.MANIFEST_NAME).is_file()
    for sub in ("sources", "assets", "audio", "work"):
        assert (path / sub).is_dir()

    on_disk = json.loads((path / mf.MANIFEST_NAME).read_text(encoding="utf-8"))
    assert on_disk["schema"] == mf.SCHEMA_VERSION
    assert on_disk["slug"] == "demo"
    assert on_disk["topic"] == "retry loops"
    assert on_disk["spec"] == {"duration_s": 75, "aspect": "16:9", "fps": 30, "preset": "final"}
    assert list(on_disk["stages"]) == list(config.stages)
    assert {e["status"] for e in on_disk["stages"].values()} == {"pending"}
    assert all(e["attempts"] == 0 for e in on_disk["stages"].values())
    # schema validation is a real check, not a no-op
    mf.validate_document(on_disk, mf.load_schema(config.schema_path))


def test_episode_new_refuses_existing(config):
    mf.create_episode(
        config.episodes_dir, "demo", "", config.stages,
        spec=mf.default_spec(fps=config.fps), schema=mf.load_schema(config.schema_path),
    )
    with pytest.raises(mf.EpisodeExists) as exc:
        mf.create_episode(
            config.episodes_dir, "demo", "", config.stages,
            spec=mf.default_spec(fps=config.fps), schema=mf.load_schema(config.schema_path),
        )
    assert "already exists" in str(exc.value)


def test_invalid_slug_rejected(config):
    with pytest.raises(mf.ManifestError) as exc:
        mf.create_episode(
            config.episodes_dir, "Bad Slug", "", config.stages,
            spec=mf.default_spec(fps=config.fps), schema=mf.load_schema(config.schema_path),
        )
    assert "invalid slug" in str(exc.value)


def test_missing_manifest_error(config):
    with pytest.raises(mf.MissingManifest) as exc:
        mf.load_manifest(config.episodes_dir / "ghost", schema=mf.load_schema(config.schema_path))
    assert "no manifest" in str(exc.value).lower()


def test_corrupt_manifest_error(episode, config):
    path, _ = episode
    (path / mf.MANIFEST_NAME).write_text("{ this is not json", encoding="utf-8")
    with pytest.raises(mf.CorruptManifest) as exc:
        mf.load_manifest(path, schema=mf.load_schema(config.schema_path))
    assert "not valid JSON" in str(exc.value)


def test_schema_rejects_unknown_status(episode, config):
    _, manifest = episode
    manifest["stages"]["PLAN"]["status"] = "finished"
    with pytest.raises(mf.SchemaError) as exc:
        mf.validate_document(manifest, mf.load_schema(config.schema_path))
    assert "PLAN" in str(exc.value) and "status" in str(exc.value)


def test_schema_rejects_unknown_top_level_key(episode, config):
    _, manifest = episode
    manifest["surprise"] = True
    with pytest.raises(mf.SchemaError) as exc:
        mf.validate_document(manifest, mf.load_schema(config.schema_path))
    assert "surprise" in str(exc.value)


def test_schema_accepts_narrate_audio_fields(episode, config):
    _, manifest = episode
    entry = manifest["stages"]["NARRATE"]
    entry["audio_samples"] = 108000
    entry["sample_rate"] = 48000
    entry["start_frame"] = 0
    entry["duration_frames"] = 2250
    mf.validate_document(manifest, mf.load_schema(config.schema_path))


def test_schema_rejects_bad_narrate_field_type(episode, config):
    _, manifest = episode
    manifest["stages"]["NARRATE"]["sample_rate"] = "48k"
    with pytest.raises(mf.SchemaError) as exc:
        mf.validate_document(manifest, mf.load_schema(config.schema_path))
    assert "sample_rate" in str(exc.value)


def test_sha256_file(tmp_path):
    target = _write(tmp_path / "a.txt", "hello")
    assert mf.sha256_file(target) == (
        "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    )
    assert mf.sha256_file(tmp_path / "missing.txt") is None
    assert mf.sha256_file(tmp_path) is None


def test_save_manifest_is_atomic(episode, monkeypatch):
    path, manifest = episode
    before = (path / mf.MANIFEST_NAME).read_text(encoding="utf-8")

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(mf.os, "replace", boom)
    manifest["topic"] = "changed"
    with pytest.raises(OSError):
        mf.save_manifest(path, manifest)
    assert (path / mf.MANIFEST_NAME).read_text(encoding="utf-8") == before
    assert [p.name for p in path.iterdir() if p.name.startswith(".manifest.")] == []


def test_save_manifest_roundtrip_is_byte_identical(episode):
    path, manifest = episode
    mf.save_manifest(path, manifest)
    first = (path / mf.MANIFEST_NAME).read_bytes()
    reloaded = mf.load_manifest(
        path, schema=mf.load_schema(path.parent.parent / "schema" / "manifest.schema.json")
    )
    mf.save_manifest(path, reloaded)
    assert (path / mf.MANIFEST_NAME).read_bytes() == first


def test_mark_done_records_input_and_output_hashes(episode):
    path, manifest = episode
    _write(path / "sources" / "ingest.json", "source material")
    mf.mark_done(path, manifest, "INGEST", artifact="sources/ingest.json")
    _write(path / "plan.md", "the plan")
    entry = mf.mark_done(path, manifest, "PLAN", artifact="plan.md")

    assert entry["status"] == "done"
    assert entry["artifact"] == "plan.md"
    assert entry["sha256"] == mf.sha256_file(path / "plan.md")
    assert entry["outputs"] == {"plan.md": mf.sha256_file(path / "plan.md")}
    assert entry["inputs"] == {"INGEST": mf.sha256_file(path / "sources" / "ingest.json")}
    assert entry["attempts"] == 0  # mark_done does not invent attempts


def test_mark_done_hashes_every_declared_output(episode):
    path, manifest = episode
    _write(path / "work" / "composition" / "index.html", "<html></html>")
    _write(path / "work" / "composition" / "scene-01.html", "<div></div>")
    entry = mf.mark_done(
        path, manifest, "COMPOSE",
        artifact="work/composition/index.html",
        outputs=("work/composition/scene-01.html",),
    )
    assert set(entry["outputs"]) == {
        "work/composition/index.html",
        "work/composition/scene-01.html",
    }
    assert all(len(digest) == 64 for digest in entry["outputs"].values())


def test_mark_done_rejects_a_declared_output_that_is_missing(episode):
    path, manifest = episode
    with pytest.raises(mf.ManifestError) as exc:
        mf.mark_done(path, manifest, "RENDER", artifact="out/demo.mp4")
    assert "does not exist" in str(exc.value)


def test_begin_and_mark_failed_record_state_and_events(episode):
    path, manifest = episode
    mf.begin(path, manifest, "PLAN", provider="local")
    mf.mark_failed(path, manifest, "PLAN", error="RuntimeError: boom")

    entry = manifest["stages"]["PLAN"]
    assert entry["attempts"] == 1
    assert entry["status"] == "failed"
    assert entry["error"] == "RuntimeError: boom"

    events = [json.loads(line) for line in (path / mf.EVENTS_NAME).read_text().splitlines()]
    assert [e["event"] for e in events] == ["stage_started", "stage_failed"]
    assert all(e["stage"] == "PLAN" for e in events)
    assert all("at" in e for e in events)


def test_completion_event_is_appended_for_each_done_stage(episode):
    path, manifest = episode
    _write(path / "plan.md", "plan")
    mf.begin(path, manifest, "PLAN", provider="local")
    mf.save_manifest(path, manifest)
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md", cost_usd=0.25)

    events = [json.loads(line) for line in (path / mf.EVENTS_NAME).read_text().splitlines()]
    completed = [e for e in events if e["event"] == "stage_completed"]
    assert len(completed) == 1
    event = completed[0]
    assert event["stage"] == "PLAN"
    assert event["sha256"] == mf.sha256_file(path / "plan.md")
    assert event["outputs"] == {"plan.md": mf.sha256_file(path / "plan.md")}
    assert event["cost_usd"] == 0.25


def test_refresh_marks_downstream_stale(episode, config):
    path, manifest = episode
    _write(path / "sources" / "ingest.json", "v1")
    mf.mark_done(path, manifest, "INGEST", artifact="sources/ingest.json")
    _write(path / "plan.md", "plan v1")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md")
    _write(path / "audio" / "narration.wav", "wav v1")
    mf.mark_done(path, manifest, "NARRATE", artifact="audio/narration.wav")
    assert manifest["stages"]["NARRATE"]["status"] == "done"

    _write(path / "sources" / "ingest.json", "v2 — different")
    transitions = mf.refresh(path, manifest, order=config.stages, timeout_s=config.stage_timeout_s)

    assert ("NARRATE", "done", "stale") in transitions
    assert manifest["stages"]["NARRATE"]["status"] == "stale"
    assert manifest["stages"]["PLAN"]["status"] == "stale"


def test_refresh_leaves_a_clean_pipeline_alone(episode, config):
    path, manifest = episode
    _write(path / "sources" / "ingest.json", "v1")
    mf.mark_done(path, manifest, "INGEST", artifact="sources/ingest.json")
    _write(path / "plan.md", "plan")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md")

    assert mf.refresh(path, manifest, order=config.stages, timeout_s=60) == []
    assert manifest["stages"]["PLAN"]["status"] == "done"


def test_refresh_marks_a_missing_artifact_stale(episode, config):
    path, manifest = episode
    artifact = _write(path / "plan.md", "plan")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md")
    artifact.unlink()
    transitions = mf.refresh(path, manifest, order=config.stages, timeout_s=60)
    assert ("PLAN", "done", "stale") in transitions


def test_refresh_marks_a_timed_out_running_stage_stale(episode, config):
    path, manifest = episode
    manifest["stages"]["PLAN"]["status"] = "running"
    manifest["stages"]["PLAN"]["started_at"] = "2020-01-01T00:00:00Z"
    transitions = mf.refresh(path, manifest, order=config.stages, timeout_s=60)
    assert ("PLAN", "running", "stale") in transitions
    assert manifest["stages"]["PLAN"]["status"] == "stale"


def test_spend_sums_stage_costs(episode):
    path, manifest = episode
    _write(path / "plan.md", "p")
    mf.mark_done(path, manifest, "PLAN", artifact="plan.md", cost_usd=0.125)
    _write(path / "out.mp4", "v")
    mf.mark_done(path, manifest, "RENDER", artifact="out.mp4", cost_usd=0.375)
    assert mf.spend(manifest) == 0.5


def test_cumulative_spend_across_episodes(config):
    for slug, cost in (("a", 0.25), ("b", 0.5)):
        path = config.episodes_dir / slug
        path.mkdir(parents=True)
        manifest = mf.new_manifest(slug, "", config.stages, spec=mf.default_spec(fps=30))
        manifest["stages"]["PLAN"]["cost_usd"] = cost
        mf.save_manifest(path, manifest)
    assert mf.cumulative_spend(config.episodes_dir) == 0.75


def test_lock_refuses_a_live_holder(episode):
    path, _ = episode
    with mf.EpisodeLock(path):
        with pytest.raises(mf.EpisodeLocked) as exc:
            mf.EpisodeLock(path).acquire()
        assert "LOCKED" in str(exc.value)
    assert not (path / mf.LOCK_NAME).exists()


def test_lock_can_be_reacquired_after_release(episode):
    path, _ = episode
    with mf.EpisodeLock(path):
        pass
    with mf.EpisodeLock(path):
        assert (path / mf.LOCK_NAME).is_file()
    assert not (path / mf.LOCK_NAME).exists()


def test_lock_replaces_a_dead_holders_file(episode):
    path, _ = episode
    (path / mf.LOCK_NAME).write_text(json.dumps({"pid": 999999, "at": "2020-01-01T00:00:00Z"}))
    with mf.EpisodeLock(path):
        assert json.loads((path / mf.LOCK_NAME).read_text())["pid"] == os.getpid()
    assert not (path / mf.LOCK_NAME).exists()
