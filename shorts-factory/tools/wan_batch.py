#!/usr/bin/env python3
"""Sequential Wan 2.2 I2V batch for the touch-display episode (rig-side).

Runs submit_sakshi_wan.py per shot (49 frames, 720x1280, block-swap 20, --no-1080),
records per-shot success in wan_batch_status.json, and never blocks on a failure:
a failed shot is logged and the batch continues.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

TOOLS = "/srv/ai/projects/wan22/tools"
PROMPTS = "/srv/ai/projects/shorts-tsf"
OUT = "/srv/ai/comfy/output/shorts/tsf"
STATUS = Path("/srv/ai/projects/shorts-tsf/wan_batch_status.json")
NEG = Path(f"{PROMPTS}/neg.txt").read_text().strip()

# (name, image in /srv/ai/comfy/input, prompt file, seed)
JOBS = [
    ("s2", "tsf_hover_s2.png", "s2_pos.txt", 1002),
    ("s3", "tsf_s3.png", "s3_pos.txt", 1003),
    ("s4", "tsf_s4.png", "s4_pos.txt", 1004),
    ("s5", "tsf_hover_s5.png", "s5_pos.txt", 1005),
    ("s6", "tsf_s6.png", "s6_pos.txt", 1006),
    ("s7", "tsf_s7.png", "s7_pos.txt", 1007),
    ("s8", "tsf_s8.png", "s8_pos.txt", 1008),
    ("s9", "tsf_hover_s9.png", "s9_pos.txt", 1009),
]


def main():
    status = json.loads(STATUS.read_text()) if STATUS.exists() else {}
    only = set(sys.argv[1:])
    for name, image, prompt_file, seed in JOBS:
        if only and name not in only:
            continue
        prompt = Path(f"{PROMPTS}/{prompt_file}").read_text().strip()
        t0 = time.time()
        print(f"[{name}] start image={image} seed={seed}", flush=True)
        r = subprocess.run(
            ["python3", "-u", "submit_sakshi_wan.py", "--image", image,
             "--motion-file", f"{PROMPTS}/{prompt_file}", "--neg", NEG,
             "--frames", "49", "--block-swap", "20", "--no-1080",
             "--prefix", f"shorts/tsf/{name}", "--seed", str(seed)],
            cwd=TOOLS, capture_output=True, text=True, timeout=1800)
        out = Path(f"{OUT}/{name}/delivery_00001.mp4")
        ok = r.returncode == 0 and out.exists() and out.stat().st_size > 100_000
        status[name] = {"ok": ok, "seconds": round(time.time() - t0), "image": image,
                        "seed": seed, "bytes": out.stat().st_size if out.exists() else 0,
                        "rc": r.returncode}
        STATUS.write_text(json.dumps(status, indent=1))
        print(f"[{name}] {'OK' if ok else 'FAIL'} {status[name]['seconds']}s "
              f"{status[name]['bytes']}B", flush=True)
        if not ok:
            print(r.stdout[-400:], r.stderr[-400:], flush=True)
    print("WAN_BATCH_DONE", flush=True)


if __name__ == "__main__":
    main()
