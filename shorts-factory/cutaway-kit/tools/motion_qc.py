#!/usr/bin/env python3
"""Measure a rendered Short: motion per frame, still stretches, hard cuts,
per-shot motion, loudness, and caption pacing from the world.json.

Motion = mean absolute difference between consecutive frames, grayscale,
downscaled to 90x160 (same measure as the owner's qc.py gate: shot mean >= 6.5,
peak >= 8.5, no still half-second). Loudness = ffmpeg ebur128 integrated LUFS.

usage: python3 tools/motion_qc.py out/video.mp4 [src/data/world.json] [--json out.json]
"""
import json, subprocess, sys
import numpy as np

W, H = 90, 160

def frames(path):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={W}:{H}:flags=area,format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)

def lufs(path):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    out = {}
    for line in r.stderr.splitlines()[::-1]:
        s = line.strip()
        if s.startswith("I:") and "I" not in out: out["I"] = float(s.split()[1])
        if s.startswith("Peak:") and "peak" not in out: out["peak"] = float(s.split()[1])
    return out

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    jout = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if jout in args: args.remove(jout)
    video, world = args[0], (json.load(open(args[1])) if len(args) > 1 else None)
    f = frames(video)
    fps = (world or {}).get("fps", 30)
    d = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))  # d[i] = change from frame i to i+1
    n = len(f)
    still_thr, cut_thr = 0.5, 30.0
    # still stretches: >= 15 consecutive frame-steps under the threshold (half a second)
    stills, run = [], 0
    for i, v in enumerate(np.append(d, 99)):
        if v < still_thr: run += 1
        else:
            if run >= 15: stills.append(((i - run) / fps, i / fps))
            run = 0
    # jumps: runs of frames changing by more than cut_thr (a hard cut is 1 frame, a whip several)
    cuts, i = [], 0
    while i < len(d):
        if d[i] > cut_thr:
            j = i
            while j + 1 < len(d) and d[j + 1] > cut_thr: j += 1
            cuts.append({"at_s": round((i + 1) / fps, 2), "frames": j - i + 1, "kind": "cut" if j == i else "whip/fast move"})
            i = j + 1
        else: i += 1
    rep = {"video": video, "frames": n, "seconds": round(n / fps, 2),
           "motion_mean": round(float(d.mean()), 2), "motion_median": round(float(np.median(d)), 2),
           "motion_p10": round(float(np.percentile(d, 10)), 2), "motion_peak": round(float(d.max()), 2),
           "frames_below_still_threshold_pct": round(100 * float((d < still_thr).mean()), 1),
           "still_stretches_over_0.5s": [[round(a, 2), round(b, 2)] for a, b in stills],
           "jumps": cuts, "loudness": lufs(video)}
    if world:
        shots, t0 = [], 0.0
        words = world.get("words", [])
        for s in world["shots"]:
            a, b = int(round(t0 * fps)), int(round((t0 + s["duration"]) * fps))
            seg = d[a:max(a + 1, b - 1)]
            ws = [w for w in words if t0 <= w["start"] < t0 + s["duration"]]
            chars = sum(len(w["text"]) + 1 for w in ws)
            shots.append({"id": s["id"], "start": round(t0, 2), "dur": s["duration"],
                          "motion_mean": round(float(seg.mean()), 2), "motion_peak": round(float(seg.max()), 2),
                          "motion_min": round(float(seg.min()), 2),
                          "callouts": len(s.get("callouts", [])), "fx": len(s.get("fx", [])),
                          "words_per_s": round(len(ws) / s["duration"], 2), "chars_per_s": round(chars / s["duration"], 1)})
            t0 += s["duration"]
        durs = [s["duration"] for s in world["shots"]]
        rep["shots"] = shots
        rep["avg_shot_s"] = round(sum(durs) / len(durs), 2)
        rep["first_callout_s"] = min((s["start"] + c["at"]) for s, w in zip(shots, world["shots"]) for c in w.get("callouts", [])) if any(w.get("callouts") for w in world["shots"]) else None
        rep["words_per_s_overall"] = round(len(words) / max(1e-6, t0), 2)
    txt = json.dumps(rep, indent=1)
    print(txt)
    if jout: open(jout, "w").write(txt)

if __name__ == "__main__":
    main()
