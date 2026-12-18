# Content Factory — architecture

Status: v0.1, 2026-12-02. Extends the proven Video Factory repo; it does not replace it.

## 1. Principles

1. **Hermes orchestrates, the CLI executes.** Every stage is a Python function with a disk
   artifact and a machine-readable result. No stage depends on conversational context.
2. **Provider-independent text.** One OpenAI-compatible adapter (OpenCode Go Plus default;
   DeepSeek and local Ollama are drop-in alternatives). No stage imports a vendor SDK.
3. **Mac control plane, GPU optional.** Every MVP stage runs locally. The rig is an optional
   adapter (`assets.comfyui`), probed and fail-closed, never a dependency.
4. **Durable, resumable, idempotent.** SQLite job store + per-episode artifact hashes.
   A killed run resumes; a duplicate topic is refused; retries are bounded.
5. **Fail closed on money and publishing.** A per-video budget is reserved before every LLM
   call. Publishing requires an approved receipt, credentials and an explicit policy flag.
6. **One scene contract, three renderers.** `scenes.json` is shared; the renderer is an
   episode property, so the same script can be graded across HyperFrames, Remotion and FFmpeg.
7. **Credentials never enter the repo.** Config names env vars; `.env` is ignored; child
   processes receive an allowlisted environment.

## 2. Component map

```
config/channels/<channel>.yaml ──┐
                                 ▼
cf CLI ── pipeline.py ── stages/ ── artifacts on disk ── SQLite (data/factory.db)
             │                │
             │                ├── videofactory.audio.directed   (Kokoro TTS)
             │                ├── videofactory.audio.timeline   (48 kHz frame grid)
             │                ├── videofactory.audio.captions   (whisper alignment)
             │                ├── videofactory.render.compose   (HyperFrames project)
             │                ├── renderers/remotion.py          (Remotion project)
             │                └── renderers/ffmpeg.py            (FFmpeg assembly)
             ├── llm.py ── OpenCode Go Plus / DeepSeek / Ollama
             ├── search.py ── yt-dlp, DuckDuckGo, page fetch
             ├── hindsight.py ── local REST :8888
             └── approval.py ── local queue + dedicated Telegram bot
```

The existing `vf` CLI remains the low-level production engine. `cf` is the autonomous layer.

## 3. Stage order and contracts

| Stage | Input | Output | Gate |
| --- | --- | --- | --- |
| `trend` | channel queries | `trend.json` — measured Shorts with views, channel median, multiple, URL, captured_at | ≥ 1 measured source or explicit `NO_DATA` |
| `strategy` | trend + Hindsight lessons + content map | `strategy.json` — topic, angle, tension, why, format | topic not already made (dedupe key) |
| `script` | strategy | `script.json` — title, hook, 4–7 beats, narration, on-screen claims | 30–60 s at measured words-per-second; claims enumerated |
| `factcheck` | script | `factcheck.json` — verdict per claim, evidence quote, source URL, severity | zero `contradicted`; `unsupported` forces rewrite, max 2 |
| `storyboard` | script + renderer | `scenes.json` — validated scene spec | schema valid; components supported by renderer; 1 narration file per scene |
| `narrate` | scenes + performance | `artifacts/<scene>.wav`, `build/directed-manifest.json` | every WAV present, expected duration ±15 % of plan |
| `captions` | WAVs + scripts | `build/timings.json`, `build/captions.json`, `build/asr/*.json` | exact script↔ASR word match or phrase fallback recorded |
| `compose` | scenes + timings + captions | composition project (HyperFrames) or renderer manifest | `hyperframes check` 0 errors (HF only) |
| `render` | composition / scenes | `artifacts/video.mp4` + `artifacts/narration-mastered.wav` + `artifacts/final.mp4` | ffprobe duration, resolution, audio present |
| `verify` | final.mp4 | `qa/report.json`, contact sheet, loudness, caption coverage | all thresholds in §7 |
| `approval` | final + metadata | `approval/request.json`, `approval/decision.json` | local queue; Telegram optional |
| `publish` | approval + metadata | `publish/plan.json` or upload receipt | `SKIPPED_BY_POLICY` unless enabled + approved |
| `analytics` | published IDs | `analytics/report.json` | `NO_PUBLISHED_VIDEOS` until uploads exist |
| `learn` | QA + benchmark + analytics | `learn/insight.json` + Hindsight write receipt | ≥ 1 retrievable memory per episode |

Stages are functions `run(ctx: StageContext) -> StageResult`. A stage may return
`StageResult(skipped="REASON")`; the pipeline records `skipped` without failing the episode.

## 4. State model

SQLite `data/factory.db` (WAL) is the queue and ledger:

```sql
episodes(id INTEGER PK, slug TEXT UNIQUE, channel TEXT, topic TEXT, topic_key TEXT,
         renderer TEXT, status TEXT, created_at TEXT, updated_at TEXT,
         UNIQUE(channel, topic_key))
stage_runs(id INTEGER PK, episode_id INT, stage TEXT, attempt INT, status TEXT,
           input_hash TEXT, artifact TEXT, artifact_sha TEXT, cost_usd REAL,
           started_at TEXT, finished_at TEXT, error TEXT,
           UNIQUE(episode_id, stage, input_hash))
llm_calls(id INTEGER PK, episode_id INT, stage TEXT, provider TEXT, model TEXT,
          prompt_tokens INT, cached_tokens INT, completion_tokens INT, cost_usd REAL,
          duration_ms INT, created_at TEXT)
approvals(id INTEGER PK, episode_id INT, channel TEXT, video_sha TEXT, status TEXT,
          requested_at TEXT, decided_at TEXT, note TEXT, UNIQUE(episode_id, video_sha))
learn_events(id INTEGER PK, episode_id INT, channel TEXT, kind TEXT, payload TEXT,
             hindsight_id TEXT, created_at TEXT)
```

Per-episode `episode.json` mirrors the spec and stage table for humans; artifacts remain the
source of truth for hashes.

- **Idempotency:** `input_hash = sha256(stage config + hashes of declared upstream artifacts)`.
  A `done` row with the same hash is reused; a changed upstream hash marks dependents stale.
- **Resume:** a `running` row with no live lock becomes `interrupted` on the next run and is
  retried up to `max_retries` (default 2). Exit codes: 0 done, 2 blocked, 3 failed.
- **Duplicate prevention:** `UNIQUE(channel, topic_key)` plus a normalized topic check against
  `episode.json` history; a repeated topic requires `--force-topic`.
- **Locks:** a per-episode `flock` on `episodes/<slug>/.lock` prevents concurrent runs.

## 5. LLM adapter

`llm.py` exposes `text()` and `json()` over `/chat/completions`:

- Providers in `config/content_factory.yaml`: `opencode-go` (default, base
  `https://opencode.ai/zen/go/v1`, token via `opencode-console token`), `deepseek`
  (`DEEPSEEK_API_KEY`), `ollama` (local, no key).
- `json()` extracts the first JSON object, validates required keys/types against the supplied
  schema subset, and retries once with the validation error appended. Two failures raise.
- Every call is logged with prompt/cached/completion tokens and a priced cost. A per-episode
  budget is checked **before** the call; over-budget raises `BudgetExceeded`.
- Temperature: 0.7 creative (strategy/script), 0.2 verification (factcheck/storyboard).

## 6. Credential isolation

- Channel YAML names credentials (`env: YOUTUBE_CLIENT_ID`); it never stores values.
- `.env` is gitignored. The CLI loads only the keys a stage declares.
- Child processes (renderer, ffmpeg, yt-dlp) receive an allowlisted env, not the whole shell.
- Telegram approval uses `CF_TELEGRAM_BOT_TOKEN` (dedicated bot), never the Hermes gateway
  bot. YouTube uses `YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN`.

## 7. Verification thresholds

| Check | Threshold |
| --- | --- |
| Duration | 30–60 s (channel config overrides) |
| Resolution / fps | 1080×1920, 30 fps, yuv420p |
| Integrated loudness | −14 LUFS ±1, true peak ≤ −1 dBTP |
| A/V offset | ≤ 100 ms |
| Caption coverage | ≥ 0.90 script words; zero unmatched units for word mode |
| Black frames | none longer than 0.5 s |
| Text collisions | zero in sampled frames (HyperFrames collision gate) |
| Contact sheet | human review at 6 timestamps |

Every gate writes a machine-readable result with a negative control where one exists.

## 8. Renderers

All consume `scenes.json` + `build/timings.json` + `build/captions.json` and emit
`artifacts/final.mp4`.

- **hyperframes** — `videofactory.render.compose` builds the project from components
  (`TerminalPanel`, `MetricLineChart`, `FlowDiagram`, `KineticText`) and captions; render with
  the pinned CLI `0.7.63`; master and mux exactly as `scripts/rebuild_episode.sh`.
- **remotion** — a local React/Remotion project in `remotion/` with four components mapping the
  same props; frame count derived from `timings.total_frames`; audio muxed after render.
- **ffmpeg** — deterministic frame generation (Pillow for paper/terminal textures), camera
  moves, burned captions from an ASS file generated from `captions.json`, encoded with
  `h264_videotoolbox` where available.

Renderer capabilities are declared in `renderers/__init__.py`; `storyboard` refuses a
component the chosen renderer cannot draw.

## 9. Multi-channel

A channel is a YAML file. Per-channel: niche, queries, renderer rotation, visual presets,
voice, publish policy, credentials, Hindsight bank/tags. Episodes are namespaced by channel;
lessons are retrieved with `channel:<slug>` tags. Instagram/TikTok adapters are future
`publish` strategies; the stage contract does not change.

## 10. Milestone acceptance (2026-12-02)

1. `make test` passes with the new unit suite (TDD evidence retained).
2. `cf doctor` reports every dependency with a path and status.
3. Three episodes render: `wifi-airtime` (HyperFrames), `token-economics` (Remotion),
   `anycast-dns` (FFmpeg), each 1080×1920, 30–60 s, verified.
4. Benchmark report: wall time per stage, CPU, peak RSS, tokens, cost, output bytes.
5. Approval requests exist locally; Telegram status is explicit.
6. Hindsight has one retrieved memory per episode (write + recall evidence).
7. `cf publish` returns `SKIPPED_BY_POLICY`; no network upload occurs.
