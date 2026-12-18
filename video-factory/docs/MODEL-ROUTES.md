# Model routes

`llm.routes` maps a pipeline stage to a provider entry in the same
`config/content_factory.yaml`. The mapping is trusted project config: a typo,
an unknown provider, an unknown protocol, a missing model or an unsupported
override refuses the plan instead of falling back to another provider.

No vendor SDK is involved. Every protocol is spoken over the standard-library
HTTP client, so the same surface reaches hosted APIs, subscription gateways
and local OpenAI-compatible or self-hosted gateways.

## Config shape

```yaml
llm:
  routes:
    scout:       {provider: opencode-go}
    strategy:    {provider: deepseek, protocol: chat}
    script:      {provider: opencode-go, model: deepseek-v4.1-flash, protocol: responses}
    factcheck:   {provider: local-gateway, protocol: chat}
    storyboard:  {provider: anthropic, protocol: anthropic}
    direction:   {provider: google, protocol: gemini}
    animation:   {provider: opencode-go}
    critique:    {provider: deepseek}
    default:     {provider: opencode-go}
```

- Keys: `scout`, `strategy`, `script`, `factcheck`, `storyboard`, `direction`,
  `animation`, `critique`, `default`. `scout` covers `scout` and every
  `scout_*` stage. `default` covers any stage that has no exact key.
- Value: `{provider: <name>, model: <optional-id>, protocol: <optional>}`.
  `provider` must exist under `providers`. `model` falls back to that
  provider's `model`. Extra keys are rejected.
- Protocol: `chat` (default), `responses`, `anthropic`, `gemini`. A provider
  entry may pin `protocol` instead; if both are set and differ, the route is
  rejected rather than guessed.
- Billing on the routed provider must be explicit: `subscription`, `metered`
  or `local`. A provider without `billing` is not usable through a route.
- When `llm.routes` is absent, or no key applies to a stage, the legacy path
  is untouched: `providers.default` and the existing chat request. Old jobs
  keep working with no new config, and their stage hashes do not change.

## Protocols

| protocol | request | auth | text extraction |
|---|---|---|---|
| chat | `POST {base_url}/chat/completions` | `Authorization: Bearer` | `choices[0].message.content`, string or text parts only |
| responses | `POST {base_url}/responses`, `store: false` | `Authorization: Bearer` | `output[]` items of type `message` with `output_text` parts only |
| anthropic | `POST {base_url}/messages` | `x-api-key`, `anthropic-version` | `content[]` blocks of type `text` only |
| gemini | `POST {base_url}/models/<id>:generateContent` | `x-goog-api-key` | `candidates[0].content.parts[]`, `thought: true` skipped |

Every protocol normalizes the system prompt, the user prompt, the output
limit (`max_tokens`, `max_output_tokens` or `maxOutputTokens`) and
temperature. Multipart text is joined; thoughts, reasoning blocks, thinking
blocks and summaries are never returned. Usage is normalized to prompt,
completion, cached and reasoning tokens. A blocked, incomplete, invalid, empty
or errored reply raises; the caller never receives a partial string. Only the
selected provider's credential is resolved, through the existing
`resolve_key` (`key_env` / `key_cmd`), and extra headers are preserved, so
the OpenCode Go entry keeps its `key_cmd` token and required headers.

There is no automatic provider fallback: a routed call makes one request per
attempt, and a retry re-enters the same route with a fresh preflight.

## Plan command

From the project root (the package lives under `src/`; an installed package
needs no `PYTHONPATH`):

```
PYTHONPATH=src python -m contentfactory.model_routes
PYTHONPATH=src python -m contentfactory.model_routes --json
```

The command loads `config/content_factory.yaml` from `CF_ROOT` (or repo
discovery), validates every route and prints the resolved plan:

```
routes: 2
  strategy: provider=deepseek model=deepseek-flash protocol=chat billing=metered
  script: provider=opencode-go model=deepseek-v4.1-flash protocol=responses billing=subscription
fallback providers.default: provider=opencode-go model=deepseek-v4.1-flash protocol=chat
```

It performs no network call and resolves no credential; a broken `key_cmd` or
an unset key environment variable cannot affect the plan. Invalid config exits
`2` with one `error:` line and no route is used.

Programmatic equivalent, no network or auth either:

```python
from contentfactory.config import load
from contentfactory import model_routes

config = load()                       # CF_ROOT is honored by load()
document = model_routes.plan(config)  # validates every configured route
route = model_routes.effective_route(config, "script")  # Route | None
```

## Switching scope

Staged switch — one stage:

```yaml
llm:
  routes:
    script: {provider: deepseek, protocol: chat}
```

Whole-project switch — every stage that is not explicitly routed:

```yaml
llm:
  routes:
    default: {provider: opencode-go}
```

A project elsewhere on disk is addressed with `CF_ROOT`:

```
CF_ROOT=/path/to/project PYTHONPATH=/path/to/repo/src python -m contentfactory.model_routes
```

Never edit the live config for a test: copy it to a scratch root, set
`CF_ROOT`, run the plan and the pipeline there. The repository's own
`config/` is not modified by this feature.

## Metered routes

A route to a `metered` provider is a paid call and is only allowed when all of
the following hold, checked before any transport, repair or retry:

- a price for the selected model exists (`providers.<name>.pricing`,
  `pricing.models.<model>`, or `config/prices.yaml`);
- the call is bound to an episode (`LLM.store` and an episode slug), so every
  call is written to the `llm_calls` ledger;
- `budget.per_video_usd` is positive and finite, and `budget.hard_stop: true`.

The preflight reserves a conservative upper bound (one token per two prompt
characters plus 64 tokens, and the full output limit, at the pinned rates)
against the remaining episode budget. The call is refused if
`spent + reserve > limit`. After the reply, the actual tokens are recorded
with the exact cost; if the provider omits usage, the conservative reserve is
recorded and the call is marked estimated. A JSON repair retry repeats the
preflight, so it cannot spend past the limit.

`subscription` and `local` routes cost `$0`, require no price and no budget,
and record their token usage when a store is present. Nothing in a route
enables a paid call automatically: a metered provider is only called because
a route names it. The OpenCode Go entry is recognized as subscription from its
own explicit `billing: subscription`, not from its name.

## Cache identity

`pipeline.config_slice` adds `llm_route: {provider, model, protocol}` for the
generative stages a route actually affects (`strategy`, `script`, `factcheck`,
`storyboard`, `direction`, `animation`, `critique`, `scout`, `scout_*`).
Nothing else changes: non-generative stages and projects without routes hash
exactly as before. Provider keys, `key_env`, `key_cmd` and prices never enter
the hash. Changing a route's provider, model or protocol therefore re-runs
that stage and only that stage.

## Failure rules

- Unknown stage key, unknown provider, unknown protocol, missing model,
  unsupported override, conflicting protocol, missing price, missing billing
  and missing `base_url` all refuse the route.
- Provider errors are reduced to one line with the host and status; the
  resolved credential is scrubbed from any detail. Raw payloads, headers and
  response bodies are never logged.
- A routed call never falls back to `providers.default`; stages receive the
  route's error instead.

## Environment

The parent process owns live subscriptions. This harness supports any
OpenAI-compatible local gateway (for example a rig router on
`http://127.0.0.1:PORT/v1`) through `protocol: chat` with `key_env: ""`, so a
model can be qualified without a running Hermes and without any bridge.
