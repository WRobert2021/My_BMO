# Retained conversation API

Owners: `conversations.py` for the projection, `receiver/store.py` for private
storage/transactions, and `feature.RelayRuntimeService` for presentation and
optional outbox synchronization. Imports start no resources. These APIs return
private message content only to the relay view; they are not status/log APIs.

## Runtime callbacks

- `conversations(*, before=None, after=None, limit=30)` returns a
  `ConversationPage` of summary dictionaries, newest activity first. Summaries
  include `conversation_id`, `recipient_id`, `participant_ids`, `label`,
  `is_group`, `preview`, `timestamp`, and local `unread_count`.
- `conversation(conversation_id)` returns one summary or `None`.
- `thread_items(conversation_id, *, before=None, after=None, limit=30)` returns
  a `ConversationPage` of `IncomingFeedItem` presentation records in
  chronological order. Despite its legacy name, that record supports both
  directions, `entry_id`, `conversation_id`, `send_state`, `is_send_record`,
  `can_reply`, and `timestamp_ns`. Native `message_id`, `chat_id`, and
  `participant_ids` are retained without rewriting the source event.
- `message_item(message_id)` looks up an exact retained source message,
  independent of the current page/recent window. Local send records without
  observed source content have no native message ID and cannot be reply targets.
- `mark_conversation_read(conversation_id, sequence)` advances a local read
  checkpoint monotonically. It does not set an Apple read flag or send anything.
- `conversation_history_status()` exposes only booleans: `sync_pending`,
  `outbox_unavailable`, `local_outbox_available`, and
  `phone_outgoing_observed`. Observation is evidence of retained outgoing data,
  not proof that every historical phone message was imported.

`ConversationPage` contains `items`, opaque `older_cursor`/`newer_cursor`, and
`read_sequence`. Limits are integers 1–100; supplying both cursors, a malformed
cursor, or an invalid limit raises `ValueError`. Pages use indexed source-time
and stable entry-ID boundaries. Opening without a cursor selects the latest
page; `before` selects the nearest older page and `after` the nearest newer
page. Only a latest page supplies a read checkpoint. It is frozen before the
page query, so later arrivals cannot be acknowledged as seen. Old backfilled
incoming messages are unread until the latest conversation is opened again.

The receiver store exposes matching lower-level `conversations`, `conversation`,
`conversation_page`, `conversation_message`, `conversation_reactions`, and
`mark_conversation_read` methods under its existing lock. Its page items retain
verified canonical event/command payloads; the runtime owns media publication
and presentation conversion. Storage errors do not become successful ACKs.

## Optional outgoing history provider

`set_outbound_history(source)` attaches the already enabled outbound
coordinator; it never opens a second outbox. The source supplies
`history_generation: str` and
`history_changes(after_revision=0, *, limit=100)`, returning ordered
`(revision, OutboundCommandRecord)` pairs. The coordinator/client delegate to
their existing owned store. The journal is monotonic across clock changes and
the generation survives restart; replacing the outbox produces a new generation.

One synchronization call processes at most five 100-record batches. The
receiver applies each batch and its checkpoint in one transaction. Errors
leave the checkpoint unchanged, preserve incoming access, and show an outgoing
history notice. No synchronization executes or retries a command. With the
provider disabled/absent, already projected history stays accessible; older
unprojected local send records require the provider to be available for import.

Schema versions are receiver **3**, kiosk outbox **2**, phone outbox **3**.
Canonical receipt/command JSON and digests remain unchanged. New sent ACKs can
carry the exact source GUID through the negotiated
[outbound extension](outbound_protocol.md). Matching requires that GUID, the
same direct destination, and an outgoing observation. Legacy unlinked sent
records remain labelled send records; names/text/time never authorize merging.
Queued ledger records are labelled **Not submitted**: they can include an
interrupted pre-submit upload and do not promise a later automatic send.

## Hosted view and cleanup

The optional conversation/list/history/message/read/status callbacks activate
conversation mode in `QtIMessageRelayView`; the bounded legacy feed remains a
fallback for older providers. All history reads use existing owned stores and
the view's existing refresh mechanism. There is no new listener or worker.
Unavailable history produces a contained notice rather than blocking startup.

Conversation actions select IDs, page retained history, follow the latest
page, and compose to the revalidated direct recipient. Group and outgoing
messages cannot become reply targets. Replies revalidate the exact native
source at preparation and retain the original chat/message context. Navigation
discards the old draft, unconsumed confirmation, recording, preparation, and
preview. Confirmed submissions remain owned by the outbound coordinator and
keep their original destination. Service/view cleanup closes their existing
resources normally. There is no Address Book dependency.

Primary tests: `tests/test_imessage_conversations.py`,
`tests/imessage_conversations_qml_probe.py`, existing receiver/outbound/runtime/
media/notification tests, and sibling `tests/test_conversation_history.py`.
Device acceptance and coverage limits are in [progress](../progress.md).
