# Kiosk Receiver Implementation

## Ownership and boundary

Stage 4 is implemented by the standard-library
`bmo.features.imessage_relay.receiver` package. `config.py` owns exact private
config validation and TLS/loopback
policy; `auth.py` owns HMAC signing/verification; `protocol.py` owns strict
wire serialization; `store.py` owns receipt/nonce SQLite; `server.py` owns the
transport-neutral application and HTTP(S) listener. Wire details live only in
`../api/receiver_protocol.md`.

The receiver does not read Apple data, consume a sender queue, or install a
daemon. Stage 7 accepts only bounded authenticated attachment chunks for a
previously committed pending manifest. The opt-in BMO adapter owns its listener
and feed; the corrected Stage 12 phone agent will contact this receiver rather
than exposing Apple data to the kiosk.

## Runtime and storage

`load_receiver_config` rejects symlink/non-file/oversized/duplicate/unknown or
mistyped config. Schema 1 loads the minimum-32-byte secret from the configured
environment variable for compatibility. Schema 2 loads it from a regular,
non-symlink, owner-readable mode-`0600` file so production startup needs no
interactive environment setup. TLS cert/key are paired; absent TLS is allowed
only with explicit loopback development. `build_server` loads TLS before
binding, opens the private store, constructs authenticator/application/server,
and closes partial resources on any failure.

Both schemas accept absolute `photo_directory`, `audio_directory`, and
`video_directory` destinations. Omitted values default to the `pi-bmo` kiosk
user's Pictures, Music, and Videos trees under a `bmo/messages` subdirectory.
These paths are used only by the feature-owned media publisher after a blob is
complete; the receiver transport continues to write only its private store.

`ReceiverStateStore` uses an `IMKR` application ID, schema version 3, WAL,
foreign keys, `synchronous=FULL`, a `0600` file, and locked transactions over
its shared connection. It stores canonical event JSON/digest keyed by stable
event ID and durable `(key_id, nonce)` replay records. Identical content returns
duplicate; conflict or storage error never ACKs. Status returns counts and last
receipt only.

Stage 14 adds a transactional indexed conversation projection, exact-message
reaction slots, durable kiosk read checkpoints, and an optional outbox change
checkpoint. Valid schema-1/2 stores upgrade in place; canonical receipts,
digests, pending uploads, ACK membership, and attachment files remain intact.
Backfill reads bounded batches. Legacy corrupt/unprojectable payloads are
retained unchanged but excluded from displayed content. New projection and
receipt commits are atomic, so projection failure cannot ACK an absent history
entry. See [conversation API](../api/conversations.md) and
`tests/test_imessage_conversations.py` for paging/migration/read semantics.

Stage 7 migrates a valid schema-version-1 store in place and adds pending event
manifests plus attachment upload rows. Bytes live outside SQLite in a private
`<database>.attachments` directory. Each 64-KiB-or-smaller chunk is flushed
before its offset commits; restart truncates any uncommitted tail. Whole-file
size and SHA-256 must match before a pending event can be promoted. No automatic
partial-file deletion or retention policy is authorized.

Stage 6 adds a read-only, bounded receipt membership lookup. Under the same
store lock it classifies at most 20 sender-provided event ID/digest pairs as
`present`, `missing`, or `conflict` in request order. It never returns other
kiosk IDs and has no delete or overwrite path.

Stage 12 adds a bounded newest-first `recent_events()` read for the dedicated
private kiosk relay view. It returns persisted canonical event JSON/digest and
receipt time; it does not mutate receipt state or expose content through status
or logs. LAN production binding requires TLS and will be activated only with
the Python 3.9 phone sender and common protocol vectors.

`ReceiverServer` is threaded, size/time bounded, rejects chunked/unsupported
bodies, caps binary chunks independently at 64 KiB, suppresses content logging,
and closes incomplete connections. The
standalone main loop runs until Ctrl-C, then closes socket and store. The Stage
10 feature adapter wraps the same ownership with plugin failure isolation.

## Configuration and tests

Tracked schema: `config/example.imessage_receiver.json`; real config, state,
certificates, keys, and secret are private/ignored. Run:

```text
python -m bmo.features.imessage_relay.receiver.server --config config/imessage_receiver.json
```

only after deliberate local provisioning. Primary
`tests/test_imessage_receiver.py` covers schema/path stripping, HMAC and replay,
durable restart/idempotency/conflict, auth-first health/status, failure mapping,
config security, socket cleanup, real loopback HTTP, reconciliation membership
and bounds, kiosk-only preservation, and timeout.
`tests/test_imessage_attachments.py` owns receiver migration, partial files,
digest/offset enforcement, restart resume, completion promotion, Live Photo
components, and bounded binary HTTP coverage.
`tests/test_imessage_live_delivery.py` owns the Stage 9 manual orchestration
contract, including real loopback delivery, deliberate receiver restart,
duplicate prevention after a lost ACK, and private durable-state modes.
