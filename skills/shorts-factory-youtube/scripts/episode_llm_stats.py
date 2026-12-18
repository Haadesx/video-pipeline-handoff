#!/usr/bin/env python3
"""Aggregate shorts-factory per-episode model ledgers (llm.jsonl) for A/B runs.

Usage: episode_llm_stats.py <episode-dir> [<episode-dir> ...]

Row keys in llm.jsonl are: fresh, cached, out, seconds, stage, usd.
There are no tokens_in/tokens_out keys — do not guess them.
"""
import json
import os
import sys


def agg(path):
    rows = []
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def report(d):
    p = os.path.join(d, "llm.jsonl")
    if not os.path.exists(p):
        print(f"{d}: no llm.jsonl")
        return
    rows = agg(p)
    fresh = sum(r.get("fresh", 0) for r in rows)
    cached = sum(r.get("cached", 0) for r in rows)
    out = sum(r.get("out", 0) for r in rows)
    sec = sum(r.get("seconds", 0) for r in rows)
    usd = sum(r.get("usd", 0.0) for r in rows)
    tps = out / sec if sec else 0
    print(f"{os.path.basename(d)}: calls={len(rows)} in={fresh}+{cached}c "
          f"out={out} model-seconds={sec:.0f} avg={tps:.0f} tok/s usd={usd:.4f}")
    bys = {}
    for r in rows:
        e = bys.setdefault(r.get("stage", "?"), [0, 0])
        e[0] += 1
        e[1] += r.get("out", 0)
    for k, v in sorted(bys.items()):
        print(f"   {k}: {v[0]} calls, {v[1]} out")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__.strip())
        sys.exit(1)
    for d in sys.argv[1:]:
        report(d)
