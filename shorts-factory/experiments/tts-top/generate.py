#!/usr/bin/env python3
"""Generate vinyl sample line with Qwen3-TTS-12Hz-1.7B-CustomVoice on Mac (MPS -> CPU fallback)."""
import os, sys, time, wave, subprocess

WD = "/Volumes/Auxilary/Hermes/shorts-factory/experiments/tts-top"
MODEL_DIR = os.path.join(WD, "models", "Qwen3-TTS-12Hz-1.7B-CustomVoice")
SAMPLES = os.path.join(WD, "samples")
os.makedirs(SAMPLES, exist_ok=True)

TEXT = ("That record doesn't store your music. Sound is air shoving and pulling, "
        "wave after wave. A cutter carves that shove straight into a spinning disc, "
        "and a needle later reads the same shove back out.")
INSTRUCT = "Warm, curious storyteller, talking to one friend at a table, natural pace."

import torch

def pick_device():
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"

def load_model():
    from qwen_tts import Qwen3TTSModel
    for dev in ("mps", "cpu"):
        try:
            t0 = time.time()
            model = Qwen3TTSModel.from_pretrained(
                MODEL_DIR, device_map=dev, dtype=torch.bfloat16,
            )
            print(f"[load] device={dev} dtype=bfloat16 in {time.time()-t0:.1f}s", flush=True)
            return model, dev
        except Exception as e:
            print(f"[load] {dev} failed: {type(e).__name__}: {e}", flush=True)
            if dev == "cpu":
                raise
    raise RuntimeError("no device")

def save_wav(arr, sr, path):
    import numpy as np
    a = np.asarray(arr)
    if a.dtype != np.float32:
        a = a.astype(np.float32)
    a = np.clip(a, -1.0, 1.0)
    pcm = (a * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())

def main():
    model, dev = load_model()

    # Discover speakers if the model exposes it
    try:
        sp = model.get_supported_speakers()
        print(f"[speakers] {sp}", flush=True)
    except Exception as e:
        print(f"[speakers] unavailable: {e}", flush=True)

    variants = [
        ("aiden", "Aiden", None),
        ("ryan", "Ryan", None),
        ("serena", "Serena", None),
        ("vivian", "Vivian", None),
        ("aiden-instruct", "Aiden", INSTRUCT),
        ("ryan-instruct", "Ryan", INSTRUCT),
    ]

    results = []
    for name, speaker, instruct in variants:
        t0 = time.time()
        try:
            audios, sr = model.generate_custom_voice(
                text=TEXT, speaker=speaker, language="English", instruct=instruct,
            )
            wav_path = os.path.join(SAMPLES, f"qwen3tts-{name}.wav")
            save_wav(audios[0], sr, wav_path)
            mp3_path = os.path.join(SAMPLES, f"qwen3tts-{name}.mp3")
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
                 "-codec:a", "libmp3lame", "-b:a", "128k", mp3_path],
                check=True,
            )
            dur = len(audios[0]) / sr
            gen_s = time.time() - t0
            size = os.path.getsize(mp3_path)
            results.append((name, speaker, instruct is not None, dev, dur, gen_s, size))
            print(f"[ok] {name}: speaker={speaker} instruct={instruct is not None} "
                  f"device={dev} audio_dur={dur:.2f}s gen_time={gen_s:.1f}s "
                  f"mp3={size/1024:.0f}KiB -> {mp3_path}", flush=True)
        except Exception as e:
            print(f"[fail] {name}: {type(e).__name__}: {e}", flush=True)
            results.append((name, speaker, instruct is not None, dev, None, None, str(e)[:300]))

    print("\n=== SUMMARY ===", flush=True)
    for r in results:
        print(r, flush=True)

if __name__ == "__main__":
    main()
