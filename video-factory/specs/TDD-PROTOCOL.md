# TDD PROTOCOL — binding for every worker

Standing rule: unit tests and test-driven development for every development. This file is
referenced by every worker brief. A report without RED evidence is unverified.

## The cycle

1. **RED** — write the failing test first. Run it. Save the exact failure output to
   `reports/tdd/<feature>-red.txt` (command, exit code, the assertion message). No implementation
   may exist in the tree when this is captured for new behavior.
2. **GREEN** — the minimum implementation that passes. Run the **full** suite, not just the new
   test. Save output to `reports/tdd/<feature>-green.txt`.
3. **REFACTOR** — clean up with the suite green; re-run and overwrite `<feature>-green.txt`.

## What counts as a test

- One behavior per test, named for the behavior.
- **Negative cases are mandatory**: unknown/invalid input, empty result, provider failure, missing
  credentials, unsupported parameter, malformed payload, out-of-range value.
- Deterministic: no network, no wall-clock dependence, no sleeps. Fixtures on disk.
- Assertions check the *contract* (status, code, ordering, numeric value, provenance fields), not
  that "something was returned".

## Evidence bar

| Requirement | Evidence |
|---|---|
| test existed before code | `reports/tdd/<feature>-red.txt` with a real failing assertion |
| suite green after | `reports/tdd/<feature>-green.txt` with the full run and counts |
| no regression | total test count never decreases |
| failure modes covered | at least one negative test per public behavior |

## Rejection rules

- Tests written after the implementation → the behavior is unverified; redo it test-first, or state
  plainly that it is unverified. Do not present the tests as proof.
- A test weakened to pass (assertion removed, expected value changed to match buggy output) is a
  failure, not a fix.
- "It works when I run the app" is not evidence. Mocking the thing under test is not a test.

## When the implementation already exists

Do not fabricate a RED artifact. Write a **reversal test**: force the new code path to return empty
(or otherwise disable it), re-run the suite, capture the errors, and put in the artifact header that
this proves the tests bite but does not prove they were written first. Record that admission where
the deliverable tracks its own evidence quality.

## Applies to tooling too

A fixed bug gets a regression test that **fails** on the old behavior. If the fix cannot be shown
failing first, it is not fixed — it is hoped.