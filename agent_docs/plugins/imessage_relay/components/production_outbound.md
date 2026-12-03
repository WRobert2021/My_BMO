# Production Outbound Relay

## Scope and accepted boundary

Stage 13 owns kiosk-originated iMessage text, reply text, photo/video, and
recorded-voice commands. Outbound tapback add/remove moves to Stage 16; its
existing wire/state scaffolding remains reserved and the native helper still
rejects it. Incoming tapback display stays accepted. The outbound path reuses
the dedicated `pi-bmo` phone service and
private TLS/HMAC relationship but remains a separate command plane: outbound
failure cannot stop incoming delivery or rewrite incoming receipt history.

New single-recipient text passed end-to-end physical acceptance on 2026-10-02.
After a `0.1.6` reply lookup failure, helper `0.1.7` corrected a reproduced
scheduling defect. The operator reported replies working on 2026-12-01 after
receiving the update procedure. Exact device/version/GUID/thread/receipt
evidence was not independently rechecked. Candidate `0.1.8` implements photo,
video, and microphone-recorded voice sending locally, including media replies.
The persistence-import candidates through `0.1.10` failed before sending;
operator diagnostics confirmed nil/source-cache. Current helper `0.1.12`
uses iPhone ChatKit media/composition APIs separately confirmed on iOS 15.1.
It verifies native registered-file identity and approved bytes instead of
requiring the presumed permanent-store directory. After the update procedure,
the operator reported a photo sent without error on 2026-12-02. Exact device/
version/GUID/recipient evidence was not independently rechecked. On 2026-12-02
the operator also reported recorded-audio sending working after the Pi input
buffer correction. On 2026-12-03 the operator confirmed video sending, all
photo/video/recorded-voice replies linked to the intended original message,
full received video/voice playback with video sound in sync, and all five
supplied offline/reconnect, restart, cancellation, duplicate, and runtime-cache
checks. Stage 13 is complete from these reports and local fault coverage;
exact new live GUIDs/installed versions/raw counts were not independently
audited. Groups and reactions still fail before native sending.

The accepted path is iMessage-only. It never silently falls back to SMS/MMS.
Groups and carrier delivery receipts are outside the current scope. Later
conversation, standalone Address Book, reaction, and polish stages are defined
in the [roadmap](../roadmap.md).

Stage 14 adds presentation linkage, not a new Apple execution path. The kiosk
outbox advances to schema 2 with an exact native message ID, generation and
monotonic history journal; the phone ledger advances to schema 3 with that ID.
Canonical commands/digests, upload state and no-retry behavior are preserved.
The already verified SpringBoard GUID is retained after success and returned
only to requests with `X-Relay-History: 1`. Old kiosks/phones remain compatible.
Receiver-owned conversations import bounded outbox changes and merge only an
exact outgoing GUID for the same destination. Unknown legacy IDs remain
explicit send records. New readers must be retained on rollback; never reset
or restore a ledger to retry. See [conversation API](../api/conversations.md)
and the sibling `phone_relay/CONVERSATIONS.md` Python-only update procedure.

## Ownership

Kiosk:

- `outbound.protocol`: canonical path-free commands and response codecs;
- `outbound.state`: private durable SQLite outbox;
- `outbound.client`: authenticated command/status transport;
- `outbound.media`: verified resumable media upload;
- `outbound.confirmation`: resource-free one-shot confirmation gate;
- `outbound.coordinator`: confirmed background text/media submission; and
- `tools.configure_outbound`: private-safe feature-gate update.

Phone project:

- `outbound_protocol.py`: matching Python 3.9 command contract;
- `outbound.py`: durable reservation, execution states, and staging;
- `service.py`: authenticated HTTP route ownership and failure isolation;
- `springboard_outbound.py`: strict local native-helper client and exact-GUID
  evidence plus read-only reply-target validation; and
- `native_sender/`: SpringBoard-injected Apple-send boundary;
  `BMOReplyContext.h` owns testable existing-chat/source/thread selection and
  `BMOReplyLookup.h` owns main-queue dispatch and bounded worker-side lookup;
  `BMOAttachmentFiles.h` validates descriptors, copying, hashing, and voice format and
  `BMOAttachmentSender.h` owns ChatKit preparation, registered-file verification, and execution.

Kiosk `outbound.attachments` owns cancellable metadata hashing and generated
voice conversion; `outbound.voice` owns explicit recording and private WAV files.
The optional neutral `FeatureMenuContext.microphone` provider supplies the
configured device and exclusive capture after runtime wake/adaptive/PTT input
yields. It no longer opens an independent Qt input. The
existing coordinator now prepares and submits both text and media. No capture,
conversion process, or worker starts during import or metadata registration.

## Command lifecycle

1. The kiosk constructs a command with a stable command ID, canonical UTC
   timestamp, explicit destination, and bounded kind-specific content.
2. A visible prompt shows the exact recipient and content. Only the exact,
   unexpired one-shot confirmation token may release it.
3. Before network activity, the kiosk commits the canonical command and digest
   to its private `0600` outbox.
4. The kiosk signs the exact request with the existing HMAC scheme and sends it
   over production TLS.
5. The phone durably reserves the command ID and canonical digest before
   entering Apple execution.
6. The same ID/digest is idempotent. A conflicting digest is rejected and
   never executes.
7. The phone moves the record to `executing`, invokes the selected executor at
   most once, and records `sent`, `failed`, or `uncertain`.
8. The kiosk accepts only an exact request ID, command ID, protocol version,
   and valid state. A missing/malformed result becomes `uncertain`, not success.

`sent` means exact outgoing Apple GUID evidence was found. It is not a carrier
delivery or read receipt. `failed` and `sent` are terminal. `uncertain` never
automatically retries; status resolution precedes any new operator decision.
`OutboundClientError.uncertain` preserves this distinction across the kiosk
client/coordinator boundary, including a lost response or post-send state-write
failure. A local prepare/enqueue failure remains a definite failure.

## Recipient, reply, and UI safety

Every command carries canonical E.164 numbers or email addresses. A reply also
carries the stable chat and source-message IDs selected from the current kiosk
receipt. No command may infer the phone's foreground conversation.

The Qt view exposes new-message and per-message reply composition only while an
outbound coordinator is available. It resolves reply context again from the
current feed rather than trusting QML-supplied identifiers. Review displays the
exact recipient and text; opening a message, attachment, or notification can
never enqueue a send.

The confirmation gate holds at most one draft command in memory for a bounded
time. Mismatch, expiry, cancellation, reuse, view cleanup, or coordinator
shutdown fails closed. Draft inspection alone opens no durable state and makes
no network request.

The existing kiosk path already prepares reply text through
`OutboundTextCoordinator.prepare_text`, using explicit `recipient_ids`, `text`,
`chat_id`, and `reply_to_message_id`. `tests/test_imessage_runtime.py` verifies
that reply recipients/context come from the current feed even if composer input
is tampered with; `tests/test_imessage_outbound.py` covers confirmation and
simulated submission. Real QML tests verify recipient changes between reply
targets and preservation of user edits during periodic refresh. The adapter
re-reads the local feed before selection/review, rejects changed or missing
destinations, and cancels a pending confirmation on view close.

Local reply execution uses the unchanged public destination fields. Python
checks one incoming ordinary iMessage, exactly one chat association, the exact
chat GUID, sender, and sole chat participant through `mode=ro`/`query_only` in
one transaction. The private bridge's `send_reply` action adds only `chat_id`
and `reply_to_message_id` to the existing text request fields.

Native reply preparation looks up the existing chat by GUID, verifies its
recipient and iMessage account/routing, and loads only the exact source GUID
through `IMChatHistoryController`. Helper `0.1.7` initiates loading on the
main queue and waits at most two seconds on the socket worker. Its main queue
remains free for completion; expired and duplicate callbacks are discarded and
can never send. Successful lookup alone returns to the main queue for exact
GUID/sender/direction/type and destination validation, thread preparation, and
the sole send call. The trusted Python caller verifies database chat membership;
native code no longer requires the independently loaded source to occupy
IMChat's cache. It reuses the source thread identifier or derives one from
exactly one matching message part. Ambiguous multipart sources fail closed.
The new-text action is preserved separately. No public text reply part/thread
field was added; `target_part` remains reaction-only. Read-only database
failures, native lookup errors/timeouts, and missing results have separate
content-free codes; the kiosk does not claim that a failed lookup proves deletion.

Selector research references are [BlueBubbles IMCore documentation](https://github.com/BlueBubblesApp/bluebubbles-docs/blob/master/private-api/imcore-documentation.md)
and [observed IMChatRegistry headers](https://github.com/nst/iOS-Runtime-Headers/blob/master/PrivateFrameworks/IMCore.framework/IMChatRegistry.h).
This is API research, not evidence of availability on this phone. All helper
code is project-owned; no upstream implementation or headers were copied.

## Media staging contract

Media commands contain only bounded blob metadata: ID, leaf transfer name,
photo/video/audio category, MIME type, exact byte count, and SHA-256. They never send
a kiosk filesystem path.

The kiosk opens only a regular non-symlink source, verifies metadata, and sends
authenticated chunks of at most 64 KiB. The phone stages bytes in private
relay-owned storage, resumes only at its durable exact offset, rejects unsafe
files, and verifies final size and digest before command execution. Terminal
sent/failed commands clean their staged media. Candidate `0.1.8` executes these
attachments through a read-only descriptor handoff, preserving private
`pi-bmo` staging permissions. The mobile-owned native cache is mode 0700,
cleaned after each request/on startup/removal. Apple's persistence API imports
the approved bytes; no project code writes Apple's storage directly.

The kiosk permits at most three upload recoveries per attachment after a
transport timeout/disconnect, waiting 0.25, 0.5, then 1 second. Each recovery
opens the same command/blob session with fresh request ID/nonce and resumes
only from its validated durable offset. A lost final chunk ACK can resolve as
complete without uploading again. The selected source stays open and its final
identity check remains mandatory. Shutdown interrupts recovery waits.
Certificate, HTTP rejection, invalid ACK, and source-validation errors stop
without recovery. Exhausted upload errors remain definite pre-command failures
and have separate timeout/interruption/verification UI messages. Message
commands are never replayed by this recovery. Phone protocol/helper/schema
and configured per-request timeouts are unchanged.

The kiosk selects up to ten supported photos/videos with optional caption or
records one voice clip up to five minutes, without caption/mixed attachments.
Record, stop, listen, discard, review, and SEND are explicit. WAV capture and
Opus CAF conversion are private and temporary; the existing ffmpeg encoder is
used. The recording worker finalizes mono PCM WAV using actual sample counts,
not Qt duration/stop notifications. It has explicit starting/recording/stopping/
ready/error states, rejects empty/all-zero/interrupted captures, and stops at
five minutes. Missing microphone providers disable only recording. Discard/view
close cancels acquisition/capture; the owning worker closes the device and
cleans generated files even when a read is still returning. The bounded wake
input diagnostic and existing 80 ms accumulation remain separate from recording
and phone sending. See [shared capture](../../../shared/microphone_capture.md).
Hashing/conversion runs off the Qt thread and cancelled/expired drafts
release generated files while preserving selected originals. Confirmed sends
are service-owned. A bounded status-only poll can resolve slow native imports.

The native helper accepts at most 512 MiB total, validates every descriptor and
hash, verifies the imported copy, and builds exact transfer/part attributes.
The 45-second preparation deadline is checked immediately before sending.
The helper lazily loads ChatKit for optional media only. The operator verified
its URL-media factory, normal/audio composition, exact-chat conversation lookup,
and message-construction signatures on iOS 15.1. Media objects and a fresh
composition are built on the main thread as required by these iPhone APIs;
Apple owns import, registration, body attributes, and the audio-message flag.
No ChatKit send method or direct persistence primitive is invoked.

The worker binds each file to its exact native transfer GUID from the fresh
composition. The path must be absolute and outside the whole helper cache;
preview URLs cannot substitute for native registration. Require regular file,
native/mobile UID ownership, owner-readable/no group-world write permissions,
reviewed byte count/SHA-256, and stable device/inode/owner/group/mode/mtime.
The permanent SMS-store prefix was retired after `0.1.11` rejected a native
registered path solely for being outside it, before ownership/hash checks.
Location is not path authority: only Apple's registry for this command's
freshly composed GUID can supply the path, never the public caller.

The mobile-owned source cache remains
`/var/mobile/Library/Caches/com.bmo.imessage-relay.sender` (0700/files 0600), with
request/startup/removal cleanup. Before the sole `IMChat sendMessage:` call,
the helper revalidates exact iMessage chat/recipient/thread, native GUID/path,
message/audio identity, and private file-identity snapshot after sendability,
then checks the deadline. Missing/unsafe/changed files fail before sending;
uncertainty never retries. Exact outgoing GUID plus every nonempty joined
attachment GUID and no recorded Apple error are required for `sent`.

Failed preparation writes bounded version-3 `media-import.status` metadata:
API/stage/result/path-relation/error enums and boolean/null proof outcomes.
No real paths/names, IDs, owner UIDs, file identities/sizes/digests, or content
are logged. Mode 0600; next media command/startup/removal clear it. Diagnostic
failure cannot affect sending; symlink/hardlink overwrite is rejected. Previous
candidate assumptions are historical, not physical acceptance evidence.

Phone relay-owned state migrates atomically from schema 1 to 2 for audio,
preserving existing command identity/state and resumable upload bytes/offsets.
Staging is bounded to 512 MiB reserved bytes/64 uploads. New sessions prune
uploads idle for 24 hours, excluding executing work; expired queued commands
fail without sending and terminal ledgers remain. These are relay-owned files
and tables, not Apple's data. Rollback retains the new state/protocol reader.

## Reaction contract

Reaction commands carry explicit recipients, chat/source-message identity,
target part, standard kind, and add/remove operation. The future native adapter
must resolve that exact target and fail closed if absent or ambiguous. It may
not send prose or fall back to the current chat. The current SpringBoard helper
rejects reaction requests before framework use.

## Native SpringBoard helper

Standalone Python/`ctypes` and mobile-broker candidates could connect to
IMDaemon but could not obtain a reliable sendable account. They are retired;
their evidence is archived in `../history/stage_13.md`.

The production boundary is native package
`com.bmo.imessage-relay.sender`, injected only into SpringBoard
through ElleKit. It:

- listens only on `/var/jb/var/run/bmo-phone-relay/outbound.sock`;
- validates `LOCAL_PEERCRED` against an installer-owned mode-`0000` marker for
  the exact `pi-bmo` UID/GID;
- uses a `mobile:pi-bmo` mode-`2710` socket directory and mode-`0660` socket;
- loads IMCore for accepted text and lazily loads ChatKit for optional media;
- verifies the exact account/registry/handle/message/chat selectors;
- waits at most five seconds for a sendable iMessage account;
- preserves text preflight/new-text behavior; local `0.1.6` adds separate
  `preflight_reply` and canonical single-recipient `send_reply` actions;
- constructs text as `NSAttributedString` and the handle as already canonical;
- calls `sendMessage:` at most once; and
- returns only bounded state, command ID, GUID, and error code.

The `pi-bmo` Python executor then queries Apple's database with SQLite URI
`mode=ro` plus `query_only` for that exact GUID and `is_from_me = 1`. Socket
loss, malformed native output, missing evidence, or an exception after entering
the Apple call is terminal `uncertain`.

The updated manual maintenance `springboard-preflight` checks text, reply, and
media readiness without taking a target or content. Production executor
startup checks text readiness independently, so an unavailable reply selector
does not disable working new texts or incoming delivery.

The production launchd and sudoers definitions select only the exact
`--enable-springboard-outbound` launcher tuple. Construction/preflight occurs
after the main process permanently drops to `pi-bmo`. Bridge failure selects a
disabled executor so incoming delivery can still start.

## Configuration and lifecycle

Normal plugin registration constructs the kiosk outbound coordinator only when
`outbound_enabled` is explicitly true. Its state defaults to
`config/private/imessage_outbound.db`. Missing/invalid control configuration,
unsafe state, or TLS setup failure leaves incoming operation available.

Operators may change only the private feature gate without displaying the
configuration:

```sh
.venv/bin/python -B -m \
  bmo.features.imessage_relay.tools.configure_outbound enable
```

The tool requires an already enabled relay entry; rejects symlinks,
non-private permissions, wrong ownership, malformed JSON, and ambiguous
entries; atomically changes only `outbound_enabled`; and supports `disable`.

The enabled coordinator/client/store are constructed at registration, while
the submission worker starts only after exact confirmation. Outbound
construction is independent of receiver startup.

Plugin cleanup closes any pending confirmation, submission worker, transport,
and owned outbox. Phone maintenance `stop` unloads the entire launchd job, so
incoming observation, network listeners, retries, staging acceptance, and
outbound execution all stop. Confirmed uninstall removes relay-owned state and
the helper package paths without touching Apple Messages data.

## Physical and test status

The following deployment facts are the last recorded 2026-10-02 acceptance,
not a fresh device check:

- Native package `0.1.5`, ElleKit, production launchd, and exact sudoers rules
  were installed.
- Content-free `springboard-preflight` returned `ready`; the production relay
  was verified running.
- One exact, separately authorized new text was released once through the kiosk
  UI, gained exact outgoing-GUID evidence, appeared on the phone, and reached
  the recipient. That authorization is consumed and its content is not tracked.
- The standalone phone suite passed 103 tests; focused deployment/native
  coverage passed 15 tests; package `0.1.5` built for `arm64` and `arm64e`.

The 2026-12-01 local reply chapter rechecked the complete BMO and phone suites,
the native candidate build, and the rendered reply composer/confirmation.
Exact results, loopback requirements, and limits are maintained in
[progress](../progress.md).

Package `0.1.6` builds for `arm64`/`arm64e` and passes native invented-object,
Python 3.9, kiosk, replay, lost-response/restart, and failure tests. The operator
then installed both Python updates and `0.1.6`, reloaded SpringBoard, and
reported preflight `ready`, relay running, and the updated/restarted kiosk.
Uploaded copies/staging were removed; rollback and Mac build artifacts remain
until acceptance. A later reply attempt reported the original unavailable
despite its presence on the phone. An invented native reproduction proved that
`0.1.6`'s main-queue nested-run-loop wait can time out before a queued completion
gets to run. Helper `0.1.7` fixes that scheduling defect and removes the
chat-cache prerequisite while preserving exact database/native source binding.
After receiving the phone update procedure, the operator reported replies
working. This records operator acceptance without independently inspecting
device/version, message GUID/thread, or recipient receipt. Phone-project
`native_sender/README.md` has the guarded update and post-reply cleanup
procedures. Retired rollback artifacts are eligible for cleanup; retain the
working `0.1.7` package for rollback. Candidate `0.1.8` now implements the
operator-requested photo/video/recorded-voice paths and passes local tests and
the native build. Phone-project `native_sender/ATTACHMENTS.md` owns the frozen
update snapshot, guarded installation/preflight, schema-aware rollback, and
cleanup. The later `0.1.12` registered-file update was followed by operator-
reported photo success, followed by recorded-audio send success after the Pi
capture fix. The final 2026-12-03 operator report accepted video sending,
all media-reply placement, recipient playback/sync/duration, and the supplied
five-case manual fault/cleanup checklist. Current evidence and limits are in
[progress](../progress.md); Stage 13 is complete. Outbound reaction add/remove
remains Stage 16. Stage 14 is planned, not started.
