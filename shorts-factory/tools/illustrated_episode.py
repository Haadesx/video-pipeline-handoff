#!/usr/bin/env python3
"""Build an illustrated episode end to end (route 1 of OVERNIGHT-20261217).

    illustrated_episode.py --episode episodes/<slug> [--reuse-images] [--seed 41] [--no-render]

Steps (all local models; nothing leaves the Mac + the rig):
 1. read the episode's script.json / clock.json / words.json / narration.wav
 2. one Krea2 prompt per shot (prompt = the shot's `show` text + the shared style suffix);
    prompts can be overridden with --prompts <json> {"style": str, "shots": {"s1": ...}}
 3. on ai-rig: stop qwen4-basalt -> ai-comfy-start -> krea_illustrate.py per shot -> ai-comfy-stop
    -> start qwen4-basalt again; PNGs come back to remotion/public/illustrations/sN.png
 4. copy the episode data into remotion/src/data + narration.wav into remotion/public
 5. npx remotion render src/index.ts IllustratedFilm out/<slug>-illustrated.mp4
Reversible: every artifact stays in the repo; git revert of the commit undoes the code, and
--reuse-images skips generation. The rig's GPU is always restored to qwen4-basalt at the end.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/Volumes/Auxilary/Hermes/shorts-factory")
REM = ROOT / "remotion"
RIG = "hermes-linux"
COMFY_PY = "/srv/ai/venvs/comfyui/bin/python"
RIG_TOOL = "/tmp/krea_illustrate.py"          # uploaded from tools/krea_illustrate.py
RIG_OUT = "/srv/ai/comfy/output"
STYLE = ("Stylized 3D clay-render tech explainer illustration, dark navy background, glowing cyan "
         "accents, warm coral skin tones, soft rim light, clean forms, subtle gradients, cinematic, "
         "high detail, vertical composition, no text, no labels, no interface icons")


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run(cmd, text=True, capture_output=True, **kw)
    if r.returncode:
        print(r.stdout[-800:], r.stderr[-800:], sep="\n", file=sys.stderr)
        raise SystemExit(f"FAILED ({r.returncode}): {cmd[0]}")
    return r.stdout


def ssh(cmd, timeout=240):
    return run(["ssh", "-o", "BatchMode=yes", RIG, cmd], timeout=timeout)


def gpu_to_comfy():
    ssh("systemctl --user stop qwen4-basalt; sleep 2; ai-comfy-start")
    ssh("nvidia-smi --query-gpu=memory.used --format=csv,noheader")


def gpu_to_llm():
    ssh("ai-comfy-stop >/dev/null 2>&1; systemctl --user start qwen4-basalt; systemctl --user is-active qwen4-basalt")


def build_prompts(episode: Path, override: Path | None):
    shots = json.loads((episode / "script.json").read_text())["shots"]
    if override:
        d = json.loads(override.read_text())
        style = d.get("style", STYLE)
        return style, {f"s{i+1}": d["shots"][f"s{i+1}"] for i in range(len(shots))}
    return STYLE, {f"s{i+1}": (s.get("show") or s.get("say", "")) for i, s in enumerate(shots)}


def generate(style: str, prompts: dict, seed: int, slug: str):
    run(["scp", "-q", str(ROOT / "tools/krea_illustrate.py"), f"{RIG}:{RIG_TOOL}"])
    gpu_to_comfy()
    try:
        for name, prompt in prompts.items():
            full = (prompt if prompt.rstrip().endswith(".") else prompt + ".") + " " + style
            out = ssh(f"cd /tmp && {COMFY_PY} {RIG_TOOL} --prompt {json.dumps(full)} "
                      f"--prefix illus_{slug}_{name} --width 1080 --height 1920 --seed {seed}", timeout=600)
            path = json.loads(out.strip().splitlines()[-1])["path"]
            dst = REM / "public/illustrations" / f"{name}.png"
            dst.parent.mkdir(parents=True, exist_ok=True)
            run(["scp", "-q", f"{RIG}:{path}", str(dst)])
            print("wrote", dst)
    finally:
        gpu_to_llm()


def copy_episode_data(episode: Path):
    for f in ("script.json", "clock.json", "words.json"):
        shutil.copy2(episode / f, REM / "src/data" / f)
    shutil.copy2(episode / "narration.wav", REM / "public/narration.wav")


def render(slug: str):
    out = REM / f"out/{slug}-illustrated.mp4"
    run(["./node_modules/.bin/remotion", "render", "src/index.ts", "IllustratedFilm", str(out),
         "--concurrency=4"], cwd=str(REM), timeout=1800)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-vf", "fps=0.2,scale=432:-1,tile=5x2",
         "-frames:v", "1", str(REM / f"out/{slug}-illustrated-contact.jpg")])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True, help="path to the episode dir")
    ap.add_argument("--prompts", default=None, help="optional prompt override json")
    ap.add_argument("--seed", type=int, default=41)
    ap.add_argument("--reuse-images", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    episode = Path(a.episode)
    if not episode.is_absolute():
        episode = ROOT / episode
    slug = episode.name
    style, prompts = build_prompts(episode, Path(a.prompts) if a.prompts else None)
    print(json.dumps(prompts, indent=1)[:400], "...", flush=True)
    if not a.reuse_images:
        generate(style, prompts, a.seed, slug)
    copy_episode_data(episode)
    if not a.no_render:
        out = render(slug)
        print("DONE", out)


if __name__ == "__main__":
    main()
