# Content Factory — infrastructure audit (2026-12-02)

Scope: decide how to build an autonomous short-form content factory on top of what already
works, using `Amanshakya-code/BitsLogicReelAutomation` as an architectural reference only.
Method: clone and read the reference source; exercise every local dependency; probe the
remote GPU host, approvals, publishing credentials and memory services. No publishing, no
purchases.

Repo inspected: `/Volumes/Auxilary/Hermes/content-factory-20261202/reference/BitsLogicReelAutomation`
(commit `HEAD`, depth 1, cloned 2026-12-02).

## 1. Reference implementation — what it actually is

Measured: `agent.mjs` 110 lines, `agents.mjs` 359, `lib/*.mjs` 398, prompts 109 → **1,064 lines
of JavaScript**. One dependency: `@playwright/mcp@0.0.86`. No tests, no database, no schema
validation.

| Layer | Implementation | Reusable idea | Limitation |
| --- | --- | --- | --- |
| Orchestration | `agent.mjs` runs 14 stages in a fixed order; per-day JSON run file resumes at the first unmarked step | Stage list and artifact-per-stage discipline | No input hashing, no per-stage idempotency, no bounded retry policy, no locking |
| LLM | Headless `claude -p` with `--json-schema`; `ask()` for JSON, `work()` for tool-using agent | JSON-schema-constrained outputs | Hard dependency on Claude Code CLI and a Claude plan; not provider-independent |
| Research | Playwright MCP drives Chrome and reads YouTube pages | Outlier = views ≥ 3× channel median | Browser fragility, no API path, no measured snapshot stored with provenance |
| State | `data/*.json` collections + one run file per day | Content map, hook bank, lessons | Whole-file rewrites, no transactions, no cross-process safety |
| Video | Delegates to a sibling `../tech-shorts` Remotion project and a second Claude session for frame review | Contact-sheet QA before final render | The engine is not in the repo; no deterministic scene contract |
| Approval | Telegram Bot API inline buttons, falls back to `data/approvals/*.txt` | One-tap approve/edit | Same bot token as other tools risks `getUpdates` conflicts; no approval receipt hash |
| Publish | YouTube Data API v3 upload + scheduled publish | Schedule-at-upload pattern | Requires OAuth; unverified GCP projects are locked to private |
| Analytics | Day+3 views vs channel median; hit → remix hooks, flop → lesson | Hit/flop thresholds and lesson write-back | Only YouTube; no per-channel isolation; lessons are a flat JSON list |
| Platforms | YouTube Shorts only | — | Instagram Reels and TikTok are explicitly not implemented |

Architectural ideas worth keeping: one artifact per stage, a content map that prevents
re-making a topic, an outlier-based research trigger, a hit/flop feedback loop, and a human
approval gate that can request an edit and re-render.

## 2. Local capability inventory

Every row was exercised on this machine on 2026-12-02.

| Capability | Status | Evidence | Decision |
| --- | --- | --- | --- |
| Isolated `video-factory` profile | WORKING | `~/.hermes/profiles/video-factory` has no cron, memories or plugins; own SOUL.md | Reuse as the factory's agent profile |
| HyperFrames renderer | WORKING | `npx --yes hyperframes@0.7.63 --version` → `0.7.63`; pilot `episodes/retry-loop-pilot/artifacts/final.mp4` 65.8 s 1080p30, G4/G5 PASS | Primary motion-graphics renderer |
| Scene spec → composition | WORKING | `src/videofactory/render/{spec,compose,components}.py` (2,342 lines); schema `schemas/scenes.schema.json` supports 16:9 and 9:16 | Reuse unchanged as the shared scene contract |
| Kokoro narration | WORKING | `.venvs/tts` imports `kokoro_onnx`; `audio/directed.py` (857 lines) does chunked TTS with per-chunk speed, exact pauses and a content-addressed cache | Reuse; no paid TTS |
| Caption pipeline | WORKING | `audio/captions.py` (1,385 lines) + whisper-cli at `/opt/homebrew/bin/whisper-cli`; phrase segmentation, alignment, coverage report | Reuse |
| Loudness mastering + QA | WORKING | `verification/g2/g2_check.py master` two-pass −14 LUFS/−1 dBTP; `verification/g5_check.py`; `voice_dynamics.py` | Reuse as the VERIFY stage |
| FFmpeg / hardware encode | WORKING | ffmpeg 8.0.1; `h264_videotoolbox` present; Apple M2 Max, 32 GB RAM; 598 GiB free on `/Volumes/Auxilary` | Third renderer (FFmpeg field-notes style) |
| Remotion | NOT INSTALLED | no `remotion` in the repo or global npm | Install locally for the editorial data-viz renderer |
| Trend discovery | MISSING | no YouTube API key; `yt-dlp 2026.10.26` at `/Library/Frameworks/Python.framework/Versions/3.12/bin/yt-dlp` | Build on yt-dlp public metadata (no login, no key) |
| Fact-checking | MISSING | no claim ledger or source store in the repo | Build LLM claim extraction + live web search + page fetch + judge |
| Job queue / durable state | PARTIAL | `manifest.py` (509 lines) gives per-episode stage state, locks, hashes, retries; no global queue, no episode identity/dedupe | Add SQLite job store; keep manifest for artifacts |
| LLM routing | PARTIAL | OpenCode Go Plus probe returned HTTP 200 (`deepseek-v4.1-flash`, 35 prompt / 10 completion tokens); DeepSeek key present in `~/.hermes/.env` | Build one OpenAI-compatible adapter with provider fallback |
| AI avatar / ComfyUI | BLOCKED (host offline) | `ssh hermes-linux` timed out; tailnet shows `ai-rig` offline, last seen 8 h ago; no local ComfyUI on :8188 | Build a fail-closed adapter; milestone must not depend on it |
| Hindsight memory | WORKING | `GET :8888/health` → `{"status":"healthy"}`; API 1.3.0; 299 facts in `hermes-default` | Per-channel learnings via REST |
| Telegram approvals | NOT CONFIGURED | `TELEGRAM_BOT_TOKEN` is commented out in `~/.hermes/.env`; no bot token in any profile | Implement adapter + local approval queue; activate when a dedicated bot token is supplied |
| YouTube publishing | NOT CONFIGURED | no `YOUTUBE_*` / `YT_API_KEY` values anywhere in Hermes env files | Publish stage fail-closed; analytics reads public data via yt-dlp until OAuth exists |
| Instagram / TikTok publishing | MISSING | no credentials or APIs | Design as channel adapters; not in MVP |

## 3. Gap analysis

1. **No autonomous front half.** The repo can render a hand-authored scene spec; it cannot
   discover a topic, write a script, verify it, or decide a look.
2. **No durable multi-episode state.** Per-episode manifests exist; a queue, duplicate
   prevention, cost ledger and approval ledger do not.
3. **One renderer.** HyperFrames is proven, but the milestone needs three distinct visual
   approaches and the reference's own engine is Remotion.
4. **No learning loop.** Hindsight is healthy but nothing writes per-channel outcomes to it.
5. **No publishing analytics.** No OAuth, and publishing is correctly out of scope today.
6. **Remote GPU is not a dependency.** The rig is offline and must stay optional; every MVP
   stage must run on the Mac.

## 4. Milestone plan

Build the missing orchestration layer inside the proven repo, keep the render/audio/QA
libraries, add two renderers, and produce three 30–60 s vertical technology explainers:

| # | Renderer | Visual approach | Topic candidate |
| --- | --- | --- | --- |
| 1 | HyperFrames | Dark technical motion graphics, diagrams, terminal panels | Wi-Fi airtime, not bandwidth |
| 2 | Remotion | Light editorial data-viz, animated charts, typographic reveals | Why the same prompt tokens cost different amounts |
| 3 | FFmpeg | Field-notes / terminal screencast, paper texture, camera moves | One anycast IP, many cities (DNS) |

Acceptance: three encoded MP4s at 1080×1920, measured loudness and caption coverage, a
contact sheet inspected frame by frame, a benchmark table (wall time, CPU, peak RSS, tokens,
cost), approval requests in the local queue, per-video Hindsight writes, and a publish stage
that refuses to run.

## 5. Assumptions and constraints

- **Pre-existing gate failure (not caused by this work):** the repo's `make test` stops at
  `profile: plugins empty` because `~/.hermes/profiles/video-factory/plugins/` contains
  `qqbot` and `weixin`, installed 2026-11-28. The gate runs before pytest, so the new suite
  cannot be evaluated through `make test` until this is resolved. Options: remove the two
  plugins (restores the profile's isolation contract) or relax the gate to allow them. Needs
  an operator decision; no mutation was made.
- No publishing, no account connections, no purchases. `publish.enabled: false` for the
  milestone; the stage must return `SKIPPED_BY_POLICY` and never call an upload API.
- The Linux rig is optional. If it comes online, the ComfyUI adapter may generate stills;
  the milestone renderers do not wait for it.
- Telegram approval uses a **dedicated** bot token, never the Hermes gateway bot (polling
  conflicts). Without a token the approval queue is local and fail-closed.
- Costs are measured from provider usage records; local compute is reported as wall time and
  hardware, not assigned a fabricated dollar figure.
