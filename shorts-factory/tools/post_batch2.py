#!/usr/bin/env python3
"""Rig-side post batch: RIFE 32fps 1080x1920 tier per shot.

ComfyUI's VHS post graph wedges the worker after one job (queue_running forever,
GPU idle), so this restarts the full-stack ComfyUI before every shot.
"""
import json
import subprocess
import time
import pathlib

RUN = "/srv/ai/migration/wan-bootstrap/run_comfy.sh"
POST = "/srv/ai/projects/wan22/tools/post_1080.py"
OUT = pathlib.Path("/srv/ai/comfy/output/shorts/tsf")
STATUS = pathlib.Path("/srv/ai/projects/shorts-tsf/post_batch_status.json")

st = json.loads(STATUS.read_text()) if STATUS.exists() else {}
for n in range(3, 10):
    d = OUT / f"s{n}"
    t0 = time.time()
    subprocess.run(["bash", RUN, "stop"], capture_output=True, timeout=120)
    subprocess.run(["bash", RUN, "start"], capture_output=True, timeout=120)
    try:
        subprocess.run(["bash", RUN, "wait"], capture_output=True, timeout=200)
    except subprocess.TimeoutExpired:
        pass
    rc = None
    try:
        r = subprocess.run(["python3", POST, "--master", str(d / "master_00001.mp4"),
                            "--prefix", f"shorts/tsf/s{n}", "--tiers", "32"],
                           capture_output=True, text=True, timeout=180)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    outs = sorted(p.name for p in d.glob("instagram_1080x1920_32fps*.mp4"))
    st[f"s{n}"] = {"rc": rc, "sec": round(time.time() - t0), "out": outs}
    STATUS.write_text(json.dumps(st, indent=1))
    print(n, st[f"s{n}"], flush=True)
print("POST_BATCH2_DONE", flush=True)
