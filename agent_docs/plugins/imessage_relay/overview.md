---
id: plugin.imessage_relay
type: plugin
plugin_type: feature/service
entrypoint: bmo.features.imessage_relay (opt-in)
status: experimental
progress: progress.md
tests: [tests/test_imessage_parser.py, tests/test_imessage_state.py, tests/test_imessage_receiver.py, tests/test_imessage_relay_e2e.py, tests/test_imessage_reconciliation.py, tests/test_imessage_attachments.py, tests/test_imessage_media_library.py, tests/test_imessage_live_validation.py, tests/test_imessage_live_delivery.py, tests/test_imessage_runtime.py, tests/test_imessage_phone_control.py, tests/test_imessage_notifications.py, tests/test_imessage_outbound.py, tests/test_imessage_outbound_attachments.py, tests/test_imessage_outbound_configuration.py, tests/test_imessage_conversations.py]
---

# Plugin: iMessage Relay

## Purpose and current stage

The plugin relays incoming iMessage text, photos, videos, and standard tapbacks
from a jailbroken iPhone to the kiosk with durable ACKs and stable-ID
idempotency. Production incoming flow is event-driven phone-to-kiosk push; the
kiosk never mounts, copies, or polls Apple's Messages database.

Stages 12 incoming delivery and 13 outbound are accepted. Stage 13 completion
was recorded on 2026-12-03 from operator reports and local fault tests. A
new, single-recipient iMessage text has passed the complete production path,
including kiosk confirmation, authenticated phone submission, exact outgoing
GUID evidence, phone history, and recipient delivery. Explicit single-recipient
replies are implemented/tested locally. After receiving the `0.1.7` correction
and update procedure, the operator reported replies working on 2026-12-01.
The operator then authorized photo/video/audio sending and selected microphone
recording for audio. The initial `0.1.8` photo attempt failed before sending.
The `0.1.10` diagnostic still reported no import. Candidate `0.1.12` uses the
iPhone ChatKit media/composition pipeline confirmed by a second operator probe,
using native registered-file owner/permission/identity/size/hash checks and
explicit destination/thread validation. After receiving the update procedure,
the operator reported a photo sent without error on 2026-12-02. Device/version,
exact GUID, and recipient receipt were not independently inspected. The kiosk
later gained bounded upload recovery after intermittent video failures. On
2026-12-03 the operator reported videos now sending, closing the reported
video-send blocker. The operator then confirmed photo/video/recorded-voice
reply placement and full received video/voice playback, sound/sync, and duration.
The five supplied offline/reconnect, restart, cancellation, duplicate, and
temporary-file cleanup checks also passed by report, completing Stage 13.
Pi console logs during voice testing exposed a wake-word overflow-reset loop.
The first recovery fix did not restore recording/activation on the Pi. Voice now uses
the runtime's configured microphone through an exclusive scoped provider,
with sample-count duration and cooperative wake resumption. Wake inference
retains its existing model/threshold and full 80 ms windows, with bounded
input diagnostics. A later stopped-BMO Pi comparison confirmed that explicit
250 ms blocking input removed overflows in both short wake/voice trials; the
current capture uses those settings with host-selected blocks. The operator
subsequently reported recorded-audio sending and Hey BMO activation working.
The acceptance covers the reported device checks, not unobserved endurance
conditions. Ordinary request capture had remained LISTENING for the operator's
roughly ten-second observation. That older core callback path
now shares the buffered reader, with sample/elapsed bounds and a visible
Transcribing state. On 2026-12-03 the operator reported that fix working; the
post-wake request-capture blocker is closed by operator acceptance.
Outbound reactions are deferred to Stage 16 and no longer block Stage 13.
Stage 14 was authorized on 2026-12-03 and now implements sender conversations,
indexed retained incoming/outgoing history, local unread state, stable paging,
and explicit conversation composition. The existing receiver owns the new
projection; an optional enabled outbox supplies bounded monotonic changes.
Phone Python observes ordinary outgoing events and returns verified native
GUIDs only through a negotiated ACK extension. No native helper change is
needed. Device update/navigation acceptance is pending. History covers retained
BMO receipts/send records; it does not claim an entire iPhone archive. Older
unlinked sent records are labelled explicitly. See
[conversations](components/conversations.md) and [API](api/conversations.md).
The roadmap retains a standalone Address Book app in Stage 15 and the remaining
relay polish in Stage 17. Incoming tapback display is retained.

## Ownership

| Area | Owner/path |
| --- | --- |
| normalized contracts and read-only parser reference | `bmo/features/imessage_relay/relay/` |
| kiosk authentication, receipts, attachments, and listener | `bmo/features/imessage_relay/receiver/` |
| indexed conversations, source/command linking, paging, local unread and reaction projection | `bmo/features/imessage_relay/conversations.py`, receiver-owned storage |
| configured microphone selection and exclusive runtime/feature access | neutral `bmo/audio_input.py`; [capture API](../../shared/microphone_capture.md) |
| completed-media publication | `bmo/features/imessage_relay/media_library.py` |
| read-only notification count API | `bmo/features/imessage_relay/notifications.py` |
| kiosk lifecycle, feed, control, and outbound registration | `bmo/features/imessage_relay/feature.py` |
| outbound protocol, state, client, staging, confirmation, coordinator | `bmo/features/imessage_relay/outbound/` |
| private-safe outbound gate and manual validation CLIs | `bmo/features/imessage_relay/tools/` |
| Qt relay adapter and view | `bmo/qt/views/imessage_relay.py`, `bmo/qt/qml/IMessageRelayView.qml` |
| phone observer, sender, control, command ledger, native client | sibling `phone_relay` project, Python 3.9 compatible |
| SpringBoard Apple-send boundary | sibling `phone_relay/native_sender/` rootless Theos package |

The sibling phone project must remain standalone: local compatibility tests use
CPython 3.9.6, the phone runs CPython 3.9.9, and the kiosk runs Python 3.13.5.
The runtimes share strict wire vectors rather than importing one another.

## Incoming production behavior

- Darwin filesystem activity wakes bounded read-only discovery; it is never
  treated as one event per notification.
- The phone persists only an observation cursor, identifier backlog, retry
  state, authentication nonces, and relay-owned outbound state. Message content
  and referenced attachment bytes are materialized only for delivery.
- Exact kiosk ACKs remove incoming backlog entries. Duplicate delivery is
  idempotent by stable event ID and canonical digest.
- One outage receives an immediate attempt and five one-minute retries.
  Exhaustion stays latched even when new messages arrive; only authenticated
  kiosk resume clears it.
- The kiosk initiates bounded weekly reconciliation; the phone scans Apple data
  locally and resends only receipts classified missing.
- The kiosk publishes verified completed media to configurable photo, audio,
  and video directories and opens it in contained Qt viewers.
- The UI orders messages newest-first by Apple source time, preserves scroll
  position, folds reaction state into target-message SVG badges, and shows one
  green/red connectivity dot.

The installed launch path begins in the built-in `mobile` persona and
immediately validates and drops the long-running service to the dedicated
non-login `pi-bmo` UID/GID. A scoped inherited ACL grants only read/traverse
access to Apple's SMS tree. The maintenance command owns full stop, start,
status, content-free SpringBoard preflight, and confirmed uninstall.

## Outbound production behavior

The kiosk has canonical text/media/reaction models, a private SQLite outbox,
authenticated TLS/HMAC client, resumable bounded media upload, and an
expiring one-shot confirmation gate. It constructs these resources only when
the plugin and `outbound_enabled` are both true. Setup failure degrades to
incoming-only operation.

Before command submission, a timeout/disconnect during media upload permits
three bounded recoveries from the phone's exact durable offset. Fresh signed
sessions reconcile lost chunk ACKs before more bytes are sent. Cancellation
interrupts recovery waits; certificate/schema/authentication failures stop
immediately. Upload failures have distinct content-free timeout/interruption/
verification wording. Command submission and terminal uncertainty still never
retry automatically. This kiosk correction requires no phone update.

The phone routes authenticated command, status, media-session, and media-chunk
requests. It durably reserves each command ID and digest before Apple execution,
rejects conflicts, converts interrupted execution to terminal `uncertain`, and
never automatically retries an Apple call.

The Apple execution boundary is a rootless helper injected only into
SpringBoard. New single-recipient text passed full physical acceptance with
`0.1.5`; replies were later reported working after the `0.1.7` update procedure.
It accepts a peer-credential-checked local request from `pi-bmo`, resolves a
sendable iMessage account, and supports new and reply text. It constructs `NSAttributedString`,
uses the validated destination as canonical, calls `sendMessage:` at most once,
and returns the generated GUID. The Python relay reports `sent` only after a
bounded read-only query finds that exact outgoing GUID.

Current local package `0.1.7` accepts an explicit reply with the exact chat
and source-message GUID. Python validates that source read-only; native code
resolves the existing chat and thread, rejects ambiguous parts and SMS/group
routing, and preserves exact-GUID evidence and terminal uncertainty. The
production new-text action is unchanged. Operator-reported deployment/preflight
passed on 2026-12-01, followed by a reported lookup failure. Helper `0.1.7`
starts exact-GUID history loading on the main queue, waits only on the socket
worker, and discards late/duplicate callbacks. Database chat membership is
validated by the Python caller; native validation checks the loaded GUID,
sender, direction/type, existing chat, recipient, and routing without requiring
a populated chat cache. Lookup/database failures have distinct content-free
codes and kiosk wording. The operator subsequently reported replies working;
exact device/version/GUID/thread/receipt details were not independently audited.
Current candidate `0.1.12` adds descriptor-based photo/video/recorded-voice
sending, including explicit media replies. Persistence candidates through
`0.1.10` failed before sending; the operator's diagnostic confirmed nil/source-
cache. A read-only SSH-stdin probe then confirmed iOS 15.1 ChatKit factories.
Media objects and a fresh normal/audio composition are prepared on the main
thread. Apple owns native message-body/voice-flag construction and registration.
The worker verifies exact registered native files and their owner/permissions,
then the helper checks
the same recipient/chat/thread/paths/message identity before the sole send.
The source cache is mobile-owned Library/Caches (0700/files 0600), cleaned per
request/startup/removal. Version-3 runtime diagnostics contain bounded
stage/result/path-relation/error enums and boolean/null file-check outcomes; diagnostic failure cannot affect send.
The standalone `native_sender/inspect_media_api.py` is import/resource-free.
Outbound groups/reactions remain rejected; wire/schema 2 and phone Python
runtime are unchanged by the native correction.
The `0.1.11` prefix-only rejection reached a native registered file outside the
presumed permanent SMS store, before ownership/hash checks. That directory
assumption is retired. `0.1.12` requires native GUID provenance, private native-
owner regular files, exact approved bytes, no helper-cache/source paths, and a
final unchanged-identity check after sendability. No client filesystem path is
accepted and no private permission is relaxed. Operator-reported photo success
and final video/voice/reply/playback acceptance are recorded in progress.

The kiosk pre-fills reply addressing, previews the original message, preserves
edits during status refresh, and clears the draft when the target changes.
Closing the view cancels its pending one-shot confirmation. Transport loss or a
post-send state failure remains visibly `uncertain` in the coordinator.

The composer selects up to ten photos/videos (512 MiB total) or records a
standalone voice clip (five minutes), with explicit preview/listen, discard,
review, and SEND. Media preparation runs in a cancellable worker; recording
resources start only on RECORD. `outbound/voice.py` owns a capture worker,
private WAV, five-minute sample-count bound, and cancellation/finalization;
the neutral `FeatureMenuContext.microphone` supplies exclusive input using the
runtime's configured device. It yields wake/adaptive/PTT capture first and
returns access on stop/error/close. A missing provider disables only voice
recording visibly. Qt state refresh remains on the GUI thread. Voice conversion
is owned by `outbound/attachments.py`; the existing ffmpeg dependency
encodes Opus CAF. Generated private files are deleted on cancellation/completion
and user-selected originals are preserved. Qt refresh dispatch is created only
after a Qt application exists and delivers worker updates on its owning thread.

## Configuration and lifecycle

Tracked examples remain disabled and contain no secrets:

- `config/example.features.json` owns plugin registration,
  `outbound_enabled`, outbound-state location, and domain config paths;
- `config/example.imessage_receiver.json` owns kiosk listener, receipt state,
  TLS/HMAC input, and published-media directories; and
- `config/example.imessage_phone_control.json` owns the authenticated phone
  control/outbound endpoint and its private TLS/HMAC input.

Private configuration remains ignored and owner-only. The outbound gate can be
changed without printing private values:

```sh
.venv/bin/python -B -m \
  bmo.features.imessage_relay.tools.configure_outbound enable
```

The configurator rejects symlinks, non-private permissions, wrong ownership,
malformed JSON, disabled relay registration, and missing or duplicate relay
entries. It atomically changes only `outbound_enabled`; `disable` uses the same
contract.

Import and menu metadata are resource-free. Enabled registration starts the
receiver and, after receiver startup succeeds, the phone-control coordinator.
It independently constructs the optional outbound coordinator/client/store;
the outbound submission worker starts only after exact confirmation. Cleanup
closes the view, confirmation gate, outbound client/store, control
worker/transport, receiver thread/socket, and receipt store. Any one
side may degrade without blocking BMO or unrelated plugins.

## Safety invariants

- Never write Apple's Messages database, WAL/SHM, attachments, metadata, or
  permissions through relay runtime code. Evidence queries use SQLite
  `mode=ro` and `PRAGMA query_only=ON`.
- Never infer a recipient from the foreground phone conversation. Commands
  carry canonical recipients and, when applicable, exact chat/message context.
- Never record message content, handles, credentials, private paths, keys, or
  private fixtures in tracked docs, examples, tests, or default diagnostics.
- `sent` is exact Apple outgoing-GUID evidence, not a carrier delivery receipt.
- A lost/ambiguous post-call result is terminal `uncertain`; status resolution
  precedes any separately approved operator decision.
- Every live phone mutation, deployment, or physical send requires explicit
  authorization for that action. The accepted text authorization is consumed.

## Verification and continuation

The 2026-12-01 local reply chapter passed the complete BMO and standalone phone
suites, executable invented native-context/lookup tests, fat native builds through `0.1.8`,
and an offscreen composer/confirmation inspection. Physical new-text acceptance
remains the recorded 2026-10-02 evidence. The operator subsequently confirmed
phone `0.1.6` installed, SpringBoard reloaded, preflight ready, relay running,
and kiosk code updated/restarted, then reported replies working after the
`0.1.7` correction/update instructions. This is operator-reported acceptance;
the operator subsequently reported photo sending without error after the
`0.1.12` procedure and recorded audio sending after the buffered-microphone
update. Wake activation also passed by operator report/log. Video sending was
subsequently reported working on 2026-12-03. The final report confirmed all
three attachment reply types linked to the original message, full recipient
video/voice playback with video sound in sync, and the five supplied manual
outage/restart/cancel/duplicate/cache checks. Stage 13 is complete from that
operator acceptance and local fault coverage. New live GUIDs, exact installed
versions, and raw cache counts were not independently audited.
Ordinary request capture after wake was also reported fixed on 2026-12-03.
Native/UI reaction add/remove remains Stage 16. Stage 14 conversation history
is implemented locally and awaits device acceptance. Stage 15's Address Book is a separate, independently
enabled BMO app with its own store/UI and optional neutral name lookup; it is
not implemented. Stage 17 retains media/speech/local-management polish.
No later stage is authorized by the current Stage 14 request.
See [progress](progress.md) for exact results, limits, and remaining gates.

Read `architecture.md` for safety boundaries, `roadmap.md` for stage
acceptance, `components/production_incoming.md` and
`components/production_outbound.md` for runtime design,
`api/receiver_protocol.md` and `api/outbound_protocol.md` for wire contracts,
and `api/notifications.md` for the future badge-facing count API. Superseded
Stage 13 experiments are opt-in at `history/stage_13.md`.
