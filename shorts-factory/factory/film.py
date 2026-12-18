"""Turns a film (a dict of scenes) into a page, photographs of it, and finally a silent movie."""
import base64
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "stage"
WORLDS = json.loads((STAGE / "worlds.json").read_text())
FPS = 30
CHROME = os.environ.get("SF_CHROME") or str(
    Path.home() / ".cache/hyperframes/chrome/chrome-headless-shell/mac_arm-152.0.7928.2"
    / "chrome-headless-shell-mac-arm64/chrome-headless-shell")


def page(film):
    b64 = lambda name: base64.b64encode((STAGE / "vendor" / name).read_bytes()).decode()
    world = ";".join(f"--{k}:{v}" for k, v in WORLDS[film["world"]].items() if k != "mood")
    html = (STAGE / "page.html").read_text()
    # "</" inside data would close the script tag early
    data = json.dumps({"title": "", **{k: v for k, v in film.items() if k != "world"}}).replace("</", "<\\/")
    for key, value in {"INTER": b64("fonts/Inter-latin.woff2"), "MONO": b64("fonts/JetBrainsMono-latin.woff2"),
                       "WORLD": world, "GSAP": (STAGE / "vendor/gsap.min.js").read_text(),
                       "RUNTIME": (STAGE / "runtime.js").read_text(), "FILM": data}.items():
        html = html.replace(f"%%{key}%%", value)
    return html


def shoot(film, times, out, width=1080, lint=False, first=0, png=False, deadline=900, parts=False):
    """Photograph the film at `times` (seconds). Returns (files, report). With `parts` the report says for every photograph where each part of the drawing is."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(page(film))
    job = dict(page=f.name, times=times, out=str(out), width=width, lint=lint, first=first, png=png, parts=parts,
               chrome=CHROME, deadline=deadline)
    try:
        done = subprocess.run(["node", str(STAGE / "camera.mjs")], input=json.dumps(job), capture_output=True,
                              text=True, timeout=deadline + 60)
    finally:
        os.unlink(f.name)
    try:
        report = json.loads(done.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        report = {"problems": [f"camera failed: {done.stderr[-400:]}"], "lint": {}, "sfx": []}
    ext = "png" if png else "jpg"
    files = [out / f"{first + i:05d}.{ext}" for i in range(len(times))]
    return [p for p in files if p.exists()], report


def sheet(files, out, cols=4, labels=None, width=270):
    """One contact sheet, read left to right then down. Labels go in a strip above each frame."""
    font = ImageFont.load_default(26)
    h, strip = round(width * 16 / 9), 36 if labels else 0
    rows = -(-len(files) // cols)
    canvas = Image.new("RGB", (cols * (width + 8), rows * (h + strip + 8)), "#777")
    draw = ImageDraw.Draw(canvas)
    for i, p in enumerate(files):
        x, y = (i % cols) * (width + 8) + 4, (i // cols) * (h + strip + 8) + 4
        canvas.paste(Image.open(p).convert("RGB").resize((width, h), Image.LANCZOS), (x, y + strip))
        if labels:
            draw.text((x + 4, y), labels[i], fill="white", font=font)
    canvas.save(out, quality=90)
    return Path(out)


def movement(files):
    """How much the picture changes from one photograph to the next, 0 to 100 (caption band ignored)."""
    small = [Image.open(p).convert("L").resize((108, 192)).crop((0, 8, 108, 134)) for p in files]
    return [round(100 * ImageStat.Stat(ImageChops.difference(a, b).point(lambda v: 255 if v > 12 else 0)).mean[0] / 255, 1)
            for a, b in zip(small, small[1:])]


def render(film, out, workers=4):
    """Every frame, in parallel browsers, then one silent H.264 file. Returns the camera report."""
    out = Path(out)
    total = max(s["start"] + s["dur"] for s in film["scenes"])
    count = round(total * FPS)
    for left in out.parent.glob("frames-*"):  # a run that was killed leaves a quarter of a gigabyte behind
        shutil.rmtree(left, ignore_errors=True)
    frames = Path(tempfile.mkdtemp(prefix="frames-", dir=out.parent))
    try:
        size = -(-count // workers)
        spans = [range(a, min(a + size, count)) for a in range(0, count, size)]
        with ThreadPoolExecutor(workers) as pool:
            reports = list(pool.map(lambda r: shoot(film, [i / FPS for i in r], frames, first=r[0], deadline=1500)[1], spans))
        got = len(list(frames.glob("*.jpg")))
        if got != count:
            raise RuntimeError(f"captured {got} of {count} frames: {[r['problems'] for r in reports]}")
        partial = out.with_suffix(".part.mp4")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"),
                        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                        "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                        str(partial)], check=True)
        partial.replace(out)
        return reports[0]
    finally:
        shutil.rmtree(frames, ignore_errors=True)
