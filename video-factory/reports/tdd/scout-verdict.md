# Scout — final verdict (2026-12-12)

Scope delivered: `src/contentfactory/scout.py`, `tests/test_cf_scout.py`, additive `research:` block in
`config/channels/tech-explainers.yaml`, evidence in `reports/tdd/scout-*`, live artifact in
`.cache/scout-20261212.json`. No CLI, pipeline, stage, publishing, provider or config changes. Nothing
committed or staged.

## Contract

`scout.discover(channel, config, llm, past_topics) -> dict` returns exactly:
`topic, angle, tension, why, hook, payoff, opening_visual` (non-empty strings), `hooks` (list[str]),
`sources` (list[str], https URLs), `evidence` (list of {url, title, excerpt}), `signal`
(`measured` | `evergreen`), `candidates` (ranked trail), plus `rationale` from the second-pass pick.
Refusals raise `StageError`; the LLM adapter's own errors (`LLMError`, `JSONError`, `BudgetExceeded`) are
re-raised as `StageError` so a caller branches on one exception type.

## What it does

1. `trend.discover(channel, cache_root, log)` for fresh outliers. Each outlier needs `views >= min_views`
   (default 1000) and a channel baseline of `videos_seen >= min_baseline_videos` (default 3) with a
   measurable median. Topics normalised through `contracts.topic_key` and excluded against
   `past_topics`.
2. If no measured candidate is grounded, the channel's `research.evergreen_topics` are tried (source-
   backed fallback, never a prompt alone).
3. One editorial LLM call per candidate set writes a 3–8 word `search_query` per candidate id. URLs,
   `site:`, `@` and `http` are rejected; a malformed reply falls back to title-derived terms.
4. Evidence: authoritative first — Wikipedia REST search + full plain-text extract and the arXiv Atom
   API, both built from fixed known-safe HTTPS endpoints with a descriptive user agent. Then the existing
   `search.ddg` path restricted to an allowlist of authoritative hosts (https only, no userinfo, no
   ports, redirect target re-checked). Pages are fetched once per run.
5. Relevance: at least half the topic terms (min 2) must appear in the page, and the page title or a
   topic acronym must anchor it. Year tokens (1900–2099) are not topic terms.
6. Grounding gate: a candidate needs `min_sources` (default 2) distinct hosts, relevant. No grounded
   candidate → `StageError` before any selection or prose. No candidates at all → `StageError("scout: no
   data")`. Selection must return a validated candidate id with an eligible evidence count; hooks must be
   3–6, distinct, ≤90 chars, and not contain a source sentence (one repair attempt, then `StageError`);
   the pick returns `hook_index` into that validated list plus payoff, opening visual and rationale.
7. `candidates` is the ranked trail: measured candidates by outlier multiple, then evergreens, with
   `evidence`/`source_hosts`/`selected` fields, followed by excluded entries carrying the reason
   (`duplicate-topic`, `below-min-views`, `thin-baseline`, `unsearchable-topic`, `insufficient-sources`).

## TDD evidence (all raw output kept)

| Artifact | Command | Result |
|---|---|---|
| `scout-baseline.txt` | full suite before any change | 618 collected, 616 passed, 2 failed (pre-existing FFmpeg `-vsync` in `test_cf_verify.py`) |
| `scout-red.txt` | `pytest tests/test_cf_scout.py` against a `discover()` skeleton | 23 collected, 23 failed with live `NotImplementedError` at call time — not a collection error |
| `scout-green.txt` | committed tests + scout | **650 passed, 0 failed** (618 committed + 32 scout) |
| `scout-red-2.txt` | positive grounding test before the authoritative lookup existed | 1 failed (real `StageError: scout: no evidence`), 26 passed |
| `scout-red-3.txt` | year-token + half-the-terms relevance floor | 2 failed with real assertions (`'2025' not in [...]`; `_relevant(thin)` True instead of False) |
| `scout-red-4.txt` | Wikipedia extract cap | 1 failed: `assert 8 == 4` |
| `scout-reversal-relevance.txt` | mutation check on the strict relevance rule | old 2-token rule lets generic pages ground a candidate → `AssertionError: unexpected LLM call`; file restored, sha256 re-verified `29a35b9b…` |
| `scout-review.txt` | `~/.hermes/hermes_protocol.sh review` | verdict `pass`; tests all passed (55.2 s); ruff findings are pre-existing in other files, none in scout |
| `scout-make-test.txt` | bare `make test` | gates fail at the pre-existing `profile: plugins empty` gate, pytest not reached — unchanged, not weakened |
| `scout-shared-tree*.txt` | unqualified full-tree runs during the window | 72 → 27 failures, all in other workers' uncommitted modules; failure set moved between runs |

Exact scout suite: 32 tests covering measured ranking, view/baseline filters, duplicate exclusion,
evergreen fallback, no-data and no-evidence stops before selection, allowlist/plain-http rejection,
source diversity, irrelevance, generic-word pages, model query plumbing and URL-like query rejection,
unknown/ungrounded candidate ids, malformed selection, provider failure, hook distinctness, originality,
repair, length floor, pick index bounds, topic duplication, and the Wikipedia extract cap.

Ruff on both new files: clean.

## Live run

Invocation:
```
cd /Volumes/Auxilary/Hermes/video-factory
. scripts/env.sh ; export TMPDIR=$PWD/.cache
env -u PYTHONPATH python3 .cache/scout_live_run.py      # builds channel+past topics, calls scout.discover, writes the JSON
```
Provider: `opencode-go` / `deepseek-v4.1-flash` (subscription entry, no metered price). Past topics read
from `episodes/*/episode.json` (3 topics). No episode data, render or publish path touched.

Result (`/Volumes/Auxilary/Hermes/video-factory/.cache/scout-20261212.json`,
captured 2026-12-12T20:12:33Z):
- signal `evergreen`; topic "SSD write slowdown as the drive fills up"
- sources: `https://en.wikipedia.org/wiki/Trim_%28computing%29`, `https://arxiv.org/abs/2603.09927v3`
  (2 distinct hosts, both fetched, both relevant to erase blocks / out-of-place writes)
- hook "Your laptop didn't slow with age — it slowed as the drive filled up." + 4 more distinct hooks,
  second-pass pick with payoff, opening visual and rationale
- trail: the 3 measured Konica Minolta printer outliers were rejected `insufficient-sources`; 8 others
  `below-min-views`; battery 0 sources, GPS 1 source, SSD 2 sources and selected

A pre-fix artifact is preserved at `.cache/scout-20261212-pre-fix.json` — that run selected a printer
story whose second source was an unrelated NLP ePrint that passed the old relevance rule on the year
token "2025". That defect is why RED 3 exists.

## Known gaps

1. **Trend data for this channel is off-niche right now.** `trend.discover` returns Konica Minolta printer
   demos for the configured queries — mathematically valid outliers, semantically unrelated. Scout
   rejects them at the evidence gate and falls back to evergreen, which is the designed behaviour, but the
   "measured" path is unusable until the channel's trend queries change (out of scope here).
2. **A single grounded candidate forces the pick.** The selection prompt shows every candidate and
   requires an eligible id, but when only one candidate has 2 sources the choice is forced. Live run: 1 of
   3.
3. **Wall time is dominated by the degraded open-web path.** With Firecrawl returning empty, each
   `search.ddg` call costs ~20 s (DDG timeout + Bing). The live run took ~7.5 min, mostly there and in
   slow Wikimedia responses; the authoritative path alone is ~0.5 s per candidate. No retry/backoff.
4. **Wikipedia throttles a spoofed browser user agent** (HTTP 429) and serves a descriptive agent. The
   lookup uses `VideoFactoryScout/0.1 (local content research; python-requests)`; sustained-volume
   behaviour beyond a few dozen requests per run is unverified.
5. `_apply_queries` swallows a provider error and falls back to title-derived queries by design; the
   selection call still fails loudly, so a dead provider cannot pass silently.
6. No CLI/stage wiring (explicitly out of scope); `discover` is API-only, so nothing calls it in
   production yet.
7. Britannica and ScienceDirect were removed from the allowlist because they return 403 to plain HTTP
   fetches; they would only waste attempts.
8. `make test` cannot go green on this host for a reason outside scout (`profile: plugins empty` gate
   reads the video-factory profile's installed plugins). Left unchanged per the brief.
