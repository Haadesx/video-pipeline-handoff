# Discovery pin evidence — verdict

Runtime: opencode-go / deepseek-v4.1-flash (provider custom), MacBook M2 Max, macOS 27.2.1.
Pass window: 2026-12-12 21:29–21:46Z on the shared tree at /Volumes/Auxilary/Hermes/video-factory,
HEAD 5dce661. No git add/commit/reset, no network, no model calls, no `cf pilot`, no episode writes.

## The defect this closes

1. `scout._editorial_verdict` accepted `{"verdict": "pass", "problems": []}`. A reviewer that simply
   agreed with the writer could lock the topic, the opening and the payoff with zero evidence. In the
   held episode the F2FS excerpt says a cleaning job *may* cause unexpected long delays; the pinned
   hook says a full drive's write stall *is* a cleaner shuffling valid data first. The independent
   checker rejected claim-01 three times, but discovery had no structural reason to look.
2. Candidate history was only `episodes.topic`, which is a paraphrase of the validated selected title
   ("Why a full SSD writes slower than an empty one" stored as "Why SSDs slow down as they fill up"),
   so the same story could come back under new wording.
3. A premise the reviewer rejected aborted discovery outright, with no chance to pin another
   candidate that already had its own fetched sources.

## Production changes

src/contentfactory/scout.py

- `EDITORIAL_SCHEMA` now requires `support`; each entry is `{field, quote, source, entails}`.
- `_support_field` (new) rejects: non-object entries, unknown fields, an out-of-range/non-int source,
  a non-string quote, a quote under 6 normalized words or 24 characters, a quote that is not a
  normalized substring of the *cited* excerpt (kills invented and swapped quotes), and an entailment
  statement under 4 words.
- `_editorial_verdict`: a pass now requires problems to be empty *and* quoted support for `topic`,
  `hook` and `payoff`. A fail keeps the previous problem schema, its verbatim-quote checks and the
  single bounded revision.
- `_editorial_system`: the rubric now demands entailment, not overlap — same subject, scope, numbers,
  qualifiers, conditions and causation; a possibility does not support an actuality; one system's
  housekeeping does not support a claim about every device; shared words support nothing.
- `ScoutUnsupported(StageError)` marks only substantive pin failures raised by `_guard_pick` (premise
  rejected, corrected pick still unsupported, mechanical hook/payoff repair exhausted). Malformed
  editorial replies, provider errors and budget errors stay plain `StageError` from `_ask` /
  `_editorial_verdict` and are never diverted into the fallback.
- One bounded fallback in `discover`: on `ScoutUnsupported` the candidate is marked
  `excluded: editorial-unsupported` with a 240-character reason, and discovery offers exactly one
  other grounded candidate (evidence >= `min_sources`, distinct hosts by construction). The selector
  is re-asked with only that candidate in the prompt and must return it. A second failure raises with
  both reasons. No new hosts, no extra searches, no extra fetches.
- `_trail` carries `excluded` and `reason` for an in-trail candidate that failed after grounding.
- `_terms` / `_paraphrase`: normalized word stems, >= 3 shared terms and >= 50% containment against
  history. Applied to measured titles, evergreen titles and the selector's chosen topic, after the
  existing exact `topic_key` check.

src/contentfactory/pilot.py

- `_selected_title` reads the same-channel episode's `research.json` through the store-provided
  `episode_dir` and returns the title only when exactly one candidate has `selected: true` and a
  non-empty string title. Anything else contributes nothing; unselected alternatives are never used.
- `_discover` passes the stored topic plus that validated selected title (deduped) as `past_topics`.

## Tests

New: tests/test_cf_pin_evidence.py (16 tests) — pass without support refused; pass missing the payoff
support refused; invented quote refused; quote cited under the wrong source refused; missing entailment
refused; short quote refused; valid support for all three choices passes; premise failure falls back to
one grounded alternate (trail records `editorial-unsupported` plus the premise reason; second selection
prompt shows only the alternate); a second failure raises with both reasons and stops after two
editorial cycles; no fallback without a second grounded candidate; stored topic blocks the original
title; selected title blocks a new paraphrase; a different story is not blocked; the fallback result
passes `pilot.validate_research`; pilot history uses only the validated selected title; an ambiguous
selection record contributes nothing.

Adapted (assertions untouched): tests/test_cf_scout.py `FakeLLM` can return a callable reply, and
`_pass()` now builds a real support list from the excerpt blocks in the editorial prompt. Two existing
tests (`test_premise_failure_is_refused_without_a_revision`,
`test_editorial_fail_after_correction_refuses`) are narrowed to a single grounded candidate so the new
bounded fallback has nothing to try; their expectations are unchanged.

## Evidence

- Baseline: 889 passed, exit 0 — reports/tdd/pin-evidence-baseline.txt (result line transcribed from
  the 21:29:13Z terminal run; the pre-change tree is gone).
- RED (captured before any production edit): 11 failed, 4 passed, exit 1 —
  reports/tdd/pin-evidence-red.txt. Six are `DID NOT RAISE StageError`; the fallback test stops on the
  old premise error; the double-failure test sees 1 editorial instead of 2; both history tests reach
  the selector instead of refusing; the pilot history lacks the selected title. The 4 passes are
  controls that must stay green (valid support, single-grounded refusal, unrelated story, ambiguous
  history).
- Targeted green: 72 passed — reports/tdd/pin-evidence-targeted-green.txt. Pilot suites: 96 passed —
  reports/tdd/pin-evidence-pilot-green.txt.
- Full suite after: 905 passed, exit 0 (889 + 16) — reports/tdd/pin-evidence-green.txt.
- Reversal (a copy under .cache, production untouched): removing the support coverage and the
  fallback makes 5 of the new tests fail — reports/tdd/pin-evidence-reversal.txt. This proves the
  tests bite; it is not first-written evidence. The 16th test (`..._pilot_validator`) was added after
  the implementation to confirm the fallback trail survives `pilot.validate_research`; it is labeled
  post-hoc, not RED.
- Protocol review: verdict pass, `python3 -m pytest -x -q` passed in 58.8s; Ruff fails on six
  pre-existing findings in files not touched here (hindsight.py, renderers/ffmpeg.py x2,
  stages/trend.py, videofactory/audio/captions.py, reports/tdd/consent-probe.py) —
  reports/tdd/pin-evidence-review.txt.
- `make test`: exit 2, the known `FAIL profile: plugins empty` gate (1 failure, unchanged from
  baseline). Not bypassed, not changed — reports/tdd/pin-evidence-make-test.txt.
- Held example, read-only probes: history blocks the exact reselection and its paraphrase while GPS
  and battery topics stay eligible; the new gate refuses a pass with no support and a swapped quote on
  the real excerpts — reports/tdd/pin-evidence-held-probe.txt,
  reports/tdd/pin-evidence-held-verdict-probe.txt.

## Changed paths

    src/contentfactory/scout.py        f17399ebada69e0e9cdeaffb3f31d162bd2124e2de4ca56418c1a1309987d36b  1428 lines
    src/contentfactory/pilot.py        01172d51b25eeb6bd6dbef2fb8310e4bb3c081612904e7d01fa7994f38471178   800 lines
    tests/test_cf_scout.py             efc9030a58fbb38ae027fc59cdb3695b9db07cd3766d6714095b9d12f6020ecc  1194 lines
    tests/test_cf_pin_evidence.py      d5ae6eefccbddb660a547697865ce849cca57689b6b84f2bd59173c3b9937809   527 lines

Both production files are untracked in HEAD (the contentfactory package has never been committed), so
`git diff` cannot show the delta; the hashes above are the record.

## Risks and open questions

1. Reviewer-side entailment stays a semantic judgment. The gate forces a verbatim, correctly cited
   quote and a stated entailment for each pinned choice and rejects missing/false/swapped/malformed
   evidence, but it cannot prove the sentence really entails the claim. A reviewer that cites a real,
   related quote and asserts entailment is still accepted mechanically — the held-probe shows exactly
   that for the F2FS quote. The rubric now names that inference as forbidden, and the independent
   factcheck that rejected claim-01 still runs after discovery.
2. Real-provider effect: the editorial reply must now carry `support`. The adapter retries once on a
   schema violation, then fails the stage closed. Expect more editorial retries and some token cost
   per discovery; no budget rule changed.
3. The paraphrase guard is lexical. It catches rewording that keeps the distinctive terms; a fully
   synonymous rephrase with disjoint words would pass. It can also refuse a different story that
   reuses >= 3 distinctive terms at >= 50% containment; both directions are tested.
4. The fallback costs one extra selection/hooks/pick/editorial cycle only when the first candidate
   fails. It adds no searches or fetches, so network scope and source policy are unchanged.
5. History now reads one local research.json per same-channel episode. A damaged or ambiguous record
   contributes its stored topic only; no guessed title is ever used.
6. `make test` and the repo-wide Ruff findings are pre-existing in this shared tree and were reported,
   not touched.
7. Nothing here authorizes release or a new pilot run; the held episode was read as data only.

## Explicitly not changed

llm.py, tests/test_cf_llm_escalation.py, stages/factcheck.py, pipeline.py, the approval path, the
channel config, episodes/go-pilot-20261212, profiles, permissions, dependencies. No supplied-research
or resume behavior changed; the 96 pilot tests pass unmodified.
