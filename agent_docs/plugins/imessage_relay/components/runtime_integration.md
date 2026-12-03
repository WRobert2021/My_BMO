# BMO Runtime Integration

## Current boundary

The opt-in `bmo.features.imessage_relay` plugin owns the kiosk receiver,
durable receipt/attachment store, phone-control coordinator, optional outbound
text coordinator, and private Qt feed/composer. The abandoned Stage 12 SSHFS
mount, kiosk-side Apple parser, continuous sender worker, and local source
reconciliation remain removed.

Import and menu metadata remain resource-free. A disabled, invalid, or missing
relay cannot block BMO or later plugins.

## Configuration

The feature entry accepts:

- `receiver_config_path`, defaulting to
  `config/imessage_receiver.json`; and
- `phone_control_config_path`, defaulting to
  `config/imessage_phone_control.json`; and
- `outbound_enabled`, defaulting to `false`; and
- `outbound_state_path`, defaulting to
  `config/private/imessage_outbound.db`; and
- `reconciliation_recent_days`, a validated phone-control bound from 1 through
  31.

Retired `source_config_path`, `relay_config_path`, and `messages_root` values
are ignored and do not open any resource. Operators should remove them from
private configuration during migration.

The receiver configuration continues to own bind address, port, durable state,
TLS, request limits, key ID, and private shared-secret source. It also owns the
user-facing completed-media destinations. Their defaults are
`/home/pi-bmo/Pictures/bmo/messages`, `/home/pi-bmo/Music/bmo/messages`, and
`/home/pi-bmo/Videos/bmo/messages`; each may be overridden with the absolute
`photo_directory`, `audio_directory`, and `video_directory` fields. Production
LAN binding requires TLS; plaintext remains limited to explicit loopback tests.

## Lifecycle

Enabled registration:

1. validates the private receiver configuration;
2. opens the private kiosk receipt store;
3. binds and starts one owned receiver thread; and
4. starts the independent phone-control coordinator when its private
   configuration is valid; and
5. creates the independent outbound text coordinator only when
   `outbound_enabled` and its private state/control configuration are valid;
   and
6. exposes aggregate status and private indexed sender conversations, with
   bounded chronological incoming/outgoing pages and local unread state; and
7. lazily publishes completed attachment blobs into the configured user-facing
   media directories when they enter a history page.

Stage 14 projects receipts inside receiver-owned schema 3. The existing enabled
outbound coordinator is attached as an optional history provider, supplying
monotonic local changes without a new store, thread, or transport. A bounded
refresh sync failure cannot stop retained incoming history. Disabled outbound
does not implicitly open its private database; already projected send history
remains readable. The legacy `recent_items()` API is retained for older hosted
providers/tests, not used as the complete conversation source.

Failure registers a degraded relay surface without preventing BMO startup.
Cleanup closes the view and pending confirmation, joins any outbound submission
worker, closes its transport/store, stops and joins the listener/control worker,
closes the receiver socket/store, and releases the port exactly once.

The Stage 12 kiosk control coordinator is independently failure-isolated. It
sends an authenticated resume request when the receiver starts, uses a
content-free 60-second health probe to detect a later connectivity return, and
then sends resume as the sole retry-latch reset. It accepts one reconciliation
request at a time and schedules a bounded recent check weekly during a
long-running process. Cleanup joins the control worker and closes its transport.
It never reads Apple data or recreates the removed mount path.

The phone-control coordinator uses `phone_control_config_path`, defaulting to
`config/imessage_phone_control.json`; the tracked shape is
`config/example.imessage_phone_control.json`. Missing or invalid control
configuration leaves the receiver and feed available while disabling phone
control and reconciliation.

## Notification count boundary

`bmo.features.imessage_relay.received_message_count()` opens the existing
receiver database read-only and returns the durable count of message events.
`new_message_count()` compares that total with a caller-owned checkpoint and
clamps database replacement/reset to zero. Reactions, duplicate requests, and
attachment-pending events do not inflate the count. This API starts no plugin
resource and owns no badge state; a future notification feature decides whether
and how to publish a typed runtime attention.

The count functions take the existing receiver database path directly; they
do not load phone-control configuration.

## UI

The relay view opens a paged sender-conversation list with previews, activity
times, and local unread counts. Opening a row shows chronological retained
incoming/outgoing messages, media/tapbacks, send states, history paging, and a
direct-recipient composer. **SYNC RECENT** explicitly requests the existing
bounded reconciliation; local refresh does not issue network history reads.
The view does not render aggregate counters or receiver prose. A compact header dot is
green only when both the kiosk receiver and phone control connection are
healthy; it is red otherwise. Group contexts remain distinct and cannot send
or reply. Contacts/Address Book are not required.

Messages are read from the kiosk-owned receiver database in Apple source-time
order. Receipt time is not used for display ordering because an offline backlog
may arrive within one receipt-clock tick. The two-second refresh reads local
state only. Indexed keyset queries reach every retained entry, beyond the old
100-receipt/20-message feed. Model changes preserve the first visible stable
message anchor; latest-page following resumes at the bottom. Paging explicitly
positions the requested history page, without marking newer pages read.

Each feed item retains its stable message ID, chat ID, and participant IDs for
Stage 13 reply preparation and reserved Stage 16 reaction targeting. Viewing or
selecting an item cannot send. Stage 14 revalidates exact retained native context
even for replies older than the current page/recent window. Switching threads
cancels drafts/preparation/recording/preview and unconsumed confirmation;
confirmed sends stay service-owned with their original destination. The
[conversation API](../api/conversations.md) specifies cursors, read checkpoints,
coverage and optional history-provider behavior. Stage 15's Address Book is
an independent app with optional name lookup, not a relay-owned contact store.
When the optional outbound coordinator is available, **NEW MESSAGE** and reply
actions open a composer, resolve context from retained history, and show a
separate exact recipient/text review. Only the matching one-shot **SEND**
confirmation starts background submission. Production Apple execution is
fully evidenced for new single-recipient text. Helper `0.1.6`
implements replies and passed operator-run deployment/readiness checks on
2026-12-01. The operator confirmed kiosk code updated/restarted; physical reply
send failed with the original reported unavailable despite its presence.
Helper `0.1.7` fixes the reproduced main-queue lookup timeout. After the update
instructions, the operator reported replies working on 2026-12-01; detailed
device/message evidence was not independently rechecked. The kiosk distinguishes
missing lookup results, lookup timeouts,
native lookup errors, and database-check errors without claiming deletion.
Uncertain results retain their uncertainty warning for every error code.

Attachment-enabled registration additionally supplies `prepare_outbound_media`,
`outbound_confirmation_provider`, and `cancel_outbound_preparation`. The view
holds only selected paths and recorder state in memory. A photo/video picker
or explicit microphone RECORD action creates a draft; preview/listen and
review do not upload or send. Background preparation hashes files and converts
recorded WAV to Opus CAF, then exposes the one-shot confirmation through the
provider. Only SEND starts upload/submission. The view cancels preparation and
unconsumed confirmation and closes recording/preview on navigation; the service
coordinator owns already confirmed submissions. Worker refreshes are queued to
the Qt thread, and no dispatch QObject is created before a Qt application.
Media limits are ten photos/videos, 512 MiB total, or one voice clip up to five
minutes without caption/other attachments. Existing audio-file picking and
shared dictation/touch-keyboard work were not requested.

Each composer has an in-memory draft ID. QML synchronizes fields after bindings
settle only when that ID changes, pre-fills read-only reply recipients, and
preserves edits during periodic status refresh. Reply composition and review
show an original-message preview. The adapter re-reads the current feed before
selection and review and rejects changed/missing targets. View close cancels
its pending one-shot confirmation even while the plugin stays enabled.
The coordinator retains `uncertain` for ambiguous submission/result-state
failures instead of showing a definite send failure.

Each completed attachment is rendered as a touch-sized inline preview rather
than a generic button. Photos show the actual local image and open when the
preview is pressed. Videos use a compact play tile, and audio uses a labeled
playback tile with the same stored-media boundary. The Qt adapter permits
selecting only a current feed path that exists as a regular, non-symlink file.
Photos render in a contained detail view following the Album presentation
pattern. Video and audio use the version-matched Qt Multimedia player within
that same hosted view, with play, pause, restart, and back controls. No desktop
handler, VLC window, shell command, or second process is started. An unavailable
blob or media decode error is reported in the view without affecting receiver
lifecycle, and closing the attachment or hosted view stops playback. Inactive
renderers receive no source URL, so a video/audio file is never also offered to
the photo decoder.

Reaction receipts are not rendered as separate messages. Both incoming and
outgoing reactions are folded into their incoming target message. Each target
part and sender has one reaction slot: its newest addition replaces the prior
kind, while its newest removal clears the slot even when Apple supplies no
reference to an earlier addition.
Active reactions are aggregated into compact badges on the target message, and
a removal makes the corresponding badge disappear on the next local refresh.
Reaction state is resolved before messages are rendered, so Apple timestamp or
receipt ordering cannot suppress a valid badge.
Reaction badges use plugin-owned SVG icons rather than platform emoji fonts, so
heart, thumb, laugh, emphasize, and question artwork renders consistently on
the kiosk. Only an optional aggregate count uses text.
The Qt adapter converts feed tuples to native variant lists before QML receives
them; nested attachment and reaction models must never cross as opaque Python
objects.

If the phone or its control configuration is unavailable, the receiver and
existing feed remain usable and the header dot turns red. No snapshot or
mounted-source status is exposed.

## Verification ownership

`tests/test_imessage_conversations.py` owns schema migration/digest retention,
indexed full-history and inbox paging, unread/restart, old-target tapbacks,
exact outgoing GUID linking/legacy records, bounded optional outbox import,
reply destination integrity, media availability, and navigation cleanup.
`tests/imessage_conversations_qml_probe.py` exercises the 800×480 inbox/thread/
group layout, controls and visual scroll-anchor preservation with invented data.

`tests/test_imessage_runtime.py` and `tests/test_imessage_outbound_attachments.py` covers opt-in registration, resource-free
metadata, failure isolation, listener lifecycle, durable feed updates,
reaction badge folding/removal, control-absent degradation, stable scrolling,
compact view structure, validated in-app attachment selection, and cleanup.
`tests/test_imessage_media_library.py` owns completed-media routing,
deterministic publication, Live Photo component separation, and unavailable
blob behavior.
`tests/test_imessage_phone_control.py` owns strict configuration,
shared canonical/HMAC vectors, ACK handling, resume/probe scheduling,
single-flight reconciliation, and control cleanup. Receiver and attachment
protocol behavior remains owned by `tests/test_imessage_receiver.py` and
`tests/test_imessage_attachments.py`. `tests/test_imessage_notifications.py`
owns read-only count/delta semantics and failure behavior.
`tests/test_imessage_outbound.py` owns command/state/client/confirmation and
coordinator behavior; `tests/test_imessage_outbound_configuration.py` owns the
private-safe feature switch. Outbound registration/UI failure isolation is
also covered by `tests/test_imessage_runtime.py` and `tests/test_imessage_outbound_attachments.py`.
