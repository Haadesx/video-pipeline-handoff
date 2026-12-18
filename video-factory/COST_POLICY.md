# Cost policy

## Defaults

- Mode `zero-paid`: no paid API calls. Local render, local TTS, local transcription.
- `budgets_usd.per_video: 0` and `budgets_usd.cumulative: 0` in `config/factory.yaml`.

## Enforcement

1. Before the first paid call of a run, the orchestrator computes `estimated_cost` from the planned calls (stage × prompt size × pinned price table) and compares it to the remaining budget.
2. If `estimated_cost > remaining`, the run refuses with `BUDGET_EXCEEDED` and writes the estimate to `manifest.json`. It does not partially execute.
3. `--dry-run` always prints the estimate, the provider for each stage, and whether the rig would be used.
4. A budget change is an explicit config edit by the operator. The agent never raises a ceiling to make a run pass.

## Accounting

`episodes/<slug>/usage.jsonl` (append-only) plus `manifest.json` totals:

```json
{"at":"…","stage":"script","provider":"deepseek","model":"deepseek-flash",
 "prompt_tokens":812,"completion_tokens":640,"cost_usd":0.0009,"measured":false}
```

`vf status <slug> --cost` sums per-video cost and the cumulative total across episodes. Estimated and measured values are labelled separately — never merged into one number.

## Free-tier reality

A public API is not assumed free, and a subscription is not assumed to include API access. Anything not verified locally is treated as paid until measured.
