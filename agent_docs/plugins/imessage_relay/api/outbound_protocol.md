# Outbound Command Protocol

## Transport and authentication

Stage 13 defines four authenticated phone endpoint shapes:

- `POST /v1/outbound/commands` submits one canonical command.
- `POST /v1/outbound/status` queries one stable command ID.
- `POST /v1/outbound/media-sessions` creates or resumes one blob upload.
- `PUT /v1/outbound/media-chunks/{upload_id}/{offset}/{request_id}` transfers
  one authenticated chunk of at most 64 KiB.

Requests use the receiver protocol's `IMESSAGE-RELAY-HMAC-V1` canonical
signature headers and production TLS. POST bodies are strict UTF-8 JSON with
`Content-Type: application/json`; duplicate fields and non-finite numbers are
rejected. PUT chunk bodies are raw bytes with
`Content-Type: application/octet-stream`. Both body types are limited to 64 KiB.
The exact HTTP method, full path, and body are signed; a signature for a control
path cannot be replayed here. Responses use bounded JSON and must match the
expected request and command/upload identity.

## Common command fields

Every command has:

- `schema_version`: integer `1`;
- `command_id`: stable safe token, unique for the intended operation;
- `created_at_utc`: canonical second-resolution UTC timestamp with `+00:00`;
- `kind`: `text`, `media`, or `reaction`; and
- `destination`: an object containing `recipient_ids`, `chat_id`, and
  `reply_to_message_id`.

`recipient_ids` contains 1–32 unique canonical E.164 numbers or email
addresses. The two context fields are explicitly `null` when unused. A reply
target is invalid without a chat ID.

Text reply context is limited to these destination fields. There is no text
reply part/thread field in version 1; `target_part` belongs to reaction commands.
Any additional native reply context requires an explicit shared wire-contract
decision before implementation.
The initial local reply implementation instead resolves the thread on the
phone and rejects ambiguous multipart sources; the public schema is unchanged.

Protocol version 1 is fixed to the iMessage service. SMS/MMS fallback is not
allowed implicitly and is not represented by this command model.

## Kind-specific fields

Text commands contain nonblank `text`, limited to 32 KiB UTF-8.

Media commands contain optional nonblank `text` and 1–10 unique media
references. Each reference contains:

- `blob_id` and a leaf-only `transfer_name`;
- `media_category`, currently `photo` or `video`;
- a matching `image/*` or `video/*` MIME type;
- `expected_bytes`, from 1 byte through 2 GiB; and
- a lowercase SHA-256 digest.

The metadata does not authorize a filesystem path. A separate authenticated
upload contract maps the blob ID to phone-owned private staging. The kiosk
opens a regular non-symlink source read-only, verifies its exact byte count and
SHA-256 digest, and never persists that local path. A session ACK returns an
opaque upload ID plus its next durable offset and `ready` or `complete`.
Chunk ACKs return the exact next durable offset and `partial` or `complete`.
The final phone chunk must pass the declared whole-file digest before becoming
complete. Repeating a session resumes from its durable offset.

Reaction commands contain `target_message_id`, `target_part` from 0 through
10,000, `reaction_kind`, and `operation`. Supported kinds are `heart`,
`thumbs_up`, `thumbs_down`, `haha`, `emphasize`, and `question`; operations are
`add` and `remove`.

## Submission and status bodies

A submission object contains exactly `protocol_version`, `request_id`, and
`command`. A status request contains exactly `protocol_version`, `request_id`,
`action: "status"`, and `command_id`.

An ACK contains exactly:

- `protocol_version: 1`;
- the exact `request_id` and `command_id`;
- `result: "ack"`;
- `status`: `accepted`, `duplicate`, or `status`; and
- `command_state`: `queued`, `executing`, `sent`, `failed`, or `uncertain`.

`failed` and `uncertain` also require a bounded non-content `error_code`. Other
states forbid it. HTTP success alone is never a command success.

## Idempotency and states

Both sides compare the stable command ID and SHA-256 digest of canonical
command JSON. Same ID and same digest is idempotent. Same ID with a different
digest is a conflict and must not execute.

`queued` means durably recorded. On the phone, `executing` brackets the one
Apple-service invocation; the kiosk uses it for an in-flight submission.
Production `sent` requires a bounded read-only query confirming the exact
native-returned outgoing GUID with `is_from_me = 1`; it is not a recipient
delivery/read receipt. The wire ACK contains state rather than the GUID.
`failed` is terminal; `uncertain` means execution may have happened but its
outcome is not proven.

The kiosk client refuses submission while its record is `executing` or
`uncertain`; an exact authenticated status query may resolve that local state
without another Apple call. A phone-side `uncertain` execution remains terminal
and never retries automatically. Kiosk `sent`/`failed` states cannot regress.

The kiosk client exposes `OutboundClientError(code, *, uncertain=False)`.
Errors after submission or while committing its result set `uncertain=True`;
the coordinator preserves that state in the UI. Preparation/state errors before
submission retain definite-failure behavior.

## Kiosk confirmation boundary

`OutboundConfirmationGate` is a resource-free, in-memory boundary between a
prepared command and the durable/network client. It holds at most one command,
returns the exact recipients and kind-specific content needed for a visible
confirmation, and releases that command only once when the matching opaque
confirmation ID is supplied before its bounded expiry. A mismatched, expired,
reused, cancelled, or post-close confirmation cannot produce a command.

Preparing, inspecting, cancelling, expiring, or closing a confirmation never
opens the outbox, contacts the phone, or invokes a send. Draft content is not
persisted by this boundary. The Qt coordinator calls the authenticated client
only with the command returned by a successful confirmation.

## Current availability

The canonical model, kiosk outbox, authenticated kiosk client, bounded
resumable media uploader, one-shot in-memory confirmation gate, and matching
phone endpoints are implemented and tested with invented data. Incoming feed
items retain the stable message, chat, and participant identifiers needed to
prepare an explicit reply or reaction. Enabled plugin registration wires the
text client into the UI only when `outbound_enabled` is true. A local
SpringBoard-injected helper and strict `pi-bmo` Unix-socket client now implement
the selected single-recipient text boundary, including exact outgoing-GUID
evidence. The executor is connected only to an exact opt-in launcher tuple. The
tracked production launchd/sudoers definitions select it. At the last recorded
physical acceptance on 2026-10-02, native package `0.1.5` and those definitions
were installed; the strengthened content-free SpringBoard preflight returned
`ready`, accepted no recipient or content, and
performed no send. The production phone relay was then verified running. The
first separately authorized kiosk text subsequently completed with exact
outgoing-GUID evidence, appeared in the phone's Messages history, and reached
the recipient. Its one-shot authorization is consumed. Later messages and all
reply, media, and reaction physical execution remain separately gated.

## Local explicit-reply bridge extension

Package `0.1.6` adds reply execution and was operator-verified installed with
content-free preflight `ready` and relay running on 2026-12-01. Physical send
acceptance still covers the earlier `0.1.5` new text only. HTTP command schema
and authentication are unchanged.
The subsequent operator-reported reply failed with `apple_reply_target_unavailable`
despite the original remaining visible. Candidate `0.1.7` corrects a reproduced
main-queue history-lookup timeout and has not been deployed/physically accepted.
The Python executor validates the exact incoming message/chat/sole recipient
through one read-only Apple transaction before contacting native code.

Private Unix-socket protocol version 1 adds two strict actions:

- `preflight_reply`: exactly `protocol_version` and `action`, with no content;
- `send_reply`: exactly `protocol_version`, `action`, `command_id`, `recipient`,
  `text`, `chat_id`, and `reply_to_message_id`.

Native code selects the existing chat by GUID and resolves the thread from the
exact source message, never from caller-supplied thread data or a foreground
chat. An ambiguous part, missing source, mismatched recipient/chat, SMS routing,
or unavailable selector fails before `sendMessage:`. Entered-call exceptions,
bridge loss, missing exact outgoing evidence, and malformed results remain
uncertain with no automatic execution retry. Native responses retain the
existing exact five fields: `protocol_version`, `state`, `command_id`, `guid`,
and `error_code`.

Candidate `0.1.7` starts asynchronous history loading on the main queue and
waits at most two seconds on the socket worker, leaving the main queue free
for completion. A late or duplicate callback cannot trigger a send. It checks
the exact loaded GUID/sender/direction/type and existing native destination;
the trusted Python caller owns the read-only database chat association check.
Native chat-cache occupancy is not required. The five-field response and
request shapes are unchanged. Definite pre-send failures distinguish:

- `apple_reply_database_unavailable`: read-only database open/query failed;
- `apple_reply_lookup_timeout`: native history completion exceeded the bound;
- `apple_reply_lookup_failed`: native loader/selector/exception failure; and
- `apple_reply_target_unavailable`: the exact lookup returned no unique source.

These codes contain no paths, SQL, recipients, or message content. The kiosk
does not interpret them as proof of deletion. After entry into `sendMessage:`,
existing exception/transport/evidence uncertainty rules still apply.

See [progress](../progress.md) for local checks, operator-provided deployment
evidence, retained rollback artifacts, and the pending physical reply gate.
