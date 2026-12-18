#!/usr/bin/env python3
"""Render a few times of a machine scene as stills + a contact sheet (fast look-dev).
usage: python3 tools/machine_stills.py SCENE.json OUTDIR [--times 1.5,4.2,...] [--mid] [--browser PATH] [--debug]
--mid: one still at the middle of every shot. Default browser flags are the cloud's (swangle + unsafe swiftshader)."""
import json, os, subprocess, sys

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
args = sys.argv[1:]
scene_path, out = args[0], args[1]
scene = json.load(open(scene_path))
def arg(f, d=None):
    return args[args.index(f) + 1] if f in args else d
times = []
if arg("--times"):
    times = [float(x) for x in arg("--times").split(",")]
if "--mid" in args or not times:
    t = 0.0
    for s in scene["shots"]:
        times.append(round(t + s["duration"] * 0.55, 3))
        t += s["duration"]
os.makedirs(out, exist_ok=True)
props = os.path.join(out, "props.json")
json.dump({"scene": scene, "times": times, "debug": "--debug" in args}, open(props, "w"))
browser = arg("--browser", "/home/user/browsers/chromium")
cmd = ["npx", "remotion", "render", "src/index.ts", "MachineFilm", out, "--sequence", "--image-format=png", f"--props={props}", f"--concurrency={arg('--concurrency', '2')}"]
if browser and os.path.exists(browser):
    cmd += [f"--browser-executable={browser}", "--gl=swangle", '--chromium-flags={"enable-unsafe-swiftshader":true}']
subprocess.run(cmd, cwd=KIT, check=True)
pngs = sorted(f for f in os.listdir(out) if f.endswith(".png") and f != "contact.png")
cols = 6 if len(pngs) > 8 else 4
rows = (len(pngs) + cols - 1) // cols
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-pattern_type", "glob", "-i", os.path.join(out, "*.png"), "-vf", f"scale=270:480,tile={cols}x{rows}", "-frames:v", "1", os.path.join(out, "contact.jpg")], check=True)
print(os.path.join(out, "contact.jpg"), times)
