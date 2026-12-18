#!/usr/bin/env python3
"""world-pilot-touch: depth map -> N depth-band RGBA layers for 2.5D parallax.

Input : experiments/world-pilot-touch/world.png  (1152x2048)
Output: remotion/public/world/touch/{layer_0..N-1.png, depth.png, layers.json}

Depth Anything V2 Small (24.8M params), MPS, via the tts-top venv python:
    ./experiments/tts-top/venv/bin/python experiments/world-pilot-touch/build_layers.py

Predicted depth is disparity-like: HIGHER = CLOSER. Band 0 is the furthest.
"""
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "experiments/world-pilot-touch/world.png"
OUT = ROOT / "remotion/public/world/touch"
N = 6
MODEL = "depth-anything/Depth-Anything-V2-Small-hf"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    img = Image.open(SRC).convert("RGB")
    w, h = img.size

    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    proc = AutoImageProcessor.from_pretrained(MODEL)
    model = AutoModelForDepthEstimation.from_pretrained(MODEL).to("mps").eval()
    inputs = proc(images=img, return_tensors="pt").to("mps")
    with torch.no_grad():
        out = model(**inputs).predicted_depth  # (1, h', w')
    d = torch.nn.functional.interpolate(
        out.unsqueeze(1), size=(h, w), mode="bilinear", align_corners=False
    )[0, 0].cpu().numpy()

    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    dn = np.clip((d - lo) / (hi - lo), 0, 1).astype(np.float32)

    # sign check: the hand is top-right, the chassis bottom — nearer should be larger
    tr = dn[: h // 3, int(w * 0.66):].mean()
    bl = dn[int(h * 0.6):, : int(w * 0.5)].mean()
    if tr < bl:
        dn = 1.0 - dn
    print(f"depth: top-right {tr:.2f} vs bottom-left {bl:.2f} -> {'inverted' if tr < bl else 'ok'}")

    Image.fromarray((dn * 255).astype(np.uint8)).save(OUT / "depth.png")

    edges = np.quantile(dn, np.linspace(0, 1, N + 1))
    layers = []
    for i in range(N):
        a, b = float(edges[i]), float(edges[i + 1])
        wdt = max((b - a) * 0.35, 0.02)
        up = np.clip((dn - a) / wdt, 0, 1) if i > 0 else np.ones_like(dn)
        dn_ = np.clip((b - dn) / wdt, 0, 1) if i < N - 1 else np.ones_like(dn)
        alpha = (up * dn_).astype(np.float32)
        m = alpha > 0.004
        mask = np.where(m, dn, 0.0)
        centre = float(mask[m].mean()) if m.any() else (a + b) / 2
        rgba = np.dstack([np.asarray(img), (alpha * 255).astype(np.uint8)])
        Image.fromarray(rgba, "RGBA").save(OUT / f"layer_{i}.png")
        layers.append({"file": f"world/touch/layer_{i}.png", "lo": round(a, 4),
                       "hi": round(b, 4), "center": round(centre, 4),
                       "cover": round(float((alpha > 0.5).mean()), 3)})
        print(i, layers[-1])

    (OUT / "layers.json").write_text(json.dumps(
        {"size": [w, h], "n": N, "depth": "world/touch/depth.png", "layers": layers}, indent=1))
    print("wrote", OUT / "layers.json")


if __name__ == "__main__":
    main()
