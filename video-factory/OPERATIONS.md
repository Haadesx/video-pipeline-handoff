# Operations

## Environment

- Mac: M2 Max, 12 cores, 32 GB RAM, macOS 27.2.
- Node v26.13.0, ffmpeg 8.0.1, Python 3.12.10, HyperFrames CLI 0.7.63 (global).
- Project root: `/Volumes/Auxilary/Hermes/video-factory` (external volume, 1.0 TB free).
- Hermes profile: `video-factory` (`hermes -p video-factory`), own skills, own SOUL.md, no cron, no messaging channels.

## Commands

```bash
./vf doctor                         # dependency check (node, ffmpeg, chrome, hyperframes, whisper, kokoro)
./vf episode new <slug> --topic "…"  # create episodes/<slug>/manifest.json + folders
./vf run <slug> --dry-run           # planned stages, providers, estimated cost
./vf run <slug> [--from STAGE] [--force STAGE] [--preset draft|final]
./vf status <slug>                  # stage table with status/artifacts
./vf render <slug> [--quality draft|high]
./vf qa <slug>                      # run the QA gates and write qa/report.json
```

## Creating a video (natural language)

Inside the `video-factory` profile:

> Make a 75-second video about how an agent gets stuck in a retry loop, using the logs in ~/project-x.

The agent calls `vf episode new`, fills `research.md`, `script.md`, `storyboard.json`, then runs `vf run`. Human approval is required at the `review` stage before `final`.

## Failure recovery

| Symptom | Cause | Action |
| --- | --- | --- |
| `check` fails with layout issues | text overflow, missing font | fix the scene HTML; `check` is the gate |
| Render hangs > 5 min for < 2 min of video | Chrome worker stall | kill the run, re-run with `--quality draft` to isolate |
| Narration duration ≠ planned duration | TTS speed drift | re-run `narration` stage; downstream stages go `stale` automatically |
| Stage `failed` twice | deterministic bug | stop retrying; `per_stage_retries: 2` is enforced |

Never leave a stage `running` after a crash: `vf status` reports `running` entries older than `stage_timeout_s` as `stale` and refuses to resume until they are cleared with `--force`.

## Disk hygiene

`work/` holds per-episode intermediates and is safe to delete after `final`. `out/` holds delivered MP4s. `episodes/<slug>/` holds the editable project (keep). Nothing large is written to the internal disk.

## Determinism checks

Re-render the same episode twice and compare frame hashes:

```bash
ffmpeg -i out/a.mp4 -f framemd5 /tmp/a.md5
ffmpeg -i out/b.mp4 -f framemd5 /tmp/b.md5
diff /tmp/a.md5 /tmp/b.md5
```

Identical inputs must produce identical frame hashes. Any drift means a nondeterministic runtime (unpinned animation, remote CDN, random seed) — find and pin it.
