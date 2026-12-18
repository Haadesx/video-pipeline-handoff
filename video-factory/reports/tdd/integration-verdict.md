# Integration verdict — pilot envelope, grounded evidence, independent check, review binding

Runtime: Hermes Agent, provider custom, model deepseek-v4.1-flash, macOS 27.2.1, CLI (text-only worker).
Date: 2026-12-12 EST. Repo: `/Volumes/Auxilary/Hermes/video-factory`, shared `main` at `16f5104`
with the five uncommitted contributions plus sibling workers' files present. No git add/commit/reset,
no edits outside the owned files, no live pilot run, no model calls from tests.

## Verdict

PASS for the scoped integration. The acceptance failure is reproduced offline and fixed: a local
`--research` capture in the exact provenance envelope now validates, the pilot grounds the script in
the saved evidence, the check re-fetches the research sources through `scout.fetch_source`, and the
review gate binds ledger quotes and lines to the saved research and script instead of trusting
`quote_checked`. Known gaps are listed below; a live `cf pilot --research .cache/scout-20261212.json`
run is the operator's, not this worker's.

## Before / after

| measure | before | after |
|---|---|---|
| `cf pilot --research .cache/scout-20261212.json` (shape only, read-only) | `PilotError: research field 'topic' must be a non-empty string` (envelope read as bare research) | envelope accepted: topic `SSD write slowdown as the drive fills up`, 5 hooks, 2 sources, 2 evidence, 14 trail entries |
| pilot-owned tests (`test_cf_pilot*.py`) | 58 passed | 96 passed (38 added: 37 integration + 1 channel-coherence) |
| shared-tree full suite `pytest tests -o addopts='' -q` | 888 passed mid-work (one test fewer than final) | 889 passed, exit 0 |
| RED evidence | — | `integration-red.txt`: 35 failed / 2 passed on behavioral assertions; `integration-red-channel.txt`: 1 failed |

## Exact changed files

- `src/contentfactory/pilot.py` (untracked contribution): provenance-envelope unwrap (strict keys,
  channel/provider/model/captured_at non-empty, billing/past_topics typed, no envelope/bare or
  nested provenance mixing, `result` must be an object, 2 MB cap unchanged, URL paths still refused);
  envelope `channel` must equal the requested channel (new, create and resume paths); source URLs must
  pass `_public_https` AND the real `scout._safe_url(url, scout.ALLOWED_HOSTS)`; ≥2 publishers; ≥3
  unique hooks with the chosen hook among them; candidate trail validated against the actual
  `scout._trail` shape (unique ids, `selected` bool, evidence count == source pack, selected
  `source_hosts` == source hosts, bounded excluded entries); review gate now requires a ledger claim
  kind, unique/non-malformed ids, `line` ids that exist in the script, non-trivial quotes bound to the
  saved research excerpt of the CITED url, sources.json equal to the validated research pack and on
  the allowlist, and blocking kinds (number/date/mechanism/name) supported; `run()` converts a stage
  failure into a local hold (`held.json`, status `held`, exit 2).
- `src/contentfactory/stages/script.py`: when `research.json` exists (pilot only) the prompt carries
  the saved `evidence[{url,excerpt}]` excerpts as untrusted quoted data with an instruction to keep
  claims inside that source context and tell one causal story. Pins, beat window, nonpilot unchanged.
- `src/contentfactory/stages/factcheck.py`: pilot path (research.json present) now always runs one
  independent extraction over title, hook, every beat's narration AND on_screen, and the payoff
  (never suppressed by the writer's claim list), requires non-empty extraction, validates `line`
  against real anchors, merges per beat, keeps line ids, and skips per-claim search/query calls
  entirely. Evidence for the judge is the saved excerpt pack only after a lazy-imported
  `scout.fetch_source` re-fetch validates every excerpt (word-exact) and at least two independent
  publishers resolve; redirects/substitutions and stale excerpts fail the stage closed. Strict judge:
  no silent source substitution, ≥12-char quote required, quote must appear in the cited URL's
  evidence; pilot gate blocks not_checkable/unsupported for number/date/mechanism/name; gated claims
  emit both claim and beat/line flags so rewrites can localize a claim the writer never listed.
  Nonpilot claim collection, search, judge fallbacks and gate are byte-for-behavior unchanged.
- `tests/test_cf_pilot.py`, `tests/test_cf_pilot_stages.py`: fixtures moved to the stricter contracts
  (allowlisted publishers via `https://en.wikipedia.org/...` + `https://www.nist.gov/...`, trail
  shape, ledger kind/line, quotes inside the saved excerpts). No assertion was weakened.
- `tests/test_cf_pilot_integration.py` (new, 38 tests): envelope accept/refuse matrix, hook/allowlist/
  publisher/trail negatives, script evidence context, pilot factcheck matrix (cited-source binding,
  no substitution, mechanism gate, on_screen coverage, nonempty extraction, nonexistent line, stale
  excerpt, redirected source, two-independent-source floor, once-per-check fetch, no search), and CLI
  end-to-end with monkeypatched `scout.fetch_source` + LLM: happy path, factcheck hold with no
  narration, changed-quote rejection on an all-skipped resume, malformed envelope, cross-channel
  envelope.
- `src/contentfactory/pipeline.py`: unchanged this round — the two-rewrite loop and `to_stage` range
  were reused as-is for the "max 2 rewrites, then hold" contract.
- `reports/tdd/integration-{red,red-channel,green,targeted-green,review,make-test}.txt` + this file.

## Evidence (commands and status)

| file | command | result |
|---|---|---|
| `integration-red.txt` (924 lines) | `env -u PYTHONPATH python3 -m pytest tests/test_cf_pilot_integration.py -o addopts='' -q` before implementation | 35 failed, 2 passed, EXIT=1 — behavioral assertion failures (PilotError text mismatch, DID NOT RAISE, pass True where False expected); no import/collection errors |
| `integration-red-channel.txt` (36 lines) | same runner, `::test_cli_pilot_refuses_an_envelope_captured_for_another_channel` before the check existed | 1 failed, EXIT=1 — envelope for `another-channel` completed with exit 0 |
| `integration-targeted-green.txt` (5 lines) | same runner, all four `test_cf_pilot*.py` files | 96 passed, EXIT=0 |
| `integration-green.txt` (16 lines) | `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` on the shared tree | 889 passed, EXIT=0 (61.56 s) |
| `integration-review.txt` (95 lines) | `~/.hermes/hermes_protocol.sh review` | verdict `pass`; pytest all passed (61.5 s); ruff failures only pre-existing in `renderers/ffmpeg.py`, `hindsight.py`, `stages/trend.py`, `videofactory/audio/captions.py`, `reports/tdd/consent-probe.py` — none in the files above; `ruff check` on the six owned files: `All checks passed!` |
| `integration-make-test.txt` (71 lines) | `make test` | EXIT=2, single `FAIL profile: plugins empty` (known profile, gate and HOME untouched); all other gates PASS |

Read-backs: `ls -la` and `wc -l` output above; red 50,534 B/924 lines, red-channel 2,015 B/36,
green 1,139 B/16, targeted 361 B/5, review 2,794 B/95, make-test 4,077 B/71.

## Relevant invocations

```
cd /Volumes/Auxilary/Hermes/video-factory
. scripts/env.sh; export TMPDIR="$PWD/.cache"
./cf pilot <slug> --research .cache/scout-20261212.json      # operator acceptance run (not run here)
env -u PYTHONPATH python3 -m pytest tests/test_cf_pilot*.py -o addopts='' -q
```

Contract as implemented: exit 0 = local pending `approval/request.json` after a clean check; exit 2 =
hold (stage failure after the two rewrites, stale/changed evidence on resume, or review problems;
`approval/held.json` written, any `request.json` withdrawn); exit 3 = unusable input before an
episode exists. No telegram, no approval, no publish, no learn.

## Remaining blockers / known gaps

- The sibling's `scout.fetch_source(url)` now exists in the shared tree (verified signature
  `(url)`, and an accidental draft test proved it performs the bounded fetch: it returned
  `HTTP 404` for a fabricated nist URL before the offline fake was installed — one set of read-only
  outbound GETs, no data changed, corrected immediately). With real pages, a live acceptance run can
  still fail closed on `evidence excerpt ... is stale` if either captured excerpt no longer appears
  word-exact on the live page; that is the intended behavior, and the fix is a fresh `scout` capture.
- The live pilot (real model, real fetch, real render) was not run by this worker; all coverage is
  offline with a monkeypatched fetch and LLM. The happy path was proven end to end only through fake
  downstream stages.
- Quote and excerpt matching is word-exact and punctuation-insensitive (`_quote_key`/`_squashed`);
  whitespace/punctuation differences pass, paraphrases do not. Review still cannot prove the stage
  fetched the page during the current invocation when every stage was cached — it proves the ledger is
  bound to the saved research excerpts, the script text and the validated source pack.
- Envelope `past_topics` is shape-checked, not deduplicated against the episode store; duplicate-topic
  refusal still comes from the existing `Store.create_episode` path.
- `make test` stops at the known `profile: plugins empty` gate before pytest, unchanged as instructed.
