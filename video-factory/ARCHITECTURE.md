# Architecture

## Shape

```
topic / project folder / notes
        │
   [research]  ──► sources/ledger.json, research.md
        │
    [outline]  ──► outline.md            (teaching goal, beats, evidence map)
        │
     [script]  ──► script.md             (narration text per scene, claim tags)
        │
 [storyboard]  ──► storyboard.json       (scene list: component, props, duration)
        │
    [assets]   ──► assets/               (images, diagrams, data series)
        │
  [narration]  ──► audio/scene-XX.wav + audio/timings.json
        │
  [animation]  ──► work/composition/     (index.html + scene HTML + gsap)
        │
    [render]   ──► out/<slug>.mp4
        │
       [qa]    ──► qa/report.json        (sync, loudness, legibility, determinism)
        │
    [review]   ──► human approval gate
        │
     [final]   ──► out/<slug>-final.mp4 + export bundle
```

Every stage reads only from artifacts on disk and writes exactly one primary artifact plus a manifest entry. No stage depends on conversational context.

## State model

One `episodes/<slug>/manifest.json` per episode:

```json
{
  "schema": 1,
  "slug": "agent-retry-loops",
  "created_at": "…",
  "topic": "…",
  "spec": {"duration_s": 75, "aspect": "16:9", "fps": 30, "preset": "final"},
  "stages": {
    "research": {"status": "done", "started_at": "…", "finished_at": "…",
                  "artifact": "research.md", "sha256": "…", "attempts": 1,
                  "cost_usd": 0.0, "provider": "deepseek:deepseek-flash"}
  }
}
```

Stage status values: `pending | running | done | failed | skipped | stale`.
A stage is `stale` when an upstream artifact hash changed after it completed — that is the re-render trigger for scene-level work.

Idempotency: a stage re-runs only if its inputs' hashes differ from the recorded ones, or `--force` is passed. A killed run resumes at the first non-`done` stage.

## Render engine

HyperFrames: a composition is an HTML file whose DOM declares timing with `data-*` attributes, rendered to MP4 by headless Chrome capture + ffmpeg encode. Verified locally: 10 s / 300 frames at 1920×1080 in 5.5 s (draft, 6 workers).

Design decisions:

- **Vendored runtime.** GSAP and fonts are copied into the project, not loaded from a CDN, so renders are offline-safe and deterministic.
- **Scene per sub-composition.** Each scene is its own HTML fragment mounted by `index.html`; scene duration comes from `audio/timings.json`, not from hand-written constants.
- **Composition is generated, not hand-authored per episode.** The LLM emits a scene spec (`storyboard.json`); a renderer turns that spec into composition HTML by instantiating components from `components/`.

## Narration and sync

Per-scene TTS is the primary path: one WAV per scene, so scene duration is known before animation is generated. Whisper transcription of the finished narration supplies word-level caption timing and a drift check against the planned durations.

Loudness normalization to −14 LUFS integrated, true peak ≤ −1 dBTP, applied once at assembly — never per scene (per-scene normalization breaks relative dynamics).

## Provider routing

`providers/` exposes one interface per capability: `research`, `script`, `storyboard`, `qa_review`. Each call records provider, model, local/remote, tokens, estimated and measured cost, and the artifact it produced. Modes: `zero-paid` (local only), `deepseek` (text reasoning only), `hybrid` (plus rig), `rig`.

## Non-goals for v1

- No web dashboard (CLI + HyperFrames preview are the interface).
- No YouTube upload, no scheduling, no account connections.
- No generative video models — visuals are deterministic 2D/2.5D graphics.
