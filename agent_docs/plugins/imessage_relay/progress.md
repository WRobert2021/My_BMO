# iMessage Relay Progress

current_stage: 13
current_chapter: Stage 13 attachment replies, recipient playback, and final acceptance
state: stage_13_video_sending_reported_working_acceptance_matrix_open
next_action: Verify photo/video/recorded-voice replies reference the exact original message on the recipient device, then confirm video sound/sync and full voice playback/duration. Finish the applicable text/media duplicate/lost-response/restart/offline/failure-isolation/cancellation/cleanup matrix before closing Stage 13. Reactions remain Stage 16; Stages 14–17 remain future implementation gates.
last_verified: 2026-12-03
last_physical_acceptance: 2026-12-03
physical_acceptance_provenance: operator now reports videos sending, alongside earlier text/reply/photo/recorded-audio and voice-runtime acceptance; no independent new GUID/thread/recipient playback audit; full earlier new-text evidence is 2026-10-02
last_operator_report: 2026-12-03, videos are now sending; move on from the video failure diagnosis. This closes the reported video-send blocker. Exact new/reply coverage, installed versions, recipient playback/sync, and media-reply placement were not detailed.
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
| 13 | in progress | text/replies/photo/video/recorded-audio sends reported working; recipient playback, media-reply placement, and applicable failure/cleanup checks remain; reactions deferred |
| 14 | planned | one sender-based conversation with retained incoming/outgoing history; future implementation |
| 15 | planned | independent Address Book BMO menu app/plugin; optional neutral name lookup for relay |
| 16 | planned | native/UI outbound reaction add/remove for exact source-message parts |
| 17 | planned | media controls, message speech, and kiosk-only deletion/retrieval polish; contact lookup optional |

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
- After the 250 ms buffering correction, the operator reported recorded-audio
  sending and Hey BMO activation working. The supplied log confirms native-rate
  voice capture and wake score 0.82, then entry into core adaptive recording.
  Recipient playback/duration and media-reply placement were not audited.
- On 2026-12-03 the operator reported the ordinary request-capture correction
  working. This closes the reported post-wake recording blocker without
  claiming a new independent device trace or full stability matrix.
- Later on 2026-12-03 the operator reported videos now sending and moved on
  from the video diagnosis. This accepts reported video sending; exact media-
  reply placement, recipient playback/sync, and the final matrix remain open.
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
  and the existing ffmpeg/libopus encoder converts WAV to Opus CAF. Recording/
  send success is now operator-reported; recipient playback/duration remains
  unverified.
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
- Groups, SMS/MMS fallback, and outbound reactions remain rejected. Reactions
  move to Stage 16; incoming tapback display stays accepted. Stages 14–17 are
  planned only. Native preflight checks media separately; normal
  service startup still text-preflights independently so optional media failure
  cannot stop accepted text or incoming delivery.

## Kiosk upload recovery

The kiosk permits three cancellable upload recoveries per blob, reopening the
same signed session and resuming at its exact durable offset. Certificate/ACK/
authentication/source failures stop; exhausted uploads have specific errors.
Command execution retains one attempt and terminal uncertainty. The operator
now reports videos sending, closing that reported blocker. The exact former
transport failure and installed versions were not independently established.
Earlier failures and candidate checks are in [history](history/stage_13.md).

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
  reported, as are recorded-audio and now video sending. Recipient playback/
  sync and media-reply placement remain open. Prior candidate history is opt-in
  below.

## Remaining Stage 13 work

- **Scope revision:** outbound reaction add/remove is deferred to Stage 16 and
  does not block Stage 13. Existing protocol/state scaffolding and incoming
  tapbacks are retained; no runtime behavior changed for this planning update.
- **Attachment replies and recipient playback:** confirm photo/video/recorded-
  voice replies reference the exact original message, received videos play
  fully with sound in sync, and received voice clips play for their full
  duration. Basic photo/video/recorded-audio sends are operator-reported working.
- **Final applicable-path matrix:** duplicate/lost-response/restart/offline,
  failure isolation, cancellation/cleanup, and terminal uncertainty. Local
  coverage already passes; remaining real-device text/reply/media cases
  must be closed before Stage 13 acceptance. Retain rollback artifacts until
  the media gates pass.
- The ordinary request-capture correction is now operator-accepted. Its
  implementation/lifecycle is in the [capture guide](../../shared/microphone_capture.md)
  and completed evidence in [history](history/stage_13.md). No runtime change
  is needed merely to record this acceptance.

## Deployment, cleanup, and remaining gates

- The current upload-recovery correction is kiosk-only (`outbound/media.py`
  and `bmo/qt/views/imessage_relay.py`); no phone Python/native package or
  private configuration change was involved. The latest video-send report is
  working; recording this acceptance requires no deployment.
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
  real Pi touch/capture/audio, recipient media playback/sync, and media-reply
  thread placement require operator verification. Stage 13 remains open.
- After Stage 13 acceptance, Stage 14 is the planned sender-conversation UI;
  Stage 15 owns the independent Address Book, Stage 16 outbound reactions, and
  Stage 17 the former polish work. The [roadmap](roadmap.md) defines their gates.
  Every new physical action needs an exact reviewed target/content; uncertainty
  never authorizes an automatic retry.

## Verification

- Existing BMO `.venv`: CPython 3.13.12; Pi target remains 3.13.5.
  `.venv/bin/python -m pytest -q tests/test_imessage_outbound.py
  tests/test_imessage_outbound_attachments.py --tb=short` passed **68 tests,
  36 subtests** in 8.60s. Initial lost-ACK/new/reply/UI regression subtests
  failed against the old behavior before implementation.
- Full `.venv/bin/python -m pytest -q --tb=short` passed **965 tests,
  2 skipped, 10055 subtests** in 29.87s. Existing optional snapshot skips are
  unchanged. Detailed output: `/tmp/be_more_pytest_video_upload.log`;
  focused output: `/tmp/bmo-video-outbound-complete.log`.
- An independent real-loopback TLS check used the phone's HTTP application,
  invented 8 MiB bytes, temporary state/test certificates, and a non-Apple
  executor. Two dropped durable chunk ACKs recovered to exactly one execution.
  Primary tests also cover a real HTTP disconnect, final/session ACK loss,
  bounded exhaustion/manual resume, cancellation, certificate/rejected/invalid
  replies, source mutation, and no execution retry after command-response loss.
- No phone source/native/dependency/configuration changed or live phone action
  was performed. Last standalone phone suite remains **145 tests**; the helper
  was not rebuilt for this kiosk correction. Earlier native, UI, shared-
  microphone, and request-capture checks are in [history](history/stage_13.md).
  Recipient playback/threading and the full device failure matrix remain
  operator checks; local tests do not establish the former transport failure.
- The latest acceptance update changes documentation only. Runtime suites
  were not rerun; relative documentation links and `git diff --check` were
  checked for this update.

## Issue-list and continuation notes

`docs/issues/Issues.txt` remains an existing locally excluded operator list.
Keyboard/dictation is still shared input backlog; recording a voice attachment
is distinct from dictation. Sender conversation grouping is Stage 14; the
Address Book moves to its own BMO app/plugin in Stage 15. The relay uses only
optional neutral lookups and owns no contact store/UI. Other plugin issues
remain separate. No Address Book plugin is implemented or registered yet.

Do not read/edit private configuration, credentials, relay messages, or
attachments during agent work; use tracked examples and invented fixtures.
Apple storage/evidence stays read-only except through the explicitly confirmed
native messaging APIs. No live phone action is implied by local implementation.
Current contracts are in `overview.md`, `architecture.md`,
`components/production_outbound.md`, and `api/outbound_protocol.md`.
