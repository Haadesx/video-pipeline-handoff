"""The settings files and the backends layer: which file is read, how overlays fold, which backend is chosen,
that replay answers the same every time, that a voice behind a command works, and that no host or model is written into the code.

python3 -m pytest -q tests/test_backends.py    Offline, a few seconds. Never reads a key and never opens a connection.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import wave
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from factory import backends, config, llm  # noqa: E402


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) if not isinstance(data, str) else data)
    return path


def using(**blocks):
    """Run with these backends in the settings (and only those), restored afterwards."""
    return mock.patch.dict(backends.CFG, {"backends": blocks})


# ---------------------------------------------------------------- which settings file

def test_local_file_wins_over_config_json(tmp_path, monkeypatch):
    monkeypatch.delenv("SF_CONFIG", raising=False)
    write(tmp_path / "config.json", {"x": 1})
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert config.chosen() == tmp_path / "config.json"
    write(tmp_path / "config.local.json", {"x": 2})
    assert config.chosen() == tmp_path / "config.local.json"


def test_sf_config_wins_and_resolves_against_cwd_then_root(tmp_path, monkeypatch):
    write(tmp_path / "config.local.json", {})
    write(tmp_path / "profiles/p.json", {})
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.chdir(ROOT / "tests")  # not tmp_path: the name is found under ROOT
    monkeypatch.setenv("SF_CONFIG", "profiles/p.json")
    assert config.chosen() == (tmp_path / "profiles/p.json").resolve()
    monkeypatch.setenv("SF_CONFIG", str(tmp_path / "nowhere.json"))
    with pytest.raises(config.ConfigError, match="does not exist"):
        config.chosen()


def test_sf_config_reaches_a_fresh_process(tmp_path):
    p = write(tmp_path / "mine.json", {"probe": "from-mine", "backends": {"llm": "replay"}})
    out = subprocess.run([sys.executable, "-c", "from factory import config; print(config.SOURCE.name, config.CFG['probe'])"],
                         cwd=ROOT, env={**os.environ, "SF_CONFIG": str(p)}, capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["mine.json", "from-mine"], out.stderr


# ---------------------------------------------------------------- overlays

def test_extends_merges_nested_blocks_and_null_removes(tmp_path, monkeypatch):
    write(tmp_path / "base.json", {"a": {"b": 1, "c": 2}, "d": 1, "e": 5, "list": [1, 2]})
    monkeypatch.setenv("SF_TEST_DIR", str(tmp_path))
    child = write(tmp_path / "sub/child.json", {"extends": "$SF_TEST_DIR/base.json", "a": {"b": 9}, "e": None, "list": [3]})
    assert config.read(child) == {"a": {"b": 9, "c": 2}, "d": 1, "list": [3]}


def test_extends_a_list_in_order_and_relative_to_the_file(tmp_path):
    write(tmp_path / "one.json", {"k": 1, "only_one": True})
    write(tmp_path / "two.json", {"k": 2})
    top = write(tmp_path / "top.json", {"extends": ["one.json", "two.json"], "mine": True})
    assert config.read(top) == {"k": 2, "only_one": True, "mine": True}


def test_extends_in_a_circle_is_an_error_not_a_hang(tmp_path):
    write(tmp_path / "a.json", {"extends": "b.json"})
    write(tmp_path / "b.json", {"extends": "a.json"})
    with pytest.raises(config.ConfigError, match="circle"):
        config.read(tmp_path / "a.json")


def test_bad_json_names_the_file(tmp_path):
    p = write(tmp_path / "bad.json", "{nope")
    with pytest.raises(config.ConfigError, match="bad.json"):
        config.read(p)


def test_shipped_profiles_fold_and_hold_no_secret():
    for p in sorted((ROOT / "profiles").glob("*.json")):
        raw = p.read_text()
        assert not re.search(r"(sk-[A-Za-z0-9]{8,}|Bearer\s+\S{8,}|\"api_key\"\s*:)", raw), p
        data = json.loads(raw)
        assert "backends" in data, p
        for kind, s in data["backends"].items():
            if isinstance(s, dict) and "api_key_env" in s:
                assert re.fullmatch(r"[A-Z][A-Z0-9_]*", s["api_key_env"]), (p, "api_key_env is a variable NAME")


# ---------------------------------------------------------------- choosing a backend

def test_backend_chosen_by_name():
    with using(llm={"use": "replay"}, vision="none", tts={"use": "none"}, image={"use": "none"}, video={"use": "none"}, depth={"use": "none"}):
        assert isinstance(backends.llm(), backends.Replay)
        assert isinstance(backends.vision(), backends.Off) and backends.vision_off()
        assert isinstance(backends.tts(), backends.NoVoice)
        assert isinstance(backends.image(), backends.NoImage)
        assert isinstance(backends.video(), backends.NoVideo)
        assert isinstance(backends.depth(), backends.NoDepth)
    with using(llm={"use": "replay"}, vision={"use": "llm"}):
        assert backends.vision() is backends.llm()


def test_unknown_backend_lists_the_valid_ones():
    with using(llm={"use": "nope"}):
        with pytest.raises(config.ConfigError) as e:
            backends.llm()
    assert 'backends.llm.use is "nope"' in str(e.value) and "openai_compat, replay" in str(e.value)
    with using(tts={"use": "espeak"}):
        with pytest.raises(config.ConfigError, match="command, none, piper, qwen_local, replay"):
            backends.tts()
    with using(image={"model": "x"}):
        with pytest.raises(config.ConfigError, match='needs "use"'):
            backends.image()


def test_old_settings_blocks_still_read_as_backends():
    old = {"model": {"base_url": "http://example.invalid/v1", "name": "m", "key_cmd": "true"}, "art": {"world_cmd": "paint {out}"}}
    with mock.patch.dict(backends.CFG, old):
        backends.CFG.pop("backends", None)
        assert backends.spec("llm")["use"] == "openai_compat" and backends.spec("llm")["model"] == "m"
        assert backends.spec("vision") == {"use": "llm"}
        assert backends.spec("image")["use"] == "command"
        assert backends.spec("video") == {"use": "none"}


def test_openai_compat_missing_key_and_unreachable_are_told_fast():
    s = {"use": "openai_compat", "base_url": "http://127.0.0.1:9/v1", "model": "m", "api_key_env": "SF_TEST_NO_SUCH_KEY",
         "timeout_connect": 2, "on_unreachable": "fail"}
    voice = {"use": "command", "cmd": f"{sys.executable} -c pass {{text}} {{out}}"}
    with using(llm=s, vision="none", tts=voice, image="none", depth="none"), mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("SF_TEST_NO_SUCH_KEY", None)
        problems, _ = backends.preflight()
        assert any("SF_TEST_NO_SUCH_KEY" in p for p in problems)
        os.environ["SF_TEST_NO_SUCH_KEY"] = "dummy"
        problems, (unreachable, _) = backends.preflight()
        assert not problems and "127.0.0.1:9" in unreachable


# ---------------------------------------------------------------- replay

def test_replay_is_deterministic_and_prefers_the_exact_answer(tmp_path):
    msgs = [{"role": "user", "content": "how does a fridge work"}]
    key = backends.fingerprint("story", msgs)
    assert key == backends.fingerprint("story", [dict(m) for m in msgs])
    assert key != backends.fingerprint("story", [{"role": "user", "content": "how does a kettle work"}])
    assert key != backends.fingerprint("other", msgs)
    pic = lambda b: [{"role": "user", "content": [{"type": "text", "text": "x"}, {"type": "image_url", "image_url": {"url": "data:" + b}}]}]
    assert backends.fingerprint("v", pic("aa")) != backends.fingerprint("v", pic("bb"))

    write(tmp_path / "story/default.txt", "any question")
    write(tmp_path / f"story/{key}.txt", "this question")
    r = backends.Replay({"use": "replay", "dir": str(tmp_path)}, "llm")
    answers = {r.complete("story", msgs, 100, 0.5, None, 60, "")[0] for _ in range(3)}
    assert answers == {"this question"}
    assert r.complete("story", [{"role": "user", "content": "else"}], 100, 0.5, None, 60, "")[0] == "any question"
    strict = backends.Replay({"use": "replay", "dir": str(tmp_path), "strict": True}, "llm")
    with pytest.raises(backends.Offline, match="no answer"):
        strict.complete("story", [{"role": "user", "content": "else"}], 100, 0.5, None, 60, "")


def test_ask_json_through_replay_returns_the_fixture(tmp_path):
    write(tmp_path / "plan/default.json", {"parts": [1, 2, 3]})
    with using(llm={"use": "replay", "dir": str(tmp_path)}):
        assert llm.ask_json("plan", "anything") == {"parts": [1, 2, 3]}
        assert llm.ask_json("plan", "anything else") == {"parts": [1, 2, 3]}
        with pytest.raises(backends.Offline):
            llm.ask("topics", "none recorded for this stage")


# ---------------------------------------------------------------- a voice behind a command

FAKE_VOICE = textwrap.dedent("""
    import math, struct, sys, wave
    out, text = sys.argv[1], sys.argv[2]
    rate, secs = 16000, 0.06 * len(text) + 0.2
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(int(rate * secs))))
""")


def test_command_tts_fills_the_template_and_builds_a_clock(tmp_path):
    script = write(tmp_path / "fake_voice.py", FAKE_VOICE)
    s = {"use": "command", "cmd": f"{sys.executable} {script} {{out}} {{text}}", "align": "estimate"}
    shots = [{"say": "Your fridge cannot make cold. It moves heat.", "tone": "hook"}, {"say": "The coils at the back get warm."}]
    with using(tts=s):
        voice = backends.tts()
        assert isinstance(voice, backends.CommandTTS) and voice.missing() == []
        clock = voice.narrate(shots, tmp_path)
    assert len(clock) == 2
    assert [w["text"] for w in clock[0]["words"]] == "Your fridge cannot make cold. It moves heat.".split()
    starts = [w["start"] for w in clock[0]["words"]]
    assert starts == sorted(starts) and starts[-1] < clock[0]["dur"]
    assert clock[1]["start"] == pytest.approx(clock[0]["dur"], abs=1e-3)
    with wave.open(str(tmp_path / "narration.wav")) as w:
        assert abs(w.getnframes() / w.getframerate() - (clock[1]["start"] + clock[1]["dur"])) < 0.05


def test_command_tts_needs_a_cmd_and_reports_a_missing_program():
    with pytest.raises(config.ConfigError, match="needs cmd"):
        backends.CommandTTS({"use": "command"}, "tts")
    assert backends.CommandTTS({"use": "command", "cmd": "/no/such/voice {text} {out}"}, "tts").missing() == ["/no/such/voice"]


def test_fill_keeps_text_as_one_argument():
    assert backends.fill("say --text {text} -o {out}", text="two words; rm -rf /", out="a b.wav") == ["say", "--text", "two words; rm -rf /", "-o", "a b.wav"]


# ---------------------------------------------------------------- nothing about the machines in the code

HOSTS = [r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", r":11500\b", r":8188\b", r":4000\b", r"tailscale", r"\.ts\.net"]
MODELS = [r"qwen\d", r"basalt", r"abliterated", r"uncensored", r"gpt-\d", r"claude-\d", r"claude-(opus|sonnet|haiku)", r"llama-?\d",
          r"mistral-", r"deepseek-", r"(?i:krea2)", r"gemma-?\d"]


def test_no_host_port_or_model_name_in_factory_code():
    found = []
    for p in sorted((ROOT / "factory").rglob("*.py")):
        for n, line in enumerate(p.read_text().splitlines(), 1):
            for pat in HOSTS + MODELS:
                if re.search(pat, line, re.I if pat in HOSTS else 0):
                    found.append(f"{p.relative_to(ROOT)}:{n}: {pat}")
    assert not found, "write these in a settings file instead:\n" + "\n".join(found)
