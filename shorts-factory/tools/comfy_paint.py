#!/usr/bin/env python3
"""One picture from a ComfyUI server anywhere on the network: the image backend's command for Krea2 (docs/BACKENDS.md).

It is tools/krea_illustrate.py turned into a client: that one runs on the rig and leaves the PNG there; this one
runs on the Mac (or anywhere), sends the same Krea2 graph to --api, waits, and downloads the result to --out.

  python3 tools/comfy_paint.py --api http://HOST:8188 --workflow krea2_txt2img.json \
      --prompt "..." --negative "..." --seed 7 --width 1152 --height 2048 --out world.png

--workflow   the ComfyUI API-format graph (the rig keeps it at /srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json;
             copy it once: scp hermes-linux:/srv/ai/projects/sakshi-avatar/workflows/krea2_txt2img.json ~/.hermes/)
--before / --after   optional shell commands run around the picture, e.g. to hand the GPU from the text model to ComfyUI and back
Exit 0 and a PNG at --out, or a non-zero exit with the reason. Standard library only.
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request


def get(url, timeout=30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True, help="the ComfyUI server, http://host:port")
    ap.add_argument("--workflow", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--negative", default="text, watermark, logo, blurry, low quality, deformed")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--width", type=int, default=1152)
    ap.add_argument("--height", type=int, default=2048)
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--before", default="")
    ap.add_argument("--after", default="")
    a = ap.parse_args()
    api = a.api.rstrip("/")

    wf = json.loads(open(a.workflow).read())
    wf.pop("15", None)                         # the graph's LoRA loader, unused for plain Krea2 (as krea_illustrate.py)
    wf["3"]["inputs"]["model"] = ["10", 0]
    wf["6"]["inputs"]["text"] = a.prompt
    wf["7"]["inputs"]["text"] = a.negative
    wf["5"]["inputs"].update(width=a.width, height=a.height, batch_size=1)
    wf["3"]["inputs"].update(steps=a.steps, seed=a.seed)
    wf["99"]["inputs"]["filename_prefix"] = "sf_world"

    if a.before:
        subprocess.run(a.before, shell=True, check=True, timeout=300)
    try:
        try:
            get(f"{api}/system_stats", timeout=10)
        except Exception as e:
            sys.exit(f"ComfyUI does not answer at {api}: {type(e).__name__}")
        req = urllib.request.Request(f"{api}/prompt", data=json.dumps({"prompt": wf}).encode(), headers={"Content-Type": "application/json"})
        pid = json.loads(urllib.request.urlopen(req, timeout=60).read())["prompt_id"]
        deadline, hist = time.time() + a.timeout, {}
        while time.time() < deadline:
            hist = json.loads(get(f"{api}/history/{pid}"))
            if pid in hist:
                break
            time.sleep(2)
        if pid not in hist:
            sys.exit(f"no picture after {a.timeout} s")
        entry = hist[pid]
        if entry.get("status", {}).get("status_str") == "error":
            sys.exit(f"ComfyUI failed: {json.dumps(entry['status'])[:400]}")
        images = entry.get("outputs", {}).get("99", {}).get("images", [])
        if not images:
            sys.exit("ComfyUI finished without a picture")
        img = images[0]
        q = urllib.parse.urlencode(dict(filename=img["filename"], subfolder=img.get("subfolder", ""), type=img.get("type", "output")))
        with open(a.out, "wb") as f:
            f.write(get(f"{api}/view?{q}", timeout=120))
    finally:
        if a.after:
            subprocess.run(a.after, shell=True, timeout=300)
    print(json.dumps({"out": a.out, "seed": a.seed}))


if __name__ == "__main__":
    main()
