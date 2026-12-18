#!/usr/bin/env python3
"""Gate smoke: the artifact-level checks that must hold on every commit.

Repo-scoped, no network. This is the canonical `make test` body; the unit
suite (tests/) runs alongside it once the pipeline code lands.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = Path.home() / ".hermes/profiles/video-factory"
G1, G2 = ROOT / "verification/g1", ROOT / "verification/g2"
failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))


def sh(*cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def stream(path: Path) -> dict:
    out = sh("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate,nb_frames,pix_fmt", "-of", "json", str(path)).stdout
    return json.loads(out)["streams"][0]


# --- config contract -------------------------------------------------------
cfg = (ROOT / "config/factory.yaml").read_text()
stages = re.findall(r"^  - (\w+)$", cfg.split("stages:")[1].split("limits:")[0], re.M)
check("config: 7 v1 stages", stages == ["ingest", "plan", "narrate", "compose", "render", "verify", "review"], ",".join(stages))
check("config: 48 kHz / 1600 samples per frame", "sample_rate: 48000" in cfg and "samples_per_frame: 1600" in cfg)
check("config: zero-paid default budget", "mode: zero-paid" in cfg and "per_video: 0" in cfg)

# --- profile isolation -----------------------------------------------------
check("profile: no cron job definitions", not [p for p in (PROFILE / "cron").rglob("*") if p.suffix in {".yaml", ".yml"}])
check("profile: memories empty", not any((PROFILE / "memories").glob("*")))
check("profile: plugins empty", not any((PROFILE / "plugins").glob("*")))

# --- vendored assets, no remote refs --------------------------------------
for rel in ("gsap.min.js", "fonts/Inter-latin.woff2", "fonts/JetBrainsMono-latin.woff2", "fonts/local.css"):
    p = ROOT / "templates/vendor" / rel
    check(f"vendor: {rel}", p.is_file() and p.stat().st_size > 0, f"{p.stat().st_size} B" if p.exists() else "missing")
check("composition: zero remote URLs", not re.search(r"https?://", (G1 / "index.html").read_text()))
check("fonts: same-dir references", "url('Inter-latin.woff2')" in (ROOT / "templates/vendor/fonts/local.css").read_text())

# --- exact CLI pins --------------------------------------------------------
for proj, pin in (("verification/g1", "0.7.63"), ("verification/g1-candidate-0919", "0.9.19")):
    pins = set(re.findall(r"hyperframes@([0-9.]+)", json.dumps(json.loads((ROOT / proj / "package.json").read_text()))))
    check(f"pin: {proj}", pins == {pin}, ",".join(sorted(pins)))

# --- shell scripts parse ----------------------------------------------------
for sh_path in sorted((ROOT / "scripts").glob("*.sh")):
    r = sh("bash", "-n", str(sh_path))
    check(f"shell: bash -n {sh_path.name}", r.returncode == 0, r.stderr.strip()[:120])

# --- episode integrity ------------------------------------------------------
motion = ROOT / "verification/results/motion-density.json"
if motion.is_file():
    m = json.loads(motion.read_text())
    # PRE-SPEC FLOOR ONLY. This records today's baseline so a render cannot
    # silently get *more* static. The real targets come from the animation
    # spec; tighten these numbers when the beat system lands.
    check("motion: baseline recorded",
          m["change_events_per_min"] >= 6 and m["longest_static_run_s"] <= 15,
          f"{m['change_events_per_min']}/min, longest {m['longest_static_run_s']}s, coverage {m['motion_coverage']}")

ep_root = ROOT / "episodes"
for ep in sorted(p for p in ep_root.iterdir()
                 if not p.name.startswith("_")
                 and ((p / "scenes.json").is_file() or (p / "performance.json").is_file())):
    spec = json.loads((ep / "scenes.json").read_text()) if (ep / "scenes.json").is_file() else {}
    ids = [s["id"] for s in spec.get("scenes", [])]
    if ids:
        check(f"episode {ep.name}: scenes parse", True, ",".join(ids))
        check(f"episode {ep.name}: narration files exist",
              all(isinstance(s.get("narration"), str) and (ep / s["narration"]).is_file()
                  for s in spec["scenes"]))
    timings_file = ep / "build/timings.json"
    if timings_file.is_file():
        timings = json.loads(timings_file.read_text())
        tids = [s["scene_id"] for s in timings["scenes"]]
        frames = timings["total_frames"]
        check(f"episode {ep.name}: timings match scenes", tids == ids, ",".join(tids))
        # Short-form episodes declare their own band in episode.json; the 60-90 s
        # band was written for the long-form pilot and must not reject a 32-58 s Short.
        declared = {}
        if (ep / "episode.json").is_file():
            declared = json.loads((ep / "episode.json").read_text()).get("spec") or {}
        lo = float(declared.get("min_seconds", 60))
        hi = float(declared.get("max_seconds", 90))
        check(f"episode {ep.name}: duration in {lo:g}-{hi:g} s", lo <= frames / 30 <= hi, f"{frames/30:.2f}s")
    perf = ep / "performance.json"
    if perf.is_file():
        doc = json.loads(perf.read_text())
        chunks = [c for sc in doc["scenes"] for c in sc["chunks"]]
        if ids:
            check(f"episode {ep.name}: performance scenes known",
                  {sc["scene_id"] for sc in doc["scenes"]} <= set(ids))
        check(f"episode {ep.name}: performance speeds in range",
              all(0.80 <= float(c["speed"]) <= 1.20 for c in chunks), f"{len(chunks)} chunks")
        check(f"episode {ep.name}: performance pauses in range",
              all(0 <= int(c["pause_before_ms"]) <= 900 and 0 <= int(c["pause_after_ms"]) <= 900
                  for c in chunks))
        check(f"episode {ep.name}: performance text non-empty",
              all(str(c["text"]).strip() and len(str(c["text"]).split()) <= 40 for c in chunks))

    ledger = ep / "sources/ledger.json"
    if ledger.is_file():
        covered = {c["scene"] for c in json.loads(ledger.read_text())["claims"]}
        check(f"episode {ep.name}: every scene carries a claim", set(ids) <= covered, ",".join(sorted(covered)))

# --- caption geometry (consult spec Q03/Q04/Q22) --------------------------
geo = ROOT / "verification/results/caption-geometry.json"
neg = ROOT / "verification/results/caption-geometry-negative.json"
if geo.is_file():
    g = json.loads(geo.read_text())
    check("caption: plate inside safe box", g["status"] == "PASS",
          f"y {g['y_top_min']}-{g['y_bottom_max']} in {g['safe_box'][1]}-{g['safe_box'][3]}")
if neg.is_file():
    n = json.loads(neg.read_text())
    check("caption: 250px inset regression rejected", n["status"] == "FAIL",
          f"y {n['y_top_min']}-{n['y_bottom_max']}, {n['violation_count']} violations")

# --- G1 determinism evidence ---------------------------------------------
a, b, neg = ((G1 / f).read_text().splitlines() for f in ("A.md5", "B.md5", "NEG.md5"))
check("G1: 150 frames per render", len(a) == len(b) == 150, f"{len(a)}/{len(b)}")
check("G1: repeat renders identical", a == b)
check("G1: negative control differs on every frame", sum(x != y for x, y in zip(a, neg)) == 150)
s = stream(G1 / "g1-a.mp4")
check("G1: 1920x1080 30fps yuv420p", (s["width"], s["height"], s["r_frame_rate"], s["pix_fmt"]) == (1920, 1080, "30/1", "yuv420p"), str(s))

# --- G2 audio gate ---------------------------------------------------------
mastered = sh(sys.executable, str(G2 / "g2_check.py"), "analyze", str(G2 / "narration-mastered.wav"))
check("G2: mastered narration passes", mastered.returncode == 0,
      json.loads(mastered.stdout)["measured"] if mastered.returncode == 0 else "gate failed")
for name in ("silent.wav", "hot.wav"):
    check(f"G2: negative control rejected ({name})",
          sh(sys.executable, str(G2 / "g2_check.py"), "analyze", str(G2 / name)).returncode == 1)



# --- collision gate --------------------------------------------------------
COMP = ROOT / "episodes/retry-loop-pilot/build/composition/index.html"
if COMP.exists():
    res = sh("node", str(ROOT / "verification/collision_gate.mjs"), str(COMP),
             "--out", str(ROOT / "verification/results/collision-gate.json"), "--step", "0.5")
    report = json.loads((ROOT / "verification/results/collision-gate.json").read_text())
    codes = sorted({f["code"] for f in report["failures"]})
    check("collision: composition has no text collision or clipped text",
          report["status"] == "PASS",
          f"{len(report['failures'])} failure(s) {codes} over {report['samples']} samples")

    # negative controls: the gate is only trusted because these fail for the right reason
    for fixture, expected in (("overlap", "TEXT_OVERLAP"), ("clip", "TEXT_CLIPPED")):
        path = ROOT / f"verification/collision-fixtures/{fixture}/index.html"
        out = ROOT / f"verification/results/collision-fixture-{fixture}.json"
        sh("node", str(ROOT / "verification/collision_gate.mjs"), str(path),
           "--out", str(out), "--step", "0.5", "--min-text", "1")
        fx = json.loads(out.read_text())
        found = {f["code"] for f in fx["failures"]}
        check(f"collision: negative control {fixture} fails with {expected}",
              fx["status"] == "FAIL" and expected in found, ",".join(sorted(found)) or "none")

print(f"\n{'FAILED' if failures else 'OK'} — {failures} failure(s)")
sys.exit(1 if failures else 0)
