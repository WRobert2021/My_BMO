# iMessage Relay Progress

current_stage: 13
last_completed_stage: 13
next_stage: 14
current_chapter: Stage 13 accepted; Stage 14 planned, not started
state: stage_13_complete
next_action: Await an explicit request to implement Stage 14 sender-based conversations and retained incoming/outgoing thread history; read its roadmap gate before implementation. Stage 15 standalone Address Book, Stage 16 reactions, and Stage 17 polish remain planned.
last_verified: 2026-12-03
last_physical_acceptance: 2026-12-03
physical_acceptance_provenance: operator reports all scoped send types, photo/video/recorded-voice reply placement, complete recipient playback/sync/duration, and all five supplied manual outage/restart/cancel/duplicate/cache checks passing; local fault tests back replay/lost-response/interrupted-execution behavior; no independent new live GUID/version/raw-count audit
last_operator_report: 2026-12-03, offline upload timed out with nothing sent and no deferred send after relay restart; restart/cancellation/duplicate/temporary-file checks passed; all three attachment reply types target the intended original; received videos play fully with sound in sync and voice recordings play for their full duration.
device_api_evidence: iOS 15.1; operator's read-only ChatKit method/signature probe on 2026-12-02

## Stage index

| Stage | State | Result / gate |
| --- | --- | --- |
| 0–7 | complete | schema, parser, queue, receiver, simulation, reconciliation, and attachment protocol accepted |
| 8 | complete | authorized read-only live discovery accepted |
| 9 | complete | manual physical iPhone-to-kiosk delivery matrix accepted |
| 10 | complete | opt-in kiosk receiver/UI lifecycle accepted |
| 11 | complete | plugin package consolidation and full physical suite accepted |
| 12 | complete | event-driven incoming phone push, kiosk presentation, maintenance, and physical acceptance passed |
| 13 | complete | operator accepts text/replies/photo/video/recorded-voice sends, all media-reply placement/playback, and five manual fault/cleanup checks; local fault tests pass; reactions deferred |
| 14 | planned | one sender-based conversation with retained incoming/outgoing history; future implementation |
| 15 | planned | independent Address Book BMO menu app/plugin; optional neutral name lookup for relay |
| 16 | planned | native/UI outbound reaction add/remove for exact source-message parts |
| 17 | planned | media controls, message speech, and kiosk-only deletion/retrieval polish; contact lookup optional |

## Stage 13 acceptance

Stage 13 is complete from the operator's device reports and the existing local
fault coverage. All rows below are operator-reported; exact new live GUIDs,
installed versions, and raw cache counts were not independently inspected.

| Check | Accepted report |
| --- | --- |
| send types | new text, reply text, photos, videos, and microphone-recorded voice work |
| media replies | photo/video/recorded-voice replies link to the intended original on the recipient device |
| recipient playback | videos play fully with sound in sync; voice recordings play for their full duration |
| offline/reconnect | stopped relay produced an upload timeout/nothing sent; starting it did not send the failed video |
| restart | the supplied accepted-message and unsent-review-draft restart checks passed |
| cancellation | recorded-voice DISCARD and pre-SEND review CANCEL checks passed |
| duplicate prevention | one confirmation/two quick SEND taps produced one message, as checked on sender/recipient |
| runtime cleanup | Pi voice temporary-directory and phone helper-cache checks passed as outlined |

The earlier new-text acceptance includes exact GUID/phone-history/recipient
evidence from 2026-10-02. Later reply/photo/voice/video implementation and
acceptance details, including the final report, are in
[Stage 13 history](history/stage_13.md). Outbound reactions were explicitly
deferred to Stage 16 and are excluded from this completed scope.

## Verification and limits

- Last full BMO run: `.venv/bin/python -m pytest -q --tb=short` passed
  **965 tests, 2 unchanged optional skips, 10055 subtests** in 29.87s.
  Log: `/tmp/be_more_pytest_video_upload.log`.
- The complete focused outbound pair passed **68 tests, 36 subtests** in 8.60s.
  The subsequent fault-only selection passed **30 tests, 4 subtests** in 6.38s;
  its log is `/tmp/bmo-stage13-acceptance-checks.log`. Five selected standalone
  phone replay/interruption/staging tests also passed. The last full standalone
  phone run remains **145 tests**.
- Local BMO Python is 3.13.12; Pi target remains 3.13.5. Standalone phone local
  Python is 3.9.6; deployed phone target remains 3.9.9. The last native build
  is helper `0.1.12`, arm64/arm64e; this acceptance update rebuilt nothing.
- An invented 8 MiB transfer against the actual phone HTTP application on
  local TLS recovered two lost durable chunk ACKs with exactly one execution
  of a non-Apple test executor. Lost responses and interrupted execution were
  fault-injected locally; no additional deliberate live mid-send crash or
  lost-response experiment is claimed beyond the operator's manual checklist.
- This final acceptance update changes documentation only. Runtime tests were
  not rerun; relative documentation links and `git diff --check` were checked.
  No agent-side live phone access, deployment, send, private configuration,
  message content, or Apple storage access occurred.

## Next stage and retained ownership

Stage 14 is planned, not implemented or started. Its gate in the
[roadmap](roadmap.md) defines one sender-based conversation with complete
retained incoming/outgoing history, pagination, stable sender identity, and
preserved native chat/message/part context for replies. Completion of Stage 13
does not authorize that implementation automatically.

Stage 15 remains a separate Address Book BMO menu app/plugin, with its own
configuration/store/UI/lifecycle and optional neutral contact-name lookup.
Stage 16 owns outbound reaction add/remove; Stage 17 owns the remaining
media/speech/kiosk-local retention polish. No Address Book plugin is registered.
Keyboard/dictation stays shared backlog, separate from voice attachments.
`docs/issues/Issues.txt` remains the locally excluded operator list.

## Deployment and cleanup record

The current upload recovery is kiosk-only; helper `0.1.12` and the phone
Python/wire/schema were not changed for it. Runtime temporary-file/cache
cleanup passed the supplied manual checks. Older installation/rollback
artifacts were not removed by this documentation update; retain a working
package/source and preserve schema-2 protocol/state readers when rolling back.
Previously recorded package/rollback locations and guarded procedures are in
the archived progress checkpoint in [history](history/stage_13.md).

Current ownership/contracts remain in [overview](overview.md),
[architecture](architecture.md),
[production outbound](components/production_outbound.md), and
[outbound API](api/outbound_protocol.md). Private configuration, credentials,
messages, and attachments remain outside agent inspection; use examples and
invented fixtures for implementation.
