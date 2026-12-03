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
