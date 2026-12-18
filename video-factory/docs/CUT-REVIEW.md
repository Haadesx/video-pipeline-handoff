# CUT-REVIEW — local quality gate for an encoded cut

`contentfactory.cut_review` inspects an already-encoded episode and either holds it or clears it
for a human editorial decision. It never authorises release, never touches approval or publish
state, and never claims to predict views, retention or platform performance. A clear verdict means
"ready for a person to look at", nothing more.

    python -m contentfactory.cut_review EPISODE_DIR [--review PATH]

`EPISODE_DIR` must be supplied explicitly. The command reads the episode's real production files
and writes only inside that episode's `qa/` directory.

## Exit codes

| code | meaning |
|------|---------|
| 0 | clear for human review — every technical check passed and an independent review bound to this cut exists |
| 2 | hold — at least one technical failure or editorial hold was found (the report lists codes) |
| 1 | tool failure — bad invocation, missing `ffmpeg`/`ffprobe`, episode directory absent, outputs unwritable |

A hold is a normal outcome, not an error. Exit 1 is reserved for cases where the review itself
could not be produced or written.

## Inputs consumed (read-only)

| path | use |
|------|-----|
| `script.json` | beat ids, narration, on-screen text and intended visual per beat |
| `scenes.json` | scene ids, components, declared aspect and fps |
| `build/timings.json` | frame-exact scene boundaries, total frames, narration wav references |
| `artifacts/final.mp4` | the encoded cut; all frames, hashes and audio measurements come from here |
| `factcheck.json` | claim verdicts |
| `qa/report.json` | the verify stage's thresholds, measurements, video hash and per-check status |
| `episode.json` | optional; slug and declared pixel size |
| `qa/collision-gate.json` or `qa/collision.json` | verified compose-time collision evidence, used only to accept a `text_collisions` skip |

Nothing else is read. No network, no browser, no external binaries beyond `ffmpeg`/`ffprobe`.

## Outputs written (inside the episode)

| path | contents |
|------|----------|
| `qa/cut-review.json` | the full report: technical vs editorial issues, beats, sheets, review status, verdict |
| `qa/cut-review-contact-sheet.png` | phone-readable grid: one row per scene, three cells (early / mid / settled) extracted from the encoded MP4, labelled with beat id, scene boundary and timestamp |
| `qa/cut-review-muted.png` | the same grid with the caption band blacked out in every cell for muted review |

Sheets are rendered offscreen by `ffmpeg` (scaled/padded frames) plus an in-process PNG writer and
bitmap font; there is no UI and no installed graphics library. Cell height follows the actual video
aspect. The caption band is taken from `config/production.yaml` (`captions.<profile>.safe_box`
scaled by the declared frame height of that profile) and falls back to a built-in fraction if the
config is unavailable; the resolved region is recorded in `caption_region`.

## What is detected

Technical (blocks the cut; reported under `technical.issues`):

- missing or malformed `script.json` / `scenes.json` / `build/timings.json` / `factcheck.json` / `qa/report.json` / `artifacts/final.mp4`
- missing, duplicated, reordered or misaligned beat/scene/timing ids; non-contiguous or negative frame timings; `total_frames` not equal to the sum of scene durations
- `qa/report.json` hash does not match the current MP4 (`video_changed_since_qa`), or records no hash at all
- `qa/report.json` measurements that disagree with an independent probe (`qa_measurement_mismatch`)
- a required verify check that is absent, failed, or skipped without evidence
- a `text_collisions` skip is accepted only with verified compose evidence (`status: PASS`, `samples > 0`, `max_text_fragments >= 20`, no failures)
- no audio stream; missing narration wav referenced by timings
- declared aspect/orientation or pixel size not matching the MP4; declared fps mismatch
- episode duration disagreeing with the timings; video/audio stream drift above 0.1 s
- integrated loudness or true peak outside the targets recorded in `qa/report.json` (defaults −14 LUFS ±1, true peak ≤ −1 dBTP)
- a blank opening: the early hook frame is a uniform colour (luma range < 16)

Editorial (holds for a human; reported under `editorial.issues`):

- a failed fact check (`pass` not true, any claim not `supported`, or no claims at all)
- missing, malformed, stale, partial or holding reviewer judgments (see below)

Beat metrics (`motion`, `narration_words`, `words_per_second`) are diagnostics only. They never
change the verdict.

## Reviewer judgments (required for a clear)

Without a bound review the verdict is `hold`. There is no default approval and nothing is
auto-filled. The review file is a separate JSON document written by an independent reviewer; the
path is either `qa/cut-review-review.json` (default) or the `--review` path.

```json
{
  "schema": 1,
  "reviewer": "name or initials of the independent reviewer",
  "reviewed_at": "2026-12-12T17:00:00+00:00",
  "video_sha256": "<64-hex sha256 of artifacts/final.mp4>",
  "inputs_sha256": "<64-hex fingerprint of the episode inputs>",
  "opening_hook": "what a muted viewer sees and understands in the first beat",
  "payoff": "how the closing beat lands the promise made in the hook",
  "beats": [
    {
      "id": "beat-01",
      "subject": "who/what the frame is about",
      "action": "the visible action or transition",
      "consequence": "what the action establishes for the argument",
      "phone_legibility": "can the on-screen text be read at phone size",
      "sync": "does the picture match the narration at this timestamp",
      "verdict": "pass"
    }
  ]
}
```

Every scene in `build/timings.json` must appear exactly once in `beats`. Every field above is
required and must be a non-empty string; `verdict` is `pass` or `hold`. The review is bound to the
exact cut and the exact inputs:

- `video_sha256` must equal the current `sha256` of `artifacts/final.mp4`; changed bytes → `hold`
- `inputs_sha256` must equal the fingerprint below; any changed or missing input → `hold`

Input fingerprint algorithm (reproducible with any sha256 tool):

```
rel in ("build/timings.json", "factcheck.json", "qa/report.json", "scenes.json", "script.json")  # sorted
line = rel + "\t" + sha256_file(episode/rel)        # literal string "missing" when absent
inputs_sha256 = sha256( " \n ".join(lines) without the spaces )
```

Missing review → `review_missing`; unreadable JSON → `review_malformed`; wrong hashes →
`review_stale_video` / `review_stale_inputs`; uncovered or unknown beats, missing fields or a bad
verdict → `review_partial`; any beat verdict `hold` → `reviewer_hold`. All are HOLD.

## Report shape

`qa/cut-review.json` carries `verdict` (`clear_for_human_review` | `hold`) and `exit_code`, plus:

- `video` — path, sha256, bytes, width, height, fps, durations, audio presence
- `aspect`, `caption_region`
- `review` — path, status (`accepted`/`missing`/`malformed`/`stale`/`partial`/`hold`), issues
- `technical` / `editorial` — status `pass`/`fail`/`hold` with `{code, detail}` issues
- `beats` — id, start, end, component, narration, on_screen, visual, `frames` (early/mid/settled seconds), metrics
- `sheets` — path, pixel size, cell size, cell count per sheet
- `inputs`, `input_fingerprint`, `diagnostics`, `limits`

## Independent verification

    cp -R episodes/<slug> /tmp/<slug>-review         # or any scratch copy
    python -m contentfactory.cut_review /tmp/<slug>-review
    # expect exit 2 with review_missing until a reviewer file is bound

    sha256sum /tmp/<slug>-review/artifacts/final.mp4
    # write qa/cut-review-review.json with that hash and the input fingerprint
    python -m contentfactory.cut_review /tmp/<slug>-review
    # expect exit 0 only when every technical check passes and no fact or review hold exists

Re-run after any re-render: changed video or input bytes automatically invalidate the old review.
