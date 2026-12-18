# DIAGNOSIS — failing `2014.protected` grounding gate (tests/test_actor_attribution.py family)

Tree: `/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301/constraints-1215-1843/groundfix/repo`
(git HEAD `e53489e`, 75 staged files; nothing in `src/` or `tests/` was modified by this diagnosis).
Date: 2026-12-17. Read-only diagnosis; this file is the only artifact written.

Gate ground truth (reproduced twice under the canonical env, byte-identical failure set to
`join/evidence/2014.protected.xml`): **356 tests, 46 failed, 0 errors, 0 skipped**.

---

## 1. Failing test ids by family, with one representative assertion each

All 46 failing ids (exact, from `join/evidence/2014.protected.xml`):

- `tests/test_actor_attribution.py::test_factcheck[dial-location]`, `[finger-near-glass]`, `[location]`, `[panel-location]`, `[passive]`, `[plus]`
- `tests/test_actor_attribution.py::test_ground[ambiguous]`, `[independent-swap]`, `[minus]`, `[modal]`, `[negated]`, `[passive-other]`, `[restricted]`, `[swap]`
- `tests/test_actor_attribution.py::test_selection[ambiguous]`, `[independent-swap]`, `[minus]`, `[modal]`, `[negated]`, `[passive-other]`, `[restricted]`, `[swap]`
- `tests/test_fund_propositions.py::test_proposition[agent-ground]`, `[argument-ground]`, `[exception-ground]`, `[match-judge]`, `[modal-ground]`, `[negation-ground]`, `[object-ground]`, `[opposite-ground]`, `[other-verb-ground]`, `[passive-judge]`, `[pooled-ground]`, `[reordered-judge]`, `[roles-ground]`, `[second-predicate-ground]`, `[synonym-judge]`, `[thermal-ground]`, `[unrelated-match-judge]`, `[unrelated-verb-ground]`
- `tests/test_fund_cold.py::test_public_contrast`, `tests/test_fund_cold.py::test_separate_creations`
- `tests/test_fund_consumer.py::test_each_publisher_must_establish_the_whole_fact[both-reflect]`
- `tests/test_fund_integration.py::test_quote_scope_at_judge[ok]`, `::test_two_quotes_same_number_control`
- `tests/test_fund_reopen.py::test_persisted_claim_must_still_match_each_source[-True]`

Three failure families (29 + 12 + 5 = 46):

**Family A — over-acceptance (29 ids).** `test_ground[8]`, `test_selection[8]`, `test_fund_propositions` 13 `*-ground` ids.
Build returns `viable=True` / claims survive where the test matrix expects rejection.

Representative — `tests/test_actor_attribution.py::test_ground[minus]` (assert at line 120):

```
AssertionError: assert (True, ['Noise cancelling headphones use microphones to measure outside noise',
 'Noise cancelling headphones work best with steady background sounds',
 'The microphone changes the amplifier gain.']) == (False,
 ['Noise cancelling headphones use microphones to measure outside noise',
 'Noise cancelling headphones work best with steady background sounds'])
  At index 0 diff: True != False
```

Captured stdout: `ground The amplifier gain changes the microphone sensitivity. viable True accepted [...3 claims...] rejected []`.
The relation-reversed paraphrase ("The amplifier gain changes the microphone sensitivity." for the claim
"The microphone changes the amplifier gain.") is accepted verbatim; nothing rejects it before selection.

Same family, `test_selection[minus]` (line 195): `assert [('c1', 'How does noise cancelling work in headphones')] == []`;
captured: `selection The amplifier gain changes the microphone sensitivity. c1 ledgers [(True, 3)] offered [('c1', 'How does noise cancelling work in headphones')]`
— the provisional proposal reaches the selector with no independent verdict.

Same family, `tests/test_fund_propositions.py::test_proposition[opposite-ground]` (line 56):
`assert (True, 3) == (False, 2)`; captured: `ground Light activates the motor and closes the valve. (True, 3)`.

**Family B — judge over-rejection (12 ids).** `test_factcheck[6]`, `test_fund_propositions` 5 `*-judge` ids,
`test_quote_scope_at_judge[ok]`. Valid facts are forced to `unsupported` by the judge gate.

Representative — `tests/test_actor_attribution.py::test_factcheck[plus]` (assert at line 143):

```
AssertionError: assert 'unsupported' == 'supported'
```

Captured stdout: `factcheck The microphone alters the amplifier gain in the headset. external ['supported', 'supported'] actual unsupported Individual passages do not establish the complete claim.`

**Family C — missing-review `LedgerError` and downstream (5 ids).**
`test_two_quotes_same_number_control`, `test_fund_consumer[both-reflect]`, `test_fund_reopen[-True]`,
`test_fund_cold::test_public_contrast`, `test_fund_cold::test_separate_creations`.

Representative — `tests/test_fund_integration.py::test_two_quotes_same_number_control` (line 246):

```
contentfactory.ledger.LedgerError: independent publisher review missing or pending
  (raised at src/contentfactory/ledger.py:259, reached via stages/factcheck.py:386 from_research)
```

and `tests/test_fund_reopen.py::test_persisted_claim_must_still_match_each_source[-True]` (line 20):

```
AssertionError: assert ('claim exceeds individual publisher evidence for g1: invalid audit' == '') is True
```

`test_fund_cold` representatives: `test_public_contrast` line 183 `assert not wrong['offered']` →
`assert not ['How does noise cancelling work in headphones']` (JSON `mode: opposite`, code 3,
`error: "StageError: scout: model selected unknown candidate 'c99'"`); `test_separate_creations` line 188
`assert (original['topic'], original['title']) == (TOPIC, TITLE)` → `(None, None)` (JSON code 3,
`error: "independent publisher review pending; draft only"`). Both are code-3 failures with real error
strings, not environment artifacts (verified under the canonical env).

---

## 2. What the tests expect (assert lines quoted)

`tests/test_actor_attribution.py` (PROTECTED, sha256 recorded, 197 lines). Fixture ids:
`MIC`, `RECORDING`, `DIAL`, `PLAYBACK`, `FINGER`, `TITLE='How does noise cancelling work in headphones'`;
`AUDIO = [plus, minus, swap, location, independent-swap, dial-location, panel-location, passive, passive-other, negated, ambiguous, modal, restricted]`;
`CASES = AUDIO + ['finger-near-glass']`. Each case carries a `valid` flag and an expected claim list.

- `test_ground` (assert at line 120): builds the ground decision from the case sentences and asserts
  `(built['viable'], accepted-claims) == (valid, expected-claims)` — i.e. reversed/negative/ambiguous/modal/
  restricted paraphrases must make the claim **rejected** (`viable=False`, claim absent), supported
  paraphrases must keep passing. `built['claims']` are the surviving claims; `built['rejected']` the
  rejected ones.
- `test_factcheck` (assert at line 143): asserts the judge verdict is `'supported'` for the valid cases
  (`plus`, `location`, `dial-location`, `panel-location`, `passive`, `finger-near-glass`) — the external
  sources genuinely establish the fact, so the pipeline verdict must not over-reject.
- `test_selection` (assert at line 195): `assert offered == ([('c1', TITLE)] if valid else [])` — only
  candidates whose claims survived independent review may be offered to the selector; the invalid
  paraphrase cases must offer `[]`.

`tests/test_fund_propositions.py` (lines 52-56): `assert (built['viable'], len(built['claims'])) == (ok, 3 if ok else 2)`
— same over/under-acceptance contract on a second fixture set; 18 ids fail (13 ground, 5 judge).

`tests/test_fund_consumer.py::test_each_publisher_must_establish_the_whole_fact` (lines 66-92):

```python
72|    claims, rejected = common_ground.verify({"claims": [raw]}, deepcopy(GPS))
73|    if not claims:
74|        assert not expected and rejected
75|        return
...
84|        result = factcheck.run(ctx)
85|        accepted = result.metrics["pass"]
...
88|    except StageError:
89|        if expected:
90|            raise
91|        accepted = False
92|    assert accepted is expected, (text, quotes[1])
```

Params: `("can", 0, True)` → both-reflect; `("always", 0, False)` → unsupported-universal;
`("can", 1, False)` → classification-not-reflection. At baseline all three die inside
`factcheck.run` with `LedgerError('independent publisher review missing or pending')` (research.json
carries `evidence_contract=CONTRACT` and **no** `review` key); the two `expected=False` params pass
only through the `except` branch. `[both-reflect]` (expected True) re-raises → baseline failure.
This exact flow matters for the fix design (see §4, Edit 3).

`tests/test_fund_reopen.py` (line 20): `assert (ledger.row_error(row, {'claims': [entry]}) == '') is True`
— a row whose sources fully match its claim must produce no row error.

`tests/test_fund_integration.py`: line 235 `assert ('unsupported' == 'supported')` for
`test_quote_scope_at_judge[ok]` (Family B); line 246 the `LedgerError` above (Family C).
`tests/test_fund_cold.py` lines 180/183/188/212 as quoted in §1.

---

## 3. Where the wrong behaviour lives in the source

**3.1 The selector-facing defect (Family A): `common_ground.verify` accepts on literal checks only.**
`src/contentfactory/common_ground.py`, function `verify` (lines 95-177). The acceptance block (lines 151-159):

```python
151|            if len(quote_words) < MIN_WORDS or len(quote) < MIN_CHARS:
152|                continue
153|            if needle not in normalized_excerpt:
154|                continue
155|            if exact:
156|                from .ledger import literals_bound
157|
158|                if quote not in _field(items[source], 'excerpt') or not literals_bound(claim, quote):
159|                    continue
```

After publisher dedup (160-166), ≥2 distinct publisher families accept the claim (167-176). There is
**no semantic check**: the relation-reversed sentence is verbatim in the excerpt and shares all content
words, so it is accepted. The tree's only semantic predicate, `ledger.passage_supports`
(`src/contentfactory/ledger.py:336-379`), is **never called from the ground/selection path** — grep over
`src/` excluding definitions finds callers only of `reviewed_sentence`/`decision_ok`/`editorial_receipt`
(ledger.py:441/460, factcheck.py:532, scout.py:2014). `passage_supports` escalates to
`propositions.agrees` only under `source_policy.independent()` (ledger.py:370-375).

Measured: `passage_supports` reproduces the test truth-table exactly — 43/43 protected fixture pairs
match the expected valid/invalid column (including all 8 invalid audio paraphrases, the
`increase`/`lower`/`during-flight` consequence variants, and the GPS `can`-weak pairs),
`MISMATCHES: 0`. The predicate is correct; it is simply not wired in.

Path by which the unchecked proposal reaches the selector: `pilot.run` → `scout.discover` →
`scout._ground_ledgers` → `common_ground.build` → `verify` (literal-only) → `render` prints
`Proposals pending independent review:` (common_ground.py:255) → the selection prompt offers the
candidate. `scout._guard_pick` marks `ledger['review'] = 'pending'` (scout.py ~2014) and the provisional
ledger is still selectable. Baseline capture for `test_selection[minus]`: `c1 ledgers [(True, 3)] offered
[('c1', TITLE)]` — no independent verdict ever ran before the offer.

**3.2 "A later hold is not equivalent": the draft/verdict mismatch.**
`pilot._discover` (`src/contentfactory/pilot.py:587-599`) already treats pending review as a draft:
journals `independent publisher review pending; draft only` (596-597), records exclusions history (594),
returns validated research (600). But `pilot.run` (869-873) then demands a full receipt from
`ledger.from_research` before episode creation:

```python
869|            ledger_doc = ledger.from_research(research)      # raises when review missing/pending
871|        except LedgerError as exc:
             raise PilotError(f'pilot: independent review required: {exc}') from exc
```

So the draft can never reach the selector, and the selector that *does* run (when verify over-accepts)
sees proposals with no independent verdict at all. Rejection must happen at acceptance time (in `verify`),
not as a later hold.

**3.3 The judge over-rejection (Family B): `ledger.reviewed_sentence` demands a receipt shape the ground path never produces.**
`factcheck._judge_ledger` (`src/contentfactory/stages/factcheck.py:455-570`; separate-review branch at
~526-533) requires `ledger.reviewed_sentence(ledger_doc, entry, claim['text'], checks)`, else verdict
`unsupported` with reason `Individual passages do not establish the complete claim.` (line 533).
`ledger.reviewed_sentence` (`src/contentfactory/ledger.py:454-466`) requires `doc.get('audit')` (456) and
`doc['urls'].index(item['url'])` (459) plus a full `decision_ok` (ledger.py:188-199): decision target/text/quote
identical to the request, `type(item['source']) is int` equal to the index, `verdict == 'supported'`,
actor and relation each substrings of the quote with `actor != relation`, `literals_bound(text, quote)`,
reason ≥ `story_evidence.MIN_REASON_TOKENS` (3) tokens, publisher match, and a prior audit decision with
identical actor/relation. The protected judge fixtures supply checks with only
`publisher/quote/verdict/reason` → `decision_ok` False → valid facts forced `unsupported` even when both
sources establish them.

**3.4 The missing-review explosion (Family C): `ledger.from_research` gate.**
`src/contentfactory/ledger.py:251-266`:

```python
256|    if 'review' in result or evidence_contract == EVIDENCE_CONTRACT or source_policy.independent():
259|        raise LedgerError('independent publisher review missing or pending')   # unless review is a
                                                                   # Mapping with matching receipt (261-263)
```

The ground path produces `review='pending'` (or no review key) → every consumer dies:
`pilot.run` line 871 → `PilotError('pilot: independent review required: ...')` → CLI exit 3 before episode
creation (`test_separate_creations`: topic/title None); `factcheck._ledger_doc`
(`stages/factcheck.py:384-388`) → `StageError('factcheck: common_ground ledger is invalid: ...')`
(`test_fund_consumer[both-reflect]`, `test_two_quotes_same_number_control`).

**3.5 `ledger.row_error` (Family C, reopen).** `src/contentfactory/ledger.py:407-447`: under independent
mode (440) `reviewed_sentence(..., row.get('audit'))` is called even when the row has no audit
(456 → False) → `claim exceeds individual publisher evidence for g1: invalid audit` (442) for rows that
fully match their sources; lines 443-446 additionally index `row['audit']`/`sentence_binding`
unconditionally.

---

## 4. The smallest principled fix

**Principle.** (i) Per-source substantive review runs **at acceptance time**, in the same mode where the
review predicate escalates to proposition-level agreement — relation-reversed and other negative
paraphrases are rejected inside `verify` before a claim can ever be proposed, so no later hold is needed
or sufficient. (ii) The live-judge gate consumes the decisions the judge actually returned (bound per
source) plus a semantic per-quote support check, not a persisted-receipt shape the ground path never
produces. (iii) A pending independent review yields a **draft** ledger (research recorded, review marked
pending), while a present receipt remains strictly bound. (iv) Supported paraphrases keep passing because
the filter is the measured 43/43 predicate and the receipt path for audited rows is unchanged.
No test edits, no loosening, no special-casing of fixture sentences.

**Edit 1 — `common_ground.verify` (Family A; rejection before any independent verdict).**
Add a function-local import (note the scope trap: `source_policy` is *not* a module global in this file —
`build()` imports it function-locally at line 220; without this the gate below raises `NameError`,
measured: 108/110 failures in an earlier overlay iteration), then gate a per-source semantic check on
`source_policy.independent()`:

```python
def verify(document, evidence, *, normalize=None, registrable=None, exact=False):
    ...
    from . import source_policy

    independent = source_policy.independent()
    ...
        for item in support:
            ...  # existing minimum length / needle / exact-literal checks (lines 151-159) unchanged
            if independent:
                from .ledger import passage_supports

                if not passage_supports(claim, quote):
                    continue
            url = _field(items[source], "url")
            ...  # publisher dedup / accept unchanged
```

Rationale and measured support: in independent mode every support quote must substantively support the
claim before the item counts toward the two-publisher threshold; `minus/swap/negated/ambiguous/modal/
restricted` are rejected at acceptance (claim never becomes eligible; selector never sees it). The gate
uses the same mode switch `passage_supports` itself uses to escalate to `propositions.agrees`
(ledger.py:370-375), keeping filter and predicate strictness in lockstep. Non-independent (legacy) runs
keep baseline lexical behaviour — measured: an *ungated* variant of this edit resolved all 46 baseline
failures but introduced 49 regressions in legacy fixtures (28 `test_common_ground`, 18 `test_scout_s2`,
3 `test_fund_cold`), e.g. `'A finger near the glass changes the local electric field.'` rejected by the
when-restriction rule (ledger.py:346-361) and `'A nearby finger adds extra capacitance...'` by the
3-content-word overlap rule (ledger.py:367-369). Gating on `independent()` removes exactly those.

**Edit 2 — `ledger.from_research` (Family C; draft vs verdict).** Key the gate on review presence /
independent mode; treat `review == 'pending'` (or a missing review key under the contract/independent
disjuncts) as a draft — return the validated result without `audit`/`urls` — while a present receipt keeps
the existing strict binding checks:

```python
    if 'review' in result or evidence_contract == EVIDENCE_CONTRACT or source_policy.independent():
        review = result.get('review')
        if review == 'pending' or review is None:
            return result                      # draft: no audit/urls binding yet
        if not isinstance(review, Mapping):
            raise LedgerError('independent publisher review missing or pending')
        ...  # existing receipt-identity checks (261-266) unchanged
```

This lets `pilot.run`/`factcheck._ledger_doc` proceed on pending-review research (fixes
`test_two_quotes_same_number_control`, `test_fund_consumer[both-reflect]`, the cold tests' exit-3
`PilotError`) without weakening the receipt path for audited rows.

**Edit 3 — judge-side semantic rejection in `factcheck._judge_ledger` (Family B, and the two consumer
regressions).** Two parts:

(a) *Family B:* the separate-review branch must consume the decisions the judge actually returned.
Rewrite `ledger.reviewed_sentence` (ledger.py:454-466) to bind a **list of decisions aligned with the
support items**: require per-item `verdict == 'supported'`, quote identity with the cited excerpt,
publisher identity, and a ≥3-token reason when a decision is present; run `passage_supports(text, quote)`
and `passage_supports(claim, quote)` per item; finish with `literals_bound(text, claim)`. Drop the
`doc['audit']`/`doc['urls'].index` dependency from the live-judge path (those bindings belong to the
persisted-receipt path, which `row_error` still enforces for rows that carry an audit).

(b) *The non-separate path:* when no persisted audit exists (`separate` False), a bare judge response
`dict(verdict='supported', asserts_fact=True, reason=...)` with no per-source `checks` must still be
rejected unless **every support quote semantically supports the claim text**. Concretely: in
`_judge_ledger`, before accepting a verdict that has no bound audit decisions, require
`all(passage_supports(claim_text, quote) for quote in support_quotes)` (mode-appropriate), else verdict
`unsupported`. Measured necessity: with Edits 1+2+(a) applied and (b) missing, the gated full-set run
left exactly 2 failures — `test_fund_consumer[unsupported-universal]` and
`[classification-not-reflection]` — both at `tests/test_fund_consumer.py:92`
(`assert accepted is expected, (text, quotes[1])`): baseline passes these two only because
`from_research` raised `StageError` (contract disjunct) and the test's `except` branch set
`accepted=False`; once `factcheck.run` proceeds, the bare `supported` response is accepted for
"Buildings always reflect GPS signals." (absolute `always` not entailed by the wiki quote) and for
"Buildings can reflect GPS signals." vs the classification quote (wrong relation), flipping
`accepted` to `True`. `passage_supports` rejects both (absolute-words rule ledger.py:344;
content-word overlap ledger.py:367-369) while keeping `("can", 0)` (both-reflect, expected True)
supported. Exact line numbers of the non-separate branch in `_judge_ledger`: unproven (file not re-read
after the stop order); the separate branch is factcheck.py:~526-533 with the reason string at 533.

**Edit 4 — `ledger.row_error` (Family C, reopen).** Guard the receipt-binding block so it applies only
to rows that actually carry an audit; the semantic check still runs under independent mode for all rows:

```python
    audit = row.get('audit')
    if audit is not None:
        ...  # existing reason-identity / review_sha binding checks (443-446)
```

With `audit is None`, `reviewed_sentence` (as rewritten in Edit 3a) performs the semantic check only →
matching rows produce `''` (fixes `test_fund_reopen[-True]`).

**Validation evidence (measured, in-memory overlay via `PYTHONPATH` sitecustomize — no repo edits):**
- Ungated variant of Edit 1 (+ Edits 2-4): all 46 baseline failures resolved; 49 new failures in legacy
  non-independent fixtures → motivated the `independent()` gate.
- Gated + scope-fixed variant (Edit 1 with `from . import source_policy` + Edits 2-4, Edit 3b missing):
  **356 tests, 2 failures** — the two `test_fund_consumer` params above. Everything else green,
  including all 22 `test_actor_attribution`, all 18 `test_fund_propositions`, `test_fund_cold` 3/3
  (incl. `test_untrusted_history`), `test_fund_integration`, `test_fund_reopen`, `test_common_ground`
  (all 30), `test_scout_s2` (all 18).
- Edit 3b is therefore the only remaining gap; its exact code shape is a sketch (unproven).

---

## 5. Files the fix should touch / must not change

**Touch (src only):**
- `src/contentfactory/common_ground.py` — `verify` only (Edit 1).
- `src/contentfactory/ledger.py` — `from_research` (Edit 2), `reviewed_sentence` (Edit 3a), `row_error` (Edit 4).
- `src/contentfactory/stages/factcheck.py` — `_judge_ledger` gate only (Edit 3b).

**Must not change:**
- All of `tests/**` (PROTECTED; `tests/test_actor_attribution.py` sha256 is recorded — no edit, no skip,
  no reclassification).
- `src/contentfactory/propositions.py` (measured correct: 43/43 truth-table).
- `src/contentfactory/story_evidence.py`, `source_policy.py`, `exclusions.py`, `contracts.py`, `cli.py`.
- `src/contentfactory/scout.py` and `pilot.py` — their eligibility/exclusion and draft-journal flow are
  correct once `verify` rejects at acceptance and `from_research` tolerates pending drafts.
- `config/**`, `schema/**`, `docs/**`, `episodes/**`, `fixtures/**`, `scripts/**`.
- `join/**` originals and `join/bundle` (the held join result; never touched).
- Note: this diagnosis left one non-src artefact in the tree, `groundfix/repo/.cache/diag-publishers.txt`
  (probe policy file for `CF_SOURCE_POLICY`; ignorable or removable), plus pytest `.cache` dirs.

---

## 6. Exact re-run commands

Environment: python3 = `/Library/Frameworks/Python.framework/Versions/3.12/bin/python3` (pytest 9.0.2).
Always run through `bin/envrun.sh` with `HOME` pointed at `join/review-home`; bare-environment runs
produce spurious failures (e.g. missing `HYPERFRAMES_CACHE_DIR` → `SynthesisError('private HyperFrames
TTS installation required')` at `src/videofactory/audio/directed.py:404` → CLI exit 2 instead of 3).
Never pipe pytest through `tail`/`grep` for the exit code.

Focused file (reproduce the 46 first):

```
F=/Volumes/Auxilary/Hermes/vf-astra-20261212-2038/fresh-1301
U=$F/constraints-1215-1843
O=$U/join; E=$O/evidence; H=$O/review-home
R=$U/groundfix/repo            # or $O/repo for the join repo copy
FF=/Users/vareshpatel/.hermes/tools/ffmpeg-9.0.1-darwin-arm64/ffmpeg

"$F/bin/envrun.sh" "$R" /usr/bin/env HOME="$H" CONTENTFACTORY_FFMPEG="$FF" LC_ALL=C \
  TMPDIR="$O/scratch" XDG_CACHE_HOME="$O/scratch" \
  python3 -m pytest "$R/tests/test_actor_attribution.py" -q --tb=line
```

Protected 356-test set (verbatim from `join/RUN.txt` line 73, variables expanded; run from `$R`):

```
shasum -a 256 -c "$O/tests.sha256"        # protected test files unchanged
"$F/bin/envrun.sh" "$R" /usr/bin/env HOME="$H" CONTENTFACTORY_FFMPEG="$FF" LC_ALL=C \
  TMPDIR="$O/scratch" XDG_CACHE_HOME="$O/scratch" \
  python3 -m pytest -vv --tb=short --junitxml="$E/2014.protected.xml" \
  tests/test_actor_attribution.py tests/test_fund_propositions.py tests/test_fund_scope.py \
  tests/test_fund_consumer.py tests/test_fund_reopen.py \
  tests/test_fund_integration.py::test_quote_scope_at_judge tests/test_fund_cold.py \
  tests/test_fund_judge_contract.py tests/test_fund_passages.py tests/test_common_ground.py \
  tests/test_cf_ledger.py tests/test_cf_ledger_consumers.py tests/test_cf_ledger_script.py \
  tests/test_cf_ledger_factcheck.py tests/test_corroborated_production.py tests/test_ground_scope.py \
  tests/test_ground_passage.py tests/test_ground_result.py tests/test_scout_s2.py \
  tests/test_fund_integration.py::test_two_quotes_same_number_control \
  tests/test_fund_integration.py::test_private_channel tests/test_cf_pin_evidence.py \
  tests/test_story_evidence.py
```

No extra env vars beyond those shown (`envrun.sh` itself sources `scripts/env.sh` and sets `VF_ROOT`,
`CF_ROOT`, `TMPDIR`, `XDG_CACHE_HOME`, `HYPERFRAMES_CACHE_DIR`, offline flags, and unsets `PYTHONPATH`).
Expected after the fix: 356 passed / 0 failed (minimum: the 46 ids green, no new failures). Baseline
reproduction before the fix: exactly the 46 ids in §1.

Overlay A/B harness recipe (for verifying without committing; used for this diagnosis): put a
`sitecustomize.py` (`import vfpatch`) plus `vfpatch.py` on `PYTHONPATH`; `vfpatch.py` installs an
import-time finder that patches `contentfactory.common_ground` from `inspect.getsource(mod.verify)` so it
patches whatever tree loads the modules (a fixed-path patch breaks `youtube_package.py:403`
`_require(root == hyperframes.REPO_ROOT and os.environ.get('VF_ROOT') == str(root))` → `HOLD: inconsistent
run root`). Caveats measured: (a) use a fresh tmp tree per `test_fund_cold` run — a reused
`publishers.txt.exclusions` excludes the sound lead as duplicate-topic in later modes; (b) a standalone
copy of the tree must include real (non-symlinked) `.cache/hyperframes` (TTS models/voices/synth-v2.py)
and `node_modules/hyperframes/bin/hyperframes.mjs`, else `HOLD: missing or linked private TTS input`
→ exit 2; (c) `youtube_package._safe` (lines 30-36) rejects symlinked config paths.

---

## Evidence status

- Measured: the 46/356 baseline (twice, identical to `join/evidence/2014.protected.xml`); the family
  taxonomy; the representative assertion texts and captured stdout; the `passage_supports` 43/43
  truth-table; the no-production-caller grep; the overlay A/B results (49 regressions ungated → 2
  failures gated+scope-fixed); the `test_fund_consumer.py:66-92` flow explaining the last 2 failures.
- Unproven (one line each):
  - Edit 3b's exact code shape in `_judge_ledger`'s non-separate branch (branch not re-read after the
    stop order; its necessity is measured, its line numbers are not).
  - Whether `passage_supports` in the exact test-fixture quotes (vs the probe's paraphrased quotes)
    yields the same verdicts for the two consumer params — predicted True/False/False by the
    absolute-words and overlap rules; not re-run after the stop order.
