# Model providers

## Modes

| Mode | Text reasoning | Media | Cost |
| --- | --- | --- | --- |
| `zero-paid` (default) | local rig or none | local | $0 |
| `deepseek` | DeepSeek `deepseek-flash` | local | metered text tokens |
| `hybrid` | DeepSeek + optional rig | local | metered text tokens |
| `rig` | rig local models | rig | $0 (rig uptime) |

A missing budget means zero spend, never unlimited.

## Capability map

| Capability | Default provider | Alternative | Notes |
| --- | --- | --- | --- |
| Research / reasoning | DeepSeek `deepseek-flash` | rig `qwen3.8-flash-next` | web access comes from the agent's own tools, not the model |
| Script writing | DeepSeek `deepseek-flash` | rig | one call per scene, temperature 0.6 |
| Scene spec (JSON) | DeepSeek `deepseek-flash` | local template | constrained JSON output, validated against schema |
| Narration | Kokoro-82M (local) | — | 12 built-in voices, `af_heart` default |
| Transcription | whisper.cpp `base.en` (local) | — | caption timing + drift check |
| Rendering | HyperFrames 0.7.63 (local) | — | headless Chrome + ffmpeg |
| Image generation | none for v1 | — | diagrams are code, not pixels |

## Rules

- No provider is called with an unset budget in a paid mode.
- Every provider call appends to `episodes/<slug>/usage.jsonl`: capability, provider, model, prompt tokens, completion tokens, estimated cost, artifact.
- Estimated cost is computed from a pinned price table in `config/prices.yaml`; measured cost is only recorded when a provider returns a billed amount.
- The rig is opt-in per run (`--rig`), never automatic, and its absence must not fail a run.

## Verified local facts (2026-11-06)

- `hyperframes render --quality draft` : 300 frames @ 1920×1080 in 5.5 s, h264, 30 fps, 6 workers.
- `hyperframes check` : 0 errors / 0 warnings on a blank 10 s composition in 12.8 s.
- `hyperframes doctor` : node/cpu/memory/disk/ffmpeg/MusicGen OK; whisper-cpp missing; Kokoro TTS missing.
- Chrome present at `/Applications/Google Chrome.app`; Playwright chromium builds cached.
