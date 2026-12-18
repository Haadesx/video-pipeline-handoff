#!/usr/bin/env python3
"""Render any world.json through the kit (the hook factory/film.py would call).

usage: python3 tools/render_world.py WORLD.json OUT.mp4 [--browser /path/chrome] [--concurrency 4]
On the Mac, leave --browser off to use remotion.config / Remotion's own Chrome."""
import json, os, subprocess, sys, tempfile

KIT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
world, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
args = sys.argv[3:]
browser = args[args.index("--browser") + 1] if "--browser" in args else None
conc = args[args.index("--concurrency") + 1] if "--concurrency" in args else "4"
chk = subprocess.run([sys.executable, os.path.join(KIT, "tools", "check_world.py"), world])
if chk.returncode: sys.exit("world.json has errors; not rendering")
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
    json.dump({"world": json.load(open(world)), "debug": False}, f)
cmd = ["npx", "remotion", "render", "src/index.ts", "WorldScene", out, f"--props={f.name}", f"--concurrency={conc}", "--crf=18"]
if browser: cmd += [f"--browser-executable={browser}", "--gl=swiftshader"]
sys.exit(subprocess.run(cmd, cwd=KIT).returncode)
