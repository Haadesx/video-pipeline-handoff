#!/usr/bin/env python3
"""Run every illustration prompt through krea_illustrate.py on the rig (one subprocess each)."""
import json
import subprocess
import sys
import time

P = "/tmp/illustration_redo_prompts.json"
PY = "/srv/ai/venvs/comfyui/bin/python"
TOOL = "/tmp/krea_illustrate.py"


def main():
    d = json.loads(open(P).read())
    style = d["style"]
    only = sys.argv[1:] or list(d["shots"])
    for name in only:
        prompt = d["shots"][name] + ", " + style
        t0 = time.time()
        out = subprocess.run([PY, TOOL, "--prompt", prompt, "--prefix", f"r2_{name}",
                              "--width", "1080", "--height", "1920", "--seed", "41"],
                             capture_output=True, text=True, timeout=1200)
        tail = (out.stdout or "").strip().splitlines()[-1:] or [out.stderr[-200:]]
        print(f"[{name}] {time.time()-t0:.0f}s rc={out.returncode} {tail}", flush=True)


if __name__ == "__main__":
    main()
