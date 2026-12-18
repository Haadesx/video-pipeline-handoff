# Video Factory

Local-first, autonomous production of faceless technical explainer videos: research → script → scene specs → narration → animated HTML composition → 1080p MP4.

Everything runs on the MacBook Pro (M2 Max, 32 GB). The Ubuntu RTX 5090 rig is optional compute and never a dependency.

## Status

Phase A (environment audit) and Phase B (profile + repository bootstrap) are done. Render engine smoke test passes. Pipeline implementation is in progress — see `PROJECT_STATUS.md` and `TASKS.md`. Nothing here produces a finished video yet.

## Quick start

```bash
cd /Volumes/Auxilary/Hermes/video-factory
./vf doctor                 # environment + dependency check
./vf episode new <slug>     # scaffold an episode
./vf status <slug>          # stage table from the manifest
```

## Layout

| Path | Purpose |
| --- | --- |
| `src/videofactory/` | Orchestrator, stage machine, providers, audio, render glue |
| `components/` | Reusable HTML/GSAP scene components |
| `templates/` | Episode and document templates |
| `episodes/<slug>/` | Per-episode artifacts and `manifest.json` |
| `out/` | Rendered MP4s and export bundles |
| `licenses/` | Asset license and attribution records |
| `docs/` | Architecture, operations, style guide |

Entry point for humans and agents: **`FACTORY_INDEX.md`**.
