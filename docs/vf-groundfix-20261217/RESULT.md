# Grounding gate — fix result (2026-12-17)

Tree: `groundfix/repo` (copy of `join/repo`, the held VF-UNSHACKLE candidate tree 3eca2cd6…)
Commit: **01cbb1e** on top of `e53489e` — 3 files, +39/−13.

## Before / after (protected 356-test set, bin/envrun.sh, HOME=join/review-home)

| | passed | failed |
|---|---|---|
| baseline (join/evidence/2014.protected.xml, 2026-12-15) | 310 | 46 |
| after fix (this tree) | **356** | **0** |

Focused `tests/test_actor_attribution.py`: 41 passed. `tests.sha256` check: all OK (tests untouched).

## Files changed

- `src/contentfactory/common_ground.py` — `verify`: per-source `passage_supports(claim, quote)`
  filter, gated on `source_policy.independent()` (function-local import). A reversed/negative
  paraphrase is rejected at acceptance, before any independent verdict — the selector never sees it.
- `src/contentfactory/ledger.py` — `from_research`: pending/missing review returns a draft instead of
  raising `LedgerError`; `reviewed_sentence`: binds the judge decisions actually returned (verdict,
  quote identity, publisher, ≥3-token reason) plus per-quote `passage_supports` for text and claim,
  finishing with `literals_bound`; `row_error`: receipt binding guarded on `audit is not None`.
- `src/contentfactory/stages/factcheck.py` — `_judge_ledger`: separate path requires checks to be a
  list; non-separate path requires every support quote to semantically support the claim text.

## Evidence

- `groundfix/DIAGNOSIS.md` — the measured diagnosis (families A/B/C, 43/43 predicate truth-table,
  overlay A/B: ungated → 49 legacy regressions, gated → 2 failures → Edit 3b).
- `groundfix/BASELINE.md` — 302/54 bare (8 env failures, HYPERFRAMES_PYTHON) = 310/46 under envrun.
- `groundfix/2014.protected.fixed.xml` — junit of the 356/0 run (timestamp 2026-12-17T01:09:18).
- `join/evidence/2014.protected.xml` — restored to the 2026-12-15 baseline (46 failures) from
  `join/scratch/2014.protected.baseline.xml` after an implementer run overwrote it; failure names
  match `join/evidence/2014.failed` (46/46).

## Re-run

```
F=/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301; U=$F/constraints-1215-1843
O=$U/join; H=$O/review-home; R=$U/groundfix/repo
FF=/Users/vareshpatel/.hermes/tools/ffmpeg-9.0.1-darwin-arm64/ffmpeg
cd $R && "$F/bin/envrun.sh" "$R" /usr/bin/env HOME="$H" CONTENTFACTORY_FFMPEG="$FF" LC_ALL=C \
  python3 -m pytest -q --tb=short <the 24 protected targets from join/RUN.txt:73>
```

Caveat carried from the implementer: with `TMPDIR=$O/scratch` (DIAGNOSIS §6's literal override) the
set is 349/7 — the 7 `test_private_channel[*]` fail on `youtube_package` `_safe` path geometry,
independent of these edits; the recorded baseline also required the default TMPDIR.
