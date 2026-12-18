# FACTORY_INDEX

Canonical entry point for Video Factory. Read this first; follow links for depth.

## What this is

An autonomous production line that turns a topic or a project folder into a finished faceless technical explainer video (1080p30, 60–90 s for the pilot), produced entirely on the MacBook Pro with local TTS and local rendering.

## Current state (2026-11-06)

| Area | State | Evidence |
| --- | --- | --- |
| Environment audit | DONE | `docs/AUDIT-2026-11-06.md` |
| Hermes profile `video-factory` | DONE | `hermes profile list`, isolated skills, own SOUL.md |
| Repository + config | DONE | this repo, `config/factory.yaml` |
| Render engine proof | DONE | 10 s / 300 frames / 1080p30 draft render in 5.5 s |
| Local TTS (Kokoro-82M) | NOT INSTALLED | `hyperframes doctor` reports missing |
| Transcription (whisper-cpp) | NOT INSTALLED | needed for caption timing |
| Stage machine | NOT BUILT | — |
| Pilot episode | NOT STARTED | — |

## Documents

| Doc | Contents |
| --- | --- |
| `ARCHITECTURE.md` | Components, data flow, stage contracts, state model |
| `OPERATIONS.md` | Commands, runbook, failure recovery |
| `MODEL_PROVIDERS.md` | Provider routing, models, what is local vs paid |
| `COST_POLICY.md` | Budget rules and enforcement |
| `STYLE_GUIDE.md` | Visual identity, motion rules, narration rules |
| `TASKS.md` | Ordered work queue with acceptance criteria |
| `PROJECT_STATUS.md` | Phase-by-phase status and open blockers |

## Commands

```bash
cd /Volumes/Auxilary/Hermes/video-factory
./vf doctor                      # dependency + environment check
./vf episode new <slug> --topic "..."   # scaffold an episode
./vf run <slug> --dry-run        # show planned work, providers, cost
./vf run <slug>                  # execute stages until blocked or done
./vf status <slug>               # stage table + artifacts
```

## Capabilities

- HTML/GSAP → MP4 rendering through HyperFrames (headless Chrome + ffmpeg), 1080p30, verified.
- Local narration through Kokoro-82M (pending install).
- Scene components: terminal window, architecture diagram, metric/chart, kinetic type, chapter card, lower third (pending build).
- Provider router with zero-paid default and explicit budgets (pending build).

## Next development tasks

See `TASKS.md` — ordered, each with a pass/fail acceptance criterion.
