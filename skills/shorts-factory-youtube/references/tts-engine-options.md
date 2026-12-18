# Narration voice engines (Shorts Factory)

What the owner accepts, the engine that is installed, and the engines already weighed so a future session does not re-试 them.

## What the owner accepts

- Kokoro-82M presets: rejected outright (all 54 — "too mechanical").
- Qwen3-TTS speakers only land with an `instruct` steering sentence; the raw speaker reads as mechanical to him. The same speaker with a storyteller/warm instruction is what made the cut.
- **He picks from rendered samples.** Render the SAME test line across speaker × instruct variants, send every file as a MEDIA link under a numbered table (speaker, instruction, length), and let him name the number. Never pick a voice for him, and never report a sample you did not send as a link.
- Test line (12–16 s at natural pace): "That record doesn't store your music. Sound is air shoving and pulling, wave after wave. A cutter carves that shove straight into a spinning disc, and a needle later reads the same shove back out."
- Instruct strings that produced clearly different, usable reads: "Warm, curious storyteller, talking to one friend at a table, natural pace."; "Bright, warm young woman telling a friend a curious story, conversational, close and clear."; "Playful, lively young woman, smiling as she explains something odd, natural pace."; "Warm, curious young woman, leaning in close, telling one friend something surprising."

## Installed engine — Qwen3-TTS 1.7B CustomVoice

- Location: `/Volumes/Auxilary/Hermes/shorts-factory/experiments/tts-top/` — `venv/` (created with `--system-site-packages` to reuse the system torch 2.12.1 with MPS), `models/Qwen3-TTS-12Hz-1.7B-CustomVoice` (4.2 GB on disk: model.safetensors 3.83 GB + speech_tokenizer 0.65 GB), `generate.py` + `generate_female.py` (sample renderers), `samples/` (all 12 Qwen renders of the test line).
- Install: `python3 -m venv --system-site-packages venv && venv/bin/pip install -U qwen-tts`, then `hf download Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice --local-dir models/...`.
- API:
  ```python
  from qwen_tts import Qwen3TTSModel
  model = Qwen3TTSModel.from_pretrained(model_dir, device_map="mps", dtype=torch.bfloat16)
  audios, sr = model.generate_custom_voice(text=..., language="English", speaker="Vivian", instruct="...")
  ```
  `device_map="mps"` works on this Mac (cpu fallback is slow but works); output 24 kHz mono float; write with soundfile or wave.
- Measured on the M2 Max (32 GB): load 1.4–3.6 s; ~1.2× realtime (13–17 s of audio in 16–21 s); the whole 12-sample sweep is ~3 min. `check.py`'s `speaks` check exercises the real engine in ~12 s.
- Speakers (9): aiden, ryan, serena, vivian, dylan, eric, ono_anna, sohee, uncle_fu. Variants in the same family: VoiceDesign 1.7B (a voice from a text description — the untried lever if the nine speakers fail), 0.6B CustomVoice (2.5 GB), Base (voice cloning — not wanted here).
- Selection history: the owner kept the instructed reads and chose **Vivian** with the warm leaning-in instruction (sample #7 of the numbered list).

## Other engines weighed (not installed — do not re-download without a new reason)

| Engine | Size | Verdict |
|---|---|---|
| Sesame CSM-1B (Apache-2.0) | 1B model, 19.6 GB HF repo (two 6.2 GB checkpoints + prompt wavs), gated | The Maya/Miles demo voices came from a fine-tune that was never released; CSM-1B is the base model, not those voices. Llama-3.2-1B backbone + Mimi decoder, shipped with two prompt wavs, needs a reference clip. Stopped mid-install when the owner chose to skip. Repo github.com/SesameAILabs/csm. |
| MOSS-TTS v1.5 (OpenMOSS-Team/MOSS-TTS, 8B MossTTSDelay) | 17 GB bf16, Apache-2.0 | Voice-cloning model — a reference clip is required, no built-in voice list; owner rejected a cloning path. Also tight on a 32 GB Mac. Siblings: MOSS-TTS-Local-Transformer (6.1 GB repo; Local-4B v1.5 / Local-1.7B), MOSS-TTSD (dialogue). |
| Spero-1 | ~1.7B (Qwen3-TTS base + LoRA) | Top of a realism leaderboard but needs CUDA/Triton serving → ai-rig only. |
| VoxCPM2 (2B), Higgs TTS 3 (4.7B, non-commercial), Fish Audio Drama 3 (35B MoE, revenue-capped), Chatterbox, KittenTTS 2, Phonon | small | Not tried; Higgs/Fish licences are the catch for monetised films. |

## Pitfalls

- Do not run two TTS venvs' imports in one interpreter: transformers 5.x + a mismatched torchvision raises `operator torchvision::nms does not exist` deep in `transformers.processing_utils`, which breaks remote-code model imports. Keep each engine in its own venv (`--system-site-packages` only reuses torch).
- A 17 GB bf16 model (8B) on a 32 GB Mac loads but leaves little for the audio codec and activations; a 1.7B (~4 GB) is comfortable and fast. Size is the gate first, then framework support (MPS).
- Generating samples for the owner: name files `qwen3tts-<speaker>[-<instructtag>].mp3`, and include the instruction text in the table — he compares the wording as much as the voice.
