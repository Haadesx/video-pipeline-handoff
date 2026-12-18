# Pilot verdict — `cf pilot` (local-only)

Runtime: Hermes Agent, model deepseek-v4.1-flash (custom provider), macOS 27.2.1, CLI.
Date: 2026-12-12 (EST). Repo: `/Volumes/Auxilary/Hermes/video-factory`, branch `main` at `0fad56c`
with other workers' uncommitted changes present. No commits, no staging, no unrelated edits.

## Verdict

PASS for the scoped wiring, with the known gaps listed below. The pilot was **not** run with a live
model or a render by this worker (per the brief); all end-to-end coverage is offline with fake stage
modules and fake scout responses. The operator runs it.

## Exact invocation

```
cd /Volumes/Auxilary/Hermes/video-factory
. scripts/env.sh
./cf pilot <slug> --research <validated-research.json>
```

Defaults: `--channel tech-explainers --renderer hyperframes`. Without `--research` the command
lazy-imports `contentfactory.scout.discover(channel, config, llm, past_topics)`; if the module is not
installed it stops with a plain error naming `--research`. Exit codes: `0` = local
`approval/request.json` written (pending, no decision, no telegram); `2` = held/refused; `3` = error.

## What changed

- `src/contentfactory/pilot.py` (new): research validation (required non-empty strings, 2–25 distinct
  public HTTPS sources, 2–50 evidence excerpts covering at least two source URLs, hooks/candidates
  bounds), local `--research` loading with no URL fetch and a 2 MB cap, lazy scout import, episode
  creation through the existing `Store` (slug + `(channel, topic_key)` dedup), `research.json` /
  `sources.json` / `strategy.json` installation, resume without overwriting changed research,
  sources, strategy or nonpilot episodes, `run_episode(from script, to verify)`, an independent
  review gate, and local `approval.request` with an empty telegram token (no send).
- `src/contentfactory/pipeline.py`: optional `to_stage` range limit (default behaviour unchanged) so
  the pilot stops after `verify` — never approval, learn or publish.
- `src/contentfactory/stages/script.py`: when `strategy.json` carries `hook` / `payoff` /
  `opening_visual` (pilot only), those are pinned: beat 1 must begin with the exact hook and carry the
  opening visual, the closing beat must deliver the payoff, and `script.json` records both. Revisions
  are re-checked; a rewrite cannot drop them. Nonpilot strategies are unchanged.
- `src/contentfactory/stages/factcheck.py`: every supported/contradicted verdict now requires its
  `evidence_quote` to appear verbatim (whitespace/case-normalised) in the fetched evidence text, else
  it is downgraded to `not_checkable` with no sources. The ledger records `schema: 2` and
  `quote_checked: true`. For pilot episodes (a `research.json` exists) the spoken hook and payoff are
  judged as claims too (a digit in either makes it a blocking number claim). Nonpilot claim sets are
  unchanged.
- `src/contentfactory/cli.py`: `pilot` subcommand, `held: <reason>` on exit 2, summary output.
- `tests/test_cf_pilot.py` (45 collected), `tests/test_cf_pilot_stages.py` (10 collected),
  `tests/test_cf_pilot_pipeline.py` (3 collected) — 58 tests, negative cases included.

The review gate (runs on every invocation, including when every stage was cached/skipped) requires:
`qa/report.json` with `overall == "pass"` and a 64-hex `video_sha256` equal to the current
`artifacts/final.mp4`; `script.json` hook equal to the research hook, spoken first, with the payoff
preserved and delivered by the closing beat; a factcheck ledger with `pass is True`, the quote-check
marker, non-empty claim text, no contradiction, every high-severity (number/date) claim `supported`,
every supported claim carrying a quote and a citation from the validated pack, and every declared
script claim plus the hook and payoff present in the ledger. On failure it writes
`approval/held.json`, withdraws any stale `approval/request.json`, sets the episode status to `held`
and exits 2. On success it sets status `review` and writes the pending local request.

## Evidence (all under reports/tdd/)

| file | command | result |
|---|---|---|
| `pilot-baseline.txt` (73 lines) | `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` | 616 passed, 2 failed (known `-vsync` contact-sheet pair), exit 1 |
| `pilot-red.txt` (1071 lines) | same pytest on the three new files | 5 passed, 51 failed on behavioural assertions (DID NOT RAISE / assert False / missing file), exit 1 |
| `pilot-red-scaffold.txt` | first RED run before the `load_research` test seam existed | preserved, not the cited RED |
| `pilot-targeted-green.txt` (5 lines) | new files only | 58 passed, exit 0 |
| `pilot-green.txt` (12 lines) | full suite, after implementation | 775 passed, exit 0 (a later direct run after the concurrent scout fix: 778 passed, exit 0) |
| `pilot-review.txt` (91 lines) | `~/.hermes/hermes_protocol.sh review` | verdict `pass`, pytest all passed (56.1 s); ruff failures are pre-existing in other workers' files only |
| `pilot-make-test.txt` (72 lines) | `make test` | exit 2: gates fail only on `profile: plugins empty` (pre-existing, unrelated; not altered); Makefile stops before pytest |

Machine-verified read-backs for the artifacts above were taken with `ls -la` and `wc -l`; sizes
range 286 B (`pilot-targeted-green.txt`) to 56,768 B (`pilot-red.txt`).

Concurrent workers: the full-suite count moved from the historical 618 (2 failing) to 775–778 passing
because the QA/portrait/scout/visual workers added tests and fixed the contact-sheet `-vsync`
failure while this work was in progress; the two baseline failures are green in the final run. One
intermediate run caught the scout worker mid-edit (`test_authoritative_lookup_grounds_when_web_search_finds_nothing`
failed at 14:45 while `scout.py`/`test_cf_scout.py` had been rewritten at 14:44); the next full run
after they finished was 778 passed, exit 0, with no change from this worker to their files. Their
lint findings (`F401`/`F841` in captions/render/trend files) are untouched. The verify stage now
emits `video_sha256` and only reports `overall: pass` when no check is skipped (collision gate
included) — read directly from the live `stages/verify.py`, not modified here.

## Known gaps

- No live `cf pilot` run, no model calls and no render by this worker; the real scout result and the
  real stage chain are untested by design (the operator runs it).
- `contentfactory.scout` was not present at implementation time; the lazy-import failure path and
  result validation are covered, but no live scout output was validated. When scout is used, its
  model call is not written to the per-episode LLM ledger because the episode row does not exist
  yet; the script/factcheck/etc. stages are ledgered normally.
- Numbers embedded in unflagged beat prose are not swept token-by-token; coverage rests on the
  script's declared `claims` list, the hook and the payoff.
- The review cannot re-verify a cached ledger's quotes beyond the `schema: 2` / `quote_checked`
  marker; the stage verified them against fetched pages when it ran.
- A supported claim that cites only web-search results (not the pinned `sources.json` pack) holds;
  this is deliberate (evidence pack discipline) but stricter than the stage's own gate.
- `run_episode` sets the episode status to `complete` before review; the pilot then overwrites it
  with `review` or `held`. A failure that raises `StageError` outside the returned report leaves the
  status at `failed` from the pipeline.
- Telegram is disabled by construction (empty token); the pilot asserts `sent is False` and refuses
  if a send is ever reported.
