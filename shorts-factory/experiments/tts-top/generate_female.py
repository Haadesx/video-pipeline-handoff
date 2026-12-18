#!/usr/bin/env python3
"""Female Qwen3-TTS voices with the same 'warm, curious storyteller' control that worked on Aiden."""
import os, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate import TEXT, INSTRUCT, SAMPLES, load_model, save_wav

VARIANTS = [
    ("serena-instruct", "Serena", INSTRUCT),
    ("vivian-instruct", "Vivian", INSTRUCT),
    ("serena-bright", "Serena", "Bright, warm young woman telling a friend a curious story, conversational, close and clear."),
    ("serena-playful", "Serena", "Playful, lively young woman, smiling as she explains something odd, natural pace."),
    ("vivian-warm", "Vivian", "Warm, curious young woman, leaning in close, telling one friend something surprising."),
    ("ono_anna-instruct", "Ono_Anna", INSTRUCT),
]

def main():
    model, dev = load_model()
    for name, speaker, instruct in VARIANTS:
        t0 = time.time()
        try:
            audios, sr = model.generate_custom_voice(text=TEXT, speaker=speaker, language="English", instruct=instruct)
            wav = os.path.join(SAMPLES, f"qwen3tts-{name}.wav")
            save_wav(audios[0], sr, wav)
            mp3 = os.path.join(SAMPLES, f"qwen3tts-{name}.mp3")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-codec:a", "libmp3lame", "-b:a", "128k", mp3], check=True)
            print(f"[ok] {name}: speaker={speaker} device={dev} dur={len(audios[0])/sr:.2f}s gen={time.time()-t0:.1f}s -> {mp3}", flush=True)
        except Exception as e:
            print(f"[fail] {name}: {type(e).__name__}: {e}", flush=True)

if __name__ == "__main__":
    main()
