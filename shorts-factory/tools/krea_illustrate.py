#!/srv/ai/venvs/comfyui/bin/python
"""Krea2 illustration generator (no LoRA) — one prompt -> one PNG via local ComfyUI.

Built from the certified sakshi krea2 graph with the LoRA loader bypassed:
node 15 (LoraLoaderModelOnly) is dropped and KSampler.model is wired to node 10 (UNETLoader).

Usage: krea_illustrate.py --prompt "..." [--negative "..."] [--seed N] [--width 768] [--height 1365]
                          [--steps 8] [--prefix slug] [--out-dir /srv/ai/comfy/output]
"""
import argparse
import json
import os
import sys
import time
import urllib.request

WORKFLOW = "/srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json"
API = "http://127.0.0.1:8188"
OUTPUT_DIR = "/srv/ai/comfy/output"

DEFAULT_NEG = "text, watermark, logo, blurry, low quality, deformed, extra fingers, bad anatomy, cropped"


def http_get_json(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--negative", default=DEFAULT_NEG)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--width", type=int, default=768)
    ap.add_argument("--height", type=int, default=1365)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--prefix", default="illus")
    ap.add_argument("--out-dir", default=OUTPUT_DIR)
    ap.add_argument("--api", default=API)
    a = ap.parse_args()

    wf = json.loads(open(WORKFLOW).read())
    wf.pop("15", None)                                  # drop the Sakshi LoRA loader
    wf["3"]["inputs"]["model"] = ["10", 0]              # KSampler reads the base UNET directly
    wf["6"]["inputs"]["text"] = a.prompt
    wf["7"]["inputs"]["text"] = a.negative
    wf["5"]["inputs"]["width"] = a.width
    wf["5"]["inputs"]["height"] = a.height
    wf["5"]["inputs"]["batch_size"] = 1
    wf["3"]["inputs"]["steps"] = a.steps
    wf["3"]["inputs"]["seed"] = a.seed if a.seed is not None else int(time.time()) % 2147483647
    wf["99"]["inputs"]["filename_prefix"] = a.prefix

    try:
        http_get_json(f"{a.api}/system_stats")
    except Exception as e:
        sys.exit(f"ComfyUI not reachable at {a.api}: {e}")

    payload = json.dumps({"prompt": wf}).encode()
    req = urllib.request.Request(f"{a.api}/prompt", data=payload, headers={"Content-Type": "application/json"})
    pid = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())["prompt_id"]
    print(f"submitted prompt_id={pid} seed={wf['3']['inputs']['seed']} {a.width}x{a.height} steps={a.steps}", flush=True)

    deadline = time.time() + 900
    hist = {}
    while time.time() < deadline:
        hist = http_get_json(f"{a.api}/history/{pid}")
        if pid in hist:
            break
        time.sleep(2)
    if pid not in hist:
        sys.exit("TIMEOUT waiting for history")
    entry = hist[pid]
    status = entry.get("status", {})
    if status.get("status_str") == "error":
        sys.exit(f"GENERATION ERROR: {json.dumps(status)[:500]}")
    images = entry.get("outputs", {}).get("99", {}).get("images", [])
    if not images:
        sys.exit("NO OUTPUT IMAGES in history entry")
    for img in images:
        path = os.path.join(a.out_dir, img.get("subfolder", ""), img["filename"])
        print(json.dumps({"path": path, "bytes": os.path.getsize(path) if os.path.exists(path) else 0}))


if __name__ == "__main__":
    main()
