# Archived Stage 13 Investigation and Activation Record

This file preserves superseded evidence. It does not override the current
architecture, progress, or outbound component documentation.

## Foundation and retired standalone adapters

Stage 13 began after Stage 12 incoming acceptance. The kiosk and phone first
implemented strict canonical text/media/reaction commands, authenticated
command/status/media endpoints, durable duplicate prevention, private media
staging, and invented cross-runtime tests.

Read-only phone inspection found the IMCore, IMFoundation,
IMSharedUtilities, ChatKit, IDS, Foundation, and libobjc surfaces in the dyld
shared cache. A Python `ctypes` automation sender could initialize and connect
to IMDaemon, but four separately authorized text attempts produced no outgoing
message. The first exposed an invalid non-null-return success assumption; the
later attempts ended terminal `uncertain` with no exact outgoing evidence.
Their command IDs and authorizations remain consumed.

Direct IMCore probes then proved that changing UID or negotiating capability
values in a standalone Python process did not provide a sendable iMessage
account. Method-replacement, explicit-daemon-connection, account-monitor, and
mobile-broker candidates all failed closed during content-free preflight or
were retired during review. None is the current production boundary.

## Selected SpringBoard boundary

The accepted design is a rootless Theos helper injected only into SpringBoard,
with a narrow Python client under `pi-bmo`. Deployment iterations established:

- Apple's user database cannot resolve the Procursus-only account, so a
  trusted installer-created mode-`0000` marker carries its numeric UID/GID.
- The fully resolved rootless bootstrap path exceeds Darwin `sun_path`; the
  socket therefore uses `/var/jb/var/run/bmo-phone-relay/outbound.sock`.
- The socket directory is `mobile:pi-bmo` mode `2710`, the socket is `0660`,
  and SpringBoard validates `LOCAL_PEERCRED` against the marker.
- Account readiness is bounded to five seconds and accepts only a sendable
  iMessage account from active/logged-in/connected/operational collections.
- Version `0.1.5` adds exact selector readiness, constructs Apple text as
  `NSAttributedString`, and marks the validated E.164/email handle canonical.

ElleKit `1.2`, package `0.1.5`, the production launchd definition, and exact
sudoers rules were installed. Content-free preflight returned `ready` and the
normal incoming/outbound phone service remained running.

## First accepted production text

After a separate exact authorization, the kiosk outbound gate was enabled with
the private-safe configurator. The user reviewed and released one new
single-recipient text through the kiosk UI exactly once. The phone durably
reserved the command, SpringBoard invoked `sendMessage:`, and the relay found
the generated outgoing GUID through a bounded read-only query. The message
appeared in the phone conversation and the recipient confirmed delivery.

That authorization is consumed. Recipient and message content are deliberately
absent from tracked documentation. Reply, media, reactions, and every later
physical message remain independently gated.

## Historical verification milestones

- Invented Python 3.13 kiosk-to-Python 3.9 phone text/media/reaction loopback
  passed with durable replay and lost-ACK behavior.
- The complete current phone suite reached 103 passing tests.
- The current kiosk iMessage suite reached 165 passing, 2 skipped, and 34
  passing subtests.
- The rootless native package built for `arm64` and `arm64e`.

Earlier intermediate test totals, failed experimental selectors, and manual
shell transcripts were diagnostic checkpoints only and are intentionally not
active continuation instructions.

## Explicit reply chapter — 2026-12-01

The following deployment/lookup notes were moved from active progress after
the operator reported that replies were working. Their pending deployment,
acceptance, and artifact-retention wording describes the earlier checkpoint.

## Deployment checkpoint — operator verified 2026-12-01

- Pre-install checks confirmed `pi-bmo` UID 1002/GID 1001 and helper `0.1.5`.
  Both updated Python files were installed and the native package upgraded to
  `0.1.6`; the operator reloaded SpringBoard afterward.
- The updated `springboard-preflight` returned
  `{"error_code":null,"state":"ready"}`. Relay start/status reported running,
  and `dpkg-query` reported `0.1.6` after the reload.
- The four uploaded copies and `/var/mobile/bmo-reply-0.1.6` staging directory
  were removed successfully. Keep `/var/mobile/bmo-reply-backup-before-0.1.6`
  and the Mac build directory until physical reply acceptance succeeds.
- The operator confirmed the kiosk has the updated BMO code and was restarted.
  A later reply attempt failed after a pause with “The original message is no
  longer available on the phone.” The operator confirmed the messages remain
  visible. This is a failed acceptance attempt, not proof of deletion or send
  acceptance; no private message contents or IDs were inspected.

## Reply lookup correction — local 2026-12-01

- A Foundation/GCD reproduction extracted the actual `0.1.6` lookup function
  and supplied an invented existing source through a main-queue callback.
  The function timed out and returned missing before the callback could run.
  Its enclosing main-queue block prevented that callback from executing; a
  nested run loop did not fix queue re-entry. The operator's reported pause is
  consistent with this defect; the exact live failing branch was not inspected.
- Candidate `0.1.7` starts history loading on the main queue and waits only on
  the socket worker. It returns successful lookup preparation to the main
  queue once. Expired/duplicate callbacks are discarded and cannot send.
- The exact read-only database source/chat/recipient check remains. Native
  code validates the loaded GUID, sender, direction/type, existing chat, sole
  recipient, account, and routing without requiring the independently loaded
  message to occupy IMChat's cache. Missing/mismatched/ambiguous targets still
  fail before sending; uncertainty and duplicate prevention are unchanged.
- Database access/query failures, native lookup errors, and timeouts now have
  separate content-free codes. Kiosk messages no longer claim deletion.
- Only phone `springboard_outbound.py` and the new helper package need copying;
  `launcher.py` is unchanged from the installed reply update. The phone project's
  `native_sender/README.md` contains guarded Mac copy, phone backup/install,
  preflight, staging cleanup, and rollback instructions. No device connection,
  deployment, or send was performed by this local correction.

### Operator-reported result

After receiving the guarded `0.1.7` copy/install/preflight/cleanup procedure,
the operator reported “replies are working.” This records working physical
reply behavior as reported by the operator. No new terminal output, message
content, exact GUID, thread, recipient receipt, or device version was
independently inspected. Stage 13 media and reaction acceptance remains open.

## Reply verification baseline before attachments

### Local reply checks

- On 2026-12-01, the existing kiosk-project `.venv` used CPython 3.13.12;
  the Raspberry Pi deployment target remains Python 3.13.5.
- Focused outbound/view checks: `44 passed, 19 subtests passed` using
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider tests/test_imessage_outbound.py tests/test_imessage_runtime.py::IMessageRuntimeViewTests`.
- Complete BMO suite: `891 passed, 2 skipped, 10025 subtests passed` using
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider` with loopback
  access. Both optional local-snapshot tests skipped because their ignored
  snapshots were unavailable. Test subprocesses used `PYTHONDONTWRITEBYTECODE=1`.
- Complete phone suite: `122 tests` passed under its existing CPython 3.9.6
  `.venv`, using `.venv/bin/python -B -m unittest discover -s tests -q`.
  Coverage includes the shared canonical reply vector, authenticated durable
  reservation, duplicates/conflicts, missing targets, lost response/restart,
  exact outgoing evidence, 18 executable invented native context checks, and
  13 native asynchronous lookup checks (main/worker/synchronous completion,
  duplicates, missing source, exception, delayed callback, expiry before start,
  and main-thread misuse). The focused phone run passed 28 tests before the
  additional native-failure propagation test; the full run includes that test.
- Package `0.1.7` built with Theos/`ldid` for `arm64` and `arm64e`; output is
  `/tmp/be_more_reply_lookup_fix_20261201/packages/com.bmo.imessage-relay.sender_0.1.7_iphoneos-arm64.deb`.
  Theos data, package output, and module cache were redirected under that task
  directory. The previous `0.1.6` task build was removed after working replies
  were reported; the `0.1.7` artifact remains. No runtime dependency
  was added or upgraded. Full logs are `/tmp/be_more_reply_lookup_fix_bmo_pytest.log`,
  `/tmp/be_more_reply_lookup_fix_phone_tests.log`, and
  `/tmp/be_more_reply_lookup_fix_native_build.log`.
- Composer and confirmation were rendered and inspected at the hosted view's
  800x420 size with invented content. Real Pi touch/audio and physical phone
  reply/thread behavior were not independently inspected by the agent. The
  operator subsequently reported working replies on 2026-12-01. Local tests
  and builds alone do not authorize deployment or sending.

## Initial attachment candidate 0.1.8 (local checkpoint, not accepted)

Photo/video and recorded-voice composition, hashing/conversion, authenticated
staging, native descriptor import, and exact linked evidence were implemented
on 2026-12-01. BMO passed 911 tests, two optional snapshot skips, and 10030
subtests; the phone passed 140 tests; arm64/arm64e packaging succeeded.
The QML views were rendered at 800x420 with invented media. A full-suite
startup-order crash (exit 139) was corrected by deferring dispatch QObject
creation until a Qt application exists; final checks passed without skipping
the affected tests. Native fixture temporary directories were later contained
under Python's owner; three sandbox-blocked socket tests passed on direct rerun.
Logs remain under `/tmp/be_more_attachment_bmo_full_verified.log`,
`/tmp/be_more_attachment_phone_full_final.log`,
`/tmp/be_more_attachment_native_build_final.log`,
`/tmp/be_more_attachment_bmo_full_final.log` (the corrected crash),
`/tmp/be_more_attachment_phone_full_handoff.log`, and
`/tmp/be_more_attachment_phone_socket_handoff.log`.

The operator then reported a **new photo** rejected with
`apple_media_import_failed`. No attachment physical gate was accepted.
The generic code did not reveal which native import check failed. Current
progress owns the locally reproduced original-source/path-alias corrections
and helper `0.1.9`; the initial `0.1.8` update artifacts remain for rollback.

## Original-file/path correction 0.1.9 (not physically accepted)

The first attachment correction selected the original local file, normalized
both sides of the store containment check, and distinguished seven pre-send
failure stages. An original-only fixture failed before the change, and an
unresolved-root mutation separately failed the alias case. BMO's full suite
passed 912 tests, two optional snapshot skips, and 10037 subtests in 24.42s;
the phone passed 141 tests in 2.884s; arm64/arm64e packaging succeeded.
Logs are `/tmp/be_more_attachment_import_bmo_full.log`,
`/tmp/be_more_attachment_import_phone_full.log`,
`/tmp/be_more_attachment_import_native_build.log`, and
`/tmp/be_more_attachment_import_regression_before.log` (expected pre-fix failure).

The operator subsequently reported “The phone did not import the attachment.
Nothing was sent.” (`apple_media_import_missing`). This did not establish
attachment acceptance. A content-free runtime probe confirmed iOS 15.1,
Foundation/IMFoundation/IMCore/IMDPersistence loaded, and the five-argument
conversation-aware import encoding `@44@0:8@16B24B28@32B40`. The old helper used
the context-free call before resolving its chat. Current progress owns the
`0.1.10` conversation-aware correction and remaining physical gates. The
`0.1.9` bundle is retained as the immediate rollback, not a working media sender.

## Conversation-aware persistence candidate 0.1.10 (physically failed)

The candidate passed 141 phone tests, 197 relay tests/two optional snapshot
skips/52 subtests, and arm64/arm64e build. It added destination/thread checks
before and after a contextual persistence call plus content-free diagnostics.
The operator then supplied `{api: contextual, result: nil, path: source,
error_code: apple_media_import_missing, version: 1}`, repeated on 2026-12-02.
This confirms no imported path and no send, not another physical attempt for
each repeated report. The internal cause remains unknown. Prior fake quality-
flag/conversation models did not establish actual Apple behavior and must not
be treated as proof of root cause or acceptance.

The next read-only probe, run over SSH stdin without installing phone files,
confirmed iOS 15.1 and ChatKit media-object, normal/audio composition, exact-chat
lookup, message-construction, and native transfer getter signatures. Current
progress owns candidate `0.1.11`. The `0.1.10` bundle/logs remain the immediate
rollback under `/tmp/be_more_attachment_chat_import_20261201/`,
`/tmp/be_more_attachment_chat_phone_full.log`,
`/tmp/be_more_attachment_chat_bmo_relay.log`, and
`/tmp/be_more_attachment_chat_native_build.log`.

## ChatKit permanent-store-prefix candidate 0.1.11 (rejected before sending)

The operator reported `api=chatkit`, `stage=registered_file`,
`result=media_object`, `path=outside`, `apple_media_import_outside_store`,
version 2 on 2026-12-02. This reaches the native registered-file check, but the
permanent-SMS-directory prefix rejected it before owner/byte verification.
No send occurred; the actual path and file metadata were not exposed. Treating
that directory as the only valid registered location was an implementation
assumption, not a validated safety boundary.

Current `0.1.12` replaces that assumption with native GUID provenance, exact
approved bytes, private native-owner regular files, helper-cache exclusion, and
file identity checked immediately before send. The actual live file must still
pass those checks; this report is not attachment acceptance. The `0.1.11`
archive remains immediate rollback under `/tmp/be_more_chatkit_attachments_20261202/`.
Its local checks were 145 phone tests, 197 relay tests/two snapshot skips/52
subtests, and arm64/arm64e build. Related logs use
`/tmp/be_more_chatkit_{phone_full,bmo_relay,native_build}_20261202.log`.

## Registered-file helper 0.1.12: reported photo success

After receiving the `0.1.12` copy/install/preflight/cleanup procedure, the
operator reported on 2026-12-02 that the picture was sent without error.
This records operator-reported photo functionality; installed version, exact
outgoing GUID/history, and recipient receipt were not independently inspected.
Video, recorded-voice playback/duration, and media-reply placement remain open.
The operator then tested recording and supplied Pi console logs showing normal
Qt/FFmpeg WAV capture startup and repeated wake-word input overflow warnings,
which began before recording. Current progress owns the kiosk-only listener
recovery correction and its remaining physical verification.

## Pi recording and wake activation after the overflow-only fix

The overflow-reset change passed the full local suite (915 tests, 2 skips,
10037 subtests), but the operator reported both recording failure after STOP
and failure of Hey BMO immediately after restart, before recording. They recall
an earlier short-window transcription/input issue and report Hey BMO worked
previously; the trained model's current provenance was not inspected.

The logs show normal Qt WAV startup and an opened 44.1 kHz wake stream. They do
not establish live audio samples, capture success, device contention, or phrase
mismatch. Source inspection found independently chosen Qt-default capture and
configured PortAudio wake input without exclusive handoff, plus reliance on Qt
stop/duration notifications. Current progress owns the shared configured-input
provider and sample-count recording correction. The existing wake model,
threshold, and 80 ms accumulation are preserved; bounded input diagnostics are
added to distinguish the remaining physical wake failure. No phone or
dependency change was required.

## Shared input handoff followed by Pi buffering comparison

The shared microphone/sample-count recording implementation passed the full
local suite (938 tests, 2 skips, 10043 subtests). In the next two BMO runs the
operator still observed repeated wake overflows and an interrupted-recording
message. The diagnostic confirmed 1280 model samples at 16 kHz with maximum
5.2 ms inference over its first 25 chunks; peak was 671 and maximum score
0.0008. That short initial window does not describe every later utterance.

A controlled stopped-BMO probe on the operator's Pi compared three roughly
three-second raw-input trials. Current wake settings negotiated 80 ms latency:
32 reads and 2 overflows. Host-selected blocks with explicit 250 ms latency
negotiated 250 ms for both wake (37 reads, 0 overflows) and voice (58 reads,
0 overflows). These operator-supplied results establish the short raw-device
comparison; no audio files or message data were saved by the probe.

Current code adopts those buffered settings for wake and feature-voice input,
preserving 80 ms model windows, the smaller-read fallback, real-overflow
rejection, configured device exclusivity, cancellation, and file cleanup.
Negotiated timing is logged without content. Only `bmo/audio_input.py` and
`bmo/speech.py` require recopying after the earlier eight-file foundation.
BMO wake recognition, audible recording/playback, and long-running Pi behavior
remain unverified; no iPhone/dependency/model/threshold change was made.

## Recorded-audio send and wake activation reported working

After the buffered-input correction, the operator reported relay audio recording
and sending working on 2026-12-02. The supplied log reports 250 ms negotiated
wake/voice input, a native-rate mono WAV, and a wake trigger at score 0.82. This
accepts reported recording/send and wake activation; recipient playback/
duration, media-reply placement, video, and long-running stability were not
independently inspected.

The next stop is the core ordinary-request path: LISTENING, then
`Recording (Adaptive)`, without transcription during roughly ten seconds of
observation. That duration alone does not establish a hang, since continued
sound can hold the old energy gate open to its 30 s bound. Source inspection
also found callback-count-only timing, a discarded initial speech window,
global stop/startup delays, and a separate input path without the proven buffer
settings. The current correction shares the buffered PCM reader, counts actual
silence samples, adds an elapsed deadline, preserves PCM, and shows Transcribing
after recording. It does not claim that callback failure or background noise
was independently established as the specific live cause.

The buffering checkpoint passed 943 tests/2 skips/10046 subtests. Current
adaptive-capture verification and remaining Pi test are in progress; its three
kiosk files require no iPhone, dependency, model, or threshold change.

## Ordinary request-capture fix accepted by operator, 2026-12-03

The operator reported the request-capture fix working, closing the post-wake
LISTENING blocker by that report. No new diagnostic trace or long-running
stability/recipient-playback result was supplied. The prior implementation run
passed 955 tests, 2 skips, and 10048 subtests; the focused capture/runtime run
passed 77 tests and 23 subtests. This acceptance update changes documentation
only and does not claim another test run or physical action.

Remaining Stage 13 work is native/UI standard reaction add/remove, video and
media-reply device acceptance, recipient voice playback/duration, and the
applicable failure/restart/duplicate/uncertainty/cleanup matrix. Text, reply,
photo, and recorded-audio send success are already reported/accepted as recorded
above. Stage 14 remains a later authorization gate.

## Roadmap reorganization requested on 2026-12-03

After the request-capture acceptance, the operator moved outbound reactions out
of Stage 13, requested one sender-based conversation/thread instead of a
per-message feed, and preferred the Address Book as a separate app. The revised
roadmap assigns Stage 14 to conversation history, Stage 15 to an independent
Address Book BMO menu app/plugin, Stage 16 to outbound reaction add/remove, and
Stage 17 to the remaining former Stage 14 media/speech/retention polish.

Stage 13 now completes after its remaining text/media device and failure/
cleanup matrix, without outbound reactions. Existing incoming tapback display
and canonical reaction scaffolding/tests are retained. The Address Book is not
implemented or registered: it will own its store/UI/lifecycle, and the relay
will consume only optional neutral name lookup. Stage 14 conversation identity
must remain independent of contact display names and preserve exact native
message/chat/part context for sends/replies.

This entry supersedes earlier remaining-work lists/stage meanings above for
future planning. It records documentation changes only; no source, schema,
plugin, dependency, or phone deployment changed. Current scopes/gates live in
`../roadmap.md` and current state in `../progress.md`.

## Verification checkpoint before upload recovery, 2026-12-03

- Existing BMO `.venv`: CPython 3.13.12; Pi target remains 3.13.5. Core request
  capture/shared-reader/transcription-state changes required the full suite. With
  `PYTHONDONTWRITEBYTECODE=1`,
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider` passed
  **955 tests, 2 skipped, 10048 subtests** in 23.50s. The optional ignored-
  snapshot tests remain skipped. No dependency changed.
- Narrow `tests/test_audio_recorder.py tests/test_audio_input.py
  tests/test_runtime_voice.py tests/test_speech.py
  tests/test_imessage_outbound_attachments.py` passed **77 tests, 23 subtests**
  in 3.40s before the full run. The two selected request-capture regressions
  failed on the old callback path before implementation. New coverage verifies
  exact WAV PCM, short initial speech, silence/no-speech, mode timing, sample/
  wall limits, cancellation/corrupt input/PTT, metadata privacy, and completed
  capture before one transcription/routing call. No real microphone is used.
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
- Current logs: `/tmp/be_more_adaptive_full_20261202.log`,
  `/tmp/be_more_adaptive_focused_20261202.log`, and
  `/tmp/be_more_adaptive_before_20261202.log` (expected old-path failures).
  Earlier buffering logs use `/tmp/be_more_input_buffer_*_20261202.log` and
  handoff logs use `/tmp/be_more_shared_microphone_*_20261202.log`;
  native checks use `/tmp/be_more_registered_media_*_20261202.log`. Prior
  checks/failures remain in the earlier entries of this history.

## Intermittent video uploads and kiosk recovery candidate, 2026-12-03

The operator recorded a Pi Camera Module 3 Wide/USB-microphone test clip.
Original playback had late audio and a trailing audio-only interval. The
revised manual command used input-rate audio (`--audio-samplerate 0`),
`--low-latency`, and an FFmpeg `-c copy -shortest` remux into `~/Videos/bmo`.
The operator reported local sync corrected; the individual cause was not
isolated and this did not modify BMO's runtime recorder.

New/reply video attempts then intermittently showed phone-unreachable after
about 13 seconds, while text/photo sends still worked. One later video
showed accepted/success on the kiosk and reached the recipient, but repeated
video attempts failed again. Exact installed helper/GUID/thread/playback
details and the live transport exception were not independently inspected.

Source inspection identified immediate upload abort on a timeout/disconnect
despite existing durable session resume support. The old behavior failed the
new lost-ACK/new/reply and distinct-error regression subtests. The kiosk now
allows three pre-command upload recoveries with cancellable 0.25/0.5/1-second
waits. Each fresh signed session reconciles the exact durable offset; no
unacknowledged chunk or message command is blindly replayed. Certificate,
HTTP/schema/ACK, and source-integrity failures stop. Upload timeout, interruption,
and certificate verification have distinct content-free errors. Source identity
checks and terminal post-submission uncertainty remain mandatory. Per-request
timeouts, wire/schema, private configuration, and all phone source/native
packages are unchanged. No actual phone connection/deployment/send occurred.

Final focused checks passed 68 tests/36 subtests in 8.60s. The complete BMO
suite passed 965 tests/2 unchanged optional skips/10055 subtests in 29.87s.
An independent local TLS check against the real phone HTTP application used
invented 8 MiB bytes and a non-Apple executor: two lost durable chunk ACKs
recovered to one execution. All state/certificates/bytes were temporary and
cleaned. The exact device failure and updated-device reliability/playback
remain unverified. Current state/gates are in `../progress.md`.

## Video sending reported working, 2026-12-03

The operator subsequently reported videos now sending and asked to move on
from the video diagnosis. This closes the reported video-send blocker by
operator acceptance. Exact installed versions, new/reply coverage, GUIDs,
recipient playback/sync, and original-message reply placement were not
independently inspected. No further diagnostic, live phone action, or runtime
change is required merely to record that report.

Next are attachment-reply placement and received video/voice playback, followed
by the applicable duplicate/lost-response/restart/offline/failure-isolation/
cancellation/cleanup and terminal-uncertainty matrix. Stage 13 remains open;
Stage 14 sender conversations follows its acceptance. This entry updates
documentation only; the preceding runtime test results were not rerun.

## Archived pre-completion progress checkpoint, 2026-12-03

This snapshot preserves completed implementation, verification, and rollback
details before the final device report. Its open-state/next-action fields are
historical and superseded by the acceptance entry below and `../progress.md`.

current_stage: 13
current_chapter: Stage 13 attachment replies, recipient playback, and final acceptance
state: stage_13_video_sending_reported_working_acceptance_matrix_open
next_action: Verify photo/video/recorded-voice replies reference the exact original message on the recipient device, then confirm video sound/sync and full voice playback/duration. Finish the applicable text/media duplicate/lost-response/restart/offline/failure-isolation/cancellation/cleanup matrix before closing Stage 13. Reactions remain Stage 16; Stages 14–17 remain future implementation gates.
last_verified: 2026-12-03
last_physical_acceptance: 2026-12-03
physical_acceptance_provenance: operator now reports videos sending, alongside earlier text/reply/photo/recorded-audio and voice-runtime acceptance; no independent new GUID/thread/recipient playback audit; full earlier new-text evidence is 2026-10-02
last_operator_report: 2026-12-03, videos are now sending; move on from the video failure diagnosis. This closes the reported video-send blocker. Exact new/reply coverage, installed versions, recipient playback/sync, and media-reply placement were not detailed.
device_api_evidence: iOS 15.1; operator's read-only probe confirms ChatKit media/composition/conversation methods and signatures on 2026-12-02

### Stage index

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

### Accepted baseline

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
  [Stage 13 history](stage_13.md). The current implementation does not
  reuse any consumed physical-send authorization.

### Current attachment candidate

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

### Kiosk upload recovery

The kiosk permits three cancellable upload recoveries per blob, reopening the
same signed session and resuming at its exact durable offset. Certificate/ACK/
authentication/source failures stop; exhausted uploads have specific errors.
Command execution retains one attempt and terminal uncertainty. The operator
now reports videos sending, closing that reported blocker. The exact former
transport failure and installed versions were not independently established.
Earlier failures and candidate checks are in [history](stage_13.md).

### Current registered-file validation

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

### Remaining Stage 13 work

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
  implementation/lifecycle is in the [capture guide](../../../shared/microphone_capture.md)
  and completed evidence in [history](stage_13.md). No runtime change
  is needed merely to record this acceptance.

### Deployment, cleanup, and remaining gates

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
  Stage 17 the former polish work. The [roadmap](../roadmap.md) defines their gates.
  Every new physical action needs an exact reviewed target/content; uncertainty
  never authorizes an automatic retry.

### Verification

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
  microphone, and request-capture checks are in [history](stage_13.md).
  Recipient playback/threading and the full device failure matrix remain
  operator checks; local tests do not establish the former transport failure.
- The latest acceptance update changes documentation only. Runtime suites
  were not rerun; relative documentation links and `git diff --check` were
  checked for this update.

### Issue-list and continuation notes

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

## Stage 13 accepted by operator reports, 2026-12-03

The operator reported all five supplied manual fault/cleanup checks passing.

| Check | Operator evidence |
| --- | --- |
| offline/reconnect | `bmo-phone-relay stop` led to an attachment-upload timeout/nothing sent; after `start`, the failed video did not send automatically |
| restart | pass for the supplied accepted-message and unsent-review-draft restart checklist |
| cancellation | pass for recorded-voice discard and photo/video review cancellation before SEND |
| duplicate prevention | pass for one confirmation and two quick SEND taps, with one sender/recipient copy |
| temporary files | pass for the outlined Pi voice-directory baseline and phone helper-cache count checks; raw counts were not pasted |

The operator separately confirmed all three photo/video/recorded-voice reply
types link to the intended original on the recipient device. Received videos
play fully with sound in sync, and received voice clips play for their full
duration. Together with earlier accepted text/reply/photo/voice/video sends
and local fault coverage, this completes Stage 13's scoped acceptance.

Latest focused fault verification before the device report passed 30 kiosk
tests/4 subtests in 6.38s plus five selected standalone phone tests (replay,
interrupted execution, durable duplicate/lost-result reservation, orphan
staging expiry/capacity, and protection of executing uploads). The last full
BMO run remains 965 passed/2 optional skips/10055 subtests; no runtime test was
rerun merely to record acceptance.

Acceptance provenance is the operator's report. New exact live GUIDs,
installed versions, raw cache values, and deliberately injected live mid-send
crash/lost-response outcomes were not independently audited. Earlier local
fault fixtures supply that automated coverage and never invoke Apple sending.
Runtime cache cleanup acceptance does not claim deletion of older install
backups/rollback packages. No new source, dependency, configuration, phone
deployment, or agent-triggered send occurred in this documentation update.

Stage 14 sender conversations is next and remains planned, not started.
Stage 15 standalone Address Book, Stage 16 reactions, and Stage 17 polish
retain their roadmap gates. Stage 13 completion does not automatically
authorize Stage 14 implementation.
