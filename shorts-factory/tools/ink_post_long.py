#!/usr/bin/env python3
"""Rig-side: RIFE 32fps 1080x1920 tier for the 8 ink clips + two 161-frame long clips.

ComfyUI's VHS post graph wedges the worker after one job, so the post tier restarts
the full-stack ComfyUI before every shot (same trick as post_batch2.py).  The Wan
submits run back to back in the same server (they never wedged).

Outputs:
  /srv/ai/comfy/output/shorts/ink/sN/instagram_1080x1920_32fps_00001.mp4  (98 f, 32 fps)
  /srv/ai/comfy/output/shorts/inkL/s7|s8/master|delivery_00001.mp4        (161 f, 16 fps)
"""
import json
import pathlib
import subprocess
import time

RUN = "/srv/ai/migration/wan-bootstrap/run_comfy.sh"
POST = "/srv/ai/projects/wan22/tools/post_1080.py"
SWDIR = "/srv/ai/projects/wan22/tools"
OUT = pathlib.Path("/srv/ai/comfy/output/shorts/ink")
LONG = pathlib.Path("/srv/ai/comfy/output/shorts/inkL")
PROMPTS = pathlib.Path("/srv/ai/projects/shorts-ink")
STATUS = PROMPTS / "post_long_status.json"
NEG = (PROMPTS / "neg.txt").read_text().strip()

st = json.loads(STATUS.read_text()) if STATUS.exists() else {}


def restart_comfy():
    subprocess.run(["bash", RUN, "stop"], capture_output=True, timeout=120)
    subprocess.run(["bash", RUN, "start"], capture_output=True, timeout=120)
    try:
        subprocess.run(["bash", RUN, "wait"], capture_output=True, timeout=200)
    except subprocess.TimeoutExpired:
        pass


# 1. RIFE 32 fps 1080 tier per clip
for n in range(1, 9):
    key = f"post_s{n}"
    if st.get(key, {}).get("rc") == 0:
        continue
    t0 = time.time()
    restart_comfy()
    try:
        r = subprocess.run(["python3", POST, "--master", str(OUT / f"s{n}/master_00001.mp4"),
                            "--prefix", f"shorts/ink/s{n}", "--tiers", "32"],
                           capture_output=True, text=True, timeout=240)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    outs = sorted(p.name for p in (OUT / f"s{n}").glob("instagram_1080x1920_32fps*.mp4"))
    st[key] = {"rc": rc, "sec": round(time.time() - t0), "out": outs}
    STATUS.write_text(json.dumps(st, indent=1))
    print(key, st[key], flush=True)

# 2. two long clips (161 f = 10 s at 16 fps) from the s7 and s8 stills
for name, image, prompt_file, seed in [("s7", "ink_s7.png", "s7_pos.txt", 7107),
                                       ("s8", "ink_s8.png", "s8_pos.txt", 7108)]:
    key = f"long_{name}"
    if st.get(key, {}).get("ok"):
        continue
    t0 = time.time()
    try:
        r = subprocess.run(["python3", "-u", "submit_sakshi_wan.py", "--image", image,
                            "--motion-file", str(PROMPTS / prompt_file), "--neg", NEG,
                            "--frames", "161", "--block-swap", "20", "--no-1080",
                            "--prefix", f"shorts/inkL/{name}", "--seed", str(seed)],
                           cwd=SWDIR, capture_output=True, text=True, timeout=1800)
        rc = r.returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    out = LONG / name / "delivery_00001.mp4"
    ok = rc == 0 and out.exists() and out.stat().st_size > 100_000
    st[key] = {"ok": ok, "rc": rc, "sec": round(time.time() - t0),
               "bytes": out.stat().st_size if out.exists() else 0}
    STATUS.write_text(json.dumps(st, indent=1))
    print(key, st[key], flush=True)

subprocess.run(["bash", RUN, "stop"], capture_output=True, timeout=120)
subprocess.run(["systemctl", "--user", "start", "qwen4-basalt"], capture_output=True, timeout=60)
print("POST_LONG_DONE", flush=True)
