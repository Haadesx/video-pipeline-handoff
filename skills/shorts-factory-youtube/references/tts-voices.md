# Narration voice (decided 2026-12-17)

Owner rejected all 54 Kokoro presets, Qwen plain speakers, MOSS-TTS and Sesame CSM. What he liked: Qwen3-TTS **instruct-controlled** voices; final pick = speaker **Serena** with the storyteller instruction.

## Engine in use
- Qwen3-TTS-12Hz-1.7B-CustomVoice (Apache-2.0), runs on this Mac's MPS, bfloat16.
- Install: `experiments/tts-top/venv` (pip `qwen-tts`), model `experiments/tts-top/models/Qwen3-TTS-12Hz-1.7B-CustomVoice` (4.2 GB on disk: 3.83 GB model.safetensors + 0.65 GB speech_tokenizer).
- Load 3.6 s; a 14–16 s line renders in 16–21 s (~1.2× realtime). Output 24 kHz mono.
- API: `from qwen_tts import Qwen3TTSModel; m = Qwen3TTSModel.from_pretrained(dir, device_map="mps", dtype=torch.bfloat16); audios, sr = m.generate_custom_voice(text=..., language="English", speaker="Serena", instruct=INSTRUCT)`.
- No numeric speed arg: tone factors (hook 1.04 / reveal 0.95) are applied with `ffmpeg -filter:a atempo=<speed>` after generation.

## Voice + instruction
- speaker `Serena`, INSTRUCT = "Warm, curious storyteller, talking to one friend at a table, natural pace."
- Other female speakers rendered: Vivian (warm/instruction variants), Ono_Anna (non-native English). Plain Serena (no instruct) sounds flatter.
- Samples: `experiments/tts-top/samples/qwen3tts-*.mp3` (serena-instruct, serena-bright, serena-playful, vivian-instruct, vivian-warm, ono_anna-instruct, plus the earlier aiden/ryan ones).

## Rejected alternatives (do not re-try without asking)
- Kokoro-82M (all presets) — "too mechanical".
- MOSS-TTS v1.5 8B (OpenMOSS-Team/MOSS-TTS, 17 GB) — voice-cloning model only, no built-in voice; owner: "we don't need a cloning thing".
- Sesame CSM-1B (19.6 GB repo, gated) — base model; Maya/Miles demo voices were a never-released fine-tune.

## Pipeline wiring
- `config.json` `voice` block: name, instruct, speed 1.0, python (tts-top venv), model (dir), whisper, whisper_model. `voices` key removed.
- `factory/speak.py` = Qwen3-TTS wrapper (stdin JSON {model, voice, instruct, lines:[{text, speed, out}]}).
- `check.py` has a `speaks` check that actually generates audio through the engine; `factory/run.py` preflight list must not reference a removed key.
- Prompt-side: `prompts/writer.md` `# Voice` was rewritten for human rhythm (no repeated sentence openers, ≤1 two-word fragment, ≤2 reactions + one direct question, read-aloud check, flat-vs-human example); shape/truth/form rules untouched.