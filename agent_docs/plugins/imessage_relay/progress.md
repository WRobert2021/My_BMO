# iMessage Relay Progress

current_stage: 13
current_chapter: photo, video, and recorded voice sending
state: attachment_candidate_0_1_8_locally_verified_deployment_pending
next_action: Deploy the frozen phone update using native_sender/ATTACHMENTS.md, reload SpringBoard, pass content-free preflight, restart the phone relay, and update/restart the kiosk. Separately review and physically verify one photo, video, and recorded voice message including playback/thread placement. Then implement reaction add/remove. Keep rollback artifacts until all media gates pass.
last_verified: 2026-12-01
last_physical_acceptance: 2026-12-01
physical_acceptance_provenance: operator reported replies working; full earlier new-text evidence is 2026-10-02

## Stage index

| Stage | State | Result / gate |
| --- | --- | --- |
| 0–7 | complete | schema, parser, queue, receiver, simulation, reconciliation, and attachment protocol accepted |
| 8 | complete | authorized read-only live discovery accepted |
| 9 | complete | manual physical iPhone-to-kiosk delivery matrix accepted |
| 10 | complete | opt-in kiosk receiver/UI lifecycle accepted |
| 11 | complete | plugin package consolidation and full physical suite accepted |
| 12 | complete | event-driven incoming phone push, kiosk presentation, maintenance, and physical acceptance passed |
| 13 | in progress | new text physically accepted; replies reported working after lookup correction; photo/video/recorded-voice candidate locally verified; physical attachment gates and reactions remain open |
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

- Candidate `0.1.8` implements one-recipient new/reply attachment sending.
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

## Deployment, cleanup, and remaining gates

- Phone source changes are `launcher.py`, `springboard_outbound.py`,
  `outbound_protocol.py`, and `outbound_state.py`, plus helper `0.1.8`.
  The phone project's `native_sender/ATTACHMENTS.md` owns guarded copy/install,
  preflight, service restart, staging cleanup, and schema-aware rollback.
- Frozen files, both packages, checksums, instructions, and license are under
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

- Existing BMO `.venv`: CPython 3.13.12; Pi target remains 3.13.5. Final full
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider` passed
  **911 tests, 2 skipped, 10030 subtests** in 23.23s. The optional local-snapshot
  tests skipped because their ignored snapshots were unavailable.
- Existing phone `.venv`: CPython 3.9.6; deployed target remains 3.9.9. Final
  `.venv/bin/python -B -m unittest discover -s tests -q` passed **140 tests**.
  After containing native fixture cleanup in the Python temporary directory,
  the handoff run passed 137 tests; three socket fixtures were blocked by
  sandbox bind permissions and passed when rerun directly with local socket
  access. No test was skipped or weakened to resolve these restrictions.
- Narrow checks ran before full suites. Coverage includes shared audio wire
  bytes, durable reservation/replay/lost results, real local descriptor passing,
  invented native import/message/reply/voice/video/timeout paths, exact joined
  evidence, schema migration/rollback, staging expiry/capacity, cancellation,
  source integrity, recorder lifecycle, and real QML controls/GUI-thread routing.
  A native retained-handle leak was caught with a weak-reference check and fixed
  using typed ARC alloc/init; the original new-text path was preserved.
- Package `0.1.8` built with existing Theos/ldid for arm64 and arm64e. Build
  outputs, module cache, and staging stayed under the task's `/tmp` directory.
  No external dependency was added/upgraded/removed. UniformTypeIdentifiers is
  a system framework compatible with the existing iOS 15 minimum.
- Composer/voice/review were rendered and inspected at 800x420 with invented
  content. Capture is mocked in tests; synthetic WAV-to-Opus-CAF encoding was
  exercised with the installed ffmpeg. Primary tests include
  `tests/test_imessage_outbound_attachments.py` and its QML probe, existing
  outbound/runtime contracts, and phone `tests/test_springboard_attachments.py`
  plus `tests/native_attachments.m`.
- Full logs: `/tmp/be_more_attachment_bmo_full_verified.log`,
  `/tmp/be_more_attachment_phone_full_final.log`, and
  `/tmp/be_more_attachment_native_build_final.log`. The earlier startup crash
  was recorded as exit 139 in `/tmp/be_more_attachment_bmo_full_final.log`;
  it was investigated and corrected, not ignored or skipped.
  Handoff phone logs are `/tmp/be_more_attachment_phone_full_handoff.log`
  and `/tmp/be_more_attachment_phone_socket_handoff.log`.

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
