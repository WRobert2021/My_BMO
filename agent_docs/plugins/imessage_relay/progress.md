# iMessage Relay Progress

current_stage: 13
current_chapter: conversation-aware attachment import
state: attachment_candidate_0_1_10_locally_verified_phone_update_pending
next_action: Apply the native-only 0.1.9-to-0.1.10 update using native_sender/ATTACHMENT_CHAT_IMPORT.md, reload SpringBoard, pass content-free preflight, and restart the phone relay. Existing kiosk/Python files need no further update. Separately review one new photo attempt; if import fails, read the bounded media-import.status before restart/another media command. Verify recipient receipt before video/voice/reply gates. Keep rollback artifacts. Reactions remain next implementation after attachment acceptance.
last_verified: 2026-12-01
last_physical_acceptance: 2026-12-01
physical_acceptance_provenance: operator reported replies working; full earlier new-text evidence is 2026-10-02
last_physical_attempt: initial new photo failed with apple_media_import_failed; subsequent 0.1.9 attempt reported apple_media_import_missing on 2026-12-01; no attachment acceptance
device_api_evidence: operator's read-only runtime probe confirmed iOS 15.1 and conversation-aware import encoding @44@0:8@16B24B28@32B40

## Stage index

| Stage | State | Result / gate |
| --- | --- | --- |
| 0–7 | complete | schema, parser, queue, receiver, simulation, reconciliation, and attachment protocol accepted |
| 8 | complete | authorized read-only live discovery accepted |
| 9 | complete | manual physical iPhone-to-kiosk delivery matrix accepted |
| 10 | complete | opt-in kiosk receiver/UI lifecycle accepted |
| 11 | complete | plugin package consolidation and full physical suite accepted |
| 12 | complete | event-driven incoming phone push, kiosk presentation, maintenance, and physical acceptance passed |
| 13 | in progress | text/replies accepted as below; photo import still failed with 0.1.9; conversation-aware 0.1.10 locally verified; physical attachment gates and reactions remain open |
| 14 | planned | media controls, speech, contacts, and kiosk-only deletion/retrieval polish; not authorized |

## Accepted baseline

- New single-recipient text passed exact outgoing-GUID, phone-history, and
  recipient-receipt checks on 2026-10-02 with helper `0.1.5`.
- After receiving the `0.1.7` reply correction/update procedure, the operator
  reported “replies are working” on 2026-12-01. New device/version/GUID/thread/
  receipt details were not independently inspected. This accepts reported
  reply functionality, not the complete Stage 13 matrix.
- Deployment, lookup correction, earlier checks, and retired experiments are in
  [Stage 13 history](history/stage_13.md). The current implementation does not
  reuse any consumed physical-send authorization.

## Current attachment candidate

The operator requested photo, video, and audio sending, then clarified audio as
**microphone recording**, not existing audio-file selection. This expands the
written Stage 13 scope to recorded voice.

- Candidate `0.1.10` retains one-recipient new/reply attachment sending from `0.1.8`.
  The kiosk selects up to ten photos/videos (512 MiB total), previews them,
  accepts an optional caption, and shows exact recipient/attachment review.
- Voice has explicit record, stop, listen, discard, and re-record controls,
  bounded to five minutes and sent alone without a caption. Qt capture is
  lazy; the existing ffmpeg/libopus encoder converts private WAV to Opus CAF.
  Actual Pi capture and iPhone voice playback/duration remain unverified.
- Cancellable background preparation hashes exact bytes. No upload/send occurs
  before the one-shot SEND confirmation. Generated voice files are cleaned;
  selected originals are preserved. A completed preparation notification cannot
  block an otherwise ready confirmation. View cleanup cancels recording,
  preview, preparation, and unconsumed confirmation; service-owned confirmed
  submissions can finish after navigation.
- Worker refresh is queued to the GUI thread. Dispatch QObject creation is
  deferred until a Qt application exists. This fixes the startup-order crash
  found by the later full-suite run; affected Qt checks and the final suite pass.
- The phone passes read-only descriptors through peer-checked Unix `SCM_RIGHTS`.
  Native code validates count/owner/mode/type/size/hash and copies only into its
  own private cache. Apple's import API owns placement in Apple's store; no
  project code directly writes an Apple attachment/database path.
- A 45-second preparation deadline prevents a slow import from later sending.
  Native code calls `sendMessage:` once. Exact outgoing iMessage GUID, every
  exact linked nonempty attachment GUID, and no recorded Apple error are
  required for sent. Lost/malformed/missing results remain uncertain; bounded
  authenticated status polling can resolve slow results without resubmission.
- Relay-owned phone outbound state migrates atomically from schema 1 to 2 for
  audio while preserving IDs/digests/states and resumable uploads. Staging is
  bounded to 512 MiB reserved bytes/64 uploads. New sessions prune uploads idle
  for 24 hours except executing work; terminal command identity is retained.
- Groups, SMS/MMS fallback, and reactions remain rejected. Stage 14 remains
  planned and unauthorized. Native preflight checks media separately; normal
  service startup still text-preflights independently so optional media failure
  cannot stop accepted text or incoming delivery.

## Current conversation-aware correction

- After the initial new-photo rejection, the operator reported `0.1.9`'s
  “The phone did not import the attachment. Nothing was sent.” This identifies
  `apple_media_import_missing`: no usable imported path, or the original cache
  path remaining, before the send call. Earlier corrections are in history.
- The operator's content-free probe confirmed iOS **15.1**, four messaging
  frameworks loaded, and the conversation-aware five-argument import ABI
  `@44@0:8@16B24B28@32B40`. The helper had used the older context-free call and
  resolved the chat afterward. API availability alone does not prove import.
- `0.1.10` validates the exact native chat and reply thread before import,
  passes the resolved chat GUID with original-file/internal-store flags, then
  revalidates that same destination/thread before the sole send. Preflight
  checks the observed ABI; no context-free/external-store fallback is used.
- The strengthened invented fixture reproduced the context-free missing import
  before the change. It now passes, including rejection of destination/thread
  changes during import. Physical success and the real API's internal reason
  for the old missing result remain unverified.
- A failed import writes at most 1024 bytes of content-free result-kind/path-
  relation/error-code metadata to native-owned `media-import.status`, mode
  0600. No identifiers, real paths, filenames, digests, or content are stored.
  Startup/next media command/removal clear it; diagnostic failure cannot change
  sending. Tests reject symlink/hardlink overwrite and verify cleanup/privacy.
- Only the native package changes at this step. The four Python files,
  schema 2, public wire, and existing kiosk error wording remain unchanged.

## Deployment, cleanup, and remaining gates

- The initial `0.1.8` source installation is `launcher.py`,
  `springboard_outbound.py`, `outbound_protocol.py`, and `outbound_state.py`.
  `native_sender/ATTACHMENTS.md` owns that baseline/schema-aware rollback.
  `native_sender/ATTACHMENT_CHAT_IMPORT.md` owns the current native-only `0.1.10`
  copy/install, preflight, service restart, staging cleanup, and immediate
  package rollback. It expects the installed helper to be `0.1.9`.
- Current packages/instructions/license/checksums are under
  `/tmp/be_more_attachment_chat_import_20261201/update/`; the matching archive is
  `/tmp/be_more_attachment_chat_import_20261201/bmo-attachment-chat-0.1.10.tar.gz`.
  Retain the `0.1.9` native-only bundle under
  `/tmp/be_more_attachment_import_fix_20261201/` for rollback.
  The initial source snapshot and rollback baseline remain under
  `/tmp/be_more_attachment_native_20261201/update/`; the same content is in
  `/tmp/be_more_attachment_native_20261201/bmo-attachments-0.1.8.tar.gz`.
- Keep the working `0.1.7` archive under
  `/tmp/be_more_reply_lookup_fix_20261201/packages/`. On rollback retain the new
  state/protocol reader for schema 2 and restore only the old executor/launcher
  and native helper. Do not reset/downgrade private databases.
- Remove upload staging after installation/preflight succeeds, retain source/
  package backups until all three physical attachment gates pass, and preserve
  configuration plus incoming/outbound history. The obsolete `0.1.6` Mac build
  was removed previously; phone cleanup has not been reported complete.
- No live phone access, deployment, microphone recording, physical send, or
  recipient playback was performed by this implementation. Device preflight,
  real Pi touch/capture/audio, photo/video/voice delivery and media-reply thread
  placement require operator verification. Stage 13 remains open.
- Reaction add, then remove, is the remaining implementation after attachment
  acceptance. Every new physical action needs its own exact reviewed target/
  content; an uncertain result never authorizes an automatic retry.

## Verification

- Existing BMO `.venv`: CPython 3.13.12; Pi target remains 3.13.5. With no kiosk
  runtime change at this step, the complete primary relay run
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider tests/test_imessage_*.py`
  passed **197 tests, 2 skipped, 52 subtests** in 10.03s. Optional local-snapshot
  tests skipped because ignored snapshots were unavailable. The last full BMO
  run (912 tests/2 skips/10037 subtests) is the unchanged `0.1.9` checkpoint.
- Existing phone `.venv`: CPython 3.9.6; deployed target remains 3.9.9. Final
  `.venv/bin/python -B -m unittest discover -s tests -q` passed **141 tests**
  in 2.795s. Runs used local socket access for invented fixtures, never the
  phone. Two focused phone tests passed before full verification.
- Narrow checks ran before full suites. Coverage includes shared audio wire
  bytes, durable reservation/replay/lost results, real local descriptor passing,
  invented native import/message/reply/voice/video/timeout paths, exact joined
  evidence, schema migration/rollback, staging expiry/capacity, cancellation,
  source integrity, recorder lifecycle, and real QML controls/GUI-thread routing.
  A native retained-handle leak was caught with a weak-reference check and fixed
  using typed ARC alloc/init; the original new-text path was preserved.
- Package `0.1.10` built with existing Theos/ldid for arm64 and arm64e. Build
  outputs, module cache, and staging stayed under the task's `/tmp` directory.
  No external dependency was added/upgraded/removed. UniformTypeIdentifiers is
  a system framework compatible with the existing iOS 15 minimum.
- Composer/voice/review were rendered and inspected at 800x420 with invented
  content. Capture is mocked in tests; synthetic WAV-to-Opus-CAF encoding was
  exercised with the installed ffmpeg. Primary tests include
  `tests/test_imessage_outbound_attachments.py` and its QML probe, existing
  outbound/runtime contracts, and phone `tests/test_springboard_attachments.py`
  plus `tests/native_attachments.m`.
- Current logs: `/tmp/be_more_attachment_chat_bmo_relay.log`,
  `/tmp/be_more_attachment_chat_phone_full.log`, and
  `/tmp/be_more_attachment_chat_native_build.log`. The expected pre-fix
  context-free import regression failure is in
  `/tmp/be_more_attachment_chat_regression_before.log`.
  Earlier `0.1.8`/`0.1.9` verification and the corrected startup crash remain in
  [Stage 13 history](history/stage_13.md).

## Issue-list and continuation notes

`docs/issues/Issues.txt` remains an existing locally excluded operator list.
Keyboard/dictation is still shared input backlog; recording a voice attachment
is distinct from dictation. Address-book work remains Stage 14, and other
plugin issues remain separate.

Do not read/edit private configuration, credentials, relay messages, or
attachments during agent work; use tracked examples and invented fixtures.
Apple storage/evidence stays read-only except through the explicitly confirmed
native messaging APIs. No live phone action is implied by local implementation.
Current contracts are in `overview.md`, `architecture.md`,
`components/production_outbound.md`, and `api/outbound_protocol.md`.
