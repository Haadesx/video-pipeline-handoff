#!/usr/bin/env python3
"""Build shot.html, render it through the shorts-factory headless-Chrome recorder,
encode the mp4 (same flags as factory/film.py), and write a contact sheet.

Rerun:  python3 experiments/three-proof/shoot.py
        python3 experiments/three-proof/check.py
Options: --build-only   rebuild shot.html and stop
         --probe        render 4 probe frames only (fast composition check)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                       # /Volumes/Auxilary/Hermes/shorts-factory
CAMERA = ROOT / "stage" / "camera.mjs"
THREE_DIR = Path("/Volumes/Auxilary/Hermes/worldmonitor_official/node_modules/three")
ESBUILD = Path("/Volumes/Auxilary/Hermes/worldmonitor_official/node_modules/.bin/esbuild")
CHROME = os.environ.get("SF_CHROME") or str(
    Path.home() / ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2"
    / "chrome-headless-shell-mac-arm64/chrome-headless-shell")

FPS = 30
TOTAL = 4.0
N = round(TOTAL * FPS)  # 120


def build_shot():
    """Bundle scene.js + three.js into one self-contained shot.html."""
    with tempfile.TemporaryDirectory(prefix="tp-build-") as td:
        bundle = Path(td) / "bundle.js"
        cmd = [str(ESBUILD), str(HERE / "scene.js"), "--bundle", "--format=iife", "--minify",
               "--target=es2020", f"--alias:three={THREE_DIR / 'build/three.module.min.js'}",
               f"--outfile={bundle}", "--log-level=warning"]
        subprocess.run(cmd, check=True)
        js = bundle.read_text().replace("</script", "<\\/script")
    html = (HERE / "page.template.html").read_text().replace("%%BUNDLE%%", js)
    out = HERE / "shot.html"
    out.write_text(html)
    return out


def run_camera(page, times, out_dir, first=0, parts=True, lint=True, deadline=900):
    out_dir.mkdir(parents=True, exist_ok=True)
    job = dict(page=str(page), times=times, out=str(out_dir), width=1080, lint=lint, first=first,
               png=False, parts=parts, chrome=CHROME, deadline=deadline)
    t0 = time.monotonic()
    done = subprocess.run(["node", str(CAMERA)], input=json.dumps(job), capture_output=True,
                          text=True, timeout=deadline + 60)
    wall = time.monotonic() - t0
    try:
        report = json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        report = {"problems": [f"camera failed (rc={done.returncode}): {done.stderr[-400:]}"], "lint": {}, "sfx": []}
    return report, wall, done.returncode


def encode(frames_dir, mp4):
    partial = mp4.with_suffix(".part.mp4")
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames_dir / "%05d.jpg"),
        "-c:v", "libx264", "-preset", "slow", "-crf", "16",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv",
        "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        str(partial)], check=True)
    partial.replace(mp4)


def contact_sheet(frames, out, cols=4, width=270, labels=None):
    font = ImageFont.load_default(26)
    h, strip = round(width * 16 / 9), 36 if labels else 0
    rows = -(-len(frames) // cols)
    canvas = Image.new("RGB", (cols * (width + 8), rows * (h + strip + 8)), "#777")
    draw = ImageDraw.Draw(canvas)
    for i, p in enumerate(frames):
        x, y = (i % cols) * (width + 8) + 4, (i // cols) * (h + strip + 8) + 4
        canvas.paste(Image.open(p).convert("RGB").resize((width, h), Image.LANCZOS), (x, y + strip))
        if labels:
            draw.text((x + 4, y), labels[i], fill="white", font=font)
    canvas.save(out, quality=90)
    return Path(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    page = build_shot()
    print(f"built {page} ({page.stat().st_size / 1024:.0f} KB)")
    if args.build_only:
        return 0

    out = HERE / "out"
    out.mkdir(parents=True, exist_ok=True)

    if args.probe:
        pdir = out / "probe"
        if pdir.exists():
            shutil.rmtree(pdir)
        times = [0.0, 1.333, 2.667, 3.967]
        report, wall, rc = run_camera(page, times, pdir, parts=True, lint=True)
        print(json.dumps({"problems": report.get("problems"), "lint": report.get("lint"),
                          "wall_s": round(wall, 2), "parts": report.get("parts")}, indent=1))
        files = sorted(pdir.glob("*.jpg"))
        contact_sheet(files, out / "probe-sheet.jpg", cols=4, width=270,
                      labels=[f"t={t:.2f}s" for t in times])
        print(f"probe sheet: {out / 'probe-sheet.jpg'} ({len(files)} frames, rc={rc})")
        return 0

    frames_dir = out / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    times = [round(i / FPS, 6) for i in range(N)]
    print(f"rendering {N} frames via {CAMERA.name} …")
    report, wall, rc = run_camera(page, times, frames_dir, parts=True, lint=True, deadline=900)
    got = len(list(frames_dir.glob("*.jpg")))
    sizes = [p.stat().st_size for p in sorted(frames_dir.glob("*.jpg"))]
    meta = {
        "frames_requested": N, "frames_captured": got, "fps": FPS, "total": TOTAL,
        "render_wall_seconds": round(wall, 2),
        "sec_per_frame": round(wall / max(1, got), 3),
        "frames_bytes_total": sum(sizes), "frame_bytes_mean": round(sum(sizes) / max(1, len(sizes))),
        "chrome": CHROME, "camera_rc": rc,
    }
    (out / "report.json").write_text(json.dumps({**report, "meta": meta}, indent=1))
    print(f"recorder: {got}/{N} frames in {meta['render_wall_seconds']}s "
          f"({meta['sec_per_frame']} s/frame), problems={report.get('problems')}, lint={report.get('lint')}")
    if got != N:
        print("ERROR: frame count mismatch", file=sys.stderr)
        return 1

    mp4 = out / "proof.mp4"
    t0 = time.monotonic()
    encode(frames_dir, mp4)
    enc = time.monotonic() - t0
    meta["encode_seconds"] = round(enc, 2)
    meta["mp4_bytes"] = mp4.stat().st_size
    (out / "report.json").write_text(json.dumps({**report, "meta": meta}, indent=1))
    print(f"encoded {mp4} ({meta['mp4_bytes'] / 1e6:.2f} MB) in {enc:.1f}s")

    pick = [0, 11, 22, 33, 44, 55, 66, 77, 88, 99, 110, 119]
    labels = [f"t={i / FPS:.2f}s" for i in pick]
    sheet = contact_sheet([frames_dir / f"{i:05d}.jpg" for i in pick], out / "contact-sheet.jpg", cols=4, labels=labels)
    meta["contact_sheet"] = str(sheet)
    (out / "report.json").write_text(json.dumps({**report, "meta": meta}, indent=1))
    print(f"contact sheet: {sheet}")
    print(f"meta: {json.dumps(meta)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
