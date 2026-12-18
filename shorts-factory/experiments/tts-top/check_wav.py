import wave, numpy as np, glob, os
for p in sorted(glob.glob("/Volumes/Auxilary/Hermes/shorts-factory/experiments/tts-top/samples/*.wav")):
    w = wave.open(p)
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32767
    print(f"{os.path.basename(p)}: rms={np.sqrt((a**2).mean()):.4f} peak={np.abs(a).max():.3f} sr={w.getframerate()} dur={w.getnframes()/w.getframerate():.2f}s")
