# Grounding — corrective scout verdict (2026-12-12)

Scope: `src/contentfactory/scout.py`, `tests/test_cf_scout.py`, research/trend sections of
`config/channels/tech-explainers.yaml`, evidence in `reports/tdd/grounding-*`. No other module, no
llm.py, no publishing/analytics, no episode, no live model call, no commit.

## What changed

1. `scout.fetch_source(url)` (new public helper): host policy `_safe_url(url, ALLOWED_HOSTS)`, descriptive
   `VideoFactoryScout` UA, 20 s timeout, 2 MB bounded streamed read, `allow_redirects=False` (any 3xx is
   refused before a next hop), text extraction that drops `head`/nav/script boilerplate, `StageError` on every
   refusal. Every evidence page in discovery now goes through it; `search.fetch_text` is no longer called
   anywhere in the module (the test fixture keeps it as a guard that fails the suite if production ever uses it).
   Wikipedia REST / arXiv Atom are now used only to discover a public article/abstract URL — evidence text is
   fetched from that public page, so a fresh `fetch_source(url)` call reproduces the excerpt verbatim.
2. `_excerpt` now selects a sentence-aligned window: the sentence with the most topic terms (40–600 chars,
   boilerplate/citation/URL sentences skipped), contiguous extension to >= 700 chars, hard cap 4000, exact
   substring of the fetched text. No mid-word 360-char fragments.
3. Curated evergreen sources: `research.evergreen_sources` maps a topic to public URLs, filtered through the
   fixed allowlist (`_curated`), fetched before open search. Measured/evergreen trail keeps ranked candidates
   (ids, score/views/multiple, evidence count, source hosts, selected flag) ahead of rejection reasons, capped
   at 20 total; past topics still filtered by `topic_key`.
4. Trend queries retargeted at everyday mechanisms; `research.topic_cues` (config-driven) records off-topic
   measured outliers as `off-topic` instead of feeding vendor demos into evidence gathering. Research input can
   no longer widen the fetch policy (`research.allowed_hosts` is ignored); open search is bounded per candidate
   by `max_searches`/`max_fetches` and by a wall-clock `search_budget_s`, and is skipped when curated sources
   already ground the candidate.
5. Hooks: declarative only (no question, <= 14 words, <= 90 chars), distinct, not copied, and no absolute /
   causal term (`must, always, never, guaranteed, guarantees, causes, caused, because`) that no excerpt states,
   with one repair attempt. The pick now receives the selected premise plus the excerpts (not hooks alone);
   payoff is <= 30 words, not a question, and subject to the same supported-claim rule.
6. Independent editorial check (`llm.json` stage `scout_editorial`): verdict pass/fail + grounded problems
   (`field`, verbatim `quote`, 0-based `source`, `fix`). Quotes are validated against the cited excerpt, a pass
   cannot carry problems and a fail must. Premise failures refuse immediately; hook/payoff/visual failures get
   exactly one bounded correction (`scout_edit`) plus a fresh editorial check, then refuse. The live negative
   example (universal "every write must erase" from a TRIM fragment + an unrelated DBMS out-of-place paper) is
   rejected by the `must` check before the editorial call even runs.

## Evidence

| Artifact | Command | Result |
|---|---|---|
| pre-change baseline | `pytest tests/test_cf_scout.py` | 32 passed (0.12 s) |
| `grounding-red.txt` | `env -u PYTHONPATH python3 -m pytest tests/test_cf_scout.py -o addopts='' -q` | RC=1, 43 failed / 13 passed (0.93 s); real `StageError: no evidence` behaviour mismatches plus 7 `AttributeError` for the absent `fetch_source` contract — no import/collection errors |
| `grounding-green.txt` | same command after implementation | RC=0, 56 passed (0.17 s) |
| `grounding-url-check.txt` | `PYTHONPATH=src python3 .cache/validate_curated.py` (bounded unauthenticated HTTPS GETs through `fetch_source`, allowed by the brief) | RC=0; 6/6 curated URLs HTTP 200 via `fetch_source`, all relevant, excerpts 700–827 chars, verbatim, sentence-ended, 2 disjoint publishers for each of 3 topics |
| `grounding-review-2.txt` | `~/.hermes/hermes_protocol.sh review` (final run) | verdict pass, pytest pass; repo-wide ruff fails only on pre-existing findings in other files; `ruff check src/contentfactory/scout.py tests/test_cf_scout.py` → all checks passed |
| `grounding-review.txt` | earlier `review` run | observed one transient failure in `tests/test_cf_pilot_integration.py::test_cli_pilot_refuses_an_envelope_captured_for_another_channel` (`storyboard: unexpected LLM schema ['component']` from a sibling worker's in-flight stage); that test passes in isolation (`grounding-shared-failure2.txt`) and in the final review run; its captured stdout also shows `factcheck: re-fetched 2 research source(s)` through `fetch_source`, claim-01 supported |
| `grounding-no-network.txt` | `pytest tests/test_cf_scout.py` with `socket.socket.connect` blocked | RC=0, 56 passed (0.18 s) — the suite makes no network calls |
| `grounding-make-test.txt` | `make test` | RC=2, gates stop at pre-existing `FAIL profile: plugins empty`; pytest not reached; gate/HOME untouched |
| `grounding-full-suite.txt` | `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` (direct run, output redirected) | exit 0, 889 passed (78.18 s) on the shared tree |
| `grounding-shared-failure.txt` | `pytest tests/test_cf_pilot.py::test_review_accepts_a_complete_pilot_episode` | observed failure once (claim/excerpt binding in the pilot worker's in-flight files); it passed in later full-suite/review runs and does not import scout discovery |

Adapted mocks (documented why): the old `search.fetch_text` page mock is now a guard because unbounded
`fetch_text` on arbitrary URLs is banned; `_research_get` mocks no longer serve `w/api.php` extracts because
article text now comes from the public page via `fetch_source` (the arXiv Atom mock still supplies only the
abstract id); happy-path LLM replies gained the mandatory `scout_editorial` pass and stage-list assertions were
extended accordingly. Old test intent (ranking, filters, duplicates, diversity, no-data/no-evidence stops,
hook repair, pick bounds) is unchanged.

## Changed files

- `src/contentfactory/scout.py`
- `tests/test_cf_scout.py`
- `config/channels/tech-explainers.yaml` (trend queries + additive research keys only; publish/analytics untouched)
- `reports/tdd/grounding-*` (this verdict included)

## Remaining blockers / not proven

1. No live model call and no `cf pilot` run (forbidden here): the editorial and revision stages are proven only
   against offline fixtures. Parent must run the pilot to exercise the real Go route.
2. No new live trend measurement: the configured mechanism queries and cue filter are implemented and unit
   tested, but the measured path's live yield on YouTube was not re-measured in this pass.
3. `make test` remains red at the pre-existing profile-plugins gate (not weakened); repo-wide ruff findings
   outside my two files remain.
4. Curated excerpts depend on publisher page layout; the six URLs validated now, but drift will surface as
   `insufficient-sources` refusal (fail closed), not as a fabricated claim.
