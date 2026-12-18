import hashlib
import json
import os
import subprocess
import sys

"""Verify every Archify page in a deliverable folder.

Usage: python3 verify_pages.py [folder]   (default: the script's own folder)

Checks per candidate: canonical schema validation, unique node ids, edge
endpoints that resolve, drilldown/parent links that exist, and an HTML whose
SHA-256 matches a passing finalize receipt somewhere in the tree.
"""

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.expanduser("~/.agents/skills/archify/bin/archify.mjs")
EDGE_KEY = {"workflow": "edges", "dataflow": "flows", "architecture": "connections"}

fails = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def walk_named(name):
    for dp, _, fs in os.walk(ROOT):
        if name in fs:
            yield os.path.join(dp, name)


candidates = sorted(walk_named("candidate.json"))

for cand in candidates:
    spec = json.load(open(cand))
    dtype, out = spec["diagram_type"], spec["meta"]["output"]

    proc = subprocess.run(
        ["node", CLI, "validate", dtype, cand, "--quality", spec["meta"].get("quality_profile", "showcase"), "--json"],
        capture_output=True, text=True, cwd=ROOT,
    )
    try:
        res = json.loads(proc.stdout or "{}")
    except ValueError:
        res = {}
    ok(res.get("ok") is True, f"{out}: validate failed ({proc.stdout[:200].strip() or proc.stderr[:200].strip()})")

    nodes = spec.get("components", []) + spec.get("nodes", [])
    ids = [n["id"] for n in nodes]
    ok(len(ids) == len(set(ids)), f"{out}: duplicate node ids")
    for edge in spec.get(EDGE_KEY.get(dtype, "connections"), []):
        for end in ("from", "to"):
            ok(edge.get(end) in ids, f"{out}: {edge.get('id')} dangling {end}={edge.get(end)}")

    hrefs = [d["href"] for n in nodes for d in n.get("drilldowns", [])]
    hrefs += [n["href"] for n in nodes if n.get("href")]
    if spec["meta"].get("parentHref"):
        hrefs.append(spec["meta"]["parentHref"])
    for href in hrefs:
        target = os.path.join(ROOT, href.split("?")[0].split("#")[0])
        ok(os.path.exists(target), f"{out}: broken link {href}")

    html = os.path.join(ROOT, out)
    ok(os.path.exists(html), f"{out}: artifact missing")
    if os.path.exists(html):
        digest = sha(html)
        claimed = set()
        for rec in walk_named(out.replace(".html", ".finalize.json")):
            try:
                art = json.load(open(rec)).get("artifact", {})
            except (OSError, ValueError):
                continue
            if os.path.basename(art.get("path", "")) == out and art.get("sha256"):
                claimed.add(art["sha256"])
        ok(digest in claimed, f"{out}: no passing receipt matches current artifact hash")

print(f"pages={len(candidates)} checks={checks} failures={len(fails)}")
for fail in fails:
    print("FAIL", fail)
sys.exit(1 if fails else 0)
