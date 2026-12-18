#!/usr/bin/env python3
"""World image -> depth map -> N depth-band RGBA layers for 2.5D parallax.

CLI version of experiments/world-pilot-touch/build_layers.py (same algorithm:
Depth Anything V2 Small, 2-98 % percentile normalisation, sign check, quantile
bands with soft 35 % feathered edges). Writes layer_0..N-1.png (0 = furthest),
depth.png and layers.json into --out. Paths inside layers.json are relative to
the kit's public/ dir when --out sits under a public/ folder (e.g. world/touch/...).

usage: python3 tools/build_layers.py --image world.png --out public/world/ep1 \
           [--layers 6] [--device auto|mps|cuda|cpu] [--model depth-anything/Depth-Anything-V2-Small-hf]
           [--no-sign-check]
"""
import argparse, json
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"


def pick_device(want):
    import torch
    if want != "auto":
        return want
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def depth_map(img, model_id, device):
    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation
    w, h = img.size
    proc = AutoImageProcessor.from_pretrained(model_id)
    model = AutoModelForDepthEstimation.from_pretrained(model_id).to(device).eval()
    inputs = proc(images=img, return_tensors="pt").to(device)
    with torch.no_grad():
        out = model(**inputs).predicted_depth  # (1, h', w'); disparity-like, higher = closer
    return torch.nn.functional.interpolate(out.unsqueeze(1), size=(h, w), mode="bilinear", align_corners=False)[0, 0].cpu().numpy()


def rel_to_public(path: Path) -> str:
    parts = path.resolve().parts
    if "public" in parts:
        i = len(parts) - 1 - parts[::-1].index("public")
        return "/".join(parts[i + 1:])
    return str(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", type=int, default=6)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--no-sign-check", action="store_true",
                    help="skip the pilot's check (top-right nearer than bottom-left); it assumes a hand reaching in from the top right")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    img = Image.open(a.image).convert("RGB")
    w, h = img.size
    dev = pick_device(a.device)
    print(f"model {a.model} on {dev}, image {w}x{h}, {a.layers} layers")
    d = depth_map(img, a.model, dev)

    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    dn = np.clip((d - lo) / (hi - lo), 0, 1).astype(np.float32)
    if not a.no_sign_check:
        tr = dn[: h // 3, int(w * 0.66):].mean()
        bl = dn[int(h * 0.6):, : int(w * 0.5)].mean()
        if tr < bl:
            dn = 1.0 - dn
        print(f"depth: top-right {tr:.2f} vs bottom-left {bl:.2f} -> {'inverted' if tr < bl else 'ok'}")

    Image.fromarray((dn * 255).astype(np.uint8)).save(out / "depth.png")
    rel = rel_to_public(out)
    N = a.layers
    edges = np.quantile(dn, np.linspace(0, 1, N + 1))
    layers = []
    for i in range(N):
        lo_, hi_ = float(edges[i]), float(edges[i + 1])
        wdt = max((hi_ - lo_) * 0.35, 0.02)
        up = np.clip((dn - lo_) / wdt, 0, 1) if i > 0 else np.ones_like(dn)
        down = np.clip((hi_ - dn) / wdt, 0, 1) if i < N - 1 else np.ones_like(dn)
        alpha = (up * down).astype(np.float32)
        m = alpha > 0.004
        centre = float(np.where(m, dn, 0.0)[m].mean()) if m.any() else (lo_ + hi_) / 2
        rgba = np.dstack([np.asarray(img), (alpha * 255).astype(np.uint8)])
        Image.fromarray(rgba, "RGBA").save(out / f"layer_{i}.png")
        layers.append({"file": f"{rel}/layer_{i}.png", "lo": round(lo_, 4), "hi": round(hi_, 4),
                       "center": round(centre, 4), "cover": round(float((alpha > 0.5).mean()), 3)})
        print(i, layers[-1])
    (out / "layers.json").write_text(json.dumps({"size": [w, h], "n": N, "depth": f"{rel}/depth.png", "layers": layers}, indent=1))
    print("wrote", out / "layers.json")


if __name__ == "__main__":
    main()
