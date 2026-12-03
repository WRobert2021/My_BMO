# iMessage Relay Stage Roadmap

This file owns future stage definitions and authorization gates, not current
status. Read `progress.md` for current state. Every stage stops at its gate;
completion never authorizes the next stage.

| Stage | Objective | Gate / excluded work |
| --- | --- | --- |
| 0 | audit repository, private snapshots, tooling, safety | no schema implementation or live access |
| 1 | establish evidence-based Messages schema behavior | no parser/network/deployment |
| 2 | implement stateless read-only parser and immutable events | no queue/network/live device |
| 3 | implement relay-owned cursor, durable queue, retry/ACK/dead-letter state | no network service |
| 4 | implement local authenticated durable idempotent kiosk receiver | no sender integration or iPhone contact |
| 5 | connect parser/queue/sender/receiver in local simulation with fault injection | no live device; stop after fault matrix |
| 6 | add bounded recent/month reconciliation and selective resend | never delete kiosk-only history |
| 7 | add authenticated bounded streaming, digest/size checks, partial state, attachment-aware ACK | no whole-file memory loading |
| 8 | manually validate read-only discovery on authorized live iPhone | no live delivery or daemon |
| 9 | manually validate real iPhone-to-kiosk at-least-once delivery | no automatic startup |
| 10 | add optional failure-isolated runtime service/UI status and reconciliation controls | sending/daemon proposals remain separate scope |
| 11 | consolidate plugin implementation under `bmo.features.imessage_relay` | layout/import changes only; full tests required before completion |
| 12 | activate event-driven incremental phone-to-kiosk incoming delivery and kiosk presentation | no Messages writes, database mounting/copying, or outbound actions; credentials remain private |
| 13 | authenticated outbound text, replies, and photo/video/recorded-voice commands | finish the scoped send/failure matrix; outbound reactions deferred to Stage 16; never write Messages DB |
| 14 | sender-based conversation inbox and complete retained thread history | follows Stage 13 acceptance and explicit implementation authorization; preserve native message/chat identities |
| 15 | standalone Address Book BMO app/plugin with optional relay name lookup | independent menu/config/store/lifecycle; relay remains functional without it |
| 16 | outbound standard reaction add/remove in the conversation UI and native sender | exact source message/part, one-shot confirmation, and separately authorized physical acceptance |
| 17 | relay media/speech polish and kiosk-local message retention controls | follows earlier accepted stages; optional Address Book lookup; never deletes or modifies iPhone Messages data |

## Roadmap revision, 2026-12-03

At the operator's request, outbound reactions move from Stage 13 to Stage 16.
Stage 14 now owns sender-based conversation threads. The previously proposed
relay-owned address book moves to an independent BMO menu app/plugin in Stage
15. The remaining former Stage 14 polish moves to Stage 17. Incoming tapback
parsing/display already accepted in Stage 12 is retained. These are planning
changes; no future-stage implementation, plugin registration, or phone update
is performed by this revision. Older history uses the stage meanings at the
time it was recorded; this roadmap owns the current definitions.

## Stage 5 acceptance shape

Only after explicit authorization, build a simulated sender against the fixed
Stage 4 protocol. Use Stage 3 queue claims, fresh nonce/request ID per attempt,
the same canonical stable event, strict ACK validation, bounded backoff, and
content-free status. Test offline before/during send, dropped/lost ACK,
duplicate request, NACK/malformed response, sender/receiver restart, ordered
backlog, poison event, recovery, SIGINT, and resource cleanup. Stop when the
simulated acceptance matrix passes.

## Stage 6 acceptance shape

Only after explicit authorization, support exact recent and UTC calendar-month
windows with bounded source and state paging. Compare only sender-provided
stable IDs plus canonical wire digests, selectively requeue acknowledged
missing receipts, preserve conflicts, reuse normal idempotent delivery, and
never enumerate or delete kiosk-only history. Test repeated runs, malformed or
mismatched responses, maximum wire bounds, restart-safe durable receipts, and
both transport-neutral and real loopback paths. Stop when this matrix passes.

## Stage 7 acceptance shape

Only after explicit authorization, persist attachment-bearing events as pending
until every available ordinary file or Live Photo component passes declared
size and whole-file SHA-256 validation. Transfer with authenticated requests no
larger than 64 KiB, persist receiver-owned offsets/files for restart resume,
reject unavailable/changed sources and metadata-only ACKs, migrate existing
receiver receipts without loss, and never load a whole file into memory. Test
interruption/lost response, duplicate chunks, digest/offset mismatch, both
sender and receiver restart, source immutability, transport-neutral calls, and
real loopback HTTP. Stop before any live-iPhone access.

## Stage 8 acceptance shape

Only after explicit authorization, collect non-content environment and file
permission facts, mount only `/var/mobile/Library/SMS` read-only, and copy the
DB/WAL/SHM trio to disposable local storage before SQLite inspection. Validate
the live schema, WAL mode, expected ROWID-range plan, bounded iMessage
discovery, contained attachment access, restart/SIGINT behavior, and unchanged
source fingerprints. Natural concurrent Messages changes make a run
inconclusive. Do not change permissions, stop Messages, write to the phone,
contact the kiosk, install a daemon, or begin Stage 9 delivery.

## Stage 9 acceptance shape

Only after explicit authorization and a written checklist, run the standalone
relay and receiver manually in the Raspberry Pi kiosk's existing `.venv`.
Mount only the authorized phone SMS root read-only, open SQLite only on stable
disposable DB/WAL/SHM copies, keep relay/receiver state private and separate,
and send over authenticated literal kiosk loopback. Validate bounded supported
backlog, real attachments, offline recovery, authentication failure, lost ACK,
duplicate prevention, receiver/relay restart, one new live event, source
immutability, and complete cleanup. A macOS rehearsal cannot satisfy the Pi
gate. Stop before BMO registration, deployment, daemon, or automatic startup.

## Later safety gates

Stage 6 must keep memory bounded and reuse idempotent receipt. Stage 7 requires
all transferable attachment blobs before event ACK and represents partial state
explicitly. Stage 8 requires separate live access authorization and
evidence of no Apple-state mutation. Stage 9 requires a written live acceptance
checklist. Stage 10 must use the normal plugin lifecycle: disabled means no
port/listener/worker/store, failure cannot block startup, and cleanup releases
every resource.

## Stage 10 acceptance shape

After explicit authorization, add an opt-in BMO feature/service adapter without
changing the default feature list. Imports and menu metadata remain
resource-free; enabled registration starts the owned receiver listener only
after private config validation. Startup failure leaves a content-free degraded
status UI and cannot block BMO or later plugins. Provide aggregate status plus
explicit recent/month reconciliation controls that use stable disposable source
copies and the existing bounded idempotent protocol. Reject concurrent jobs and
fail closed when config, source, authentication, or storage is unavailable.
Close the view, reconciliation worker, listener, store, socket, and port exactly
once on registry shutdown. Validate with invented local data and offscreen Qt,
then stop before default enablement, private provisioning, deployment, daemon
installation, phone contact, or outbound Messages actions. Physical kiosk
touch/VNC, binding, restart, and stability evidence remains a final gate.

## Stage 11 acceptance shape

After explicit authorization, move the root relay and receiver packages, the
BMO feature adapter, and plugin-specific manual tools into one
`bmo.features.imessage_relay` package. Preserve the established Qt, test,
example-config, and documentation locations. Update every active import and CLI
reference without leaving compatibility shims or duplicate package identities.
Do not change behavior, schemas, dependencies, private configuration, runtime
enablement, or deployment. Structural/static checks must pass immediately; the
complete relay, shared extension/Qt, setup, and repository test suites must pass
before Stage 11 can be accepted.

## Stage 12 acceptance shape

After explicit authorization, split production incoming delivery between a
standalone Python 3.9-compatible phone agent and the opt-in kiosk receiver. A
filesystem notification wakes bounded read-only source discovery; the phone
records only stable identifiers/cursor/retry state, pushes normalized new
events and only their referenced attachments, and removes backlog entries only
after exact durable kiosk ACKs. It must never copy the complete database or
attachment tree.

The first outage episode permits one immediate attempt and five one-minute
retries. Exhaustion latches delivery dormant; later incoming messages may join
the backlog but cannot reset the circuit. Only an authenticated kiosk resume
request resets it. The kiosk sends resume when its receiver starts or network
availability returns, builds its own receipt database from accepted events,
and never pulls Apple data.

Once or twice weekly, the kiosk requests a bounded reconciliation that the
phone performs locally against Apple state and the existing kiosk receipt
classification endpoint. Missing events may be resent; conflicts and
kiosk-only history remain unchanged. Deletion may prune an unacknowledged
identifier only after controlled evidence proves the live schema mapping.

Test Python 3.9 compatibility, coalesced/burst discovery, cursor/backlog
restart, deletion revalidation, latched retry exhaustion, authenticated resume,
lost ACK, duplicates, text/reactions/attachments, bounded reconciliation,
credential redaction, UI refresh, and full cleanup before physical activation.
Prove Apple state unchanged and stop before any outbound Messages action.

## Stage 13 planning gate

After Stage 12 incoming activation is accepted and Stage 13 is explicitly
authorized, first document the verified phone-side sending interface and
evaluate whether the separate iPhone Python 3.9.9 environment is sufficient or
a narrow native bridge is required. Define authenticated and replay-protected
command contracts, stable outgoing request IDs, duplicate prevention, text
replies, photo/video/recorded-voice staging,
delivery states, UI confirmation, failure isolation, cleanup, and phone
resource use before implementation. A physical send requires a separate
confirmation after invented-data simulation passes. Direct database writes,
implicit recipient selection, silent duplicate sends, and credential embedding
remain prohibited.

## Stage 13 acceptance shape

Stage 13 is accepted only when all scoped production Apple-execution paths pass:

- new single-recipient iMessage text;
- reply text bound to explicit recipient, chat, and source-message identity;
- photo, video, and microphone-recorded voice messages with verified bounded staging;
- duplicate, lost-response, restart, offline, failure-isolation, cleanup, and
  terminal-uncertainty behavior around every applicable path.

The reply composer pre-fills recipients from the selected receipt, preserves
the exact chat/message context through review, and cancels an unconsumed
confirmation when the view closes. The initial reply chapter rejects ambiguous
multipart targets until an explicit part-selection contract is verified.

Protocol/state scaffolding or invented execution does not count as physical
Apple-send acceptance. Each kind first requires complete invented/local tests,
then reviewed deployment and content-free preflight, then a new authorization
naming the exact physical action. Authorization for one command is consumed by
that attempt and never authorizes a retry or another kind. Group messaging
and carrier delivery/read receipts are not required for Stage 13. The operator
expanded Stage 13 on 2026-12-01 to include microphone-recorded voice messages;
existing audio-file selection was not requested. Stop before Stage 14 even
when this matrix is complete.

Outbound reaction implementation/physical acceptance is now Stage 16 and is
not a Stage 13 completion requirement. Keep existing reaction protocol/state
scaffolding and its tests; the production helper remains explicitly unavailable
for outbound reactions until that later work is implemented and accepted.

## Stage 14 conversation-thread gate

After Stage 13 acceptance and explicit implementation authorization, replace
the per-message inbox with one direct conversation per stable normalized sender
identity. The conversation list shows latest activity, a message/media preview,
and kiosk unread state; opening it shows that sender's chronological history
and a composer for the explicit destination.

- Group every retained message from the same direct sender into that
  conversation, with paging/indexed queries instead of only grouping the current
  recent-feed window. Preserve history, stable IDs, receipts, ACKs, and digests.
- Include received text/media and outgoing messages/send states. The current
  `recent_items` presentation filters incoming events and has a bounded recent
  window; it is not already a complete bidirectional history API. Audit retained
  events/outbox records and any missing phone-authored outgoing coverage before
  implementation. Needed phone observation/wire changes require a reviewed,
  bounded read-only design; never portray an incomplete source as complete.
- Preserve per-message native chat/message/part identity. UI conversation
  grouping must not rewrite Apple's chats, infer the phone's foreground
  conversation, or redirect a reply. Keep distinct group-chat membership
  separate from direct-sender grouping; group sending is not added by this UI.
- Use normalized identifiers as stable keys and names as labels. Matching
  display names do not merge different senders. The conversation feature works
  before the Address Book exists and when that later app is disabled/broken.
- Maintain pagination, scroll position, attachment availability/playback, and
  restart/dedup/reconciliation behavior. Switching conversations cancels stale
  drafts/unconsumed confirmations and releases preview/recording resources;
  confirmed service-owned submissions retain their exact original destination.

Stage 14 acceptance covers multiple senders, repeated messages, identical
display names, incoming/outgoing media, existing incoming tapback badges and
send states, full retained-history
paging, restart, duplicates/reconciliation, unread state, stable scrolling,
reply targeting, and cancellation/cleanup. Verify touch/navigation on the Pi.
Stop at the Stage 14 gate; grouped messaging UI does not authorize a physical
send or the next stage.

## Stage 15 standalone Address Book gate

The Address Book is planned, not implemented. After the preceding gate and
explicit implementation authorization, build it as a separate BMO menu app/
feature plugin. It owns its registration, configuration, private persistence,
UI, validation, lifecycle/cleanup, and tests independently of iMessage Relay.
It must work with the relay disabled or absent.

- Provide create/edit/delete and browse/search for local contacts, with stable
  contact IDs, display names, and explicitly linked normalized phone/email
  identifiers. Do not use names as identity or guess that matching names are
  the same person. Linking multiple addresses requires deliberate identity/
  conversation-migration design that preserves retained message identities.
- Supply optional display-name resolution to the relay and future consumers
  through a narrowly owned neutral read-only contract. Define/document that
  callable API during implementation; no such provider is implemented now.
  The relay does not construct the app or access its private database directly.
- Provider discovery is lazy and failure-isolated. Conversation threads,
  sending, incoming delivery, and startup work when the app/provider is absent,
  disabled, removed, or broken, using sender identifiers for visual labels.
- Contact rename/removal must not split/delete message history or change an
  outgoing destination. Relay deletion/purge must not remove Address Book data.
  Access to iPhone contacts or automatic contact sync is not required.

At implementation time, add the app's own overview/progress, routing, ownership,
configuration examples, and primary tests under its independent plugin owner.
Acceptance covers standalone operation, contact CRUD/persistence/privacy,
normalization/identity collisions, optional-provider present/absent/failure,
restart, cleanup, and Pi touch use. Stop at the Stage 15 gate.

## Stage 16 outbound reaction gate

After explicit implementation authorization, add kiosk controls and verified
native execution for standard reaction add and remove. Reuse the existing
canonical reaction command/state scaffolding without weakening the accepted
text/media behavior. Bind each operation to the exact source-message ID and
part within its original conversation; ambiguous/missing targets fail closed.
The standalone Address Book is optional for labels, never a sending dependency.

Require exact reviewed confirmation, authenticated durable reservation,
duplicate prevention, bounded status resolution, and terminal uncertainty with
no automatic Apple retry. Verify native API readiness separately. Acceptance
requires add/remove across applicable text/media parts, missing/ambiguous
targets, duplicates/lost responses/restarts/offline/failure isolation, and full
resource cleanup, followed by separately authorized physical add/remove tests.
Incoming reaction parsing/display remains usable throughout. Stop at Stage 16.

## Stage 17 polish gate

Stage 17 follows the earlier accepted work and explicit implementation
authorization. It owns the remaining former Stage 14 polish and kiosk-local
management features:

- contained photos and videos support bounded pinch-to-zoom and pan, with the
  transform reset whenever the viewer closes or changes media;
- video and audio players provide a touch-sized volume control plus a seek
  track with elapsed and total time;
- audio playback includes a contained visualizer that fails independently when
  sample data is unavailable and never prevents normal playback;
- each incoming text message in the relay has a user-invoked speak action, and
  the face notification badge can invoke speech for its unread text messages;
- speech optionally resolves a name through the standalone Stage 15 Address
  Book's neutral lookup contract as
  `[sender name] said [message text]`, otherwise it says
  `An unknown contact said [message text]`; it does not announce numbers or
  speak automatically on receipt;
- individual kiosk messages can be deleted locally, and a separately confirmed
  purge can remove the kiosk's complete relay message and attachment store;
- durable kiosk-only suppression records prevent deleted events from returning
  through duplicate delivery or normal reconciliation; and
- an explicit force-retrieve action can clear the selected suppression scope
  and request bounded authenticated resend from the phone when the source still
  exists there.

Message deletion, purge, and force retrieval must be transactional,
restart-safe, auditable without retaining message content in diagnostics, and
clear about what will happen before confirmation. They must not send a delete,
edit, or other mutation to the iPhone. Purge must preserve only the minimum
suppression/control state needed to honor the user's no-resync choice. Force
retrieval must be explicit and bounded; it cannot silently restore suppressed
messages.

Address Book data stays under its independent app owner and survives any relay
message purge. Speech must use the scoped feature-announcement interface,
respect Quiet Hours,
cancel when the relay view closes, and remain optional when speech is
unavailable. Media controls must remain usable by touch at kiosk resolution,
release playback resources on navigation, and preserve relay operation when a
codec or visualizer is unavailable. Stage 17 acceptance requires focused
persistence, restart, UI, destructive-confirmation, resync-suppression,
force-retrieval, contact-resolution, speech, and physical touch tests. Stop at
the Stage 17 gate when those pass.
