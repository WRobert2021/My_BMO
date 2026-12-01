# Production Outbound Relay

## Scope and accepted boundary

Stage 13 owns kiosk-originated iMessage text, reply text, photo/video, and
standard tapback commands. It reuses the dedicated `pi-bmo` phone service and
private TLS/HMAC relationship but remains a separate command plane: outbound
failure cannot stop incoming delivery or rewrite incoming receipt history.

New single-recipient text is the only current production Apple-execution path.
It passed end-to-end physical acceptance on 2026-10-02. Local package `0.1.6`
implements explicit single-recipient replies and passes invented/local tests;
deployment and physical reply acceptance remain pending. Groups, photo/video,
and reaction shapes still fail before native sending.

The accepted path is iMessage-only. It never silently falls back to SMS/MMS.
Outbound audio, groups, carrier delivery receipts, and Stage 14 polish are
outside the current scope.

## Ownership

Kiosk:

- `outbound.protocol`: canonical path-free commands and response codecs;
- `outbound.state`: private durable SQLite outbox;
- `outbound.client`: authenticated command/status transport;
- `outbound.media`: verified resumable media upload;
- `outbound.confirmation`: resource-free one-shot confirmation gate;
- `outbound.coordinator`: confirmed background text submission; and
- `tools.configure_outbound`: private-safe feature-gate update.

Phone project:

- `outbound_protocol.py`: matching Python 3.9 command contract;
- `outbound.py`: durable reservation, execution states, and staging;
- `service.py`: authenticated HTTP route ownership and failure isolation;
- `springboard_outbound.py`: strict local native-helper client and exact-GUID
  evidence plus read-only reply-target validation; and
- `native_sender/`: SpringBoard-injected Apple-send boundary;
  `BMOReplyContext.h` owns testable existing-chat and thread selection.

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
through `IMChatHistoryController`, with a two-second bounded wait. It verifies
chat membership, then reuses the source thread identifier or derives one from
exactly one matching message part. Ambiguous multipart sources fail closed.
The new-text action is preserved separately. No public text reply part/thread
field was added; `target_part` remains reaction-only.

Selector research references are [BlueBubbles IMCore documentation](https://github.com/BlueBubblesApp/bluebubbles-docs/blob/master/private-api/imcore-documentation.md)
and [observed IMChatRegistry headers](https://github.com/nst/iOS-Runtime-Headers/blob/master/PrivateFrameworks/IMCore.framework/IMChatRegistry.h).
This is API research, not evidence of availability on this phone. All helper
code is project-owned; no upstream implementation or headers were copied.

## Media staging contract

Media commands contain only bounded blob metadata: ID, leaf transfer name,
photo/video category, MIME type, exact byte count, and SHA-256. They never send
a kiosk filesystem path.

The kiosk opens only a regular non-symlink source, verifies metadata, and sends
authenticated chunks of at most 64 KiB. The phone stages bytes in private
relay-owned storage, resumes only at its durable exact offset, rejects unsafe
files, and verifies final size and digest before command execution. Terminal
sent/failed commands clean their staged media. This transfer layer is tested;
the SpringBoard helper does not yet execute media sends.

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
- loads only the required non-UI messaging frameworks;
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

The updated manual maintenance `springboard-preflight` checks both text and
reply readiness without taking a target or content. Production executor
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

Local `0.1.6` builds for `arm64`/`arm64e` and passes native invented-object,
Python 3.9, kiosk, replay, lost-response/restart, and failure tests. This does
not change the recorded installed version or authorize device contact. Next is
reviewed reply deployment/preflight and separately authorized physical reply
acceptance, followed by photo/video and reaction add/remove.
