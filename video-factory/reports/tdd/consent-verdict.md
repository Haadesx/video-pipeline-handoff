# YouTube PRIVATE adapter — consent corrective pass verdict

Runtime banner: deepseek-v4.1-flash via custom provider (OpenCode Go), Hermes CLI, macOS.
Repository: /Volumes/Auxilary/Hermes/video-factory, shared working tree, base commit caa51b3.
No git writes, no config/profile/cron changes, no credentials read, no OAuth, no network from
tests, no upload, no publishing policy enabled. `publish.upload` stub untouched.
Review runtime files changed outside this scope while it ran (other workers were editing
`tests/test_cf_scout.py`, `src/contentfactory/pilot.py` and `tests/test_cf_pilot_integration.py`
during the measured runs); those edits are not mine and were not modified.

## Verdict

PASS for this bounded corrective pass. All changes fail closed. Remaining failures in the
shared tree belong to two concurrent worker files and are reported below as observed.

## Failure reproduced first (RED)

The parent failure was reproduced on the pre-fix code with the exact scenario: a stored
resumable session plus an approval decision changed to `revision_requested`, where preflight
refuses but `upload()` resumed the stored session, sent 17 further video bytes (state
`bytes_sent=10` of a 27-byte video) to the mock transport, and returned `VERIFIED`.

Command: `env -u PYTHONPATH python3 reports/tdd/consent-probe.py` (pre-fix)
Result: `preflight: refused PolicyError: APPROVAL_REQUIRED` / `upload: returned VERIFIED` /
`transport_requests: 5` / `video_byte_puts: [17]` / `receipt_exists: True`.

Same probe after the fix: `upload: refused PolicyError: APPROVAL_REQUIRED` /
`transport_requests: 0` / `video_byte_puts: []` / `receipt_exists: False`.

Behavioral RED before any implementation (new tests only; no import/collection errors):

- Command: `env -u PYTHONPATH python3 -m pytest tests/test_cf_youtube_private.py -o addopts='' -q`
- Result: 29 failed, 41 passed, exit 1. Failures are behavioral assertion failures
  (`DID NOT RAISE`, wrong return path, unexpected requests, leaked token).
- Artifact: `reports/tdd/consent-red.txt` (command, raw output, exit codes, probe output).

Pre-existing unsafe fixture corrected: the two resume tests shipped `metadata_sha256: "d"*64`
instead of the real release digest. They now use `stored_state(digest)` with the genuine
digest produced by `add_release` (still a passing success path), and digest mismatch is proven
separately by `test_upload_refuses_a_stored_session_with_a_stale_metadata_digest`. No other
expectation was weakened.

## Behavior added (all refusals fail closed, no request before the refusal point)

- Resume and read-back-only reconciliation now run every current gate under the lock before
  any credential value or network call: policy switches, `publish.plan` approval/hash,
  platform (`youtube` must be listed), credential role names, QA pass with `video_sha256`,
  fact check supported with citations, and release confirmation.
- Existing `youtube/state.json` or `youtube/receipt.json` that is null, empty, partial,
  malformed, or of an unrecognized shape is refused (`STATE_UNREADABLE` /
  `RECEIPT_UNREADABLE`). A retry never silently starts a new session on an ambiguous retry.
- Verified receipts are accepted only with a complete shape: `status=verified`, valid video
  id, nonempty channel id, `privacy_status=private`, and a 64-hex `video_sha256`.
- Stored session state is bound to the current release before credentials and again before
  every video byte PUT: exact `video_sha256`, `metadata_sha256`, `privacy=private`, channel
  id, title, and size. Any mismatch refuses with `APPROVAL_STALE` / `CHANNEL_MISMATCH` /
  `UPLOAD_STATE_INVALID`.
- Rechecks run before session initiation (approval changing during the token exchange stops
  the run with no session) and before each byte PUT (approval changing during resume
  reconciliation stops the run with no byte sent; state becomes `ambiguous` for review).
- Session URIs are accepted only when HTTPS, `googleapis.com` host, path
  `/upload/youtube/v3/videos`, no userinfo, no fragment, and port 443 or default.
- Committed ranges must match `bytes=0-<end>` exactly; malformed, non-contiguous, non-zero
  start, exceeding the file, or regressing below the recorded offset are refused. A 308 with
  no range while the state records committed bytes is refused as a regression.
- Transport error text is scrubbed of the environment credentials, the access token, the
  full session URI, and its `upload_id`.
- Fresh sessions now record `privacy: private` in `youtube/state.json`.

## Verification

Targeted GREEN:

- Command: `env -u PYTHONPATH python3 -m pytest tests/test_cf_youtube_private.py -o addopts='' -q`
- Result: 70 passed, exit 0 (`reports/tdd/consent-green.txt`, which also holds the post-fix
  probe output and `ruff check` on both owned code files: `All checks passed!`, exit 0).

Review:

- Command: `~/.hermes/hermes_protocol.sh review`
- Result: verdict `fail`; its `pytest -x -q` run stopped on
  `tests/test_cf_pilot_integration.py::test_load_research_accepts_a_provenance_envelope`
  (`PilotError: pilot: research field 'topic' must be a non-empty string`) in another
  worker's untracked `src/contentfactory/pilot.py`. Not in owned files; not modified.
  Artifact: `reports/tdd/consent-review.txt`.

Bare `make test`:

- Result: exit 2, gates failed on the known pre-existing gate `FAIL profile: plugins empty`.
  The gate was not changed or bypassed. Artifact: `reports/tdd/consent-make-test.txt`.

Full suite against the actual shared tree:

- Command: `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q`
- Result: 78 failed, 810 passed in 62.17s, exit 1. All 78 failures are in concurrent worker
  files: 43 in `tests/test_cf_scout.py`, 35 in `tests/test_cf_pilot_integration.py` (both
  untracked, modified during the run at 15:38–15:40 by other workers; their error text is
  about scout evidence sources and pilot research fields, and neither file imports
  `contentfactory.youtube`). Zero failures in the owned test file. Observed, not hidden.
  Artifact: `reports/tdd/consent-full-suite.txt`.
- Re-run minutes later while those workers kept editing (direct, exit status is pytest's):
  `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` → 16 failed, 872 passed,
  exit 1; failures split `tests/test_cf_pilot.py` 12, `tests/test_cf_pilot_stages.py` 2,
  `tests/test_cf_scout.py` 2, zero youtube. The same tree produced 78 → 29 → 16 failures
  across three runs purely from concurrent worker edits, so the full-suite count is a moving
  target owned by those workers. Artifact: `reports/tdd/consent-full-suite-latest.txt`.

## Changed files (exact)

- `src/contentfactory/youtube.py` (modified in place, untracked in this shared tree)
- `tests/test_cf_youtube_private.py` (modified in place, untracked)
- `docs/YOUTUBE-PRIVATE.md` (updated to describe the strict gates, rechecks, state binding,
  URL/range rules, and operator behavior; still no publishing authorization)
- `reports/tdd/consent-red.txt`, `reports/tdd/consent-green.txt`,
  `reports/tdd/consent-review.txt`, `reports/tdd/consent-make-test.txt`,
  `reports/tdd/consent-full-suite.txt`, `reports/tdd/consent-probe.py`,
  `reports/tdd/consent-verdict.md`

## Invocation

Preflight (no network, no state):
`env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/<slug> --preflight`
Upload (only after every gate passes; not run here, no credentials, no live access):
`env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/<slug>`

## Remaining blockers / known gaps

- The CLI upload path with the real `_urlopen` transport is still not exercised end to end;
  only local preflight, refusal, and mock-transport paths ran. The first real upload remains
  operator-supervised with confirmation against YouTube Studio.
- `make test` remains red on the pre-existing `plugins empty` gate and the full suite on the
  two concurrent worker files listed above; neither is a defect of this module and neither
  was touched.
- A stored session that YouTube reports as complete without a video id still requires manual
  YouTube Studio review (`UPLOAD_COMPLETE_UNCONFIRMED`), by design.

## Artifact read-back (2026-12-12T20:41:13Z)
```
-rw-r--r--@ 1 vareshpatel  staff   12190 Dec 12 15:40 docs/YOUTUBE-PRIVATE.md
-rw-r--r--@ 1 vareshpatel  staff  190851 Dec 12 15:40 reports/tdd/consent-full-suite.txt
-rw-r--r--@ 1 vareshpatel  staff     677 Dec 12 15:37 reports/tdd/consent-green.txt
-rw-r--r--@ 1 vareshpatel  staff    4149 Dec 12 15:39 reports/tdd/consent-make-test.txt
-rw-r--r--@ 1 vareshpatel  staff    1544 Dec 12 15:36 reports/tdd/consent-probe.py
-rw-r--r--@ 1 vareshpatel  staff   54502 Dec 12 15:36 reports/tdd/consent-red.txt
-rw-r--r--@ 1 vareshpatel  staff    4491 Dec 12 15:38 reports/tdd/consent-review.txt
-rw-r--r--@ 1 vareshpatel  staff    7685 Dec 12 15:41 reports/tdd/consent-verdict.md
-rw-r--r--@ 1 vareshpatel  staff   41536 Dec 12 15:37 src/contentfactory/youtube.py
-rw-r--r--@ 1 vareshpatel  staff   56529 Dec 12 15:36 tests/test_cf_youtube_private.py
    1115 src/contentfactory/youtube.py
    1497 tests/test_cf_youtube_private.py
     243 docs/YOUTUBE-PRIVATE.md
    2855 total
$ env -u PYTHONPATH python3 -m pytest tests/test_cf_youtube_private.py -o addopts='' -q
......................................................................   [100%]
70 passed in 0.26s
EXIT=0
```
