"""Runs inside the voice environment (it owns the qwen_tts package). stdin: {model, voice, instruct, lines:[{text, speed, out}]}"""
import json
import os
import subprocess
import sys

import soundfile
import torch
from qwen_tts import Qwen3TTSModel

job = json.load(sys.stdin)
model, errs = None, []
for device in ("mps", "cpu"):  # mps is the proven path on this Mac; cpu is the fallback, never the plan
    try:
        model = Qwen3TTSModel.from_pretrained(job["model"], device_map=device, dtype=torch.bfloat16)
        break
    except Exception as e:
        errs.append(f"{device}: {type(e).__name__}: {e}")
if model is None:
    raise RuntimeError("Qwen3-TTS would not load — " + " | ".join(errs))
for line in job["lines"]:
    audios, sr = model.generate_custom_voice(text=line["text"], language="English",
                                             speaker=job["voice"], instruct=job.get("instruct"))
    raw = line["out"] + ".raw.wav"
    soundfile.write(raw, audios[0], sr, subtype="PCM_16")
    speed = line.get("speed", 1.0)
    if speed != 1.0:
        # tempo change keeps the pitch, so a faster tone is still the same voice
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-filter:a", f"atempo={speed}", line["out"]], check=True)
        os.remove(raw)
    else:
        os.replace(raw, line["out"])
