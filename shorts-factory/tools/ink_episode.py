#!/usr/bin/env python3
"""ink_episode.py — build an ink-silhouette proof from a world.json.

world.json (from tools/style_plan.py) → Krea2 stills on ai-rig (LoRA-free,
1152x2048, 8 steps) → remotion/public/ink/sN.png + remotion/src/data/world-ink.json

The GPU swap is the documented one: stop qwen4-basalt → ai-comfy-start →
generate → ai-comfy-stop → start qwen4-basalt.

Usage: python3 tools/ink_episode.py experiments/ink-pilot/world-ink.json [--skip-gen]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RIG = "hermes-linux"
LAB_TOOL = "/srv/ai/projects/shorts-illustrate/krea_illustrate.py"
COMBO = "/srv/ai/venvs/comfyui/bin/python"


def sh(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("world")
    ap.add_argument("--skip-gen", action="store_true")
    ap.add_argument("--seed", type=int, default=500)
    a = ap.parse_args()

    world = json.loads(Path(a.world).read_text())
    style = json.loads((ROOT / f"styles/{world['style']}.json").read_text())
    shots = world["shots"]
    pub = ROOT / "remotion/public/ink"
    pub.mkdir(parents=True, exist_ok=True)

    tmp = ROOT / "experiments/ink-pilot/_prompts"
    tmp.mkdir(parents=True, exist_ok=True)
    for s in shots:
        (tmp / f"p{s['n']}.txt").write_text(s["prompt"])
    (tmp / "neg.txt").write_text(style["negative"])

    if not a.skip_gen:
        sh(["ssh", RIG, "rm -rf /tmp/ink_prompts"])
        r = sh(["scp", "-q", "-r", str(tmp), f"{RIG}:/tmp/ink_prompts"])
        if r.returncode:
            sys.exit(f"scp prompts failed: {r.stderr[:300]}")
        gen = f"""set -e
systemctl --user stop qwen4-basalt
sleep 2
ai-comfy-start >/tmp/ink_comfy_start.log 2>&1
for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -m 2 http://127.0.0.1:8188/system_stats >/dev/null && break || sleep 5; done
cd /srv/ai/projects/shorts-illustrate
for n in {' '.join(str(s['n']) for s in shots)}; do
  {COMBO} krea_illustrate.py --prompt "$(cat /tmp/ink_prompts/p$n.txt)" --negative "$(cat /tmp/ink_prompts/neg.txt)" --seed $(({a.seed} + n)) --width 1152 --height 2048 --steps 8 --prefix ink_ep_$n | tail -1
done
ai-comfy-stop >/tmp/ink_comfy_stop.log 2>&1 || true
systemctl --user start qwen4-basalt
echo INK_GEN_DONE
"""
        r = sh(["ssh", RIG, "bash -s"], input=gen, timeout=1500)
        print((r.stdout or "")[-1200:])
        if r.returncode:
            print(r.stderr[-1500:])
            sys.exit("generation failed")
        for s in shots:
            src = f"/srv/ai/comfy/output/ink_ep_{s['n']}_00001_.png"
            dst = pub / f"s{s['n']}.png"
            r = sh(["scp", "-q", f"{RIG}:{src}", str(dst)])
            if r.returncode:
                sys.exit(f"copy failed for shot {s['n']}: {r.stderr[:300]}")
            s["file"] = f"ink/s{s['n']}.png"
            print("got", dst.name, dst.stat().st_size)

    data = {"style": world["style"], "title": world["title"], "fps": world["fps"],
            "shots": [{"n": s["n"], "file": s["file"], "frames": s["frames"], "kind": s.get("kind", ""),
                       "beat": s.get("beat", "")} for s in shots]}
    out = ROOT / "remotion/src/data/world-ink.json"
    out.write_text(json.dumps(data, indent=1) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
