#!/usr/bin/env python3
"""Stand-in narration for cloud tests: script.json -> narration.wav + clock.json, with Piper instead of Qwen3-TTS.

The owner's voice (Qwen3-TTS "Vivian", factory/speak.py) runs only on his Mac. In a cloud box without its weights this
speaks the script with a Piper voice installed from PyPI (default: the `joe-us-piper-voice` package, en_US-joe-medium,
CC0) and lays the film's clock out exactly the way factory/voice.narrate does (same breaths, gaps, tail, whole frames),
so anything built on the clock lines up when the real voice replaces it.

Word times come from the engine itself: Piper exposes how many samples each phoneme lasts (include_alignments), and
each word's phonemes are found in the sentence's by a sequence match. A word whose phonemes cannot be matched
to its words takes times between its found neighbours, by length (reported in clock.json's "timing" field).

Run it with a Python that has piper-tts, onnx and a voice package:
  python3 tools/standin_narrate.py EPISODE_DIR [--voice-model x.onnx --voice-config x.onnx.json] [--pace 1.0]
Writes EPISODE_DIR/narration.wav (48 kHz mono 16-bit) and EPISODE_DIR/clock.json ({"scenes": [...]} with the same
rows as voice.narrate; an existing "beats" list in clock.json is kept).
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

RATE, FPS = 48000, 30
FRAME = RATE // FPS
TONES = {"hook": (1.04, 0.0), "normal": (1.0, 0.0), "reveal": (0.95, 0.3)}  # as factory/voice.py: speed, breath before


def sentences(text):  # factory/voice.sentences, copied so this tool needs no factory config
    parts = re.split(r"(?<=[.!?…])\s+(?=[\"'A-Z0-9])", text.strip())
    out = []
    for p in parts:
        if out and len(p.split()) < 3:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def resample(x, sr):
    """float mono at sr -> 48 kHz with ffmpeg's resampler."""
    with tempfile.TemporaryDirectory() as d:
        write(f"{d}/in.wav", x, sr)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/in.wav", "-ar", str(RATE), "-ac", "1", "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def write(path, x, sr=RATE):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


SKIP = {"^", "$", "_", " ", "ˈ", "ˌ"}


def plain(phonemes):
    return [p for p in phonemes if p not in SKIP and not re.fullmatch(r"[.,!?;:—…]", p)]


def speak(voice, text, length_scale):
    """One sentence -> (audio at 48 kHz, [word start seconds], how the times were made).

    The sentence's phonemes, with the samples each lasts, are matched against each word phonemized on its own
    (espeak sometimes joins or reshapes words in context, so this is a sequence match, not a count of spaces).
    A word whose phonemes are not found takes a time between its found neighbours, by length."""
    from difflib import SequenceMatcher
    from piper_tts import SynthesisConfig
    chunks = list(voice.synthesize(text, SynthesisConfig(length_scale=length_scale), include_alignments=True))
    sr = chunks[0].sample_rate
    audio = np.concatenate([c.audio_float_array for c in chunks]).astype(np.float32)
    words = text.split()
    starts, how = [None] * len(words), "engine"
    stream, at, offset = [], 0, 0  # (phoneme, sample where it starts) for the whole sentence
    for c in chunks:
        at = offset
        for a in c.phoneme_alignments or []:
            if plain([a.phoneme]):
                stream.append((a.phoneme, at))
            at += int(a.num_samples)
        offset += len(c.audio_float_array)
    if not stream:
        how = "estimated (the engine gave no alignments)"
    else:
        mine, owner = [], []
        for k, w in enumerate(words):
            ph = plain([p for s_ in voice.phonemize(w) for p in s_])
            mine += ph
            owner += [k] * len(ph)
        match = SequenceMatcher(None, mine, [p for p, _ in stream], autojunk=False)
        for a, b, n in match.get_matching_blocks():
            for j in range(n):
                k = owner[a + j]
                if starts[k] is None and (a + j == 0 or owner[a + j - 1] != k or j == 0):
                    starts[k] = stream[b + j][1] / sr
        missed = [w for w, t in zip(words, starts) if t is None]
        if missed:
            how = f"engine, {len(missed)} of {len(words)} words between neighbours ({' '.join(missed)})"
    if starts[0] is None:
        starts[0] = stream[0][1] / sr if stream else 0.0
    end = len(audio) / sr
    known = [(k, t) for k, t in enumerate(starts) if t is not None] + [(len(words), end)]
    for (i0, t0), (i1, t1) in zip(known, known[1:]):
        weights = [len(words[k]) + 2 for k in range(i0, i1)]
        for k in range(i0 + 1, i1):
            starts[k] = t0 + (t1 - t0) * sum(weights[: k - i0]) / sum(weights)
    x = resample(audio, sr)
    # trim the silence Piper leaves around the sentence, as voice.trim does, and move the word times with it
    loud = np.flatnonzero(np.abs(x) > 0.004)
    a0 = max(0, loud[0] - int(0.02 * RATE)) if len(loud) else 0
    a1 = min(len(x), loud[-1] + int(0.02 * RATE)) if len(loud) else len(x)
    x = x[a0:a1]
    starts = [max(0.0, s - a0 / RATE) for s in starts]
    for k in range(1, len(starts)):
        starts[k] = max(starts[k], starts[k - 1] + 0.03)
    return x, starts, how


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--voice-model")
    ap.add_argument("--voice-config")
    ap.add_argument("--pace", type=float, default=1.0, help="global speed factor on top of the tones (1.1 = 10%% faster)")
    args = ap.parse_args()
    from piper_tts import PiperVoice
    if args.voice_model:
        model, config = args.voice_model, args.voice_config
    else:
        from joe_us_piper_voice import config_path, model_path
        model, config = model_path(), config_path()
    voice = PiperVoice.load(model, config_path=config, include_alignments=True)
    ep = Path(args.episode)
    shots = json.loads((ep / "script.json").read_text())["shots"]
    track, clock, cursor, timing = [], [], 0, []
    for i, shot in enumerate(shots):
        speed, breath = TONES.get(shot.get("tone"), TONES["normal"])
        parts = [np.zeros(int((0.04 if i == 0 else 0.16 + breath) * RATE), np.float32)]
        spans, words = [], []
        lines = sentences(shot["say"])
        for n, text in enumerate(lines):
            x, starts, how = speak(voice, text, 1.0 / (speed * args.pace))
            at = sum(map(len, parts)) / RATE
            spans.append((at, at + len(x) / RATE))
            words += [dict(text=w, start=round(at + s, 3)) for w, s in zip(text.split(), starts)]
            timing.append(dict(shot=i, sentence=text, words=how))
            parts += [x, np.zeros(int((0.34 if n + 1 < len(lines) else 0.3) * RATE), np.float32)]
        if i + 1 == len(shots):
            parts.append(np.zeros(int(0.9 * RATE), np.float32))
        x = np.concatenate(parts)
        x = np.pad(x, (0, -len(x) % FRAME))
        clock.append(dict(start=round(cursor / RATE, 4), dur=round(len(x) / RATE, 4), end_of_speech=round(spans[-1][1], 3), words=words))
        cursor += len(x)
        track.append(x)
    audio = np.concatenate(track)
    audio = audio / (np.abs(audio).max() or 1) * 0.89  # about -1 dBFS peak; the mixer sets the loudness
    write(ep / "narration.wav", audio)
    old = ep / "clock.json"
    keep = {}
    if old.exists():
        prev = json.loads(old.read_text())
        if isinstance(prev, dict):
            keep = {k: v for k, v in prev.items() if k not in ("scenes", "voice", "timing")}
    out = dict(scenes=clock, **keep, voice=dict(engine="piper", model=Path(model).name, standin=True, pace=args.pace,
                                                note="cloud stand-in; the real films use Qwen3-TTS Vivian on the Mac"),
               timing=dict(method="piper phoneme alignments, sequence-matched to words", not_exact=[t for t in timing if t["words"] != "engine"]))
    old.write_text(json.dumps(out, indent=1))
    total = cursor / RATE
    bad = len(out["timing"]["not_exact"])
    print(f"{len(shots)} scenes, {sum(len(c['words']) for c in clock)} words, {total:.2f} s; "
          f"{len(timing) - bad}/{len(timing)} sentences timed by the engine")


if __name__ == "__main__":
    sys.exit(main())
