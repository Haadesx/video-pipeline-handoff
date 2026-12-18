#!/usr/bin/env python3
"""Rig-side Wan 2.2 I2V batch for the ink-silhouette pilot ("THE TOWER WALKS").

For each shot: submit_sakshi_wan.py (49 frames, 720x1280, block-swap 20,
--no-1080) from /srv/ai/comfy/input/ink_sN.png with the motion prompt in
/srv/ai/projects/shorts-ink/sN_pos.txt.  Records wan_batch_status.json; a failed
shot is logged and the batch continues.

Usage: python3 ink_wan_batch.py [s1 s2 ...]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

TOOLS = "/srv/ai/projects/wan22/tools"
PROMPTS = Path("/srv/ai/projects/shorts-ink")
OUT = Path("/srv/ai/comfy/output/shorts/ink")
STATUS = PROMPTS / "wan_batch_status.json"
NEG = Path(f"{PROMPTS}/neg.txt").read_text().strip()

JOBS = [(f"s{n}", f"ink_s{n}.png", f"s{n}_pos.txt", 7000 + n) for n in range(1, 9)]


def main():
    status = json.loads(STATUS.read_text()) if STATUS.exists() else {}
    only = set(sys.argv[1:])
    for name, image, prompt_file, seed in JOBS:
        if only and name not in only:
            continue
        prompt = Path(f"{PROMPTS}/{prompt_file}")
        t0 = time.time()
        print(f"[{name}] start image={image} seed={seed}", flush=True)
        r = subprocess.run(
            ["python3", "-u", "submit_sakshi_wan.py", "--image", image,
             "--motion-file", str(prompt), "--neg", NEG,
             "--frames", "49", "--block-swap", "20", "--no-1080",
             "--prefix", f"shorts/ink/{name}", "--seed", str(seed)],
            cwd=TOOLS, capture_output=True, text=True, timeout=1800)
        out = OUT / name / "delivery_00001.mp4"
        ok = r.returncode == 0 and out.exists() and out.stat().st_size > 100_000
        status[name] = {"ok": ok, "seconds": round(time.time() - t0), "image": image,
                        "seed": seed, "bytes": out.stat().st_size if out.exists() else 0,
                        "rc": r.returncode}
        STATUS.write_text(json.dumps(status, indent=1))
        print(f"[{name}] {'OK' if ok else 'FAIL'} {status[name]['seconds']}s "
              f"{status[name]['bytes']}B", flush=True)
        if not ok:
            print(r.stdout[-400:], r.stderr[-400:], flush=True)
    print("INK_WAN_BATCH_DONE", flush=True)


if __name__ == "__main__":
    main()
