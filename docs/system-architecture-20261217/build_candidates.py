#!/usr/bin/env python3
"""Build the Archify candidate JSONs for the Hermes system map (2026-12-17)."""
import json
import os
import subprocess
import time

ROOT = "/Volumes/Auxilary/Hermes/system-architecture-20261217"
CLI = os.path.expanduser("~/.agents/skills/archify/bin/archify.mjs")

STAMP = time.strftime("%H%M%S")


def arc_dir(kind: str, slug: str) -> str:
    d = os.path.join(ROOT, ".archify", f"{kind}-{slug}-{STAMP}")
    os.makedirs(d, exist_ok=True)
    return d


def write(kind: str, slug: str, doc: dict) -> str:
    d = arc_dir(kind, slug)
    p = os.path.join(d, "candidate.json")
    with open(p, "w") as f:
        json.dump(doc, f, indent=1)
    return p


# ---------------------------------------------------------------- master (architecture)
master = {
    "schema_version": 1,
    "diagram_type": "architecture",
    "meta": {
        "title": "Hermes — system overview (2026-12-17)",
        "locale": "en",
        "output": "hermes-system.html",
    },
    "layout": {"mode": "auto"},
    "components": [
        {"id": "desktop", "type": "frontend", "label": "Hermes Desktop", "sublabel": "chat + preview panes",
         "drilldowns": [{"href": "turn-flow.html", "label": "One turn, step by step", "diagram_type": "workflow"}]},
        {"id": "gateway", "type": "backend", "label": "Hermes gateway", "sublabel": "pid 73540 · :8642 / :9120",
         "drilldowns": [
             {"href": "turn-flow.html", "label": "Turn workflow", "diagram_type": "workflow"},
             {"href": "memory-stack.html", "label": "Memory & retrieval", "diagram_type": "dataflow"}]},
        {"id": "dashboard", "type": "frontend", "label": "Dashboard", "sublabel": "tailnet :9119"},
        {"id": "sessions", "type": "database", "label": "Sessions & ledgers", "sublabel": "transcripts · actions.jsonl"},
        {"id": "skills", "type": "backend", "label": "Skills library", "sublabel": "894 SKILL.md · gate top-3"},
        {"id": "plugins", "type": "backend", "label": "Plugins", "sublabel": "20 enabled"},
        {"id": "mcp", "type": "backend", "label": "MCP servers", "sublabel": "7 servers"},
        {"id": "memory", "type": "database", "label": "Memory stack", "sublabel": "hot + Hindsight + KB",
         "drilldowns": [{"href": "memory-stack.html", "label": "Memory & retrieval", "diagram_type": "dataflow"}]},
        {"id": "cron", "type": "backend", "label": "Cron scheduler", "sublabel": "63 enabled / 164 jobs",
         "drilldowns": [{"href": "cron-automation.html", "label": "Scheduled automation", "diagram_type": "workflow"}]},
        {"id": "launchd", "type": "backend", "label": "launchd agents", "sublabel": "18 ai.hermes.* entries"},
        {"id": "providers", "type": "cloud", "label": "Cloud LLMs", "sublabel": "OpenCode Go · OpenRouter · DeepSeek"},
        {"id": "rig", "type": "cloud", "label": "ai-rig GPU plane", "sublabel": "router :11500 · Qwen4 35B",
         "drilldowns": [{"href": "rig-plane.html", "label": "ai-rig internals", "diagram_type": "architecture"}]},
        {"id": "delegation", "type": "backend", "label": "Subagents & kanban", "sublabel": "delegate_task · 10 slots"},
        {"id": "aux", "type": "database", "label": "Auxilary drive", "sublabel": "/Volumes/Auxilary · 820 GiB used",
         "drilldowns": [{"href": "projects-tree.html", "label": "Project workspaces"}]},
        {"id": "whatsapp", "type": "messagebus", "label": "WhatsApp bridge", "sublabel": "node :3000 · delivery"},
        {"id": "consult", "type": "external", "label": "ChatGPT bridge", "sublabel": "browser consult"},
    ],
    "connections": [
        {"id": "c-desktop-gateway", "from": "desktop", "to": "gateway", "label": "chat turn"},
        {"id": "c-dashboard-gateway", "from": "dashboard", "to": "gateway", "label": "state read"},
        {"id": "c-gateway-sessions", "from": "gateway", "to": "sessions", "label": "store transcript"},
        {"id": "c-gateway-skills", "from": "gateway", "to": "skills", "label": "skill gate"},
        {"id": "c-gateway-plugins", "from": "gateway", "to": "plugins", "label": "hooks"},
        {"id": "c-gateway-mcp", "from": "gateway", "to": "mcp", "label": "tool calls"},
        {"id": "c-gateway-memory", "from": "gateway", "to": "memory", "label": "context in/out"},
        {"id": "c-gateway-providers", "from": "gateway", "to": "providers", "label": "chat completions"},
        {"id": "c-gateway-rig", "from": "gateway", "to": "rig", "label": "local models"},
        {"id": "c-gateway-delegation", "from": "gateway", "to": "delegation", "label": "delegate_task"},
        {"id": "c-gateway-aux", "from": "gateway", "to": "aux", "label": "project files"},
        {"id": "c-gateway-whatsapp", "from": "gateway", "to": "whatsapp", "label": "deliver"},
        {"id": "c-whatsapp-gateway", "from": "whatsapp", "to": "gateway", "label": "inbound msgs"},
        {"id": "c-gateway-consult", "from": "gateway", "to": "consult", "label": "consult (MCP)"},
        {"id": "c-cron-gateway", "from": "cron", "to": "gateway", "label": "agent jobs"},
        {"id": "c-cron-aux", "from": "cron", "to": "aux", "label": "local reports"},
        {"id": "c-launchd-gateway", "from": "launchd", "to": "gateway", "label": "start · keepalive"},
    ],
    "cards": [
        {"dot": "cyan", "title": "Measured 2026-12-17 18:39 EST", "items": [
            "MacBook (M2 Max, 32 GB) = sole control plane; macOS 27.3",
            "~/.hermes = 90.4 GB · 894 SKILL.md · 158 skill dirs",
            "cron: 164 jobs, 63 enabled (53 no_agent) · launchd: 18 hermes entries",
            "7 MCP servers · 20 plugins enabled · 7 providers · 11 profiles"]},
        {"dot": "emerald", "title": "Two machines, one tailnet", "items": [
            "Mac gateway :8642 and :9120; dashboard :9119 on tailnet IP",
            "ai-rig RTX 5090 (32.6 GB): router :11500, qwen4-basalt :8096, bridge :4000",
            "tailnet: vareshs-mbp-3, ai-rig, iphone182, varesh-desktop (offline 1d), vareshs-macbook-pro (offline 97d)"]},
        {"dot": "amber", "title": "Storage split", "items": [
            "/Volumes/Auxilary: 1.9 TiB volume, 820 GiB used; 320 entries under Hermes/",
            "Biggest: hermes_trading_project 18.2 GB · shorts-factory 8.2 GB · research 4.7 GB · layercairn 3.1 GB",
            "Main disk /: 926 GiB (13 GiB used on the system volume)"]},
        {"dot": "violet", "title": "State at capture", "items": [
            "qwen4-basalt.service active (GPU 24.1 GB used); ComfyUI baseline service inactive",
            "Cron delivery: 55 local, 4 whatsapp, 2 bot-chat",
            "Conversational entry is the desktop app; cron and launchd are the always-on paths"]},
    ],
}

# ---------------------------------------------------------------- turn flow (workflow)
turn = {
    "schema_version": 2,
    "diagram_type": "workflow",
    "meta": {"title": "One Hermes turn — message to reply", "locale": "en", "output": "turn-flow.html",
             "parentHref": "hermes-system.html"},
    "lanes": [
        {"id": "chan", "label": "Channel"},
        {"id": "gw", "label": "Hermes gateway"},
        {"id": "dep", "label": "Context & capability"},
        {"id": "store", "label": "Stores & providers"},
    ],
    "phases": [
        {"id": "in", "label": "Receive", "fromCol": 0, "toCol": 0},
        {"id": "asm", "label": "Assemble", "fromCol": 1, "toCol": 2},
        {"id": "act", "label": "Think + act", "fromCol": 3, "toCol": 4},
        {"id": "fin", "label": "Deliver", "fromCol": 5, "toCol": 5},
    ],
    "mainPath": ["inbox", "ingress", "skilgate", "ctxpack", "modelcall", "persist", "reply"],
    "nodes": [
        {"id": "inbox", "lane": "chan", "col": 0, "type": "messagebus", "label": "Inbound message", "sublabel": "desktop · WhatsApp · cron"},
        {"id": "reply", "lane": "chan", "col": 5, "type": "messagebus", "label": "Reply / push", "sublabel": "chat · WhatsApp"},
        {"id": "ingress", "lane": "gw", "col": 0, "type": "backend", "label": "Gateway ingress", "sublabel": "session key · profile"},
        {"id": "skilgate", "lane": "gw", "col": 1, "type": "backend", "label": "Skill gate", "sublabel": "search → top 3 skins".
            replace("skins", "skills")},
        {"id": "ctxpack", "lane": "gw", "col": 2, "type": "backend", "label": "Context assembly", "sublabel": "memory · session · tools"},
        {"id": "modelcall", "lane": "gw", "col": 3, "type": "cloud", "label": "Model call", "sublabel": "provider · streaming"},
        {"id": "tools", "lane": "gw", "col": 4, "type": "backend", "label": "Tool loop", "sublabel": "terminal · browser · MCP"},
        {"id": "persist", "lane": "gw", "col": 5, "type": "database", "label": "Persist turn", "sublabel": "transcript · ledger"},
        {"id": "sessdb", "lane": "store", "col": 0, "type": "database", "label": "Session store", "sublabel": "SQLite · transcripts"},
        {"id": "skills", "lane": "store", "col": 1, "type": "backend", "label": "Skills + plugins", "sublabel": "894 skills · 20 plugins"},
        {"id": "memset", "lane": "store", "col": 2, "type": "database", "label": "Memory stack", "sublabel": "hot + Hindsight + KB"},
        {"id": "providers", "lane": "store", "col": 3, "type": "cloud", "label": "Providers", "sublabel": "OpenCode Go · OpenRouter"},
        {"id": "mcpsrv", "lane": "store", "col": 4, "type": "backend", "label": "MCP servers", "sublabel": "alpaca · KB · graphify"},
        {"id": "delg", "lane": "store", "col": 5, "type": "backend", "label": "Subagents", "sublabel": "delegate · kanban"},
    ],
    "edges": [
        {"id": "e1", "from": "inbox", "to": "ingress", "label": "message", "variant": "emphasis"},
        {"id": "e2", "from": "ingress", "to": "skilgate", "label": "classify task", "variant": "emphasis"},
        {"id": "e3", "from": "skilgate", "to": "ctxpack", "label": "load skills", "variant": "emphasis"},
        {"id": "e4", "from": "ctxpack", "to": "modelcall", "label": "prompt", "variant": "emphasis"},
        {"id": "e5", "from": "modelcall", "to": "tools", "label": "tool_use", "variant": "dashed"},
        {"id": "e6", "from": "tools", "to": "modelcall", "label": "tool_result", "variant": "dashed", "role": "return"},
        {"id": "e7", "from": "modelcall", "to": "persist", "label": "final text", "variant": "emphasis"},
        {"id": "e8", "from": "persist", "to": "reply", "label": "deliver", "variant": "emphasis"},
        {"id": "e9", "from": "ingress", "to": "sessdb", "label": "load session", "variant": "default"},
        {"id": "e10", "from": "skilgate", "to": "skills", "label": "top 3", "variant": "default"},
        {"id": "e11", "from": "ctxpack", "to": "memset", "label": "retrieve", "variant": "default"},
        {"id": "e12", "from": "modelcall", "to": "providers", "label": "chat completions", "variant": "default"},
        {"id": "e13", "from": "tools", "to": "mcpsrv", "label": "MCP calls", "variant": "default"},
        {"id": "e14", "from": "tools", "to": "delg", "label": "delegate_task", "variant": "default"},
        {"id": "e15", "from": "persist", "to": "memset", "label": "write back", "variant": "dashed"},
    ],
    "cards": [
        {"dot": "cyan", "title": "What the gate does", "items": [
            "Every user message runs skill_search.py first; the top 3 skills load before the reply",
            "Profiles swap skills/plugins/cron/memories per session (11 profiles on disk)",
            "Context = hot memory + session + skill text + tool schemas"]},
        {"dot": "emerald", "title": "Tool loop", "items": [
            "Tools execute inside the gateway process (terminal, files, browser, MCP, delegate)",
            "delegate_task fans out up to 10 children, depth 2; model_map picks qwen4 / flashnext / deepseek"]},
    ],
}

if __name__ == "__main__":
    for kind, slug, doc in [("architecture", "hermes-system", master), ("workflow", "turn-flow", turn)]:
        p = write(kind, slug, doc)
        print("wrote", p)
