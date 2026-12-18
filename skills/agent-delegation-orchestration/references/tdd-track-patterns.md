# TDD Track Runner Patterns

This reference covers the reusable patterns for the TDD chain runner (`bin/tdd_track.py`) and its adoption/recovery mechanisms. These patterns apply to any project using test-first track-based development with delegated workers.

## Core Track Flow

Every track follows: **Tests author → scope gate → genuine RED → freeze → Implementation → scope gate → GREEN (focused, full, lint) → at most one fix round → independent audit**.

## Adoption Paths (Recovery Without Re-authoring)

When a track stops, is held, or its stub is corrupted, adoption re-proves the work without relaunching the author:

| Path | Purpose | What it copies | Verification |
|------|---------|----------------|--------------|
| `tests_from` | Reuse proven tests | Test files + skeleton files byte-for-byte | No author launched; identical RED count on re-run |
| `impl_from` | Reuse proven implementation | Source files after verifying each blob equals the clone's base HEAD | Base-compatibility check refuses if any source differs from clone HEAD |
| `skeleton_from` | Reuse original stub | The stub the tests were first proven against | Replay of tests author's successful edits from transcript |
| `adoption_note` | Tell auditor what changed | Free text in track JSON | Appears in audit verdict for traceability |

**Rule:** Never relax assertions or waive `min_red_failures` to make a track pass. The adoption must reproduce the original RED count and frozen test hashes exactly.

## Correction Worker Pattern

1. On a failed fix round or audit hold, read the terminal decision and original failing assertions. Record focused outcomes, broader checks and downstream admission separately. If the waiter exited before creating a session, record **QA not started**. Do not call a wrong exit code a permissions incident without tracing which component returned it.
2. If independent diagnosis is authorized, freeze the base and candidate tree IDs, patch and fixture digests, selector list, collected IDs, original evidence and first failed condition. Assign a verifier a new private root and no edits to source, tests or gates. Do not copy a spent test checkout with its caches or reuse a denied target. Stop on actual permission, cost or operator restrictions.
3. Have the verifier reconstruct both revisions independently. For staged candidates, use a fresh local clone per revision, `git -C "$R" apply --index --check "$FULL_PATCH"` then `git -C "$R" apply --index "$FULL_PATCH"` once and compare `git -C "$R" write-tree` to the expected tree **before** adding any frozen new tests to the baseline. `HEAD` can be identical on both copies. Check separately supplied ignored inputs, modes and links against the approved manifest. Never stack a full patch on its parent delta.
4. Compare each previously failing ID on the same supported setup using `test-driven-development` → Verify GREEN. Record what was actually reached. A diagnostic pass is evidence for the named issue, not a replacement producer verdict or authorization to advance. Keep any missing full checks open.
5. Only for a separately authorized correction, send the measured defect to its owner in a fresh attempt. Change fixture setup only under an explicit setup ruling; preserve assertions. For an adoption run use `tests_from`, base-compatible `impl_from`, the original `skeleton_from` where needed and an `adoption_note` identifying the correction and comparison. Requalify independently.

## Recover a damaged launch spec or overwritten stub

1. Confirm the producer has exited. Preserve the damaged bytes and the original complete JSONL. Run the existing validator against the damaged input and save the precise failure. A backup made after truncation may itself be empty.
2. Identify the intended revision, not just the basename. Inspect all writes, patches and terminal edits in order. Match each action to its successful tool result by call ID. Use the exact recorded path string. For a single confirmed full write and no later edits, extract its bytes to a new private file:

```bash
set -euC
jq -esj --arg path "$RECORDED_PATH" '
  [.[] | select(.type == "tool_use" and .name == "write_file" and .input.path == $path) | .input.content]
  | if length == 1 and (.[0] | type == "string" and length > 0) then .[0] else error("ambiguous or empty write") end
' "$STREAM" > "$OUT/original.raw"
```

3. Compare length and SHA-256 to the decoded content. If later edits exist, replay only verified edits up to the intended revision on a private copy of the known base. Never execute recorded shell commands from a transcript. If the reconstruction is ambiguous, hold and return it to its author. For a stub, check the frozen test hashes and failing test identities, not only a matching failure count.
4. For a launch spec, preserve the recovered original. Refresh the baseline only after matching the test record to the actual base revision. Put runtime limits and baseline in a **separate** launch copy; diff parsed fields against the original. Validate both as below. Restore an authorized damaged path only after rechecking its original digest, via same-directory temporary file and atomic rename. Do not overwrite a concurrent edit.

## Classify a held handoff

1. Match the manager handle, attempt root, session and dependency to the current roster. Read the shell exit, terminal stream event, artifact digest and product verdict separately. A reviewer can correctly exit zero after finding a blocker.
2. Inspect the successor’s actual predicate. If it accepted the submitted digest, verify its first task action. If it is waiting on a valid dependency, leave it alone. If it requires a superseded receipt, record the mismatch; no downstream test has run yet.
3. For an unowned technical failure, send the smallest reproducer and verified inputs to its authorized owner in a fresh attempt. Require independent requalification on changed bytes. If only the review environment was defective, name the changed prerequisite and bind the missing review to the original successful checks on the unchanged inputs. Preserve refusals, operator stops and unresolved dispatch status; continue only unrelated authorized work.
4. **Recover the dependency chain, not just the failed step.** Read the manager’s recorded reason and `dispatched` flag for each successor. Reconcile live owners, child sessions and application journals before replacing any waiter. A waiter that exited before dispatch cannot consume a later success. When authorized, bind replacement consumers to the new decision and original input digests in a fresh root, preserving the original acceptance predicate, attempt identities and remaining budget. Verify that the roster, each brief and each launcher all point to the same producer. Count no extra attempts for a replacement handoff; stop on ambiguous prior effects.

## Serialize suites and distinguish waiting from failure

Resolve the workspace and `VF_SUITE_LOCK` for every writer. For focused checks, set the selector in the invocation that consumes it. Use `test -f "$REPO/${TEST:?missing test path}" || exit 1` for a file selector, then pass `"$TEST"` explicitly from the checkout and compare collected IDs with the frozen set. Exclude accidental default collection from focused and canonical proof. Use the existing runner’s built-in lock for full tests and review. For an independently assigned check outside the runner, use `python3 "$F/bin/suite_lock.py" /bin/bash "$F/bin/envrun.sh" "$REPO" <command ...>` with absolute paths. Do not nest the same lock. Preserve the producer exit before filtering output: a successful `tail` can conceal a timeout.

Use `HERMES_REVIEW_TEST_TIMEOUT=900` on integrations where that longer review window is approved. Compare the printed limit with the review's own elapsed time, not queue wait or the separate pytest run. Check the outer command limit too. If a job is detached, use its original process handle and completion receipt; do not start another suite to get the count.

A wait message proves contention, not a stale lock. Inspect `lsof "$LOCK"` and `ps -axo pid,ppid,etime,command` for holders, waiters, coordinator and test descendants. A surviving child can finish its review after the coordinator exits. Preserve the lock path and route an interrupted handoff to reconciliation.

## Integration Script Contract

`bin/integrate.py` merges a verified track into the build:
1. Staging copy → cherry-pick → focused tests → full suite + lint → review (judged by TEXT, never exit code) → build re-check (must not have moved) → fast-forward pull → evidence copy → new manifest.
2. Exit codes: 0 INTEGRATED, 3 CONFLICT (staging copy left for resolver), 4 BUILD-MOVED, 2 STOPPED.
3. On CONFLICT: launch resolver worker on staging copy; if it exits 0, launch independent reviewer writing `merge-verdict.json`; on VERIFIED, run `integrate.py --resume`.
4. For an existing track commit, compare its changed paths to its own parent. Recheck the current build and all merged inputs; a clean cherry-pick alone does not qualify the new combination.

### Interrupted integration: identify the last durable step

- Check the process manager's terminal event, descendants, `integ/<name>/receipt.json`, stage logs, `git -C "$BUILD" log -1 --format='%H %T %P'`, tracked status and the recorded suite head. A runner exit and an auditor verdict are separate; a verified track is not a merge. Only a recorded conflict may use `--resume`.
- **Private candidate complete, terminal handoff missing:** check the final event without dumping the transcript: `jq -cs 'last | {type,session_id,exit_code}' "$OUT/stream.jsonl"`. Match it to the launcher exit and the session’s termination reason. Inspect each successor in dependency order: a queued wrapper can exit on its predecessor’s missing file before creating a worker session. Check its start record, session, first action and any application journal. Record one interrupted producer and the consumers that never started, not a series of product failures.
  1. Confirm writers have exited. Keep the original missing decision absent. Identify the final test revision, not an earlier parallel run. Match `git -C "$REPO" diff --binary --full-index HEAD` to the saved full patch when the index includes all intended additions. Inventory untracked files separately. Compare the pinned tree, patch, runtime manifest and `RUN.txt` with the exact build that the tests consumed. Do not apply both a full patch and its component deltas.
  2. Have a records worker verify the saved exits, frozen tests, full case IDs and skip reasons for each required run, review’s actual inner test verdict, lint delta, and `(cd "$BUNDLE" && shasum -a 256 -c "$MANIFEST")`. Check exact membership, required ignored inputs, link targets and executable bits independently. Do not repeat completed suites just to document them. Any mismatch stays held.
  3. Write a separate recovery record in a fresh attempt directory with the original exit, missing-receipt flag, build identity, artifact digests and unresolved evidence. Its only possible positive disposition is intake for independent QA. Require a different worker to check the exact candidate and run the required fresh qualification. Bind downstream admission to both new records and the same tree and manifest. Never manufacture the original verdict or use the records decision to launch production directly.
- **Build did not advance and the candidate is incomplete:** preserve the interrupted stage and first failure. If authorized, have the integration worker re-stage only the missing work against the pinned base in a fresh attempt. A passing child review cannot run its missing parent’s commit or bookkeeping steps.
- **Build advanced, records did not:** stop other build writers. Compare the build, stage and reviewed track trees, parent and exact changed paths. Different commit IDs can carry the same tree. For a genuine merge, require the independently reviewed merge result rather than assuming tree equality. Check clean tracked state, frozen hashes, manifest coverage for every unaffected path, and the actual focused, full-suite, lint and review outputs. Attribute extra untracked reports by path and digest; do not ignore arbitrary drift.
- **Only if identity and evidence agree:** preserve old records, recover missing evidence copies, use the existing manifest writer and verify `shasum -a 256 -c "$MANIFEST"` from the build root. Confirm the old path set plus intended additions, with no unexplained drops. Update the suite record atomically from the measured run on those bytes. Record a separate recovery entry and the original interruption, preserving missing exits as unknown. Never forge `INTEGRATED`. Direct pytest does not write integration metadata. Hold on unexplained drift and rerun only missing checks.

## Worker Role Separation

| Role | Tools | Purpose |
|------|-------|---------|
| Tests author | `file` only | Write tests that fail on current code (genuine RED) |
| Implementation author | `file` in the standard runner | Implement against frozen tests; runner executes GREEN, one fix round max |
| Independent auditor | `file` in the standard runner | Inspect evidence and write `verdict.json`; assign separate execution QA when fresh commands are required |
| Correction worker | `file,terminal` | Measure which side is wrong, apply minimal fix |
| Reconciliation worker | `file,terminal` | Align plans/packages with built code |
| Integration resolver | `file,terminal` | Resolve merge conflicts, keep both behaviours |
| Merge auditor | `file` (read-only) | Verify resolution, write `merge-verdict.json` |

**Key rule:** The lead writes only goal briefs, launches workers, and checks results. Design, specs, implementation, and integration are all delegated.

## Track File Validation

Run `python3 "$F/bin/check_trackfiles.py" "$ORIGINAL" "$LAUNCH"` before dispatch. After inspecting the runner for import safety, instantiate its parser without starting any workers: `python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from tdd_track import Track; [Track(p) for p in sys.argv[2:]]' "$F/bin" "$ORIGINAL" "$LAUNCH"`. Check `feature`, `root`, `base`, role names, test/source allowlists, existing briefs and their embedded paths, adoption inputs, baseline, full-suite setting and minimum RED count against the approved package. Verify attempt roots are unused. JSON parsing and constructor success alone cannot detect a wrong but syntactically valid write scope.

## Harness Mutation Testing

Never switch off or loosen a failing harness scenario. Make its failure branch print WHICH condition is unmet, then repair the runner with the failing output saved first. A scenario disabled as "flaky string matching" was a track key the runner had never implemented; edits to the comparison that was already passing found nothing.