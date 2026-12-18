# Delegation model routes — validation 2026-12-16

## What was done

- Hermes v1.0.6+11 (core with pluggable delegation providers) + official `advanced-delegation`
  plugin v1.2.1 — **already installed and enabled** (`~/.hermes/plugins/advanced-delegation`);
  v1.2.1 == GitHub main, requires Hermes >= 0.22.5. No reinstall needed.
- No better native option: the built-in `default` delegation mode has no per-task model parameter
  (docs: "the pin is global"); per-task model choice is the official plugin's `model_map` backend.
  (Kanban's per-task model override is a separate system and was not touched.)
- Switched the default profile to `delegation.backend: model_map` and defined 5 named routes
  (config.yaml → `delegation.backends.model_map.options`), default route `deepseek`:

  | option | provider | model | notes |
  |---|---|---|---|
  | qwen4 | ai-rig | qwen4-35b-uncensored-basalt | local, free, fast (Basalt v0.7.3, 262144 ctx) |
  | flashnext | ai-rig | qwen3.8-flash-next-abliterated-basalt | local 125B, single-stream |
  | glm-flash | opencode-go | glm-5.3-flash | cheap remote |
  | deepseek | opencode-go | deepseek-v4.1-flash | DEFAULT (same model as orchestrator) |
  | deepseek-high | opencode-go | deepseek-v4.1-flash + reasoning_effort high | effort demo |

- Set `delegation.oneshot_max_children: 4` (default 2) so a one-shot run can fan out ≥3 children.
- Backups: `~/.hermes/config.yaml.bak-delegation-20261216T230646` (copied next to this file as
  `config.yaml.bak-delegation-before`); after-state `config.yaml.after` here.

## Validation (headless fresh sessions — `hermes chat --query-file … --oneshot -Q --format stream-json`)

Run 1 — `deleg-route-test-out.jsonl` — ONE delegate_task call, three tasks in parallel:

| option | reported model | route.provider | answer (expected) | duration |
|---|---|---|---|---|
| qwen4 | qwen4-35b-uncensored-basalt | ai-rig | 391 (17*23) ✓ | 22.7 s |
| deepseek | deepseek-v4.1-flash | opencode-go | 323 (17*19) ✓ | 16.6 s |
| glm-flash | glm-5.3-flash | opencode-go | 493 (17*29) ✓ | 16.6 s |

All `status: completed`; each result carries `route {backend: model_map, label, provider, model,
reasoning_effort, service_tier}`. Corroboration: the ai-rig qwen4-basalt journal shows the engine
started 23:09:25 and served the child (`pp=30539 … tg=318 … end=stop`).

Run 2 — `deleg-route-test-out2.jsonl` — same batch repeated: all 3 completed again
(6.4 s / 11.6 s / 26.0 s); **config.yaml byte-identical before and after the dispatch**
(`cmp` clean).

Run 3 — `deleg-route-test-out3.jsonl` — default fallback + per-route effort:
- no `option` → route label `deepseek` (default), deepseek-v4.1-flash ✓
- `deepseek-high` → same model, `reasoning_effort: high` ✓ (vs `max` inherited on default routes)

## Limitations

- Backend is pinned per session (captured when the session's tools are built). A config change
  applies from the next session (`/new`) or `/delegation model_map --now`. A fresh
  `hermes chat --oneshot` session picks it up immediately (used for validation).
  Any already-running session keeps its old backend (this desktop chat still routes on the old
  `default` mode until /new; plain delegate_task calls there still work via delegation.model).
- One ai-rig engine at a time: do not batch `qwen4` and `flashnext` in parallel (router swaps).
- Each child prompt is ~58–62k input tokens (measured: 61510 / 62079 / 58679) — 4 parallel children
  fit the qwen4 262144 context (4 × 60k = 240k).
- `reasoning_effort` on the ai-rig routes is whatever the parent/default carries (saw `max`);
  per-route override works where the provider supports it (deepseek-high verified).
- The one-time config hash change after the very first dispatch was a formatting rewrite only —
  logical content identical to the after-state (normalized leaf diff vs before-backup = exactly the
  four intended changes: backend, options, default, oneshot_max_children).

## How to use going forward

`delegate_task(tasks=[{goal, context, option: "qwen4"}, …])` — option ∈ {qwen4, flashnext,
glm-flash, deepseek, deepseek-high}; omit → deepseek. Check each result's `route` echo.
Do NOT edit delegation.model/provider for a single task. Inspect with `hermes delegation config --show`.
Skill updated: `agent-delegation-orchestration` (Model routes section).
