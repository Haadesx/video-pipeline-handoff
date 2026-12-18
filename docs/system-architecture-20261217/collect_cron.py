#!/usr/bin/env python3
"""Evidence collector: Hermes cron inventory summary (counts + names + schedules + delivery)."""
import json
import os
from collections import Counter

p = os.path.expanduser("~/.hermes/cron/jobs.json")
d = json.load(open(p))
jobs = d.get("jobs", d) if isinstance(d, dict) else d

en = [j for j in jobs if j.get("enabled")]
print("cron jobs total:", len(jobs), "enabled:", len(en), "disabled:", len(jobs) - len(en))
print("delivery:", Counter(str(j.get("deliver") or j.get("delivery") or "")[:40] for j in en).most_common(8))
print("no_agent:", sum(1 for j in en if j.get("no_agent")), "agent:", sum(1 for j in en if not j.get("no_agent")))
print("schedules:", Counter(str(j.get("schedule", ""))[:24] for j in en).most_common(12))
for j in sorted(en, key=lambda x: str(x.get("name"))):
    print(" -", str(j.get("name", ""))[:46].ljust(46), "|", str(j.get("schedule", ""))[:26].ljust(26),
          "|", "no_agent" if j.get("no_agent") else "agent", "|", str(j.get("deliver") or "")[:30])
