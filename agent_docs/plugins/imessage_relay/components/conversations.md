# Stage 14 conversations

Status: implemented locally, authorized 2026-12-03; device acceptance pending.
Stage 13 remains accepted. Local work performed no live phone access, deployment,
or send.

## Source audit and read-only phone boundary

Before Stage 14 the view read at most 100 receipts and rendered 20 incoming messages.
It cannot supply complete retained threads. The phone's `MessagesSource`
already materializes direction, chat GUID, participants, text, and attachments,
but discovery explicitly skipped ordinary outgoing messages. The existing event
wire accepts outgoing messages; enabling their observation needs no event
shape/digest change. Discovery and reconciliation remain bounded SQLite
`mode=ro`/`query_only` reads. The phone continues storing identifiers rather
than Apple message content. No Apple table, attachment, read flag, or permission
is modified. Historical outgoing messages never received by the kiosk are not
claimed as retained; existing bounded reconciliation can retrieve them after
the phone update. The UI must expose that coverage limit.

The SpringBoard helper already returns an exact outgoing GUID and Python verifies
it read-only. Stage 14 preserves that GUID in relay-owned command
state and adds optional `source_message_id` to sent command/status ACKs when
the authenticated kiosk requests `X-Relay-History: 1`. Omit
the field for legacy/unknown results, preserving existing canonical vectors.
Old kiosks omit the header; old phones ignore it. Do not change native helper
calls or retry execution. Exact GUIDs link kiosk sends to observed phone events;
identical text, timestamps, filenames, or display names never authorize a merge.
Older send records lacking a GUID remain clearly labeled, unlinked records.

## Kiosk-owned indexed projection

Conversation entries, summaries, reaction slots, read checkpoints, and an
outbox synchronization checkpoint live inside the schema-3 receiver database. Migrate old
receipts transactionally without changing canonical JSON, digests, IDs, ACKs,
attachment bytes, or private-file policy. Project newly committed receipts in
the same transaction. Index conversation/time/stable entry ID for keyset pages;
do not load all retained content on refresh.

The schema-2 kiosk outbox gains exact source GUIDs, a private generation token,
and a monotonic change journal. The view's bounded local sync projects changed
records and advances its checkpoint atomically in receiver-owned state. A
failed sync leaves the source ledger intact and is retryable as presentation
work, never as a send. The runtime attaches only its already enabled outbound
coordinator; with it absent, retained incoming/projected history still works.
No independent private outbox is opened. Sent phone events and linked local records form one
entry. Pending/failed/uncertain/legacy records retain their explicit states.

Direct identity uses conservative phone/email normalization; names are labels.
Separate group membership/chat contexts remain separate and cannot compose or
reply through the single-recipient sender. Kiosk unread state is durable and
local, based on committed incoming-entry sequence, not phone read receipts.
Reactions are resolved by exact message/part/sender and source-time ordering,
including targets outside the former recent window.

## UI and lifecycle

Provide paged conversations ordered by latest activity, with preview/time and
unread count. A selected thread shows chronological bounded history pages,
incoming/outgoing styling, send state, media, tapbacks, and explicit destination
composition. Replies revalidate the exact retained source chat/message and
selected conversation, independent of the recent feed. Preserve visible message
anchors across refresh. Switching threads clears drafts, recording, media
preview, and unconsumed confirmation. Confirmed submissions stay service-owned.

No new worker or listener starts on import. Receiver/outbox resources retain
their existing enabled lifecycle/cleanup. Missing outgoing support or an
unavailable outbox cannot disable retained incoming conversations. Address Book
and outbound reactions are not implemented by this stage.

The callback/page/state contract is in [conversation API](../api/conversations.md).
The phone update changes five Python modules, not helper `0.1.12`; the guarded
operator procedure lives in sibling `phone_relay/CONVERSATIONS.md`. Keep the
new database readers during any source/UI rollback; never reset ledgers to
replay a send. Existing `SYNC RECENT` performs bounded historical retrieval;
unobserved messages outside that window are not a complete phone archive.

## Verification gate

Use invented fixtures for migration/digests, more than 100 retained messages,
keyset boundaries/ties, multiple senders and identical labels, group isolation,
incoming/outgoing media, exact GUID linking, unread/restart/reconciliation,
old-target tapbacks, reply integrity, state changes, and navigation cleanup.
Run focused tests first, full relay/shared contracts and the repository suite
before handoff, plus standalone Python 3.9 phone tests for changed boundaries.
Render/inspect the 800x480 Qt view. Physical phone update, touch/scroll, outgoing
observation, and sender/thread verification remain operator acceptance checks.

## Handoff and changed files

| Files | Change / reason |
| --- | --- |
| `bmo/features/imessage_relay/conversations.py` (new) | indexed identity/history/reactions/read projection and exact source linking |
| `receiver/store.py` | atomic schema-3 backfill/receipt projection and private paging/checkpoint APIs |
| `outbound/{state,protocol,client,coordinator}.py` | schema-2 journal/native-ID storage, optional ACK codec/header, existing-resource history provider |
| `feature.py`, `notifications.py` | failure-isolated conversation/media presentation and incoming-only notification totals |
| `bmo/qt/views/imessage_relay.py`, `bmo/qt/qml/IMessageRelayView.qml` | inbox/threads/paging, stable scroll anchors, trusted composer/replies and navigation cleanup |
| `tests/test_imessage_conversations.py`, `tests/imessage_conversations_qml_probe.py` (new) | history/migration/linking/lifecycle and 800×480 visual integration coverage |
| `tests/test_imessage_{receiver,attachments,notifications}.py` | new schema expectations, preserved upgrade behavior and outgoing-badge exclusion |
| sibling `phone_relay/{source,outbound,outbound_protocol,outbound_state,springboard_outbound}.py` | read-only outgoing discovery, exact-GUID return/persistence and negotiated ACKs |
| sibling `tests/test_conversation_history.py` (new), `tests/test_source.py`, `tests/test_springboard_attachments.py` | read-only outgoing media, exact wire vectors, negotiation/restart/idempotency and migrations |
| relay overview/progress/components/APIs, `agent_docs/INDEX.md`, core repo map, both READMEs, sibling `CONVERSATIONS.md` (new) | current ownership, coverage limits, schema/rollback contract and operator install/cleanup/device checks |

All changes remain unstaged. No dependency or native-helper changes were made.
Git summary: 23 modified tracked files plus five new files in BMO; the new
projection, API/design documents and two test/probe files are included in the
changed-file table above. The standalone phone project changes five source
modules, two existing tests, one new test, its README and the new update guide.
The five-module deployment snapshot, source-only guide, MIT license and checksums
are at `/tmp/be_more_conversations_20261203/update` on the Mac. Checksums and
shell/Python-3.9 syntax were verified; no install block was executed.

Primary history command:
`.venv/bin/python -m pytest -q tests/test_imessage_conversations.py --tb=short`
passed **31 tests, 15 subtests**. The prior complete relay selection
`.venv/bin/python -m pytest -q tests/test_imessage*.py --tb=short` passed
**242 tests, 2 unchanged optional skips, 78 subtests** before the final
history/failure-isolation cases were added; the final full suite includes them.
Exact final full-suite results and log paths are in [progress](../progress.md).
All fixtures are invented; socket tests use local loopback/Unix sockets.
`git diff --check`, relative documentation links, and update-bundle hashes are
handoff checks. The offscreen probe renders inbox, direct thread and group at
800×480; review screenshots are `/tmp/bmo-stage14-conversation-*.png`.

Remaining device checks: install the Python update and restart both runtimes;
sync a bounded recent window; check two senders, more than 30 retained messages,
incoming/outgoing media/tapbacks, local unread/restart, touch scrolling, older
reply targeting, exact outgoing merge and draft/recording cleanup. Live sends
remain an operator decision. Older phone messages outside retained/reconciled
coverage and legacy unlinked sends are explicit limits. No device endurance or
full-phone-archive claim is made. Do not roll back database readers or erase
ledgers. Suggested commit: `Add Stage 14 sender conversations and retained history`.
