# iMessage Relay Progress

current_stage: 14
last_completed_stage: 13
next_stage: 15
current_chapter: Stage 14 local implementation verified; phone update and device acceptance
state: awaiting_stage_14_device_acceptance
next_action: Update/restart BMO and install the five tested phone Python modules using sibling phone_relay/CONVERSATIONS.md, then verify sender separation, retained paging/media/tapbacks, local unread/restart, touch scrolling, outgoing exact-ID merge, older replies and navigation cleanup. Keep schemas 3/2/3 readers; helper 0.1.12 is unchanged. Do not start Stage 15 yet.
last_verified: 2026-12-03
last_physical_acceptance: 2026-12-03
stage_14_physical_acceptance: pending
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
| 14 | local implementation verified | indexed retained sender threads, outgoing observation/exact linking, paging/unread and UI; phone update and device acceptance pending |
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

- Final Stage 14 BMO run: `.venv/bin/python -m pytest -q --tb=short` passed
  **998 tests, 2 unchanged optional skips, 10070 subtests** in 31.70s.
  Log: `/tmp/bmo-stage14-full-final.log`.
- `.venv/bin/python -m pytest -q tests/test_imessage_conversations.py --tb=short`
  passed **31 tests, 15 subtests** in 1.70s. Log:
  `/tmp/bmo-stage14-conversations-final.log`. This includes schema/digest
  migration, >100-message paging, exact/legacy send linking, media, old replies,
  local unread, optional-provider failure isolation, and navigation cleanup.
- Sibling `.venv/bin/python -m unittest discover -s tests -q` passed
  **149 tests** in 3.031s; `/tmp/bmo-stage14-phone-full-final.log`.
- Invented offscreen QML inbox/direct/group rendering at 800×480, paging/control
  routing and visual scroll-anchor preservation passed. Screenshots were
  inspected at `/tmp/bmo-stage14-conversation-*.png`.
- Local BMO Python is 3.13.12; Pi target remains 3.13.5. Standalone phone local
  Python is 3.9.6; deployed phone target remains 3.9.9. The last native build
  is helper `0.1.12`, arm64/arm64e; Stage 14 changes no native code or dependencies.
- Phone snapshot checksums, operator shell/Python-3.9 syntax, relative
  documentation links and `git diff --check` passed. Source and guide are at
  `/tmp/be_more_conversations_20261203/update`; no install block was executed.
- No agent-side live phone access, deployment, send, private configuration,
  message content, or Apple storage access occurred. Device update/touch/outgoing
  history/reply acceptance remains pending. Retained history is not a complete
  phone archive; legacy sends without a linkable GUID stay labelled records.

## Stage 14 handoff and retained ownership

Stage 14 implementation was explicitly authorized on 2026-12-03. Its gate in the
[roadmap](roadmap.md) defines one sender-based conversation with complete
retained incoming/outgoing history, pagination, stable sender identity, and
preserved native chat/message/part context for replies. Completion of Stage 13
did not itself authorize implementation; the subsequent user request did.
The source audit, bounded read-only design, changed-file summary and verification
handoff are in [conversation implementation](components/conversations.md).
The callable contract is in [conversation API](api/conversations.md). No agent
deployment/send is implied by implementation. Update/restart the kiosk and phone,
then use the device checklist in sibling `phone_relay/CONVERSATIONS.md` before
marking Stage 14 complete. Stage 15 is not started.

Stage 15 remains a separate Address Book BMO menu app/plugin, with its own
configuration/store/UI/lifecycle and optional neutral contact-name lookup.
Stage 16 owns outbound reaction add/remove; Stage 17 owns the remaining
media/speech/kiosk-local retention polish. No Address Book plugin is registered.
Keyboard/dictation stays shared backlog, separate from voice attachments.
`docs/issues/Issues.txt` remains the locally excluded operator list.

## Deployment and cleanup record

Stage 14 needs five phone Python updates, not a new native package or respring.
The phone ledger becomes schema 3; the kiosk receiver/outbox become schemas 3/2.
Keep these readers on rollback and preserve canonical commands/receipts and
duplicate-prevention state. Never reset/replay an uncertain send. The prepared
update guide includes guarded source backup, installation and staging cleanup.
Existing runtime temporary-file/cache checks passed Stage 13; Stage 14 adds no
new media-directory owner. Older artifacts were not removed; retain working
package/source backups through device acceptance.
Previously recorded package/rollback locations and guarded procedures are in
the archived progress checkpoint in [history](history/stage_13.md).

Current ownership/contracts remain in [overview](overview.md),
[architecture](architecture.md),
[production outbound](components/production_outbound.md), and
[outbound API](api/outbound_protocol.md). Private configuration, credentials,
messages, and attachments remain outside agent inspection; use examples and
invented fixtures for implementation.
