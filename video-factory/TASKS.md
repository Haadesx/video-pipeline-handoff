# Tasks — VIDEO-FACTORY-V1

Governing document: the corrected gate order in `verification/GATE-REPORT.md`. This file is the work queue that satisfies it. A task is done only when its gate result file exists and its negative control was actually observed.

## G0 — Isolation, storage, networking, budget policy

Status: IN PROGRESS

1. Profile `video-factory` created with `--no-skills` — DONE.
2. Prove no inherited cron, messaging channel, memory, plugin or kanban automation — pending.
3. Repository on `/Volumes/Auxilary` — DONE.
4. Outbound provider allowlist + no cloud rendering + telemetry/update opt-out — pending.
5. Cache relocation for HyperFrames extraction cache — pending.
6. Per-episode billable reservation before any DeepSeek call — pending (T1 worker, extended by G7).

Negative controls: unauthorized paid media stub must be denied; uncached DeepSeek call against $0 budget must be rejected before invocation; an unrelated profile's cron/memory must be invisible here.

## G1 — Render determinism

Status: NOT STARTED

Minimal ~5 s composition: moving rectangle, GSAP number counter, SVG line animation, static and animated text.

1. Run on 0.7.63 pinned project-local.
2. Capture versions, Chrome path, ffmpeg config, worker count, GPU setting.
3. Render twice; compare decoded frame hashes.
4. Negative control: inject wall-clock text, prove the comparison detects it, restore.
5. Evaluate one newer pinned candidate in isolation (separate project) — do not replace the baseline unless it passes.

Pass: 1920×1080, 30 fps, exact frame count, identical decoded-frame hashes across runs, zero network resources.

## G2 — Kokoro TTS

Status: BLOCKED on G1

Preflight: enumerate files/sizes/revisions/deps/cache, expected disk, then install HyperFrames' local Kokoro path (≈311 MB model + 27 MB voices).

Test script 20–30 s with technical vocabulary, numbers, punctuation, currency. Measure load time, synthesis time, RTF, memory, disk footprint. Human listening review.

Pass: intelligible; terminology and numbers correct; valid nonempty WAV; no paid API; −14 LUFS ±1, true peak ≤ −1 dBTP; no clipping or abrupt joins.
Negative controls: silent/corrupt WAV rejected; over-amplified clip fails QA; a known mispronunciation is not marked approved by format/loudness alone.

## G3 — Sample-accurate sync + captions

Status: BLOCKED on G2

48 kHz canonical; 1,600 samples per frame at 30 fps; per-scene `audio_samples`, `start_frame`, `duration_frames`; global offsets from cumulative integer frames.

Captions: local ASR + exact-script reconciliation + monotonicity check; phrase-level fallback recorded as reduced precision.

Pass: scene boundaries within 33.33 ms; no drift > 1 frame end-to-end; word cues within 100 ms where measurable; cues chronological and in-scene; editing one scene does not regenerate other narration.
Negative controls: 150 ms shift must fail; omitted/duplicated word or decreasing timestamp must fail; middle-scene duration change must shift later offsets.

## G4 — Three-scene pilot

Status: BLOCKED on G3

65–75 s, 130–155 words. Scene 1 The loop (~20–22 s, terminal + retry counter), Scene 2 The cost (~22–26 s, animated line chart, illustrative label), Scene 3 The guardrail (~22–27 s, flow diagram: bounded retries, spend limit, stop/escalate).

Primitives: TerminalPanel, MetricLineChart, FlowDiagram, KineticText, CaptionOverlay. Scene specs schema-validated.
Negative control: unknown component id and missing chart property must be rejected before the renderer launches.

## G5 — Encoded output QA

Status: BLOCKED on G4

ffprobe + ffmpeg + extracted frames + human review. 1920×1080, constant 30 fps, H.264 yuv420p, duration in range, audio sample rate/channel layout, no black frames or clipped text, readability at reduced playback, contrast, loudness, EOF timestamp agreement. Design floor ≈44–48 px for important text at 1080p, verified visually.
Negative controls: clipped label, undersized low-contrast legend, wrong export resolution must each be detected.

## G6 — Hard-kill recovery

Status: BLOCKED on G4

Stages: INGEST → PLAN → NARRATE → COMPOSE → RENDER → VERIFY → REVIEW. Content-derived input hashes, output hashes, durable completion events, atomic manifest writes, per-episode single-writer lock.
Negative control: SIGKILL mid-render; relaunch must recover the stage, reuse valid artifacts, discard partial output, not report complete; corrupt one cached artifact and confirm hash mismatch invalidates it.

## G7 — Budget enforcement

Status: BLOCKED on G2 (needs a billable path to guard)

Durable reservation before invocation (episode, stage, provider, model, estimated tokens, estimated charge, reserved budget, actual usage, request/retry identity, outcome).
Negative controls: budget below estimate must refuse; timeout after a possibly-charged request must not auto-retry or release the reservation; restart after reservation must preserve it; missing price must fail closed.
If interception is impossible through the Hermes transport, disable automated paid generation and report the boundary rather than claiming a guarantee.

## G8 — Offline and independence

Status: BLOCKED on G4

Run narration, composition, render, verification with no network and no AI rig, using cached plan and downloaded models. Missing DeepSeek must produce REQUIRES_ONLINE_REASONING, not a retry loop.
Negative control: remove a cached reasoning artifact offline; planner must report the missing prerequisite.

## G9 — Independent review and handoff

Status: BLOCKED on G5–G8

Separate pass from the implementation pass. Deliverables per mission: README, package.json + lockfile, policy/, components/, schemas/, pipeline/, episodes/retry-loop-pilot/{manifest.json, events.jsonl, costs.jsonl, script.md, scenes.json, artifacts/, final.mp4}, verification/{GATE-REPORT.md, results/, keyframes/, environment.json, HANDOFF.md}.
Negative control: a reviewer working only from the handoff, with one nonsecret prerequisite deliberately omitted, must see the omission surfaced by preflight.
