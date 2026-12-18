"""Every model the factory calls, chosen by name in the settings. No stage knows a host, a port, a model or a key.

    "backends": {
      "llm":    {"use": "openai_compat" | "replay", ...},
      "vision": {"use": "llm" | "openai_compat" | "replay" | "none", ...},
      "tts":    {"use": "qwen_local" | "piper" | "command" | "replay", ...},
      "image":  {"use": "command" | "none", ...},
      "video":  {"use": "command" | "none", ...},
      "depth":  {"use": "kit" | "command" | "none", ...}
    }

docs/BACKENDS.md lists every key. A settings file without "backends" still works: the old "model", "voice" and
art.world_cmd blocks are read as openai_compat, qwen_local and command.
"""
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import requests

from .config import CFG, ROOT, SOURCE, ConfigError


class ModelError(RuntimeError):
    """A model did not give a usable answer. Stages retry, skip or wait on it."""


class Offline(ModelError):
    """This backend cannot answer here by design (switched off, or nothing was recorded). Never an outage, so nobody waits for it."""


class Unavailable(RuntimeError):
    """A picture, a film or a depth map cannot be made with the backends of this settings file."""


def expand(value):
    """A setting with $NAME or ${NAME} in it, read from the environment. Unset names leave it empty."""
    if not isinstance(value, str):
        return value
    out = os.path.expandvars(value)
    return "" if "$" in out else os.path.expanduser(out)


def fill(template, **values):
    """A command template, a list or one string, with {name} filled in. A string is split first, so a filled value is
    always exactly one argument and never passes through a shell."""
    if not template:
        raise ConfigError("the command template is empty")
    args = shlex.split(template) if isinstance(template, str) else [str(a) for a in template]
    out = []
    for a in args:
        for k, v in values.items():
            a = a.replace("{" + k + "}", str(v))
        out.append(expand(a) if a.startswith(("$", "~")) else a)
    return out


def run(args, timeout, what, env=None):
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})})
    except FileNotFoundError:
        raise RuntimeError(f"{what}: the program {args[0]} does not exist") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{what}: no result after {timeout} s") from None
    if done.returncode:
        raise RuntimeError(f"{what} failed (exit {done.returncode}): {(done.stdout + done.stderr)[-600:]}")
    return done


def where(path):
    """A path from the settings: absolute, or under the factory's folder."""
    p = Path(expand(str(path)))
    return p if p.is_absolute() else ROOT / p


# ---------------------------------------------------------------- what the settings say, old files included

def spec(kind):
    """The settings of one backend, with the older settings blocks read as backends when "backends" does not name it."""
    given = (CFG.get("backends") or {}).get(kind)
    if given is not None:
        if isinstance(given, str):
            return {"use": given}
        if not isinstance(given, dict) or "use" not in given:
            raise ConfigError(f'backends.{kind} needs "use": the name of a {kind} backend (config: {SOURCE})')
        return given
    m, v, art = CFG.get("model"), CFG.get("voice"), CFG.get("art") or {}
    if kind == "llm":
        if not m:
            raise ConfigError(f"no backends.llm and no old \"model\" block in {SOURCE}")
        return dict(use="openai_compat", base_url=m.get("base_url"), model=m.get("name"), key_cmd=m.get("key_cmd"), headers=m.get("headers") or {},
                    parallel=m.get("parallel", 4), usage_meter=True, on_unreachable="wait", double_price=m.get("double_price"),
                    usd_per_million=m.get("usd_per_million"))
    if kind == "vision":
        return {"use": "llm"}
    if kind == "tts":
        return {"use": "qwen_local", **(v or {})} if v else {"use": "none"}
    if kind == "image":
        return dict(use="command", cmd=art["world_cmd"], timeout=art.get("world_timeout", 1800)) if art.get("world_cmd") else {"use": "none"}
    if kind == "depth":
        return {"use": "kit"}
    return {"use": "none"}


_made, _made_lock = {}, threading.Lock()


def pick(kind, table):
    s = spec(kind)
    if s["use"] not in table:
        raise ConfigError(f'backends.{kind}.use is "{s["use"]}"; the {kind} backends are: {", ".join(sorted(table))} (config: {SOURCE})')
    key = (kind, json.dumps(s, sort_keys=True, default=str))
    with _made_lock:  # one object per setting, so a key read once or a voice loaded once is kept; a changed setting makes a new one
        if key not in _made:
            _made[key] = table[s["use"]](s, kind)
        return _made[key]


# ---------------------------------------------------------------- text and pictures in, text out

class OpenAICompat:
    """Any server that speaks the OpenAI chat-completions protocol: a local llama.cpp, vLLM, LiteLLM or SGLang, or a cloud host.

    base_url        up to and including /v1
    model           the model name the server knows
    api_key_env     the NAME of the environment variable that holds the key (never the key); leave out for none
    key_cmd         older way: a command that prints {"access_token": ...}
    headers         extra HTTP headers
    parallel        requests at once (4)
    timeout_connect seconds to wait for the server to answer at all (20)
    timeout_idle    longest silence between streamed chunks (150)
    retries         tries per ask (4)
    reasoning       send reasoning_effort when a stage asks for it (true)
    usage_meter     ask GET base_url/usage for the plan's limits before a film (OpenCode only; false)
    on_unreachable  "fail" (stop at once) or "wait" (wait out an outage, as the night run always did); default fail
    usd_per_million {input, cached, output} list prices, for the film's cost cap; leave out for a free server
    double_price    {utc_hours: [...]} hours at which no film starts
    record_dir      write every answer here as a replay fixture
    """

    def __init__(self, s, kind):
        self.s, self.kind = s, kind
        self.base_url = (expand(s.get("base_url")) or "").rstrip("/")
        self.model = s.get("model") or s.get("name")
        if not self.base_url or not self.model:
            raise ConfigError(f"backends.{kind} (openai_compat) needs base_url and model (config: {SOURCE})")
        self.headers = dict(s.get("headers") or {})
        self.parallel = int(s.get("parallel", 4))
        self.connect, self.idle = float(s.get("timeout_connect", 20)), float(s.get("timeout_idle", 150))
        self.retries = s.get("retries")
        self._key, self._lock = dict(value=None, until=0), threading.Lock()

    def label(self):
        return self.model

    def token(self):
        env = self.s.get("api_key_env")
        if env:
            value = os.environ.get(env)
            if not value:
                raise ConfigError(f"backends.{self.kind}: set the environment variable {env} to the key for {self.base_url} (it is read at run time and never written down)")
            return value
        if not self.s.get("key_cmd"):
            return ""
        with self._lock:
            if time.time() > self._key["until"]:
                try:
                    done = subprocess.run(self.s["key_cmd"], capture_output=True, text=True, timeout=60)
                    self._key.update(value=json.loads(done.stdout)["access_token"], until=time.time() + 600)
                except (subprocess.TimeoutExpired, OSError, ValueError, KeyError) as e:  # an outage like any other; never show its output
                    raise ModelError(f"the model sign-in command failed ({type(e).__name__}); run it by hand to see why") from None
            return self._key["value"]

    def forget_token(self):
        self._key["until"] = 0

    def auth(self, token):
        return {**self.headers, **({"Authorization": f"Bearer {token}"} if token else {})}

    def complete(self, stage, messages, max_tokens, temperature, effort, limit, token):
        """One request, streamed, so a long think never trips an idle timeout. Returns (text, usage, finish_reason)."""
        body = dict(model=self.model, messages=messages, max_tokens=max_tokens, temperature=temperature, stream=True, stream_options={"include_usage": True})
        if effort and self.s.get("reasoning", True):
            body["reasoning_effort"] = effort
        text, usage, finish, began, heard = [], {}, None, time.time(), 0
        # timeout_idle is the longest silence allowed between chunks, not the length of the reply
        with requests.post(self.base_url + "/chat/completions", json=body, headers=self.auth(token), stream=True, timeout=(self.connect, self.idle)) as r:
            if r.status_code != 200:
                if r.status_code == 401:
                    self.forget_token()
                raise ModelError(f"HTTP {r.status_code} from {self.base_url}: {r.text[:300]}")
            r.encoding = "utf-8"
            for line in r.iter_lines(decode_unicode=True):
                if time.time() - began > limit:  # keep-alive lines can otherwise hold a dead request open all night
                    late = ModelError(f"no finished reply after {limit} s")
                    late.usage = {"completion_tokens": round(heard / 2.9)}  # it was still paid for; measured, 2.9 characters make a token
                    raise late
                if not line or not line.startswith("data:") or line.strip() == "data: [DONE]":
                    continue
                event = json.loads(line[5:])
                if event.get("error"):
                    raise ModelError(str(event["error"])[:300])
                usage = event.get("usage") or usage
                for choice in event.get("choices") or []:
                    said = choice.get("delta") or {}
                    heard += len(said.get("content") or "") + len(said.get("reasoning_content") or "")
                    text.append(said.get("content") or "")
                    finish = choice.get("finish_reason") or finish
        text = "".join(text).strip()
        if self.s.get("record_dir") and text and finish != "length":
            out = where(self.s["record_dir"]) / stage / f"{fingerprint(stage, messages)}.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text)
        return text, usage, finish

    def reach(self):
        """"" when the server answers at all (any HTTP status), else why not. Takes at most timeout_connect."""
        try:
            requests.get(self.base_url + "/models", headers=self.headers, timeout=(self.connect, self.connect))
            return ""
        except requests.RequestException as e:
            return f"cannot reach {self.base_url} ({type(e).__name__}) within {self.connect:g} s"


def fingerprint(stage, messages):
    """The same question gives the same name: the stage, every text, and every picture by its bytes."""
    flat = []
    for m in messages:
        parts = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
        for p in parts:
            url = (p.get("image_url") or {}).get("url", "")
            flat.append([m["role"], p.get("text", ""), hashlib.sha256(url.encode()).hexdigest() if url else ""])
    return hashlib.sha256(json.dumps([stage, flat], ensure_ascii=False).encode()).hexdigest()[:16]


class Replay:
    """Answers from recorded files: no model, no key, no network, the same answer every time.

    dir     the fixtures folder (fixtures/replay): one folder per stage
    strict  true: only an exact match counts; false (default): a stage's default answer stands in for any question

    For stage S and a question with fingerprint H it returns dir/S/H.txt (or .json), else dir/S/default.txt (or .json).
    An openai_compat backend with record_dir writes these files.
    """
    parallel = 8
    retries = 1

    def __init__(self, s, kind):
        self.s, self.kind = s, kind
        self.dir = where(s.get("dir", "fixtures/replay"))

    def label(self):
        return f"replay:{self.dir.name}"

    def token(self):
        return ""

    def forget_token(self):
        pass

    def complete(self, stage, messages, max_tokens, temperature, effort, limit, token):
        key = fingerprint(stage, messages)
        for name in (key,) + (() if self.s.get("strict") else ("default",)):
            for ext in (".txt", ".json"):
                p = self.dir / stage / (name + ext)
                if p.exists():
                    return p.read_text().strip(), {}, "stop"
        raise Offline(f"replay has no answer for the stage {stage}: record one as {self.dir / stage / key}.txt" + ("" if self.s.get("strict") else f" or {self.dir / stage}/default.txt"))

    def reach(self):
        return "" if self.dir.is_dir() else f"the replay folder {self.dir} does not exist"


class Off:
    """No model here: whatever asks it is told so at once, and goes on without it."""
    parallel = 8
    retries = 1

    def __init__(self, s, kind):
        self.s, self.kind = s, kind

    def label(self):
        return "none"

    def token(self):
        return ""

    def forget_token(self):
        pass

    def complete(self, stage, *a, **k):
        raise Offline(f"backends.{self.kind} is none, so {stage} is skipped")

    def reach(self):
        return ""


LLMS = {"openai_compat": OpenAICompat, "replay": Replay}
VISIONS = {"openai_compat": OpenAICompat, "replay": Replay, "none": Off, "llm": None}


def llm():
    return pick("llm", LLMS)


def vision():
    """The critic that looks at pictures. "llm" (the default) is the text model, when it can see."""
    return llm() if spec("vision")["use"] == "llm" else pick("vision", VISIONS)


def vision_off():
    return spec("vision")["use"] == "none"


# ---------------------------------------------------------------- voice

class QwenLocal:
    """The owner's Mac voice: Qwen3-TTS in its own Python (factory/speak.py), Whisper for word times.
    python, model, name, instruct, speed, whisper, whisper_model: paths and voice, as the old "voice" block."""

    def __init__(self, s, kind):
        self.s = s

    def missing(self):
        return [str(self.s.get(k)) for k in ("python", "model", "whisper", "whisper_model") if not self.s.get(k) or not Path(expand(self.s[k])).exists()]

    def narrate(self, shots, folder):
        from . import voice
        s = self.s

        def speak(lines):
            voice.run([expand(s["python"]), Path(voice.__file__).with_name("speak.py")], timeout=900, env={"PATH": "/opt/homebrew/bin:/usr/bin:/bin"},
                      input=json.dumps(dict(model=expand(s["model"]), voice=s["name"], instruct=s.get("instruct", ""), lines=lines)))
        return voice.assemble(shots, folder, speak, voice.whisper(expand(s["whisper"]), expand(s["whisper_model"])), float(s.get("speed", 1.0)))


class CommandTTS:
    """Any voice behind a command, one sentence per call (Kokoro, Qwen3-TTS on the rig, a cloud voice through curl, ...).

    cmd       template; {text} {out} {voice} {speed} {instruct} are filled in; it writes {out} (any audio ffmpeg reads)
    voice, instruct, speed (1.0), timeout per sentence (300), env (extra environment)
    align     "estimate" (by word length, default) or "whisper" (then whisper and whisper_model are paths)
    """

    def __init__(self, s, kind):
        self.s = s
        if not s.get("cmd"):
            raise ConfigError(f"backends.tts (command) needs cmd, a template with {{text}} and {{out}} (config: {SOURCE})")

    def missing(self):
        first = fill(self.s["cmd"], text="", out="", voice="", speed="", instruct="")[0]
        gone = [first] if not (shutil.which(first) or Path(first).exists()) else []
        if self.s.get("align") == "whisper":
            gone += [str(self.s.get(k)) for k in ("whisper", "whisper_model") if not self.s.get(k) or not Path(expand(self.s[k])).exists()]
        return gone

    def narrate(self, shots, folder):
        from . import voice
        s = self.s

        def speak(lines):
            for line in lines:
                run(fill(s["cmd"], text=line["text"], out=line["out"], voice=s.get("voice", ""), speed=line["speed"], instruct=s.get("instruct", "")),
                    int(s.get("timeout", 300)), "the tts command", s.get("env"))
                if not Path(line["out"]).exists():
                    raise RuntimeError(f"the tts command wrote nothing at {line['out']}")
        align = voice.whisper(expand(s["whisper"]), expand(s["whisper_model"])) if s.get("align") == "whisper" else voice.estimate
        return voice.assemble(shots, folder, speak, align, float(s.get("speed", 1.0)))


class Piper:
    """A free local voice from PyPI, run by tools/standin_narrate.py (word times from the engine itself).

    python       a Python with piper-tts and the voice package installed (default: this one); $NAME is read from the environment
    voice_model, voice_config   an .onnx voice and its .json (default: the joe-us-piper-voice package, CC0)
    pace         speed factor on top of the script's tones (1.0)
    """

    def __init__(self, s, kind):
        self.s = s

    def python(self):
        return expand(self.s.get("python")) or sys.executable

    def missing(self):
        try:
            run([self.python(), "-c", "import piper_tts" + ("" if self.s.get("voice_model") else ", joe_us_piper_voice")], 60, "piper")
            return []
        except RuntimeError:
            return [f"piper-tts and joe-us-piper-voice in {self.python()} (pip install piper-tts joe-us-piper-voice, or set backends.tts.python)"]

    def narrate(self, shots, folder):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "script.json").write_text(json.dumps({"shots": shots}))
            voice = ["--voice-model", expand(self.s["voice_model"]), "--voice-config", expand(self.s.get("voice_config") or self.s["voice_model"] + ".json")] if self.s.get("voice_model") else []
            run([self.python(), ROOT / "tools/standin_narrate.py", d, *voice, "--pace", str(self.s.get("pace", 1.0))], 1800, "piper")
            shutil.copyfile(Path(d) / "narration.wav", Path(folder) / "narration.wav")
            return json.loads((Path(d) / "clock.json").read_text())["scenes"]


class ReplayTTS:
    """A narration that exists already: narration.wav and clock.json from dir, or from the film's own folder when dir is not set."""

    def __init__(self, s, kind):
        self.s = s

    def missing(self):
        d = self.s.get("dir")
        return [str(where(d) / n) for n in ("narration.wav", "clock.json") if not (where(d) / n).exists()] if d else []

    def narrate(self, shots, folder):
        src = where(self.s["dir"]) if self.s.get("dir") else Path(folder)
        if not (src / "narration.wav").exists() or not (src / "clock.json").exists():
            raise RuntimeError(f"tts replay: {src} has no narration.wav and clock.json to replay")
        if src.resolve() != Path(folder).resolve():
            shutil.copyfile(src / "narration.wav", Path(folder) / "narration.wav")
        clock = json.loads((src / "clock.json").read_text())
        scenes = clock["scenes"] if isinstance(clock, dict) else clock
        if len(scenes) != len(shots):
            raise RuntimeError(f"tts replay: {src}/clock.json has {len(scenes)} scenes for a script of {len(shots)} shots")
        return scenes


class NoVoice:
    def __init__(self, s, kind):
        pass

    def missing(self):
        return ["a voice: set backends.tts"]

    def narrate(self, shots, folder):
        raise Unavailable("backends.tts is none: no voice is set")


TTS = {"qwen_local": QwenLocal, "command": CommandTTS, "piper": Piper, "replay": ReplayTTS, "none": NoVoice}


def tts():
    return pick("tts", TTS)


# ---------------------------------------------------------------- pictures, films, depth

class CommandImage:
    """A picture from a command (a ComfyUI workflow through tools/comfy_paint.py, any local or cloud image model).

    cmd      template; {prompt} {negative} {out} {seed} {width} {height} are filled in; it writes a PNG at {out}
    timeout  seconds per picture (1800); env (extra environment)
    """
    use = "command"

    def __init__(self, s, kind):
        self.s = s
        if not s.get("cmd"):
            raise ConfigError(f"backends.image (command) needs cmd (config: {SOURCE})")

    def paint(self, prompt, negative, out, seed, width, height, timeout=None):
        run(fill(self.s["cmd"], prompt=prompt, negative=negative, out=out, seed=seed, width=width, height=height),
            int(timeout or self.s.get("timeout", 1800)), "the image command", self.s.get("env"))


class NoImage:
    use = "none"

    def __init__(self, s, kind):
        pass

    def paint(self, *a, **k):
        raise Unavailable("backends.image is none: no picture can be painted with these settings")


class CommandVideo:
    """A clip from a command (Wan, LTX, a cloud video model behind a client script).
    cmd: template with {prompt} {image} {out} {seconds} {seed} {width} {height}; timeout (3600); env."""
    use = "command"

    def __init__(self, s, kind):
        self.s = s
        if not s.get("cmd"):
            raise ConfigError(f"backends.video (command) needs cmd (config: {SOURCE})")

    def generate(self, prompt, out, image="", seconds=5, seed=0, width=1080, height=1920):
        run(fill(self.s["cmd"], prompt=prompt, image=image, out=out, seconds=seconds, seed=seed, width=width, height=height),
            int(self.s.get("timeout", 3600)), "the video command", self.s.get("env"))


class NoVideo:
    use = "none"

    def __init__(self, s, kind):
        pass

    def generate(self, *a, **k):
        raise Unavailable("backends.video is none: no clip can be generated with these settings")


class KitDepth:
    """The cutaway kit's tools/build_layers.py (its own depth model). python: art.layers_python; device: art.layers_device."""
    use = "kit"

    def __init__(self, s, kind):
        self.s = s

    def layers(self, image, out, n, device="auto", sign_check=False):
        from . import world  # world.kit is looked up at call time, so tests can stand in for it
        world.kit("build_layers.py", "--image", image, "--out", out, "--layers", n, "--device", self.s.get("device") or device,
                  *["--no-sign-check"] * (not sign_check))


class CommandDepth:
    """Depth layers from a command. cmd: template with {image} {out} {layers}; it writes {out}/layers.json and the layer PNGs
    as build_layers.py does ({"layers": [{"file": "layer_0.png", "center": 0.1}, ...]}, far to near). timeout (1800); env."""
    use = "command"

    def __init__(self, s, kind):
        self.s = s
        if not s.get("cmd"):
            raise ConfigError(f"backends.depth (command) needs cmd (config: {SOURCE})")

    def layers(self, image, out, n, device="auto", sign_check=False):
        Path(out).mkdir(parents=True, exist_ok=True)
        run(fill(self.s["cmd"], image=image, out=out, layers=n), int(self.s.get("timeout", 1800)), "the depth command", self.s.get("env"))


class NoDepth:
    use = "none"

    def __init__(self, s, kind):
        pass

    def layers(self, *a, **k):
        raise Unavailable("backends.depth is none: the picture cannot be split into layers with these settings")


IMAGES = {"command": CommandImage, "none": NoImage}
VIDEOS = {"command": CommandVideo, "none": NoVideo}
DEPTHS = {"kit": KitDepth, "command": CommandDepth, "none": NoDepth}


def image():
    return pick("image", IMAGES)


def video():
    return pick("video", VIDEOS)


def depth():
    return pick("depth", DEPTHS)


# ---------------------------------------------------------------- before a run

def preflight(renderer=None):
    """(problems, unreachable) before anything is spent. problems: settings that are wrong or programs that are missing.
    unreachable: the text model's server does not answer, and what the settings say to do about it ("fail" or "wait")."""
    problems = []
    for kind, get in (("llm", llm), ("vision", vision), ("tts", tts)):
        try:
            b = get()
            env = getattr(b, "s", {}).get("api_key_env")
            if env and not os.environ.get(env):  # a key named but not set is a settings problem, found now and not after an hour
                problems.append(f"{kind}: set the environment variable {env} (the key for {b.base_url}); it is read at run time and never written down")
            problems += [f"{kind}: missing {m}" for m in getattr(b, "missing", lambda: [])()]
        except (ConfigError, ModelError) as e:
            problems.append(str(e))
    if renderer == "WorldFilm":
        for get in (image, depth):
            try:
                get()
            except ConfigError as e:
                problems.append(str(e))
    unreachable, then = "", "wait"
    if not problems:
        b = llm()
        unreachable = b.reach()
        then = spec("llm").get("on_unreachable", "fail")
    return problems, (unreachable, then)


def describe():
    """One line for the log: which backend does what."""
    out = []
    for kind in ("llm", "vision", "tts", "image", "video", "depth"):
        try:
            s = spec(kind)
            extra = s.get("model") or s.get("name") if s["use"] == "openai_compat" else ""
            out.append(f"{kind}={s['use']}" + (f"({extra})" if extra else ""))
        except ConfigError as e:
            out.append(f"{kind}=? ({e})")
    return f"backends from {SOURCE.name}: " + ", ".join(out)
