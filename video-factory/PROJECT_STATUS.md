# Project status

Last updated: 2026-11-06 17:35Z

Governing plan: the corrected gate order from the architecture review (`verification/GATE-REPORT.md`, consult thread 6aee07c8, verdict CONDITIONAL APPROVAL). Gates supersede the earlier A–H phase plan.

## Gates

| Gate | State | Evidence |
| --- | --- | --- |
| G0 isolation/storage/budget | PARTIAL | `verification/GATE-REPORT.md` — isolation and external-volume storage proven; allowlist + billable reservation outstanding |
| G1 render determinism | PASS | `verification/results/G1.json` — 150/150 identical decoded frames, byte-identical MP4, negative control caught |
| G1c candidate 0.9.19 | PASS, not adopted | same report — 1.8× slower capture path |
| G2 Kokoro TTS | MACHINE PASS, human pending | `verification/results/G2.json` — RTF 0.47/0.79, mastered −14.92 LUFS / −1.98 dBTP |
| G3 sync + captions | NOT STARTED | — |
| G4 pilot (3 scenes, 65–75 s) | **PASS** — `episodes/retry-loop-pilot/artifacts/final.mp4`, 65.8 s, 1080p30 | `hyperframes check` 0 errors; 5 layout defects fixed |
| G5 encoded QA | **PASS** — 10/10 (duration, A/V Δ13 ms, −14.89 LUFS / −1.9 dBTP, no black frames) | full-file human caption pass still worthwhile |
| G6 kill/resume | IN PROGRESS — stage runners + fingerprint resume being wired | — |
| G7 budget guard | NOT STARTED | — |
| G8 offline | NOT STARTED | — |
| G9 handoff | NOT STARTED | — |

## What exists now

- Isolated `video-factory` Hermes profile: `--no-skills`, own SOUL.md, 8 linked render/media skills, no cron, no channels, no memories, responds on deepseek-flash in ~5 s.
- Repository on `/Volumes/Auxilary/Hermes/video-factory` (git, 3 commits) with FACTORY_INDEX, ARCHITECTURE, OPERATIONS, MODEL_PROVIDERS, COST_POLICY, STYLE_GUIDE, TASKS, plus `docs/AUDIT-2026-11-06.md`.
- Vendored render assets: gsap 3.14.2 + Inter/JetBrains Mono variable fonts (172 KiB) — zero remote references at render time.
- Deterministic render proven on the pinned CLI; 5 s 1080p30 renders in ~7 s.
- Kokoro narration working end-to-end with a measured loudness gate.
- `vf` CLI accepted: stage machine with atomic manifest writes, per-episode lock, interrupted-stage recovery, retry caps and a budget guard; `doctor`/`episode new`/`status --cost`/`run --dry-run` exercised by hand; 95 unit tests plus 25 gate checks green under `make test`.
- External-volume layout: `.cache/` (537 MiB incl. chrome copy + TTS), `.venvs/tts` (129 MiB), repo 8.3 MiB + episodes.

## Environment facts worth remembering

- **The HyperFrames global CLI self-upgraded 0.7.63 → 0.9.19 during `hyperframes init`** without prompting. Never render through the global binary; every project pins its own version via npx.
- `hyperframes doctor`'s "latest" value is stale (said 0.8.4 while npm had 0.9.19). Trust `check`/`info --json`.
- CLI 0.7.63 hardcodes `~/.cache/hyperframes`; only 0.9.19+ honours `HYPERFRAMES_CACHE_DIR`. On this pin the TTS subtree is symlinked to the external volume.
- Kokoro emits 24 kHz mono; the factory's canonical timeline is 48 kHz (1,600 samples per frame at 30 fps), so narration is resampled at master time.
- `hermes` reports an unrelated install-state warning ("venv out of sync with uv.lock", "3 failed dependency syncs"). Pre-existing, not caused by this work, and it does not block the profile; left untouched deliberately.

## Next action

Human listening verdict on `verification/g2/narration-mastered.wav` → G3 (48 kHz timeline, whisper ASR with script reconciliation, caption cues) → G4 three-scene pilot.
