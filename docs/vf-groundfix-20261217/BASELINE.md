# BASELINE — protected grounding set, groundfix tree

Measured 2026-12-17 ~00:14 local (UTC-05:00) on this host. Read-only run: no source or test
file edited; `-p no:cacheprovider`; diagnostic scratch removed afterwards (repo `git status`
shows 0 untracked files; only the pre-existing staged join delta).

- Tree: `/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301/constraints-1215-1843/groundfix/repo`
- Interpreter: Python 3.12.10 (`/usr/local/bin/python3`), pytest 9.0.2, pluggy 1.6.0
- pytest-timeout 2.4.0 is present but was not needed: no hangs, no network stalls; the whole
  set finished in well under a minute, so `--timeout=120` was omitted.

## 1. Command and result

Exact command used (test list from `join/RUN.txt` line 73, run directly — no envrun.sh wrapper):

```
cd /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301/constraints-1215-1843/groundfix/repo && python3 -m pytest -q --tb=no -p no:cacheprovider tests/test_actor_attribution.py tests/test_fund_propositions.py tests/test_fund_scope.py tests/test_fund_consumer.py tests/test_fund_reopen.py tests/test_fund_integration.py::test_quote_scope_at_judge tests/test_fund_cold.py tests/test_fund_judge_contract.py tests/test_fund_passages.py tests/test_common_ground.py tests/test_cf_ledger.py tests/test_cf_ledger_consumers.py tests/test_cf_ledger_script.py tests/test_cf_ledger_factcheck.py tests/test_corroborated_production.py tests/test_ground_scope.py tests/test_ground_passage.py tests/test_ground_result.py tests/test_scout_s2.py tests/test_fund_integration.py::test_two_quotes_same_number_control tests/test_fund_integration.py::test_private_channel tests/test_cf_pin_evidence.py tests/test_story_evidence.py
```

Result — wall clock **24 s**, exit code 1:

| metric  | value |
|---------|-------|
| collected | 356 |
| passed    | 302 |
| failed    | 54  |
| errors    | 0   |
| skipped   | 0   |

Counting note: `pyproject.toml` sets `addopts = "-q"`, which stacks with the command's `-q`
into `-qq` and suppresses pytest's final "N failed, M passed" line. Counts above are derived
from the progress line (302 `.` + 54 `F` = 356 characters, reaching 100%) and the short test
summary (54 `FAILED` lines, 0 `ERROR` lines). Full log kept at
`~/.hermes/cache/scratch/gf-protected-20261217-001427.log`.

## 2. Failed test ids — sorted, grouped by test file

**Comparison with the recorded baseline** (`join/result.json` → `after.protected`, and
`join/evidence/2014.protected.xml` / `2014.failed`): recorded **356 collected / 310 passed /
46 failed / 0 errors / 0 skipped** (9.94 s).

- Collected: **matches** (356).
- Passed/failed: **does not match** — this run has 54 failures, 8 more than the recorded 46
  (302 passed vs 310).
- The recorded 46 are a strict subset of this run's 54 (verified by set comparison against
  `join/evidence/2014.failed`).
- The 8 extra failures: `tests/test_fund_integration.py::test_private_channel` in all 7 of its
  parametrizations (`empty`, `enough`, `first`, `fourteen`, `missing-policy`, `quota`, `thin`)
  plus `tests/test_fund_cold.py::test_untrusted_history`.
- Cause (verified, not suspected): **environment, not tree**. The recorded run went through
  `fresh-1301/bin/envrun.sh`, which sources the repo's `scripts/env.sh` and exports
  `HYPERFRAMES_PYTHON`, `WHISPER_BIN`, `WHISPER_MODEL`, `VF_ROOT`/`CF_ROOT`, and in-checkout
  `TMPDIR`/`XDG_CACHE_HOME`/`HYPERFRAMES_CACHE_DIR`. Bare pytest lacks `HYPERFRAMES_PYTHON`, so
  `youtube_package._local_creation`'s tool check fails with `HOLD: missing local media tool:
  None` and the CLI exits 2 where these tests expect 3. Re-running the *identical* bare command
  with the envrun.sh environment reproduced gives exactly **46 failures, set-identical** to
  `evidence/2014.failed` (9 s; log `~/.hermes/cache/scratch/gf-protected-envrun-env.log`).
  The groundfix and join trees are byte-identical (`diff -rq` clean excluding caches), and both
  fail the same 8 tests when run bare — confirming the divergence is environmental.

Files with failures (6 of the 23 file arguments; the other 15 files — test_fund_scope,
test_fund_judge_contract, test_fund_passages, test_common_ground, test_cf_ledger,
test_cf_ledger_consumers, test_cf_ledger_script, test_cf_ledger_factcheck,
test_corroborated_production, test_ground_scope, test_ground_passage, test_ground_result,
test_scout_s2, test_cf_pin_evidence, test_story_evidence — had zero failures):

### tests/test_actor_attribution.py — 22 failures

```
tests/test_actor_attribution.py::test_factcheck[dial-location]
tests/test_actor_attribution.py::test_factcheck[finger-near-glass]
tests/test_actor_attribution.py::test_factcheck[location]
tests/test_actor_attribution.py::test_factcheck[panel-location]
tests/test_actor_attribution.py::test_factcheck[passive]
tests/test_actor_attribution.py::test_factcheck[plus]
tests/test_actor_attribution.py::test_ground[ambiguous]
tests/test_actor_attribution.py::test_ground[independent-swap]
tests/test_actor_attribution.py::test_ground[minus]
tests/test_actor_attribution.py::test_ground[modal]
tests/test_actor_attribution.py::test_ground[negated]
tests/test_actor_attribution.py::test_ground[passive-other]
tests/test_actor_attribution.py::test_ground[restricted]
tests/test_actor_attribution.py::test_ground[swap]
tests/test_actor_attribution.py::test_selection[ambiguous]
tests/test_actor_attribution.py::test_selection[independent-swap]
tests/test_actor_attribution.py::test_selection[minus]
tests/test_actor_attribution.py::test_selection[modal]
tests/test_actor_attribution.py::test_selection[negated]
tests/test_actor_attribution.py::test_selection[passive-other]
tests/test_actor_attribution.py::test_selection[restricted]
tests/test_actor_attribution.py::test_selection[swap]
```

### tests/test_fund_consumer.py — 1 failure

```
tests/test_fund_consumer.py::test_each_publisher_must_establish_the_whole_fact[both-reflect]
```

### tests/test_fund_cold.py — 3 failures

```
tests/test_fund_cold.py::test_public_contrast
tests/test_fund_cold.py::test_separate_creations
tests/test_fund_cold.py::test_untrusted_history
```

### tests/test_fund_integration.py — 9 failures

```
tests/test_fund_integration.py::test_private_channel[empty]
tests/test_fund_integration.py::test_private_channel[enough]
tests/test_fund_integration.py::test_private_channel[first]
tests/test_fund_integration.py::test_private_channel[fourteen]
tests/test_fund_integration.py::test_private_channel[missing-policy]
tests/test_fund_integration.py::test_private_channel[quota]
tests/test_fund_integration.py::test_private_channel[thin]
tests/test_fund_integration.py::test_quote_scope_at_judge[ok]
tests/test_fund_integration.py::test_two_quotes_same_number_control
```

### tests/test_fund_propositions.py — 18 failures

```
tests/test_fund_propositions.py::test_proposition[agent-ground]
tests/test_fund_propositions.py::test_proposition[argument-ground]
tests/test_fund_propositions.py::test_proposition[exception-ground]
tests/test_fund_propositions.py::test_proposition[match-judge]
tests/test_fund_propositions.py::test_proposition[modal-ground]
tests/test_fund_propositions.py::test_proposition[negation-ground]
tests/test_fund_propositions.py::test_proposition[object-ground]
tests/test_fund_propositions.py::test_proposition[opposite-ground]
tests/test_fund_propositions.py::test_proposition[other-verb-ground]
tests/test_fund_propositions.py::test_proposition[passive-judge]
tests/test_fund_propositions.py::test_proposition[pooled-ground]
tests/test_fund_propositions.py::test_proposition[reordered-judge]
tests/test_fund_propositions.py::test_proposition[roles-ground]
tests/test_fund_propositions.py::test_proposition[second-predicate-ground]
tests/test_fund_propositions.py::test_proposition[synonym-judge]
tests/test_fund_propositions.py::test_proposition[thermal-ground]
tests/test_fund_propositions.py::test_proposition[unrelated-match-judge]
tests/test_fund_propositions.py::test_proposition[unrelated-verb-ground]
```

### tests/test_fund_reopen.py — 1 failure

```
tests/test_fund_reopen.py::test_persisted_claim_must_still_match_each_source[-True]
```

Total: 22 + 1 + 3 + 9 + 18 + 1 = **54**.

## 3. Collection errors

None. 0 `ERROR` lines; collection completed with 356 items and no errors. Tail of the short
test summary (the log's final lines — last entry is a FAILED, no ERROR entries anywhere):

```
FAILED tests/test_fund_integration.py::test_private_channel[quota] - assert (...
FAILED tests/test_fund_integration.py::test_private_channel[missing-policy]
```

## 4. Re-run command

A verifier can paste this to reproduce the baseline above (356 collected / 302 passed /
54 failed / 0 errors / 0 skipped, ~25 s):

```
cd /Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301/constraints-1215-1843/groundfix/repo && python3 -m pytest -q --tb=no -p no:cacheprovider tests/test_actor_attribution.py tests/test_fund_propositions.py tests/test_fund_scope.py tests/test_fund_consumer.py tests/test_fund_reopen.py tests/test_fund_integration.py::test_quote_scope_at_judge tests/test_fund_cold.py tests/test_fund_judge_contract.py tests/test_fund_passages.py tests/test_common_ground.py tests/test_cf_ledger.py tests/test_cf_ledger_consumers.py tests/test_cf_ledger_script.py tests/test_cf_ledger_factcheck.py tests/test_corroborated_production.py tests/test_ground_scope.py tests/test_ground_passage.py tests/test_ground_result.py tests/test_scout_s2.py tests/test_fund_integration.py::test_two_quotes_same_number_control tests/test_fund_integration.py::test_private_channel tests/test_cf_pin_evidence.py tests/test_story_evidence.py
```

To reproduce the *recorded* 310/46 instead, run the same command inside the envrun.sh
environment (source the repo's `scripts/env.sh` and export `VF_ROOT="$PWD" CF_ROOT="$PWD"
TMPDIR="$PWD/.cache" XDG_CACHE_HOME="$PWD/.cache" HYPERFRAMES_CACHE_DIR="$PWD/.cache/hyperframes"
HYPERFRAMES_PYTHON=/Volumes/Auxilary/Hermes/video-factory/.venvs/tts/bin/python
WHISPER_BIN=$(command -v whisper-cli) WHISPER_MODEL=/Volumes/Auxilary/Hermes/video-factory/.cache/whisper/ggml-base.en.bin`
first) — the decisive variable is `HYPERFRAMES_PYTHON` (plus the whisper/TTS cache paths for
the `test_private_channel` family).
