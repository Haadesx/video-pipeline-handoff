#!/usr/bin/env python3
"""style_plan.py — the world.json planner (style stage, ink-silhouette path).

Reads styles/<style>.json (the style bible) and asks the local model for a shot
list that obeys its grammar.  Each shot prompt gets style.prompt_suffix appended,
so every generated still belongs to the same world.

Usage:
  python3 tools/style_plan.py --style ink-silhouette --topic "How a war elephant carried a tower into battle" \
      --shots 8 --out experiments/ink-pilot/world-ink.json
  python3 tools/style_plan.py --style ink-silhouette --script episodes/<dir>/script.json --shots 10 --out …

Output world.json:
  {"style": id, "title": str, "fps": 24,
   "shots": [{"n":1,"beat":"…","kind":"icon poster","seconds":1.0,"frames":24,
              "prompt":"<shot prompt + suffix>"} …]}
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory import llm  # noqa: E402


def script_text(p: Path) -> str:
    d = json.loads(p.read_text())
    shots = d.get("shots", [])
    lines = [d.get("title", "")]
    for i, s in enumerate(shots, 1):
        lines.append(f"{i}. {s.get('say', '')} [{s.get('show', '')}]")
    return "\n".join(lines)


def plan_prompt(style: dict, topic: str, script: str, n: int) -> str:
    kinds = ", ".join(style["shots"]["grammar"])
    return f"""You are an art director planning a {style['name']} short ({style['medium']}) in the style of {style['reference']}.

STYLE BIBLE
- palette: {style['palette']}
- motif (must recur in 2-3 shots): {style['motif']}
- motion: {style['motion']}
- type: {style['type']}
- shot grammar for this style: {kinds}

TOPIC: {topic}
{("SCRIPT:" + chr(10) + script) if script else ""}

Write the shot list: exactly {n} shots. Each shot:
  "n": number 1..{n},
  "beat": one short sentence of what the viewer sees and learns,
  "kind": one of the styles's shot grammar,
  "seconds": 0.6-1.4 (cut rhythm for this style),
  "prompt": a self-contained image-generation prompt describing ONLY the picture — subject, framing, pose, scale, where the red accent/light is. No text/letters/captions in the prompt. No style words (the style suffix is appended automatically). Aim for strong poster compositions: macro inserts, symmetric icons, wide armies, action diagonals, payoff tableau.

Return strict JSON: {{"title": "<film title>", "shots": [ … ]}}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", required=True)
    ap.add_argument("--topic", default="")
    ap.add_argument("--script", default="")
    ap.add_argument("--shots", type=int, default=8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    style = json.loads((ROOT / f"styles/{a.style}.json").read_text())
    script = script_text(Path(a.script)) if a.script else ""
    topic = a.topic or (json.loads(Path(a.script).read_text()).get("title", "") if a.script else "")
    if not topic:
        sys.exit("need --topic or --script with a title")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    llm.use_ledger(out.with_suffix(".llm.jsonl"), None)

    v = llm.ask_json("ink-plan", plan_prompt(style, topic, script, a.shots),
                     max_tokens=12000, temperature=0.8)
    shots = v.get("shots") or []
    if len(shots) != a.shots:
        sys.exit(f"planner returned {len(shots)} shots, wanted {a.shots}")
    fps = 24
    for i, s in enumerate(shots, 1):
        s["n"] = i
        s["prompt"] = f"{s['prompt'].strip()} {style['prompt_suffix']}"
        s["frames"] = max(8, round(float(s.get("seconds", 1.0)) * fps))
        s.setdefault("kind", "")
        s.setdefault("beat", "")
    world = {"style": a.style, "title": v.get("title", topic), "fps": fps, "shots": shots}
    out.write_text(json.dumps(world, indent=1) + "\n")
    print(f"wrote {out} — {len(shots)} shots, {sum(s['frames'] for s in shots)} frames @ {fps} fps "
          f"= {sum(s['frames'] for s in shots)/fps:.1f} s; title: {world['title']}")


if __name__ == "__main__":
    main()
