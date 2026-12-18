# YouTube PRIVATE upload adapter

`contentfactory.youtube` is a standalone, disabled-by-default, approval-gated adapter that
uploads one approved episode to YouTube as a **private** video. It is deliberately separate
from the `publish` stage: `cf run` never calls it, `publish.upload` is still the milestone
stub, and nothing in the pipeline imports this module.

This adapter is not enabled by this document. It performs no upload unless a human runs the
command below after every gate passes.

## What it will not do

- It never uploads automatically, from `cf run`, cron, or the publish stage.
- It never schedules a release (`publishAt` is never sent).
- It sends `notifySubscribers=false` explicitly, so the upload never notifies subscribers.
- It never uploads anything except `privacyStatus: private`.
- It never reads credentials from a file, command line, or inline config value. Only the
  environment variables named by the channel config are read.
- It never sends credentials or bytes to a host outside `googleapis.com`.
- It never logs tokens, client secrets, refresh tokens, or the resumable session URI.
- It never retries a byte-transfer failure blindly. An interrupted transfer is reconciled
  through the recorded resumable session, or refused for manual review.

## Required policy state

Four switches must all be literally `true`. Absent or non-boolean values are refused.

Factory `config/content_factory.yaml`:

```yaml
publish:
  enabled: true
  require_approval: true
```

Channel `config/channels/<slug>.yaml`:

```yaml
publish:
  enabled: true
  require_approval: true
  platforms: [youtube]
  credentials:
    client_id: YOUTUBE_CLIENT_ID
    client_secret: YOUTUBE_CLIENT_SECRET
    refresh_token: YOUTUBE_REFRESH_TOKEN

youtube:
  channel_id: UCxxxxxxxxxxxxxxxxxxxxxx
  category_id: "27"
  tags: [optional, tags]
```

`channel.youtube.channel_id` is the intended upload channel. If it is present, the release
confirmation must name the same channel; the authenticated channel must match it before any
bytes are sent. If it is absent, the release confirmation's `channel_id` is the intended
channel and the authenticated channel must match that.

The repository ships both files with `publish.enabled: false`. This adapter does not edit them.

## Local preflight (safe, no network)

Run from the repository root (the package uses a `src/` layout and is not installed, so
`PYTHONPATH=src` is required):

```sh
cd /Volumes/Auxilary/Hermes/video-factory
env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/<slug> --preflight
```

Preflight performs every local gate and prints the exact upload metadata plus its
`metadata_sha256`. It opens no network connection, starts no session, and writes no state.
When the release confirmation is missing, the refusal message includes the expected
`metadata_sha256` so a human can write the confirmation.

Measured refusal example:

```text
$ env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/anycast-dns --preflight
refused: SKIPPED_BY_POLICY: factory publish.enabled is not true
$ echo $?
2
```

Exit codes: `0` ready (or already uploaded), `2` refused by policy/credential gate,
`3` failed or unverifiable.

## Gate order

Preflight refuses in this order; the first failing gate is the reported reason:

1. An existing verified receipt with a complete shape (status, video id, channel id,
   `privacy_status: private`, and a 64-hex `video_sha256`) → `ALREADY_UPLOADED` (no upload,
   exit 0). A receipt file that exists but is null, empty, partial, or otherwise unverified →
   `RECEIPT_UNREADABLE`.
2. Factory `publish.enabled` → `SKIPPED_BY_POLICY`.
3. Channel `publish.enabled` → `SKIPPED_BY_POLICY`.
4. Factory `require_approval` → `APPROVAL_POLICY_DISABLED`.
5. Channel `require_approval` → `APPROVAL_POLICY_DISABLED`.
6. `publish.plan` safety gates: human approval → `APPROVAL_REQUIRED`; declared credentials
   present in the environment → `CredentialError`; approved video hash still current →
   `APPROVAL_STALE`.
7. Channel `publish.platforms` must include `youtube` → `PLATFORM_NOT_ENABLED`.
8. Credential role mapping names exactly `client_id`, `client_secret`, `refresh_token`.
9. QA report `overall == "pass"` and `video_sha256` equals the current `final.mp4` hash →
   `QA_NOT_PASSED` / `QA_STALE`.
10. Fact check must be `pass: true` with at least one claim, every claim `supported`, and every
    claim carrying at least one nonempty citation URL → `FACTCHECK_REQUIRED` /
    `FACTCHECK_NOT_CLEAN`.
11. Release confirmation → `RELEASE_REQUIRED` / `RELEASE_STALE` /
    `RELEASE_CHANNEL_MISMATCH`.

## Release confirmation

`episodes/<slug>/youtube/release.json` is the human release act. It must be written after the
approval decision and bind the exact video, exact metadata, and intended channel:

```json
{
  "status": "released",
  "confirmed_by": "Varesh Patel",
  "confirmed_at": "2026-12-12T13:00:00+00:00",
  "video_sha256": "<sha256 of artifacts/final.mp4>",
  "metadata_sha256": "<printed by preflight>",
  "channel_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
  "title": "<exact approved title>",
  "privacy": "private"
}
```

Refusals: `status` not `released` → `RELEASE_REQUIRED`; missing `confirmed_by` →
`RELEASE_REQUIRED`; `confirmed_at` earlier than `decision.decided_at` → `RELEASE_STALE`;
video hash, metadata digest, title, or privacy mismatch → `RELEASE_STALE`; channel conflict →
`RELEASE_CHANNEL_MISMATCH`. Any later edit to the title, description, tags, category, or
channel changes `metadata_sha256` and invalidates the release.

## Upload

Only after preflight exits 0:

```sh
cd /Volumes/Auxilary/Hermes/video-factory
env -u PYTHONPATH PYTHONPATH=src python3 -m contentfactory.youtube episodes/<slug>
```

`--channel <slug>` overrides the channel recorded in `episode.json`; `--root <path>` points at
a different factory root.

The adapter then:

1. Acquires `episodes/<slug>/youtube/upload.lock` with `O_EXCL`; an existing lock refuses
   with `UPLOAD_LOCKED`. Every gate above runs again under the lock, before any credential is
   read and before any network call. Any existing `youtube/state.json` that is null, empty,
   partial, or unrecognized is refused as `STATE_UNREADABLE`; a retry never silently starts a
   new session.
2. Exchanges the environment refresh token at `https://oauth2.googleapis.com/token`.
3. Calls `channels.list?part=id&mine=true`, and refuses `CHANNEL_MISMATCH` unless the
   token exposes exactly one channel and it equals the intended channel. This happens before
   any session or byte.
4. Rechecks every gate once more before the session is created, so an approval revoked during
   the token exchange stops the run with no session and no state.
5. Starts an official Data API v3 resumable session:
   `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers=false`
   with `X-Upload-Content-Type: video/mp4`, `X-Upload-Content-Length`, and a JSON body whose
   only status field is `privacyStatus: private`.
6. Validates the returned session URL before sending bytes: HTTPS only, a `googleapis.com`
   host, the `/upload/youtube/v3/videos` path, no userinfo, no fragment, and no port other
   than 443 (or the default). Redirects are disabled in the HTTP opener, so an Authorization
   header cannot be forwarded to a redirect target.
7. Writes `youtube/state.json` before transferring, uploads the file, verifies the uploaded
   video with `videos.list?part=snippet,status`, and requires the exact video id, the intended
   channel id, and `privacyStatus: private`.
8. Writes the permanent receipt `youtube/receipt.json`. The receipt is the duplicate guard:
   any later run returns `ALREADY_UPLOADED` without a request.

## Interrupted and ambiguous uploads

`youtube/state.json` records the session URI, channel, privacy, video hash, metadata digest,
title, total bytes, and committed offset. It is written before the first byte, so an
interruption always leaves a record.

Resumed transfers and read-back-only reconciliation now repeat **every gate above** under the
lock and before credentials or network: policy switches, human approval, QA, fact-check,
release confirmation, platform, and credential names. They additionally bind the stored
record to the current release and reject, with no network request, any mismatch in the exact
`video_sha256`, `metadata_sha256` digest, `private` privacy, channel id, title, or file size.
A revoked or edited approval, release, QA report, or fact check therefore stops a stored
session just as it stops a fresh one.

- Every video byte PUT is preceded by another full gate and binding recheck. If approval
  changes during the token exchange or during resume reconciliation, the run refuses before
  sending that byte (exit 2), marks the state `ambiguous`, and leaves the session for review.
- Network or API failure during the byte transfer marks the state `ambiguous` and exits 3.
  Rerunning the command resumes the **same** session: it asks the server for the committed
  byte range (`Content-Range: bytes */<total>`) and sends only the remaining bytes. It never
  starts a second session while one is recorded.
- A committed range that is malformed, does not start at byte zero, exceeds the file, or
  regresses below the recorded offset is refused as `UPLOAD_STALLED` /
  `UPLOAD_STATE_INVALID`. So is a status query that reports no range when the state records
  committed bytes.
- A resumable session that returns 404/410 is refused as `UPLOAD_SESSION_LOST`. The video may
  already exist. Check YouTube Studio before deleting `youtube/state.json`.
- All bytes committed but no video id returned (`UPLOAD_COMPLETE_UNCONFIRMED`), or a malformed
  upload response, is refused. Check YouTube Studio; do not delete state to force a re-upload.
- Read-back channel or privacy mismatch (`READBACK_MISMATCH`) leaves the state `unverified`
  with the video id. Rerunning performs **read-back only** and never re-uploads those bytes.
  If the read-back still fails, the video needs manual action in YouTube Studio.
- A crash can leave `youtube/upload.lock` behind. Confirm no run is active and no video was
  created, then remove the lock manually. This adapter does not auto-break locks.

## Credentials and OAuth linking

Only environment variables are read. The channel config names them; it never stores values.
The adapter assumes a refresh token already exists. It does **not** implement the OAuth consent
or device flow, does not open a browser, and does not write token files. Account linking is a
separate operator action requiring separate approval.

Official references:

- https://developers.google.com/youtube/v3/docs/videos/insert
- https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol
- https://developers.google.com/youtube/v3/docs/videos/list
- https://developers.google.com/youtube/v3/docs/channels/list
- https://developers.google.com/identity/protocols/oauth2/web-server#offline

## Tests and scope

`tests/test_cf_youtube_private.py` exercises every gate and the upload state machine through an
isolated mock transport. No test opens a socket, reads a real credential, or contacts YouTube.
The suite includes adversarial regression tests that reproduce a consent failure: a stored
resumable session whose episode approval was changed to `revision_requested` must be refused
with `APPROVAL_REQUIRED` and zero network requests, never resumed. Resume tests bind the
stored state to the genuine `metadata_sha256` printed by preflight; a mismatched digest is
tested separately as a refusal. This document does not authorize enabling the switches,
writing a refresh token, or uploading.

Owned files: `src/contentfactory/youtube.py`, `tests/test_cf_youtube_private.py`,
`docs/YOUTUBE-PRIVATE.md`, `reports/tdd/youtube-*`. `publish.upload` and every pipeline file
are unchanged.

Known test gap: the CLI upload path (real `_urlopen` transport) is not exercised end to end;
only its local preflight and refusal paths run in the suite. The first real upload must be
operator-supervised and confirmed against YouTube Studio.
