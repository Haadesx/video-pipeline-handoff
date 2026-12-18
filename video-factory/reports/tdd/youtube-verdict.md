# YouTube PRIVATE adapter — TDD verdict

Runtime banner: deepseek-v4.1-flash via custom provider, Hermes CLI, macOS.
Repository: /Volumes/Auxilary/Hermes/video-factory at base commit 0fad56c.
No commits, staging, config edits, live-setting changes, OAuth linking, or uploads were made.

## Verdict

PASS for the bounded pilot, with the known gaps listed below.

Delivered only in the owned paths:

- `src/contentfactory/youtube.py` — standalone adapter and `python -m` CLI.
- `tests/test_cf_youtube_private.py` — 40 tests, isolated mock transport only.
- `docs/YOUTUBE-PRIVATE.md` — operator documentation, exact commands, refusals, state rules.
- `reports/tdd/youtube-*.txt` — baseline, RED, GREEN, review, make-test, final-suite evidence.
- `reports/tdd/youtube-verdict.md` — this file.

`publish.upload` is unchanged and still raises `NotImplementedError`. The publish stage does
not import or dispatch this adapter. No other source, config, profile, cron, or GUI state was
touched.

## Behavior implemented

- Separate command: `env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube <episode-dir>`.
- Local preflight (`--preflight`) opens no socket, writes no state, and prints the exact
  metadata plus `metadata_sha256` a human must bind in `youtube/release.json`.
- Refusal order: verified receipt → `ALREADY_UPLOADED`; factory `publish.enabled`; channel
  `publish.enabled`; factory `require_approval`; channel `require_approval`; existing
  `publish.plan` gates (approval hash, declared credentials, stale video); credential role
  names; QA `overall == "pass"` with matching `video_sha256`; fact-check all-supported with
  nonempty citations; release confirmation bound to video hash, metadata digest, exact title,
  intended channel, privacy, and a confirmation time at or after approval.
- Upload path: OAuth refresh-token exchange from environment variables only; `channels.list`
  identity check requiring exactly one authenticated channel equal to the intended channel
  before any session or byte; resumable session initiation with
  `notifySubscribers=false`; HTTPS/`googleapis.com` session-host validation; redirects
  disabled in the HTTP opener; bytes transferred with `Content-Range`; `videos.list`
  read-back requiring the exact video id, intended channel, and `private` status; permanent
  receipt.
- Interruption safety: `O_EXCL` per-episode lock; state file written before transfer;
  network failure marks `ambiguous`; rerun resumes the recorded session by querying the
  committed range and never starts a second session; lost session, complete-without-id,
  malformed response, and read-back mismatch refuse rather than duplicate; read-back-only
  recovery for `unverified` state.
- Secrets: only environment values are read; tokens, client secrets, refresh tokens, session
  URIs, and `upload_id` values are scrubbed from errors and never logged; receipt/state carry
  no credentials.
- Private only: metadata status is exactly `{"privacyStatus": "private"}`; no `publishAt`;
  initiation always sends `notifySubscribers=false`.

## Evidence

Baseline, measured before any edit (historical; concurrent workers later changed the tree):

- Command: `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q`
- Result: 2 failed, 616 passed, 618 collected, 26.41s, exit 1.
- Failures: `test_cf_verify.py::test_tiny_video_fails_the_gates_but_still_reports_everything`
  and `test_cf_verify.py::test_spec_video_passes_every_executed_check` (FFmpeg).
- Artifact: `reports/tdd/youtube-baseline.txt`.

RED, tests present before any behavior existed (stub returned None):

- Command: `env -u PYTHONPATH python3 -m pytest tests/test_cf_youtube_private.py -o addopts='' -q`
- Result: 37 failed, 2 passed, 39 tests, 0.65s, exit 1.
- Failure kind: behavioral only — 28 `DID NOT RAISE <PolicyError>` plus assertion/TypeError
  failures. Zero import/collection errors; zero `NotImplementedError`.
- The two passing tests are pre-existing invariants, not new behavior: the publish stage does
  not dispatch YouTube, and `publish.upload` remains unimplemented.
- Artifact: `reports/tdd/youtube-red.txt` (includes `ls -l` of test and stub, raw output, exit).

Targeted GREEN:

- Command: `env -u PYTHONPATH python3 -m pytest tests/test_cf_youtube_private.py -o addopts='' -q`
- Result: 40 passed, 0.29s, exit 0.
- Artifact: `reports/tdd/youtube-targeted-green.txt` (39-test run) and the final 40-test run
  recorded in this verdict. One extra adversarial test
  (`test_upload_refuses_when_all_bytes_are_committed_without_a_video_id`) was added during
  review after GREEN; it is a regression guard for existing behavior, not TDD-first evidence.
- Two test assertions were corrected during GREEN because the read-back URL also contains
  `part=snippet`; the corrected check identifies an initiation by a resumable URL without
  `upload_id`. The assertions were tightened, not weakened.

Full suite:

- First GREEN run: `env -u PYTHONPATH python3 -m pytest tests -o addopts='' -q` → 773 passed,
  35.72s, exit 0. Artifact: `reports/tdd/youtube-green.txt`.
- Final direct run after review changes: 778 passed, 0 failed, 59.31s, exit 0.
  Artifact: `reports/tdd/youtube-final-suite.txt` (775-pass run); the 778-pass count is the
  latest direct run and moves with concurrent worker additions.

Review:

- Command: `~/.hermes/hermes_protocol.sh review`
- Result: verdict `pass`; its pytest run passed (94.6s); lint false from 5 pre-existing Ruff
  findings in `hindsight.py` and `renderers/ffmpeg.py`, none in the owned files.
- Owned-file lint: `env -u PYTHONPATH python3 -m ruff check src/contentfactory/youtube.py
  tests/test_cf_youtube_private.py` → `All checks passed!`, exit 0.
- Artifact: `reports/tdd/youtube-review.txt`.

Bare `make test`:

- Direct run: exit 2; the suite was not reached. `verification/verify_gates.py` failed one
  pre-existing gate: `FAIL profile: plugins empty`. This is the unrelated failure named in the
  brief. Nothing was weakened or changed to bypass it.
- Artifact: `reports/tdd/youtube-make-test.txt`.

Measured CLI refusal:

```text
$ env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/anycast-dns --preflight
refused: SKIPPED_BY_POLICY: factory publish.enabled is not true
$ echo $?
2
```

Concurrent-tree note: other workers added `test_cf_pilot*.py`, `test_cf_scout.py`,
`test_cf_portrait_qa.py`, `test_cf_visual_direction.py` and modified shared source while this
pilot ran. One intermediate full run failed
`tests/test_cf_scout.py::test_generic_word_pages_are_not_evidence`; a later run passed after
that worker's change landed. Those files and the unrelated config edit were not touched here.
Counts above are the measurements at their recorded times, not a frozen baseline.

## Exact tests run (40)

test_preflight_refuses_when_factory_publish_disabled
test_preflight_refuses_when_channel_publish_disabled
test_preflight_refuses_when_channel_approval_switch_is_off
test_preflight_refuses_when_factory_approval_switch_is_off
test_preflight_refuses_without_human_approval
test_preflight_refuses_when_video_changed_after_approval
test_preflight_requires_credentials_in_the_environment
test_preflight_rejects_inline_secret_values_as_credentials
test_preflight_requires_three_named_credential_env_vars
test_preflight_refuses_without_a_qa_report
test_preflight_refuses_qa_pass_with_skips
test_preflight_refuses_qa_hash_mismatch
test_preflight_refuses_unsupported_fact_check
test_preflight_refuses_claim_without_citations
test_preflight_refuses_missing_fact_check
test_preflight_requires_release_confirmation
test_preflight_refuses_unreleased_confirmation
test_preflight_refuses_stale_release_video_hash
test_preflight_refuses_release_metadata_mismatch
test_preflight_refuses_release_for_another_channel
test_preflight_refuses_release_older_than_approval
test_preflight_ready_binds_private_metadata_and_digest
test_preflight_makes_no_network_request
test_upload_is_idempotent_when_a_verified_receipt_exists
test_upload_refuses_when_the_episode_lock_exists
test_upload_verifies_channel_then_uploads_private_and_reads_back
test_upload_never_sends_bytes_to_an_untrusted_session_host
test_upload_refuses_a_different_authenticated_channel_before_bytes
test_upload_marks_network_failure_ambiguous_and_never_blindly_retries
test_upload_resumes_the_recorded_session_without_a_second_initiate
test_upload_refuses_when_all_bytes_are_committed_without_a_video_id
test_upload_readback_mismatch_is_unverified_and_never_reuploads
test_upload_rejects_a_malformed_video_id
test_upload_token_failure_is_a_safe_error
test_upload_never_logs_credentials_or_the_session_uri
test_second_upload_after_success_is_idempotent
test_publish_stage_does_not_dispatch_youtube
test_publish_upload_stub_is_still_unimplemented
test_cli_preflight_prints_ready_plan_without_uploading
test_cli_refusal_is_exit_two_with_the_exact_reason

No test performs a real outbound request, reads a real credential, or uploads anything.

## File read-back

```text
-rw-r--r--@ 1 vareshpatel  staff  35631 Dec 12 14:41 src/contentfactory/youtube.py
-rw-r--r--@ 1 vareshpatel  staff  33777 Dec 12 14:41 tests/test_cf_youtube_private.py
-rw-r--r--@ 1 vareshpatel  staff  10034 Dec 12 14:48 docs/YOUTUBE-PRIVATE.md
     951 src/contentfactory/youtube.py
     913 tests/test_cf_youtube_private.py
     216 docs/YOUTUBE-PRIVATE.md
9b4d85f59623f770dae62de52b3f83da35249f3556ea59cb4d12088fe84f0d41  src/contentfactory/youtube.py
b05d929ffdf94144756ab1c8c4166db9acecf167a733e682a6dc48819a463a97  tests/test_cf_youtube_private.py
fa7ceea276c659110cfb2e64154a5251c9ba3c458d37615575cc272d4682f3a2  docs/YOUTUBE-PRIVATE.md
```

Hashes are the files at the final test run; they may drift only if another worker edits these
owned paths, which none did during this pilot.

## Known gaps and residual risks

1. OAuth account linking is deliberately not implemented. The adapter assumes a provisioned
   refresh token; obtaining one is a separate operator action requiring separate approval.
2. No real YouTube request was made. The official resumable protocol is exercised only through
   the mock transport. The first live upload must be operator-supervised and confirmed in
   YouTube Studio.
3. The CLI upload path with the real `_urlopen` transport is not exercised end to end; only
   preflight and refusal run through `main` in the suite.
4. Google’s behavior for a status query on a fully committed session is handled in both
   observed forms: `200/201` with a video resource proceeds to read-back; `308` with a full
   range is refused as `UPLOAD_COMPLETE_UNCONFIRMED` for manual review. This avoids duplicates
   but may require a human to reconcile a rare finalization edge.
5. Release freshness uses `confirmed_at >= decision.decided_at` from operator-supplied ISO
   timestamps; clock skew is an operator responsibility.
6. A crashed process can leave `youtube/upload.lock`; recovery is manual by design, documented
   in `docs/YOUTUBE-PRIVATE.md`.
7. Malformed state/receipt JSON fails closed with exit 3 (`STATE_UNREADABLE` /
   `RECEIPT_UNREADABLE`) instead of a policy-refusal code; no upload occurs.
8. `channel.youtube.category_id` defaults to `27` (Education) when omitted. It is part of the
   metadata digest, so the release confirmation binds whatever value is used.
9. When `channel.publish.credentials` is a list instead of a mapping, exactly three names are
   accepted in the order `client_id`, `client_secret`, `refresh_token`; the documented form is
   the mapping.
10. The full-suite counts move with concurrent workers; 775 passed is this run’s measurement,
    not a permanent repository count.
