# Backends: which model does what, chosen in a settings file

Every model call in the factory goes through `factory/backends.py`: text and JSON (`llm.ask`, `llm.ask_json`),
the picture critic (`llm.look`), the voice, the world picture, video clips and depth layers. Which program or server
answers is set in a settings file, never in the code. No host, port, model name or key is written in `factory/`
(`tests/test_backends.py` checks this).

## Which settings file is read

1. `SF_CONFIG=path/to/file.json` if set (a path from the current folder, or from `shorts-factory/`).
2. else `config.local.json` (ignored by git, for your own machine),
3. else `config.json`.

A file can start with `"extends": "other.json"` (or a list of files): it is laid over the other. Blocks are merged key
by key, anything else is replaced, and `null` removes a key. `$VARS` and `~` work in the path.
Keys live only in environment variables; a settings file names the variable (`"api_key_env": "RIG_KEY"`), never the value.

## The backends

```json
"backends": {
  "llm":    {"use": "openai_compat" | "replay", ...},
  "vision": {"use": "llm" | "openai_compat" | "replay" | "none", ...},
  "tts":    {"use": "qwen_local" | "piper" | "command" | "replay" | "none", ...},
  "image":  {"use": "command" | "none", ...},
  "video":  {"use": "command" | "none", ...},
  "depth":  {"use": "kit" | "command" | "none", ...}
}
```

A kind may also be just a name: `"vision": "none"`. An unknown name stops the run before anything is spent and lists
the valid ones. A kind that `backends` leaves out is read from the old blocks: `model` becomes `openai_compat`,
`voice` becomes `qwen_local`, `art.world_cmd` becomes an image `command`, so an old `config.json` still works.

| kind | use | what it is | keys |
|---|---|---|---|
| llm, vision | `openai_compat` | any OpenAI-compatible server: llama.cpp, vLLM, SGLang, LiteLLM, the rig's router, a cloud host | `base_url` (up to `/v1`), `model`, `api_key_env` (variable name), `headers`, `parallel` (4), `timeout_connect` (20 s), `timeout_idle` (150 s between streamed chunks), `retries` (4), `reasoning` (true), `on_unreachable` (`fail` or `wait`), `usd_per_million` {input, cached, output}, `double_price`, `usage_meter`, `record_dir`, `key_cmd` (old way) |
| llm, vision | `replay` | recorded answers from `fixtures/replay/<stage>/`: no model, no network, same answer every time | `dir` (fixtures/replay), `strict` (false: the stage's `default` file answers any question) |
| vision | `llm` | the same backend as llm (a model that sees) | none |
| vision | `none` | nobody looks: the critic steps are skipped and the film is marked "nobody watched it" | none |
| tts | `qwen_local` | Qwen3-TTS on the Mac in its own Python, Whisper for word times | `python`, `model`, `name`, `instruct`, `speed`, `whisper`, `whisper_model` (as the old `voice` block) |
| tts | `piper` | free CPU voice from PyPI via `tools/standin_narrate.py` | `python` (a Python with `piper-tts joe-us-piper-voice`; `$SF_PIPER_PYTHON` works), `voice_model`, `voice_config`, `pace` |
| tts | `command` | any voice behind a command, one sentence per call | `cmd` with `{text} {out} {voice} {speed} {instruct}`, `voice`, `instruct`, `speed`, `timeout` (300), `env`, `align` (`estimate` or `whisper` + `whisper`, `whisper_model`) |
| tts | `replay` | an existing `narration.wav` + `clock.json` | `dir` (default: the film's own folder) |
| image | `command` | any picture maker; `tools/comfy_paint.py` sends a ComfyUI graph to a server and downloads the PNG | `cmd` with `{prompt} {negative} {out} {seed} {width} {height}`, `timeout` (1800), `env` |
| video | `command` | any clip maker | `cmd` with `{prompt} {image} {out} {seconds} {seed} {width} {height}`, `timeout`, `env` |
| depth | `kit` | the cutaway kit's `build_layers.py` | `device` |
| depth | `command` | any depth splitter that writes `layers.json` like `build_layers.py` | `cmd` with `{image} {out} {layers}`, `timeout`, `env` |

`cmd` is a string or a list. Each `{name}` is filled as one argument (text with spaces stays one argument; nothing goes
through a shell). Arguments starting with `$` or `~` are expanded.

Other blocks a profile may set: `style` (default look), `paths` {`episodes`, `history`, `morning`} (where films go),
and `render` for Remotion: `browser_executable`, `gl`, `chromium_flags`, `concurrency`, `timeout_ms`, `extra_flags`,
`render_timeout_s`, `pixel_ratio`, `preview_frames` (e.g. `"0-59"`: render only that slice, for a quick check).

## Profiles in `profiles/`

| file | for |
|---|---|
| `cloud.json` | no model at all: replayed text, no critic, Piper voice, no painter, SwiftShader render. CI and cloud boxes. |
| `rig.json` | the Mac, with text and vision from the ai-rig's router and world pictures from ComfyUI/Krea2 on the rig. Voice, search and depth from `config.json`. |
| `rig-flash.json` | `rig.json` with the router's other model |
| `rig-litellm.json` | `rig.json` through LiteLLM on port 4000 |
| `openai.json` | example for an OpenAI-compatible cloud host |

## On the Mac: switch to the rig by settings alone

```sh
cd shorts-factory
export RIG_KEY=...            # the router's key; put it in your shell profile or keychain, never in a file here
SF_CONFIG=profiles/rig.json ./sf check
SF_CONFIG=profiles/rig.json ./sf make --style machine-3d "How a refrigerator keeps food cold"
```

The 2.5D world style with Krea2 pictures painted on the rig:

```sh
scp hermes-linux:/srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json ~/.hermes/krea2_txt2img.json   # once
SF_CONFIG=profiles/rig.json ./sf make --style cutaway-2.5d "How a touch screen knows where you tapped"
```

If the GPU cannot hold the text model and Krea2 at once, add `"--before", "<command that frees the GPU>", "--after",
"<command that brings the model back>"` to the image `cmd` in a `config.local.json` that extends `profiles/rig.json`.
To use it every time without `SF_CONFIG`: `echo '{"extends": "profiles/rig.json"}' > config.local.json`.

When the rig does not answer, the run stops at once with "cannot start: the text model does not answer: cannot reach
... within 10 s". Set `"on_unreachable": "wait"` to wait out an outage instead (the old night-run behaviour).

## In the cloud (no model, no key)

```sh
SF_PIPER_PYTHON=/path/to/venv/bin/python SF_CONFIG=profiles/cloud.json ./sf make --style machine-3d "How a refrigerator keeps food cold"
```

The text answers come from `fixtures/replay/`. Today only `machine-plan` has a default (the fridge plan), so this works
on an episode that already has its story (topic, script, sources). To record a whole run as fixtures, add
`"record_dir": "fixtures/replay"` to an `openai_compat` llm on a machine that has the model, then replay it anywhere.

## Adding a backend

1. Write a class in `factory/backends.py` with `__init__(self, s, kind)` (`s` is its settings block) and the method its
   kind needs: `complete(...)` for llm/vision, `narrate(shots, folder)` for tts, `paint(...)` for image,
   `generate(...)` for video, `layers(...)` for depth. Optional: `missing()` (programs or files it needs, checked before
   a run), `reach()` (for llm: "" when the server answers). Put every key it reads in its docstring.
2. Add it to that kind's table (`LLMS`, `VISIONS`, `TTS`, `IMAGES`, `VIDEOS`, `DEPTHS`).
3. Use it from a profile: `"tts": {"use": "yourname", ...}`. Usually a `command` backend is enough and no code is needed.
