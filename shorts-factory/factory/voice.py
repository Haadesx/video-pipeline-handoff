"""Narration: speaks each shot, finds when every word is said, lays out the film's clock, mixes the final sound.
Which voice speaks is backends.tts (docs/BACKENDS.md); this module lays out the clock the same way for every voice."""
import json
import re
import subprocess
import tempfile
import wave
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from . import sound
from .film import FPS
from . import backends

RATE = 48000
FRAME = RATE // FPS
# speed, and the breath taken before the line
TONES = {"hook": (1.04, 0.0), "normal": (1.0, 0.0), "reveal": (0.95, 0.3)}


def run(cmd, **kw):
    done = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if done.returncode:
        raise RuntimeError(f"{cmd[0]} failed: {done.stderr[-500:]}")
    return done


def read(path):
    """Any audio file as 48 kHz mono floats."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(RATE), "-ac", "1", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def write(path, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


def trim(x, floor=0.004, keep=0.02):
    loud = np.flatnonzero(np.abs(x) > floor)
    if not len(loud):
        return x[:0]
    pad = int(keep * RATE)
    return x[max(0, loud[0] - pad): loud[-1] + pad]


def sentences(text):
    parts = re.split(r"(?<=[.!?…])\s+(?=[\"'A-Z0-9])", text.strip())
    out = []
    for p in parts:  # a one or two word sentence is spoken with its neighbour, or it sounds clipped
        if out and len(p.split()) < 3:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def plain(word):
    return re.sub(r"[^a-z0-9]", "", word.lower())


def heard(wav, script, whisper_bin, whisper_model):
    """[(word, start, end)] as the recogniser hears them, in seconds."""
    with tempfile.TemporaryDirectory() as d:
        run([whisper_bin, "-m", whisper_model, "-f", wav, "-oj", "-of", f"{d}/w", "-ml", "1",
             "--no-prints", "--prompt", script], timeout=300)
        rows = json.loads(Path(d, "w.json").read_text(errors="replace"))["transcription"]
    words = []
    for r in rows:
        text, a, b = r["text"], r["offsets"]["from"] / 1000, r["offsets"]["to"] / 1000
        if not plain(text):
            continue
        if text.startswith(" ") or not words:
            words.append([text.strip(), a, b])
        else:
            words[-1][0] += text
            words[-1][2] = max(words[-1][2], b)
    return words


def whisper(whisper_bin, whisper_model):
    """A word timer that listens (whisper.cpp)."""
    return lambda wav, script: heard(wav, script, whisper_bin, whisper_model)


def estimate(wav, script):
    """A word timer that does not listen: place() then spreads each sentence's words by their length."""
    return []


def place(script_words, found, start, end):
    """Give every script word a start time. Words the recogniser missed are spread between their neighbours."""
    size = np.cumsum([0] + [len(w) + 2 for w in script_words])
    guess = start + (end - start) * size / size[-1]  # by length alone, which is never far off within one sentence
    times = [None] * len(script_words)
    match = SequenceMatcher(None, [plain(w) for w in script_words], [plain(w[0]) for w in found], autojunk=False)
    for a, b, n in match.get_matching_blocks():
        for k in range(n):
            if start - 0.15 <= found[b + k][1] <= end:
                # the recogniser is precise but sometimes a word late, and then the rest of the line gets crushed
                times[a + k] = float(min(max(found[b + k][1], guess[a + k] - 0.25, start), guess[a + k] + 0.25))
    known = [(-1, start)] + [(i, t) for i, t in enumerate(times) if t is not None] + [(len(times), end)]
    for (i, t0), (j, t1) in zip(known, known[1:]):
        weights = [len(script_words[k]) + 2 if k >= 0 else 0 for k in range(i, j)]
        total = sum(weights) or 1
        for k in range(i + 1, j):
            times[k] = t0 + (t1 - t0) * sum(weights[: k - i]) / total
    for k in range(1, len(times)):  # never backwards
        times[k] = max(times[k], times[k - 1] + 0.03)
    return [round(t, 3) for t in times]


def narrate(shots, folder):
    """Speak the script with the voice the settings choose. Returns the clock: one row per shot with start, dur and timed words. Writes narration.wav."""
    return backends.tts().narrate(shots, folder)


def assemble(shots, folder, speak, timer, pace=1.0):
    """The clock for any voice that speaks one sentence at a time. speak(lines) writes every line["out"];
    timer(wav, words) gives [(word, start, end)] heard in one shot's sound, or [] to place the words by length."""
    folder = Path(folder)
    with tempfile.TemporaryDirectory() as d:
        lines = []
        for i, shot in enumerate(shots):
            speed, _ = TONES.get(shot.get("tone"), TONES["normal"])
            for j, s in enumerate(sentences(shot["say"])):
                lines.append(dict(shot=i, text=s, speed=round(speed * pace, 3), out=f"{d}/{i:02d}-{j:02d}.wav"))
        speak(lines)
        track, clock, cursor = [], [], 0
        for i, shot in enumerate(shots):
            _, breath = TONES.get(shot.get("tone"), TONES["normal"])
            parts = [np.zeros(int((0.04 if i == 0 else 0.16 + breath) * RATE), np.float32)]
            spans = []
            mine = [l for l in lines if l["shot"] == i]
            for n, l in enumerate(mine):
                x = trim(read(l["out"]))
                at = sum(map(len, parts)) / RATE
                spans.append((l["text"], at, at + len(x) / RATE))
                parts += [x, np.zeros(int((0.34 if n + 1 < len(mine) else 0.3) * RATE), np.float32)]
            if i + 1 == len(shots):
                parts.append(np.zeros(int(0.9 * RATE), np.float32))  # let the last picture land
            x = np.concatenate(parts)
            x = np.pad(x, (0, -len(x) % FRAME))  # whole frames, so sound and picture can never drift apart
            write(f"{d}/shot.wav", x)
            found = timer(f"{d}/shot.wav", shot["say"])
            words = []
            for text, a, b in spans:
                tokens = text.split()
                words += [dict(text=w, start=t) for w, t in zip(tokens, place(tokens, found, a, b))]
            clock.append(dict(start=round(cursor / RATE, 4), dur=round(len(x) / RATE, 4), end_of_speech=round(spans[-1][2], 3), words=words))
            cursor += len(x)
            track.append(x)
    write(folder / "narration.wav", np.concatenate(track))
    return clock


def captions(clock):
    """Cues of two to six words that break where a speaker would breathe, and never flash by."""
    cues = []
    for shot in clock:
        words = [dict(text=w["text"], start=round(shot["start"] + w["start"], 3)) for w in shot["words"]]
        stop = round(shot["start"] + min(shot["dur"], shot["end_of_speech"] + 0.25), 3)
        clauses, part = [], []
        for w in words:
            part.append(w)
            if re.search(r"[.,;:!?…—]$", w["text"]):
                clauses.append(part)
                part = []
        clauses += [part] if part else []
        groups = []
        for c in clauses:
            size = sum(len(w["text"]) + 1 for w in c)
            n = max(-(-len(c) // 5), -(-size // 27))
            cut = [round(i * len(c) / n) for i in range(n + 1)]
            groups += [c[x:y] for x, y in zip(cut, cut[1:]) if y > x]
        i = 0
        while i + 1 < len(groups):  # a cue too short to read joins its shorter neighbour
            if groups[i + 1][0]["start"] - groups[i][0]["start"] < 0.6 and len(groups[i]) + len(groups[i + 1]) <= 7:
                groups[i] += groups.pop(i + 1)
            else:
                i += 1
        for g, after in zip(groups, groups[1:] + [None]):
            cues.append(dict(start=g[0]["start"], end=after[0]["start"] if after else stop, words=g))
    if cues:
        cues[0]["start"] = 0.0
    return cues


def srt(cues):
    stamp = lambda t: f"{int(t // 3600):02d}:{int(t // 60 % 60):02d}:{int(t % 60):02d},{int(round(t % 1 * 1000)) % 1000:03d}"
    return "\n".join(f"{i}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{' '.join(w['text'] for w in c['words'])}\n" for i, c in enumerate(cues, 1))


def loudness(path):
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True)
    return json.loads(done.stderr[done.stderr.rindex("{"): done.stderr.rindex("}") + 1])


def mix(folder, events, video, out):
    """The film's sound (sound.mixdown: voice, a continuous ducked music bed, room tone, effects, -14 LUFS, true peak
    under -1 dBTP) joined to the silent film. The encoder moves peaks and level a little, so the delivered file is measured."""
    folder, out = Path(folder), Path(out)
    seconds = float(json.loads(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", video]).stdout)["format"]["duration"])
    sound.mixdown(folder / "narration.wav", events, folder / "mix.wav", duration=seconds,
                  seed=int(sum(map(ord, folder.name))) % 997)  # each film its own chords and tempo, the same on every rerun
    gain = 0.0
    for _ in range(3):
        run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", folder / "mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=disabled:attack=5:release=60",
             "-c:a", "aac", "-b:a", "192k", "-ar", str(RATE), "-movflags", "+faststart", out], timeout=600)
        m = sound.measure(out)
        if abs(m["lufs"] + 14) <= 0.5 and (m["true_peak"] or -99) <= -1.0:
            break
        gain += -14 - m["lufs"] - max(0.0, (m["true_peak"] or -99) + 1.0)  # a peak over the ceiling costs a little level
    return m["lufs"]
