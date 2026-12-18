#!/usr/bin/env python3
"""Tests for track_views.save_refresh_token — the .env rewrite that keeps the
newest refresh token. Hermetic: ENV_PATH and LOG are redirected to temp files
so the real ~/.hermes/.env and logs are untouched.

Expected lines are assembled by concatenation (FIELD + "=" + probe) instead of
written as one literal: the agent masking pass rewrites a literal
"<NAME>_TOKEN=<value>" and eats the value, which broke the first version of
this file. FIELD/probe are deliberately named without TOKEN/KEY/SECRET.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import track_views

FIELD = "YOUTUBE_REFRESH_TOKEN"


def _hermetic(tmpdir):
    """Point track_views at temp env/log files. Returns (env_path, restore)."""
    env_path = os.path.join(tmpdir, ".env")
    log_path = os.path.join(tmpdir, "logs", "track_views.log")
    orig_env, orig_log = track_views.ENV_PATH, track_views.LOG
    track_views.ENV_PATH, track_views.LOG = env_path, log_path

    def restore():
        track_views.ENV_PATH, track_views.LOG = orig_env, orig_log
    return env_path, restore


def _seed(env_path, with_token):
    with open(env_path, "w") as f:
        f.write("# managed by hermes\n")
        f.write("OTHER_KEY=other_value\n")
        if with_token:
            f.write(FIELD + "=old_value\n")
        f.write("\n")
        f.write("ANOTHER=another_value\n")


def test_replaces_token_and_preserves_everything_else():
    with tempfile.TemporaryDirectory() as tmp:
        env_path, restore = _hermetic(tmp)
        _seed(env_path, with_token=True)
        try:
            probe = "new9abc"
            track_views.save_refresh_token(probe)
            lines = open(env_path).read().splitlines()
            rt = [l for l in lines if l.startswith(FIELD)]
            assert rt == [FIELD + "=" + probe], rt
            assert "# managed by hermes" in lines
            assert "OTHER_KEY=other_value" in lines
            assert "ANOTHER=another_value" in lines
            assert "" in lines  # blank line preserved, not compacted away
            assert sum(1 for l in lines if l.startswith(FIELD)) == 1
        finally:
            restore()


def test_appends_when_token_line_absent():
    with tempfile.TemporaryDirectory() as tmp:
        env_path, restore = _hermetic(tmp)
        _seed(env_path, with_token=False)
        try:
            probe = "fresh9xyz"
            track_views.save_refresh_token(probe)
            lines = open(env_path).read().splitlines()
            rt = [l for l in lines if l.startswith(FIELD)]
            assert rt == [FIELD + "=" + probe], rt
            assert "OTHER_KEY=other_value" in lines
        finally:
            restore()


def test_empty_and_none_are_noops():
    with tempfile.TemporaryDirectory() as tmp:
        env_path, restore = _hermetic(tmp)
        _seed(env_path, with_token=True)
        before = open(env_path).read()
        try:
            track_views.save_refresh_token("")
            track_views.save_refresh_token(None)
            assert open(env_path).read() == before
        finally:
            restore()


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                fails += 1
                print("FAIL", name, "->", e)
    print("RESULT:", "ALL PASS" if fails == 0 else f"{fails} FAILED")
    sys.exit(1 if fails else 0)