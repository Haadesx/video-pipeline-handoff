import importlib.util
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, "src")
spec = importlib.util.spec_from_file_location("yt_tests", "tests/test_cf_youtube_private.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

from contentfactory import youtube

for name, value in m.ENV.items():
    os.environ[name] = value

with tempfile.TemporaryDirectory(dir=pathlib.Path(".cache")) as tmp:
    episode_dir, ch, digest = m.ready_episode(pathlib.Path(tmp))
    m.write_json(episode_dir / "youtube" / "state.json", m.stored_state(digest))
    m.set_decision(episode_dir, "revision_requested")
    preflight_outcome = None
    try:
        youtube.preflight(episode_dir, m.EPISODE, ch, m.CONFIG)
        preflight_outcome = "READY_FOR_UPLOAD"
    except Exception as exc:
        preflight_outcome = f"refused {type(exc).__name__}: {exc}"
    transport = m.resume_transport()
    try:
        result = youtube.upload(
            episode_dir, m.EPISODE, ch, m.CONFIG, transport=transport, log=lambda _l: None
        )
        outcome = f"returned {result.get('status')}"
    except Exception as exc:
        outcome = f"refused {type(exc).__name__}: {exc}"
    video_puts = [len(r.data) for r in transport.requests if r.method == "PUT" and r.data]
    print("preflight:", preflight_outcome)
    print("upload:", outcome)
    print("transport_requests:", len(transport.requests))
    print("video_byte_puts:", video_puts)
    print("receipt_exists:", (episode_dir / "youtube" / "receipt.json").exists())
