# Outbound Command Protocol

## Transport and authentication

Stage 13 defines four authenticated phone endpoint shapes:

- `POST /v1/outbound/commands` submits one canonical command.
- `POST /v1/outbound/status` queries one stable command ID.
- `POST /v1/outbound/media-sessions` creates or resumes one blob upload.
- `PUT /v1/outbound/media-chunks/{upload_id}/{offset}/{request_id}` transfers
  one authenticated chunk of at most 64 KiB.

The 2026-12-03 roadmap revision limits Stage 13 production acceptance to text,
replies, and media. Outbound reaction execution is deferred to Stage 16. The
canonical reaction schema/state scaffolding below is retained unchanged; it
does not imply a working native/UI reaction sender. Incoming tapbacks are
unaffected. This planning change does not alter endpoints, wire bytes, or
existing validation/tests.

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
- `media_category`: `photo`, `video`, or `audio`;
- a matching `image/*`, `video/*`, or `audio/*` MIME type;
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

Before command submission, the kiosk can recover from a transport timeout or
disconnect at most three times per blob, with 0.25/0.5/1-second cancellable waits.
Each recovery creates a fresh signed session request for the same command/blob
and resumes from the exact returned durable offset; it never blindly replays
an unacknowledged chunk. A complete session resolves a lost final chunk ACK.
Certificate verification, rejected requests, malformed/mismatched ACKs, and
source-integrity failures do not trigger recovery. Exhaustion leaves the kiosk
command queued with zero command attempts and raises the content-free
`outbound_media_upload_timeout` or `outbound_media_upload_interrupted` code.
Certificate verification instead raises `outbound_media_tls_failed` immediately.
These codes describe pre-command upload failures; command submission and
post-submission uncertainty/status-only resolution are unchanged. No public
wire/schema field or phone source/package changes are required.

The operator expanded Stage 13 to recorded voice on 2026-12-01. Candidate
`0.1.8` production execution is bounded to one recipient and 512 MiB total.
The kiosk chooses up to ten photos/videos, or records one standalone voice
clip up to five minutes. Voice uses `audio/x-caf` Opus with no caption or mixed
attachments. Existing audio-file selection was not requested. The canonical
reference limit remains 2 GiB; production preparation/staging can reject a
reference or aggregate above its smaller capacity before any Apple call.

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

Stage 14 adds negotiated response metadata: command/status requests from the
new kiosk include `X-Relay-History: 1`. Only when requested, a new phone may
include `source_message_id` in a `sent` ACK if the exact verified native GUID
is known. The field is a nonempty string of at most 512 characters with no NUL;
null and other states reject it. Unknown/legacy IDs omit the field entirely.
Old kiosks get the unchanged response shape; old phones ignore the header.
Canonical command JSON, digests, request bodies/HMAC vectors, and protocol
version remain unchanged. Both stores preserve a known GUID on later legacy
ACKs and reject a different GUID. It is private message identity, not a log or
status-counter field. [Conversation history](conversations.md) uses it for exact
outbox/observation linking, never content/time heuristics.

## Idempotency and states

Both sides compare the stable command ID and SHA-256 digest of canonical
command JSON. Same ID and same digest is idempotent. Same ID with a different
digest is a conflict and must not execute.

`queued` means durably recorded. On the phone, `executing` brackets the one
Apple-service invocation; the kiosk uses it for an in-flight submission.
Production `sent` requires a bounded read-only query confirming the exact
native-returned outgoing GUID with `is_from_me = 1`; it is not a recipient
delivery/read receipt. Legacy ACKs contain state alone; the negotiated Stage 14
extension can also return the exact GUID.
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

`OutboundTextCoordinator` retains its existing name/text API and adds:

- `prepare_media(*, recipient_ids, paths=(), voice_path=None, text=None,
  chat_id=None, reply_to_message_id=None, on_complete=None) -> bool`: starts
  cancellable local preparation, never an upload or send;
- `pending_confirmation() -> OutboundConfirmation | None`: reads the completed
  gate and cleans expired generated files; and
- `cancel_preparation()`: cancels work and a completed-but-not-yet-presented
  media confirmation without affecting a submitted command.

`OutboundCommandClient.submit` also accepts optional `cancelled`, a shutdown
event checked during media hashing/upload and before command submission.
Source mappings are transient and generated voice files are released after
cancel/completion. A lost/slow media command result may trigger bounded
authenticated status reads, never a second submission.

## Current availability

The canonical model, kiosk outbox, authenticated kiosk client, bounded
resumable media uploader, one-shot in-memory confirmation gate, and matching
phone endpoints are implemented and tested with invented data. Incoming feed
items retain the stable message, chat, and participant identifiers needed to
prepare an explicit reply or reaction. Enabled plugin registration wires the
text/media client into the UI only when `outbound_enabled` is true. A local
SpringBoard-injected helper and strict `pi-bmo` Unix-socket client now implement
single-recipient text/reply and attachment sending, including exact outgoing-
GUID evidence. The executor is connected
only to an exact opt-in launcher tuple. The
tracked production launchd/sudoers definitions select it. At the earlier fully
audited new-text acceptance on 2026-10-02, native package `0.1.5` and those definitions
were installed; the strengthened content-free SpringBoard preflight returned
`ready`, accepted no recipient or content, and
performed no send. The production phone relay was then verified running. The
first separately authorized kiosk text subsequently completed with exact
outgoing-GUID evidence, appeared in the phone's Messages history, and reached
the recipient. Its one-shot authorization is consumed. Later messages and all
media and reaction physical execution remain separately gated. The operator
later reported replies working after the `0.1.7` update procedure.

The final 2026-12-03 operator report accepts photo/video/recorded-voice sends,
all three media-reply types targeting the intended original, recipient
playback/sync/duration, and the supplied five manual fault/cleanup checks.
Stage 13 is complete from these reports and local fault coverage. New live
GUIDs, exact installed versions, and raw cache counts were not independently
audited. Current evidence/limits and the separate Stage 14 gate are in
[progress](../progress.md); no callable or wire contract changed for acceptance.

## Local explicit-reply bridge extension

Package `0.1.6` adds reply execution and was operator-verified installed with
content-free preflight `ready` and relay running on 2026-12-01. Physical send
acceptance initially covered the earlier `0.1.5` new text only. HTTP command schema
and authentication are unchanged.
The subsequent operator-reported reply failed with `apple_reply_target_unavailable`
despite the original remaining visible. Helper `0.1.7` corrects the reproduced
main-queue history-lookup timeout. After the update procedure was supplied,
the operator reported replies working on 2026-12-01; exact device/version and
per-message evidence were not independently rechecked.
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

Helper `0.1.7` starts asynchronous history loading on the main queue and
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
evidence, operator-reported working replies, artifact cleanup, and the remaining
photo/video/recorded-voice/reaction gates.

## Candidate attachment bridge and phone state upgrade

Package `0.1.8` adds content-free `preflight_media` and a strict `send_media`
action. The latter contains exactly `protocol_version`, `action`, `command_id`,
`recipient`, `text`, `chat_id`, `reply_to_message_id`, and the ordered public
`media` metadata. One read-only Unix descriptor accompanies each item through
`SCM_RIGHTS`; no kiosk or phone staging path appears in JSON.

The peer-checked native helper validates metadata, descriptor type/owner/mode,
size, hash, count, total bound, and standalone Opus CAF shape. It copies only
into its mobile-owned private cache and calls Apple's persistence API to import
the file. Project code never directly writes Apple's attachment/database
paths. Imported bytes must match before registration and the sole send call.
An import exceeding the 45-second preparation deadline cannot later send.

Helper `0.1.9` corrects original-file selection (`highQuality:NO`) and resolves
both the allowed root and returned path before checking store containment.
It adds these bounded pre-send failure codes without changing request/response
shapes, the public wire format, or the schema-2 Python reader:

- `apple_media_transfer_unavailable`, `apple_media_type_unavailable`;
- `apple_media_import_missing`, `apple_media_import_outside_store`;
- `apple_media_import_unreadable`, `apple_media_import_changed`; and
- `apple_media_registration_failed`.

They do not contain paths/content and cannot authorize a retry. Older
`apple_media_import_failed` remains supported. The operator's reported new
photo failure used that old generic code; its exact live sub-step is unknown.

The next reported `0.1.9` failure was `apple_media_import_missing`. The
operator's read-only probe confirmed iOS 15.1 and the conversation-aware import
ABI `@44@0:8@16B24B28@32B40`. Candidate `0.1.10` requires that five-argument
selector and validates the exact native destination/reply thread before import.
Its chat GUID is native-derived from the explicit approved recipient/context;
the public request gains no field. The same destination/thread is checked again
before sending. No context-free or external-store fallback is attempted.

The operator subsequently confirmed that contextual call returned nil/source.
Candidate `0.1.11` uses the iPhone ChatKit URL-media/composition/conversation
factories whose signatures were separately verified on the same iOS 15.1 phone.
Apple constructs the message and ordered transfer GUIDs; the helper verifies
the exact registered native files and explicit destination/thread before
the sole `IMChat sendMessage:`. It never accepts preview/cache-only paths as
registered files. Request/response bodies and schema 2 remain unchanged.

The `0.1.11` physical report reached a native registered path and failed only
the presumed permanent-store prefix, before ownership/hash checks. `0.1.12`
replaces that assumption with native GUID provenance, regular native/mobile-
owned file, safe permissions, exact size/hash, and stable identity through the
send boundary. The entire helper cache remains excluded. Callers gain no path
field or arbitrary-file capability; wire shapes and schema 2 are unchanged.

On failed preparation, native-owned `media-import.status` may contain at most
1024 bytes with exactly `version: 3`, `api: "chatkit"`, `stage`, `result`, `path`,
`error_code`, and `checks`. Stage remains `destination`, `media_object`,
`composition`, `message`, or `registered_file`. Path is a relation enum:
`missing`, `relative`, `source`, `helper_cache`, `store`, `outside`; never a real
path. `outside` alone is informational, not rejection. Result remains
`nil`/`media_object`/`string`/`url`/`dictionary`/`array`/`number`/`other`.
Checks can be empty or contain boolean/null (not checked) outcomes for
`registered_transfer`, `native_guid`, `outside_helper_cache`, `regular_file`,
`owner_match`, `safe_permissions`, `size_match`, `hash_match`, `stable_file`.
No raw file metadata/content is included. Older helper versions lack some
fields; do not interpret old diagnostic schemas as the new policy.
The file is mode 0600, cleared on startup/next media command/removal, and
best-effort. This operator diagnostic is not a command/status wire change.

Submitted media responses contain the usual five native fields plus
`attachment_guids`, a unique exact-length list. Failures, uncertainties, and
preflight keep the existing five-field shape. `sent` additionally requires
every exact GUID joined to the exact outgoing iMessage, nonempty attachment
sizes, and no recorded Apple error, through `mode=ro`/`query_only` queries.
Missing linked evidence or a malformed/lost result is terminal uncertain.

Only the phone relay's own outbound database advances to schema 2. Its atomic
schema-1 migration preserves command IDs/digests/states, upload IDs/offsets,
and staged bytes while admitting `audio`. Staging reserves at most 512 MiB and
64 uploads. A new session prunes uploads idle for 24 hours except executing
work; expired queued commands fail and terminal command identities remain.
Rollback retains the schema-2 reader/protocol and restores only the former
executor/launcher and helper, never downgrading or resetting durable state.

These paths pass local/invented checks and builds. Deployment, real Pi capture,
native phone import, recipient playback/delivery, and physical media replies
remain separate acceptance checks. The phone project's
`native_sender/ATTACHMENTS.md` owns install, preflight, rollback, and cleanup.
