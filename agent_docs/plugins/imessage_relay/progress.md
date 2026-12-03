# iMessage Relay Progress

current_stage: 13
current_chapter: exclusive configured microphone capture and wake input diagnosis
state: shared_microphone_capture_locally_verified_pi_update_pending
next_action: Stop BMO, update all eight runtime/UI files listed in shared/microphone_capture.md, preserve the existing trained wakeword.onnx, and restart. Test wake activation before recording; if it fails, collect the new bounded Wake input summary. Record/STOP/LISTEN, discard/close, and verify wake resumes before a separately reviewed one-shot send. No iPhone/dependency update. Video/voice/media-reply gates and reactions remain open.
last_verified: 2026-12-02
last_physical_acceptance: 2026-12-02
physical_acceptance_provenance: operator reported photo sent without error after 0.1.12 procedure; exact installed version/GUID/recipient receipt not independently inspected; full earlier new-text evidence is 2026-10-02
last_operator_report: 2026-12-02, recording fails or never finishes after STOP; Hey BMO fails immediately after restart before recording; the operator reports it worked previously and recalls an earlier short-audio-window bug; current model provenance is unknown
device_api_evidence: iOS 15.1; operator's read-only probe confirms ChatKit media/composition/conversation methods and signatures on 2026-12-02

## Stage index

| Stage | State | Result / gate |
| --- | --- | --- |
| 0–7 | complete | schema, parser, queue, receiver, simulation, reconciliation, and attachment protocol accepted |
| 8 | complete | authorized read-only live discovery accepted |
| 9 | complete | manual physical iPhone-to-kiosk delivery matrix accepted |
| 10 | complete | opt-in kiosk receiver/UI lifecycle accepted |
| 11 | complete | plugin package consolidation and full physical suite accepted |
| 12 | complete | event-driven incoming phone push, kiosk presentation, maintenance, and physical acceptance passed |
| 13 | in progress | text/replies and photo success reported as below; 0.1.12 native identity validation; shared mic/recorder correction locally verified, Pi retest pending; video/voice/media-reply gates and reactions remain open |
| 14 | planned | media controls, speech, contacts, and kiosk-only deletion/retrieval polish; not authorized |

## Accepted baseline

- New single-recipient text passed exact outgoing-GUID, phone-history, and
  recipient-receipt checks on 2026-10-02 with helper `0.1.5`.
- After receiving the `0.1.7` reply correction/update procedure, the operator
  reported “replies are working” on 2026-12-01. New device/version/GUID/thread/
  receipt details were not independently inspected. This accepts reported
  reply functionality, not the complete Stage 13 matrix.
- After receiving the `0.1.12` native registered-file update procedure, the
  operator reported a picture sent without error on 2026-12-02. This records
  reported photo functionality; exact installed version, outgoing GUID, phone
  history, and recipient receipt were not independently inspected.
- Deployment, lookup correction, earlier checks, and retired experiments are in
  [Stage 13 history](history/stage_13.md). The current implementation does not
  reuse any consumed physical-send authorization.

## Current attachment candidate

The operator requested photo, video, and audio sending, then clarified audio as
**microphone recording**, not existing audio-file selection. This expands the
written Stage 13 scope to recorded voice.

- Candidate `0.1.12` retains one-recipient new/reply attachment sending from `0.1.8`.
  The kiosk selects up to ten photos/videos (512 MiB total), previews them,
  accepts an optional caption, and shows exact recipient/attachment review.
- Voice has explicit record, stop, listen, discard, and re-record controls,
  bounded to five minutes and sent alone without a caption. The plugin owns
  the explicit capture worker and private WAV; a neutral runtime provider uses
  the configured input exclusively. Duration comes from captured samples,
  and the existing ffmpeg/libopus encoder converts WAV to Opus CAF. Audible Pi
  recording and iPhone voice playback/duration remain unverified.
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

## Current registered-file validation

- The operator's `0.1.11` diagnostic is ChatKit/registered_file/media_object/
  outside/apple_media_import_outside_store. The native object/registration path
  was reached; a hardcoded permanent-SMS-store prefix stopped verification
  before file ownership/bytes were checked. The actual folder was not exposed.
  No send occurred on that attempt. The later operator-reported photo success
  followed the `0.1.12` procedure; private path/owner/hash data was not inspected.
- The permanent-directory requirement was an implementation assumption.
  `0.1.12` binds authorization to the native transfer GUID created by this
  exact ChatKit composition, native-process file ownership, safe permissions,
  exact approved size/hash, and stable file identity. Public commands still
  contain no path. Merely naming a file cannot authorize it.
- Registered paths must be absolute and outside the entire helper cache,
  including renamed copies. Open read-only/nonblocking/no final symlink
  following; require regular file, owner-readable, no group/world write, and
  owner matching native/mobile UID. Missing/native-mismatched/unsafe files fail
  before hashing. Size/hash and device/inode/owner/group/mode/mtime must match.
- The private in-memory identity snapshot is rechecked after `canSendMessage:`
  immediately before the final deadline and sole send. Native GUID/path,
  destination/thread, message identity/audio flag, and outgoing evidence gates
  remain. No direct Apple-store write, permission change, or automatic retry.
- Version-3 mode-0600 diagnostics add only boolean/null check outcomes to bounded
  API/stage/result/path-relation/error enums. No real path/name, IDs, owner UID,
  inode, size, digest, or content is logged. Earlier diagnostic versions remain
  history. Diagnostic failure cannot affect sending.
- The registered-outside-SMS positive regression failed with `0.1.11` before
  the change. New tests retain cache/preview/missing/symlink rejection, add
  owner/permission/type policy, size and same-size hash failures, renamed helper
  copies, and post-verification metadata changes at `canSendMessage:`. This is
  local evidence, not physical delivery/receipt/playback acceptance.
- ChatKit APIs/call shapes, owned mobile cache lifecycle, public wire/schema 2,
  four phone Python files remained unchanged by that native correction. The API
  signatures were operator-verified on iOS 15.1. Photo success is now operator-
  reported; video/voice/media-reply gates remain open. Prior candidate history
  is opt-in below.

## Current Pi microphone correction

- The operator reports STOP fails/does not finish and wake activation fails
  before recording. The earlier overflow-only fix did not restore functionality.
  Previous Qt/FFmpeg lines indicated recorder startup; they did not prove audio
  capture, a phone error, or that device contention caused the live failure.
- Source inspection found independent Qt-default voice capture with no device
  handoff from the configured PortAudio wake listener. The neutral
  `bmo.audio_input` provider now supplies the configured device to a plugin-owned
  recording worker. It yields wake/adaptive/PTT capture cooperatively, bounds
  ownership waiting, and cancels by consumer event, menu scope, or shutdown.
  Continuous modes yield without spinning. Stop/error/close return device access.
- Voice finalizes from actual samples, with explicit starting/stopping states,
  a five-minute bound, and no Qt duration-signal dependency. Empty/all-zero/
  interrupted captures fail before review; private generated files are cleaned.
  Missing providers visibly disable voice while text/photos/incoming remain.
- Preserve the existing trained model and threshold. The installer defaults to
  Hey Jarvis only when no valid model exists; the operator says Hey BMO worked
  before, so phrase mismatch is not established. The 80 ms accumulation fix
  remains (44100 Hz/1024 reads still produce 16000 Hz/1280 model samples).
  One bounded Wake input diagnostic after 25 chunks reports signal peak,
  sample rates/window size, max score, and slowest inference without audio,
  model paths, or message data. It will distinguish the remaining Pi failure.
- All local captures use invented PCM/fake devices. Physical wake recognition,
  microphone audibility, and driver behavior remain unverified. The shared
  [capture contract and update checklist](../../shared/microphone_capture.md)
  lists all eight runtime/UI files; updating only speech.py is insufficient.

## Deployment, cleanup, and remaining gates

- The initial `0.1.8` source installation is `launcher.py`,
  `springboard_outbound.py`, `outbound_protocol.py`, and `outbound_state.py`.
  `native_sender/ATTACHMENTS.md` owns that baseline/schema-aware rollback.
  `native_sender/ATTACHMENT_REGISTERED_FILES.md` owns the current native-only `0.1.12`
  copy/install, preflight, service restart, staging cleanup, and immediate
  package rollback. It expects the installed helper to be `0.1.11`; the new
  photo-success report follows that procedure, so do not reinstall for this
  kiosk-only microphone correction.
- Current packages/instructions/license/checksums are under
  `/tmp/be_more_registered_media_20261202/update/`; the matching archive is
  `/tmp/be_more_registered_media_20261202/bmo-registered-media-0.1.12.tar.gz`.
  Retain the `0.1.11` bundle under `/tmp/be_more_chatkit_attachments_20261202/`
  for immediate rollback, plus the `0.1.10` bundle under
  `/tmp/be_more_attachment_chat_import_20261201/` and
  the earlier `0.1.9` bundle under `/tmp/be_more_attachment_import_fix_20261201/`.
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
  real Pi touch/capture/audio, photo recipient evidence, video/voice delivery and media-reply thread
  placement require operator verification. Stage 13 remains open.
- Reaction add, then remove, is the remaining implementation after attachment
  acceptance. Every new physical action needs its own exact reviewed target/
  content; an uncertain result never authorizes an automatic retry.

## Verification

- Existing BMO `.venv`: CPython 3.13.12; Pi target remains 3.13.5. The shared
  microphone/runtime/UI contract required the full suite. With
  `PYTHONDONTWRITEBYTECODE=1`,
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider` passed
  **938 tests, 2 skipped, 10043 subtests** in 23.71s. The optional ignored-
  snapshot tests remain skipped. No dependency changed.
- Narrow `tests/test_audio_input.py tests/test_speech.py
  tests/test_imessage_outbound_attachments.py` passed **53 tests, 18 subtests**
  in 3.25s. Final shared-microphone contracts passed **15 tests, 2 subtests**
  in 1.14s before the final full run. Five restricted-loopback relay fixtures
  initially failed; rerunning those exact tests with local socket access
  passed **5/5**, followed by the successful full suite. The earlier overflow-
  only checkpoint and its expected pre-fix failures are historical.
- The earlier complete primary relay run passed **197 tests, 2 skipped,
  52 subtests** in 10.12s for the native `0.1.12` correction. The current full
  suite above includes those contracts; no phone runtime change was needed
  for the subsequent Pi microphone correction.
- Existing phone `.venv`: CPython 3.9.6; deployed target remains 3.9.9. Last
  `.venv/bin/python -B -m unittest discover -s tests -q` passed **145 tests**
  in 2.835s. Runs used local socket access for invented fixtures, never the
  phone. The native fixture and four metadata-inspector tests passed before
  full verification.
- Narrow checks ran before full suites. Coverage includes shared audio wire
  bytes, durable reservation/replay/lost results, real local descriptor passing,
  invented native import/message/reply/voice/video/timeout paths, exact joined
  evidence, schema migration/rollback, staging expiry/capacity, cancellation,
  source integrity, recorder lifecycle, and real QML controls/GUI-thread routing.
  A native retained-handle leak was caught with a weak-reference check and fixed
  using typed ARC alloc/init; the original new-text path was preserved.
- Package `0.1.12` built with existing Theos/ldid for arm64 and arm64e. Build
  outputs, module cache, and staging stayed under the task's `/tmp` directory.
  No external dependency was added/upgraded/removed. UniformTypeIdentifiers is
  a system framework compatible with the existing iOS 15 minimum. ChatKit is
  dynamically loaded only for media; its selected APIs were confirmed on the
  operator's iOS 15.1 phone. No Raspberry Pi dependency changed.
- The current kiosk composer/voice/review were rendered/inspected at 800x420
  with invented content. QML checks cover provider absence, starting/stopping,
  ready/re-record/listen, review, and explicit send actions; photo/voice controls
  fit. Capture uses fake devices/PCM in tests; synthetic WAV-to-Opus-CAF encoding was
  exercised with the installed ffmpeg. Primary tests include
  `tests/test_imessage_outbound_attachments.py` and its QML probe, existing
  outbound/runtime contracts, and phone `tests/test_springboard_attachments.py`
  plus `tests/native_attachments.m`.
- Current logs: `/tmp/be_more_shared_microphone_full_20261202.log`,
  `/tmp/be_more_shared_microphone_focused_20261202.log`,
  `/tmp/be_more_shared_microphone_contracts_20261202.log`, and
  `/tmp/be_more_shared_microphone_loopback_20261202.log`. The initial restricted
  run is `/tmp/be_more_shared_microphone_narrow_20261202.log`. Previous native
  checks use `/tmp/be_more_registered_media_*_20261202.log`; prior checks/
  failures remain in [Stage 13 history](history/stage_13.md).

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
