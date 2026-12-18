#!/usr/bin/env python3
"""Child candidates: memory-stack (dataflow), rig-plane (architecture), cron-automation (workflow),
projects-tree (tree)."""
import json
import os
import time

ROOT = "/Volumes/Auxilary/Hermes/system-architecture-20261217"
STAMP = time.strftime("%H%M%S")


def write(kind: str, slug: str, doc: dict) -> str:
    d = os.path.join(ROOT, ".archify", f"{kind}-{slug}-{STAMP}")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "candidate.json")
    with open(p, "w") as f:
        json.dump(doc, f, indent=1)
    print("wrote", p)
    return p


# ------------------------------------------------------------ memory-stack (dataflow)
mem = {
    "schema_version": 1, "diagram_type": "dataflow",
    "meta": {"title": "Memory & retrieval — how context is stored and reloaded", "locale": "en",
             "output": "memory-stack.html", "parentHref": "hermes-system.html"},
    "stages": [{"label": "Conversation"}, {"label": "Write path"}, {"label": "Stores"},
               {"label": "Retrieval"}, {"label": "Next turn"}],
    "nodes": [
        {"id": "turn", "type": "frontend", "label": "Turn transcript", "sublabel": "gateway · sessions", "stage": 0, "row": 1},
        {"id": "retain", "type": "backend", "label": "Hindsight retain", "sublabel": "facts + entities", "stage": 1, "row": 0},
        {"id": "kbsync", "type": "backend", "label": "KB sync", "sublabel": "files → chunks", "stage": 1, "row": 1},
        {"id": "memtool", "type": "backend", "label": "memory tool", "sublabel": "curated writes", "stage": 1, "row": 2},
        {"id": "hot", "type": "database", "label": "Hot memory", "sublabel": "MEMORY.md + USER.md", "stage": 2, "row": 0},
        {"id": "hbank", "type": "database", "label": "Hindsight bank", "sublabel": "Postgres :5433 · hermes-default", "stage": 2, "row": 1},
        {"id": "kb", "type": "database", "label": "KB vectors", "sublabel": "7667 files · 6511 vectors", "stage": 2, "row": 2},
        {"id": "holo", "type": "database", "label": "Fact store", "sublabel": "memory_store.db · 299 facts", "stage": 2, "row": 3},
        {"id": "brain", "type": "database", "label": "Brain graph", "sublabel": "55 entities · 20,951 relations", "stage": 2, "row": 4},
        {"id": "recall", "type": "backend", "label": "Recall", "sublabel": "recall · kb_search · session_search", "stage": 3, "row": 1},
        {"id": "prompt", "type": "frontend", "label": "Prompt context", "sublabel": "injected every turn", "stage": 4, "row": 1},
    ],
    "flows": [
        {"from": "turn", "to": "retain", "label": "episode", "variant": "emphasis"},
        {"from": "turn", "to": "kbsync", "label": "files changed"},
        {"from": "turn", "to": "memtool", "label": "explicit save"},
        {"from": "retain", "to": "hbank", "label": "retain"},
        {"from": "kbsync", "to": "kb", "label": "embed"},
        {"from": "memtool", "to": "hot", "label": "curate"},
        {"from": "hbank", "to": "recall", "label": "semantic search"},
        {"from": "kb", "to": "recall", "label": "kb_search"},
        {"from": "holo", "to": "recall", "label": "fact lookup"},
        {"from": "brain", "to": "recall", "label": "entity links"},
        {"from": "recall", "to": "prompt", "label": "top hits", "variant": "emphasis"},
        {"from": "hot", "to": "prompt", "label": "always loaded", "variant": "emphasis"},
    ],
    "cards": [
        {"dot": "cyan", "title": "Measured 2026-12-17", "items": [
            "Hot files: MEMORY.md 14,849 / 14,900 chars; USER.md 9,749 / 10,000 chars",
            "KB index: 7,667 files, 6,511 vectors (sqlite-vec, 45.6 MB)",
            "Fact store: 299 facts; Brain: 55 entities, 20,951 relation lines"]},
        {"dot": "emerald", "title": "Which memory answers which question", "items": [
            "memories / preferences: memory tool → MEMORY.md, USER.md (always in prompt)",
            "cross-session observations: hindsight_recall / hindsight_reflect (Postgres :5433, API :8888)",
            "documents: kb_search → kb_read (knowledge_idx.db, MCP knowledge-base)",
            "session detail: session_search (SQLite transcripts)"]},
        {"dot": "violet", "title": "Background writers", "items": [
            "launchd ai.hermes.kb.reindex every :00/:30; cron hindsight-* jobs prune and summarize",
            "cron memory-prefill-generator writes the prefill file read at session start"]},
    ],
}

# ------------------------------------------------------------ rig-plane (architecture)
rig = {
    "schema_version": 1, "diagram_type": "architecture",
    "meta": {"title": "ai-rig — the GPU plane", "locale": "en", "output": "rig-plane.html",
             "parentHref": "hermes-system.html"},
    "layout": {"mode": "auto"},
    "components": [
        {"id": "mac", "type": "external", "label": "Mac control plane", "sublabel": "gateway · ssh hermes-linux"},
        {"id": "router", "type": "backend", "label": "ai-rig router :11500", "sublabel": "OpenAI-compatible front door"},
        {"id": "bridge", "type": "backend", "label": "ai-rig bridge :4000", "sublabel": "Anthropic format · LiteLLM"},
        {"id": "qwen4", "type": "backend", "label": "qwen4-basalt :8096", "sublabel": "Qwen4-35B A3B · 262k ctx"},
        {"id": "comfy", "type": "backend", "label": "ComfyUI :8188", "sublabel": "Krea2 · Wan 2.2 · RIFE"},
        {"id": "blender", "type": "backend", "label": "Blender lab", "sublabel": "/srv/ai/blender-lab-20261217"},
        {"id": "ollama", "type": "backend", "label": "Ollama :11434", "sublabel": "Ollama models"},
        {"id": "gpu", "type": "backend", "label": "RTX 5090 · 32.6 GB", "sublabel": "one engine at a time"},
        {"id": "disk", "type": "database", "label": "Rig disk /", "sublabel": "1.8 TiB · 802 GB used"},
    ],
    "connections": [
        {"id": "r1", "from": "mac", "to": "router", "label": "tailnet HTTPS"},
        {"id": "r2", "from": "bridge", "to": "router", "label": "routes to"},
        {"id": "r3", "from": "router", "to": "qwen4", "label": "swap engine"},
        {"id": "r4", "from": "router", "to": "ollama", "label": "swap engine"},
        {"id": "r5", "from": "qwen4", "to": "gpu", "label": "24.1 GB in use"},
        {"id": "r6", "from": "comfy", "to": "gpu", "label": "render jobs"},
        {"id": "r7", "from": "blender", "to": "gpu", "label": "Cycles"},
        {"id": "r8", "from": "ollama", "to": "gpu", "label": "serves"},
        {"id": "r9", "from": "mac", "to": "comfy", "label": "ssh · :8188"},
    ],
    "cards": [
        {"dot": "cyan", "title": "Measured 2026-12-17 18:52 EST", "items": [
            "Services: ai-rig-router, ai-rig-bridge, qwen4-basalt active; comfyui baseline inactive",
            "GPU: RTX 5090, 24,121 MiB / 32,607 MiB used",
            "Disk: 1.8 TiB, 802 GB used; /srv/ai/comfy/output 3.1 GB"]},
        {"dot": "amber", "title": "Basalt v0.7.3 engine", "items": [
            "qwen4-basalt: Qwen4-35B-A3B abliterated (SC117 NVFP4 pack), --max-context 262144, --vision dynamic",
            "Binds tailnet 100.116.103.79:8096; router binds 100.116.103.79:11500 only"]},
        {"dot": "violet", "title": "Media path", "items": [
            "Krea2 text2img via ComfyUI (LoRA-free path used for illustrations)",
            "Wan 2.2 i2v needs the full-stack ComfyUI (custom nodes); the baseline service disables them"]},
    ],
}

# ------------------------------------------------------------ cron-automation (workflow)
cron = {
    "schema_version": 2, "diagram_type": "workflow",
    "meta": {"title": "Scheduled automation — cron jobs to delivery", "locale": "en",
             "output": "cron-automation.html", "parentHref": "hermes-system.html"},
    "lanes": [{"id": "sched", "label": "Scheduler"}, {"id": "run", "label": "Execution"},
              {"id": "land", "label": "Outputs"}],
    "phases": [{"id": "tick", "label": "Tick", "fromCol": 0, "toCol": 0},
               {"id": "run", "label": "Run job", "fromCol": 1, "toCol": 2},
               {"id": "land", "label": "Land + deliver", "fromCol": 3, "toCol": 5}],
    "mainPath": ["cron", "noagent", "state", "deliver"],
    "nodes": [
        {"id": "cron", "lane": "sched", "col": 0, "type": "backend", "label": "Cron scheduler", "sublabel": "63 enabled / 164 jobs"},
        {"id": "noagent", "lane": "run", "col": 1, "type": "backend", "label": "no_agent scripts", "sublabel": "53 enabled"},
        {"id": "agentjob", "lane": "run", "col": 2, "type": "cloud", "label": "Agent jobs", "sublabel": "10 enabled"},
        {"id": "state", "lane": "land", "col": 3, "type": "database", "label": "State + reports", "sublabel": "~/.hermes/state"},
        {"id": "guardian", "lane": "land", "col": 4, "type": "security", "label": "Guardian report", "sublabel": "cadence safety net"},
        {"id": "deliver", "lane": "land", "col": 5, "type": "messagebus", "label": "Delivery", "sublabel": "55 local · 5 WhatsApp"},
    ],
    "edges": [
        {"id": "c1", "from": "cron", "to": "noagent", "label": "spawns", "variant": "emphasis"},
        {"id": "c2", "from": "cron", "to": "agentjob", "label": "agent prompt", "variant": "emphasis"},
        {"id": "c3", "from": "noagent", "to": "state", "label": "writes"},
        {"id": "c4", "from": "agentjob", "to": "state", "label": "writes"},
        {"id": "c5", "from": "state", "to": "guardian", "label": "checks"},
        {"id": "c6", "from": "guardian", "to": "deliver", "label": "alerts"},
        {"id": "c7", "from": "state", "to": "deliver", "label": "flush reports"},
    ],
    "cards": [
        {"dot": "cyan", "title": "Measured 2026-12-17", "items": [
            "cron/jobs.json: 164 jobs, 63 enabled (53 no_agent, 10 agent)",
            "Delivery of enabled jobs: 55 local, 4 whatsapp:14707585500, 2 bot-chat, 1 whatsapp wildcard",
            "launchd: 18 ai.hermes.* entries (gateway, dashboard, kb.reindex, evening.*, guardian…)"]},
        {"dot": "emerald", "title": "Shape of the fleet", "items": [
            "Watchdogs + audits + backups dominate the enabled set (guardian, system-watchman, gateway-storm-watch)",
            "Agent jobs are rare: jarvis-briefing, eod-wrap, daily-research-tech-report, commitment-miner",
            "Schedulers are separate processes from the chat turn; they enter the gateway as a prompt or a script"]},
    ],
}

# ------------------------------------------------------------ projects-tree (tree)
tree = {
    "schema_version": 1, "diagram_type": "tree",
    "meta": {"title": "Storage layout — ~/.hermes and /Volumes/Auxilary/Hermes", "locale": "en",
             "output": "projects-tree.html"},
    "layout": {"direction": "down"},
    "nodes": [
        {"id": "root", "label": "Hermes storage", "sublabel": "system drive + Auxilary drive"},
        {"id": "hhome", "label": "~/.hermes", "sublabel": "90.4 GB", "parent": "root"},
        {"id": "auxh", "label": "/Volumes/Auxilary/Hermes", "sublabel": "320 entries", "parent": "root"},
        {"id": "agent", "label": "hermes-agent", "sublabel": "7.7 GB · code + venv", "parent": "hhome"},
        {"id": "installs", "label": "installs", "sublabel": "14.4 GB · PM environments", "parent": "hhome"},
        {"id": "profiles", "label": "profiles", "sublabel": "22.4 GB · 11 profiles", "parent": "hhome"},
        {"id": "skills", "label": "skills", "sublabel": "12.6 GB · 894 SKILL.md", "parent": "hhome"},
        {"id": "cache", "label": "cache", "sublabel": "5.1 GB", "parent": "hhome"},
        {"id": "xbrl", "label": "xbrl_cache", "sublabel": "5.1 GB", "parent": "hhome"},
        {"id": "checkpoints", "label": "checkpoints", "sublabel": "3.6 GB", "parent": "hhome"},
        {"id": "tools", "label": "tools", "sublabel": "2.6 GB", "parent": "hhome"},
        {"id": "venvs", "label": "venvs", "sublabel": "1.4 GB", "parent": "hhome"},
        {"id": "trading", "label": "hermes_trading_project", "sublabel": "18.2 GB · paper trading", "parent": "auxh"},
        {"id": "shorts", "label": "shorts-factory", "sublabel": "8.2 GB · YouTube pipeline", "parent": "auxh"},
        {"id": "research", "label": "research", "sublabel": "4.7 GB", "parent": "auxh"},
        {"id": "layercairn", "label": "layercairn-20261201", "sublabel": "3.1 GB · private IP", "parent": "auxh"},
        {"id": "projects", "label": "projects", "sublabel": "1.5 GB", "parent": "auxh"},
        {"id": "skydive", "label": "skydive-harnesses-20261216", "sublabel": "1.1 GB", "parent": "auxh"},
        {"id": "jobhunt", "label": "job-hunt", "sublabel": "0.41 GB", "parent": "auxh"},
        {"id": "sysmap", "label": "system-architecture-20261217", "sublabel": "this map", "parent": "auxh"},
    ],
    "cards": [
        {"dot": "cyan", "title": "Measured 2026-12-17", "items": [
            "~/.hermes 90.4 GB; /Volumes/Auxilary/Hermes top-8 projects shown by size",
            "Auxilary volume 1.9 TiB: 820 GiB used, 1.1 TiB available",
            "Main disk /: 926 GiB (system volume shows 13 GiB used)"]},
    ],
}

if __name__ == "__main__":
    write("dataflow", "memory-stack", mem)
    write("architecture", "rig-plane", rig)
    write("workflow", "cron-automation", cron)
    write("tree", "projects-tree", tree)
