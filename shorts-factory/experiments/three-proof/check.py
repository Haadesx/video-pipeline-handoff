#!/usr/bin/env python3
"""Acceptance checks for the three.js hero-shot proof (experiments/three-proof).

Run:  python3 experiments/three-proof/check.py
Exit 0 only when every check passes. Written before shot.html/shoot.py (RED first).
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CAMERA = ROOT / "stage" / "camera.mjs"
CHROME = os.environ.get("SF_CHROME") or str(
    Path.home() / ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2"
    / "chrome-headless-shell-mac-arm64/chrome-headless-shell")
FPS = 30
N = 120
SAMPLE_FRAMES = [0, 30, 60, 90, 119]

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_camera(page, times, out, first=0, parts=False, lint=False, deadline=600):
    out.mkdir(parents=True, exist_ok=True)
    job = dict(page=str(page), times=times, out=str(out), width=1080, lint=lint, first=first,
               png=False, parts=parts, chrome=CHROME, deadline=deadline)
    done = subprocess.run(["node", str(CAMERA)], input=json.dumps(job), capture_output=True,
                          text=True, timeout=deadline + 60)
    try:
        report = json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        report = {"problems": [f"camera failed: {done.stderr[-400:]}"], "lint": {}, "sfx": []}
    return report, done.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "out"))
    args = ap.parse_args()
    out = Path(args.out)
    frames_dir = out / "frames"
    page = HERE / "shot.html"
    mp4 = out / "proof.mp4"
    report_path = out / "report.json"

    # 1. frames exist: 120 jpegs, 00000..00119, each 1080x1920
    files = sorted(frames_dir.glob("*.jpg")) if frames_dir.is_dir() else []
    expected = [f"{i:05d}.jpg" for i in range(N)]
    names_ok = [p.name for p in files] == expected
    sizes_ok, dims_ok = True, True
    sizes = []
    bad = []
    for p in files:
        try:
            with Image.open(p) as im:
                if im.size != (1080, 1920):
                    dims_ok = False
                    bad.append(f"{p.name}:{im.size}")
                sizes.append(p.stat().st_size)
            if sizes[-1] < 20_000:
                sizes_ok = False
        except Exception as e:  # noqa: BLE001
            dims_ok = False
            bad.append(f"{p.name}:{e}")
    check("frames: 120 jpg at 1080x1920 (00000..00119)",
          len(files) == N and names_ok and dims_ok and sizes_ok,
          f"count={len(files)} names_ok={names_ok} dims_ok={dims_ok} bad={bad[:4]} "
          f"bytes_total={sum(sizes)} ({sum(sizes)/1e6:.2f} MB) mean={round(sum(sizes)/max(1,len(sizes))/1024)} KB")

    # 2. recorder report clean
    report = {}
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text())
        except ValueError as e:
            report = {"problems": [f"bad report.json: {e}"]}
    probs = report.get("problems")
    lint = report.get("lint")
    check("recorder report: problems empty and lint empty",
          isinstance(probs, list) and len(probs) == 0 and isinstance(lint, dict) and len(lint) == 0,
          f"problems={probs} lint={lint}")

    # 3. mp4: 1080x1920, 30 fps, ~4 s, h264, yuv420p, 120 frames
    probe = {}
    if mp4.is_file():
        done = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                               "-show_entries",
                               "stream=codec_name,width,height,avg_frame_rate,r_frame_rate,nb_read_frames,pix_fmt:format=duration,size",
                               "-of", "json", str(mp4)], capture_output=True, text=True)
        try:
            probe = json.loads(done.stdout)
        except ValueError:
            probe = {}
    stream = (probe.get("streams") or [{}])[0]
    fmt = probe.get("format") or {}
    try:
        duration = float(fmt.get("duration", 0))
    except ValueError:
        duration = 0.0
    mp4_ok = (mp4.is_file() and stream.get("codec_name") == "h264" and stream.get("width") == 1080
              and stream.get("height") == 1920 and stream.get("avg_frame_rate") == "30/1"
              and stream.get("pix_fmt") == "yuv420p" and str(stream.get("nb_read_frames", "")) == str(N)
              and 3.9 <= duration <= 4.1)
    check("mp4: 1080x1920, 30 fps, 120 frames, ~4 s, h264 yuv420p", mp4_ok,
          f"exists={mp4.is_file()} size={(mp4.stat().st_size if mp4.is_file() else 0)} B "
          f"probe={{codec={stream.get('codec_name')}, {stream.get('width')}x{stream.get('height')}, "
          f"fps={stream.get('avg_frame_rate')}, frames={stream.get('nb_read_frames')}, "
          f"pix_fmt={stream.get('pix_fmt')}, duration={duration:.3f}s}}")

    # 4. WebGL context actually created: fresh page probe through camera.mjs, parts() laced with __gl
    gl_ok, gl_detail = False, "shot.html missing or probe failed"
    if page.is_file():
        with tempfile.TemporaryDirectory(prefix="glprobe-") as td:
            rep, rc = run_camera(page, [0.0], Path(td), parts=True, deadline=300)
            parts = rep.get("parts") or []
            gl = (parts[0] if parts else {}).get("gl", "") if isinstance(parts[0] if parts else {}, dict) else ""
            ctx_ok = isinstance(gl, str) and gl.startswith("WebGL") and "RenderingContext" in gl
            gl_ok = rc == 0 and not rep.get("problems") and ctx_ok
            renderer_info = (parts[0] if parts else {}).get("rendererInfo", "") if parts else ""
            gl_detail = f"__gl={gl!r} renderer={str(renderer_info)[:120]!r} problems={rep.get('problems')}"
    check("WebGL: page created a WebGL context (window.__gl via parts())", gl_ok, gl_detail)

    # 5. determinism: re-render 5 sampled times in a fresh browser; byte-identical sha256
    det_ok, det_detail = False, "skipped"
    if page.is_file() and files:
        with tempfile.TemporaryDirectory(prefix="det-") as td:
            # same time list the full render used (shoot.py rounds to 6 dp; camera.mjs
            # serialises the float into `seek(<t>)`, so 119/30 unrounded is a different t)
            times = [round(i / FPS, 6) for i in SAMPLE_FRAMES]
            rep, rc = run_camera(page, times, Path(td), parts=False, deadline=300)
            rows, same = [], True
            for k, idx in enumerate(SAMPLE_FRAMES):
                a = frames_dir / f"{idx:05d}.jpg"
                b = Path(td) / f"{k:05d}.jpg"
                ha, hb = (sha256(a) if a.is_file() else "missing"), (sha256(b) if b.is_file() else "missing")
                ok = ha == hb and ha != "missing"
                same &= ok
                rows.append(f"{idx}:{'same' if ok else 'DIFF'}")
            det_ok = rc == 0 and same and not rep.get("problems")
            det_detail = f"frames=[{', '.join(rows)}] problems={rep.get('problems')}"
    check("determinism: 5 sampled frames re-rendered byte-identical (sha256)", det_ok, det_detail)

    # 6. no still half-second: every frame vs frame 15 later (0.5 s) shows real change
    move_ok, move_detail = False, "skipped"
    if len(files) == N:
        small = [Image.open(p).convert("L").resize((108, 192)) for p in files]
        diffs = []
        for i in range(0, N - 15, 5):
            d = ImageChops.difference(small[i], small[i + 15])
            diffs.append(100.0 * ImageStat.Stat(d).mean[0] / 255.0)
        mn, av = min(diffs), sum(diffs) / len(diffs)
        move_ok = mn > 0.15
        move_detail = f"0.5s-gap diff (0-100): min={mn:.2f} mean={av:.2f} samples={len(diffs)}"
    check("motion: no still half-second (0.5 s frame gap changes)", move_ok, move_detail)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
