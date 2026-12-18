# GATE REPORT — VIDEO-FACTORY-V1

Governing mission: consult thread `6aee07c8` (Verdict: CONDITIONAL APPROVAL) — receipt at
`/Volumes/Auxilary/Hermes/chatgpt-consult/video-factory-20261106/consult-receipt.md`.
Last updated: 2026-11-06T17:32Z.

## Matrix

| Gate | Subject | Status | Negative control |
| --- | --- | --- | --- |
| G0 | Isolation, storage, networking, budget | PARTIAL — isolation + storage proven; provider allowlist and billable reservation outstanding | pending with G7 |
| G1 | Render determinism | **PASS** on baseline 0.7.63 | PASS (wall-clock injection, 150/150 frames) |
| G1c | Newer pinned candidate 0.9.19 | PASS on determinism, **not adopted** (1.8× slower capture path, no unmet requirement) | not run (not adopted) |
| G2 | Kokoro TTS + loudness | **PASS** — machine checks + operator listening approval 2026-11-06T17:30Z | PASS (silent, over-amplified); pronunciation is a human judgement, not an instrumented check |
| G3 | Sample-accurate sync + captions | **PASS** (11/11 checks, 4/4 controls) | shift 150 ms, middle-scene pad, duplicated word, decreasing timestamps — all caught |
| G4 | Three-scene pilot | **PASS** — 65.8 s, 1080p30, Kokoro narration, word-level captions, `hyperframes check` 0 errors | 5 render defects found and fixed (caption plate overflow, terminal overrun, chart note occlusion, dead opening frames, diagram label collisions) |
| G5 | Encoded QA | **PASS** — 10/10 checks on the encoded MP4 | black-frame scan, A/V timestamp agreement, loudness of the decoded audio |
| G6 | Kill/resume | IN PROGRESS — stage runners being wired for idempotent resume | — |
| G7 | Budget enforcement | BLOCKED on G2 (needs a billable path) | — |
| G8 | Offline | BLOCKED on G4 | — |
| G9 | Independent handoff | BLOCKED | — |

## G0 — Isolation and storage (proven parts)

| Requirement | Evidence | Result |
| --- | --- | --- |
| No cloned profile | `hermes profile create video-factory --no-skills`, no clone flags | PASS |
| No inherited cron | `profiles/video-factory/cron/` holds only lock/heartbeat files, empty `output/`, zero job definitions | PASS |
| No inherited memories | `memories/` empty; `prefill_messages_file` cleared so the default profile's prefill cannot leak | PASS |
| No messaging channels | `config get platforms` → not set; no bot token | PASS |
| No plugins / MCP servers | `plugins/` empty; `config get mcp_servers` → not set | PASS |
| Artifacts on external volume | repo, venv (126 MiB), TTS models (337 MiB) all under `/Volumes/Auxilary/Hermes/video-factory` | PASS |
| Shared caches recorded | `~/.cache/hyperframes/chrome` (196 MiB, shared with any other HyperFrames use) remains on the internal disk; 0.7.63 hardcodes that path | RECORDED |

Outstanding: outbound-provider allowlist, telemetry/update opt-out for the CLI, per-episode billable reservation (G7).

## G1 — Render determinism (PASS)

5 s composition, 1920×1080, 30 fps, one clip, paused GSAP timeline registered on `window.__timelines["g1"]`, all assets vendored (gsap 3.14.2; Inter + JetBrains Mono variable woff2). Rendered with `npx --yes hyperframes@0.7.63` — the global CLI was never used.

| Measurement | Value |
| --- | --- |
| `check` | 0 errors, 0 warnings, 0 layout issues, 24/24 WCAG AA |
| Render A / B | 150 frames each, 7.3 s / 6.8 s |
| Decoded frame hashes | identical, 150/150 |
| MP4 sha256 | identical, 263,196 bytes |
| Stream | h264, 1920×1080, yuv420p, 30/1 |

Negative control: `Date.now()` injected into the footer → 150/150 frames differed; composition restored (0 occurrences remain).
Defect caught by the gate: `local.css` used `fonts/…` relative to itself → two 404s; fixed before render.
Visual check: t=2.0 frame shows all elements, counter reading 53 (expected), no clipping.

### G1c — candidate 0.9.19

`check` passed (0 errors, 1 info: no audio). Two renders → 150/150 identical frames, correct specs. Capture path reports "hardware gpu"; 12.7 s vs 7.3 s on the baseline, i.e. ~1.8× slower for the same 5 s. Not adopted: the baseline already meets every pilot requirement and is faster. Revisit only if a 0.9.x feature is needed.

## G2 — Kokoro (machine pass)

Preflight enumerated 325,532,387 B model + 28,214,398 B voices before downloading; installed `kokoro-onnx 0.6.1` + `onnxruntime 1.31.1` into a dedicated venv on the external volume (126 MiB), TTS cache relocated (337 MiB) and symlinked so the pinned CLI still resolves it.

| Measurement | Value |
| --- | --- |
| Voice / lang / speed | af_heart / en-us / 1.0 |
| Script | 70 words, technical vocabulary, numbers, currency |
| Duration | 26.752 s @ 24 kHz mono |
| RTF | 0.47 (run 1) / 0.79 (run 2 under concurrent load) — both faster than real time |
| Raw loudness | −22.59 LUFS, −3.51 dBTP → correctly fails the delivery gate |
| Mastered | **−14.92 LUFS, −1.98 dBTP, 48 kHz** → passes |
| Method | two-pass `loudnorm`, master TP target −2.0, gate ≤ −1.0 |

Negative controls: silent WAV → rejected; over-amplified sine → rejected. Mispronunciation control requires the human listening review and is not claimed.

Human review artifact: `verification/g2/narration-mastered.wav` (script alongside at `verification/g2/tts-script.txt`).

## Stop-and-report policy

Stop at G0/G1/G2/G3 on a hard prerequisite failure. G1 passed, G2 is machine-passing; the next move is the human listening verdict, then G3.

## G3 — Sample-accurate sync and captions (PASS)

Real assets, not fixtures: three Kokoro WAVs (21.056 / 22.507 / 22.251 s) transcribed with whisper.cpp 1.9.5 `base.en`, reconciled against the scripts, then pushed through the timeline and caption builders.

| Measurement | Value |
| --- | --- |
| Frames per scene | 632 / 675 / 668 (48 kHz, 1,600 samples/frame) |
| Global starts | 0 / 632 / 1307 — integers, cumulative, no float accumulation |
| Total | 1,975 frames = 65.833 s (pilot range 65–75 s) |
| Residual samples | −512 / +320 / −768 (all within half a frame) |
| Caption precision | word-level; 166 cues; coverage 1.0 on all three scenes |
| Validator | 0 violations on the clean build |

Negative controls, all detected:

| Control | Result |
| --- | --- |
| 150 ms shift of every cue | 5 `bounds` violations |
| Middle scene padded by 1.0 s | scene-03 start moved 1307 → 1337 (+30 frames) while scene-01 stayed at 0 |
| One duplicated ASR word | precision flipped to `phrase`, `unmatched_asr=1`, reason `asr_precision_below_threshold` |
| Non-monotonic cue timing | `monotonic` + `overlap` violations |

Number canonicalisation was forced by the data: the script's "one thousand" is transcribed as "1"+"000"; both sides are reduced to a numeric token before alignment (`num:1000`), so a correct reading is not scored as an error.

Build note: the first caption implementation gated word precision at coverage ≥ 0.90, which let a single duplicated word pass silently (57 ASR units vs 56 script units scored 0.9825). The gate now requires exact one-to-one correspondence; anything else falls back to phrase cues and records why.

## G4 — Pilot video (PASS)

Artifact: `episodes/retry-loop-pilot/artifacts/final.mp4` (3.8 MB, 65.80 s).

| Measurement | Value |
| --- | --- |
| Source | `scenes.json` (3 scenes) + `script.md` + `sources/ledger.json` |
| Composition | 3 clips, 1,975 frames, one paused GSAP timeline |
| Narration | Kokoro `af_heart`, three scenes, 65.813 s mastered to −14.88 LUFS / −1.99 dBTP |
| Captions | 166 word-level cues, coverage 1.0 per scene |
| Render | 59.5 s first build, 76.8 s after the layout fixes (1,975 frames at 1080p30) |
| `hyperframes check` | 0 errors, 90/90 WCAG AA contrast |

Defects the gate caught, none of which the unit tests could see:

1. Caption plate stacked all 56 hidden cues inside a flex column → plate ~2,000 px tall, 8 `panel_out_of_canvas` errors. Fixed by a fixed-height band with absolutely positioned cues.
2. Terminal window overran the caption band; its last log line was painted under the plate.
3. Chart source note sat under the caption plate (`text_occluded`); moved under the title.
4. Opening 0.767 s was a dead dark frame (window faded in from opacity 0); entrance is now transform-only.
5. Flow-diagram edge labels collided with node text and with the closing kinetic line.

## G5 — Encoded output (PASS)

| Check | Result |
| --- | --- |
| Resolution / fps / codec / pix_fmt | 1920×1080, 30.0, h264, yuv420p |
| Duration | 65.800 s video, 65.813 s audio (Δ 13 ms) |
| Loudness (decoded) | −14.89 LUFS, −1.9 dBTP, LRA 2.3 |
| Black frames | none (0.4 s / 2 % luma threshold; the dark canvas design needs this threshold, 10 % misfires) |
| Container | faststart, AAC 192 kb/s, 48 kHz |

Open on G5: caption legibility is verified by sampled frames plus the WCAG contrast check, not by reading every cue; a human pass over the full 65 s is still worthwhile before publishing.
