# iMessage Relay Progress

current_stage: 13
current_chapter: explicit reply deployment and physical acceptance
state: reply_locally_implemented_physical_acceptance_pending
next_action: Review native package 0.1.6 and matching phone changes; obtain authorization for deployment and content-free reply preflight, then a separately authorized exact physical reply. No live action is authorized by local acceptance.
last_verified: 2026-12-01
last_physical_acceptance: 2026-10-02

## Stage index

| Stage | State | Result / gate |
| --- | --- | --- |
| 0–7 | complete | schema, parser, queue, receiver, simulation, reconciliation, and attachment protocol accepted |
| 8 | complete | authorized read-only live discovery accepted |
| 9 | complete | manual physical iPhone-to-kiosk delivery matrix accepted |
| 10 | complete | opt-in kiosk receiver/UI lifecycle accepted |
| 11 | complete | plugin package consolidation and full physical suite accepted |
| 12 | complete | event-driven incoming phone push, kiosk presentation, maintenance, and physical acceptance passed |
| 13 | in progress | new text physically accepted; explicit reply implemented/tested locally; reply physical acceptance and photo/video/reactions remain gated |
| 14 | planned | media controls, speech, contacts, and kiosk-only deletion/retrieval polish; not authorized |

## Last recorded live acceptance — 2026-10-02

The 2026-12-01 reply implementation checked local source and invented tests.
It did not contact either device, inspect private configuration, or reverify
the deployment below.

- Incoming phone-to-kiosk delivery was active and physically accepted for
  text bursts, photo, video, reactions, offline recovery, stable newest-first
  presentation, and embedded media.
- The phone service ran under dedicated non-login UID 1002/GID 1001
  (`pi-bmo`) after launch from the built-in `mobile` persona. Apple Messages
  access remains read-only through the scoped inherited ACL.
- Native package `com.bmo.imessage-relay.sender` version `0.1.5`, ElleKit, the
  production launchd definition, and the exact sudoers rules were installed.
- `bmo-phone-relay springboard-preflight` returned
  `{"error_code":null,"state":"ready"}` and the production relay was verified
  running afterward.
- The private kiosk feature gate was enabled. Its contents and credentials are
  intentionally not inspected or recorded in tracked documentation.
- One separately authorized new single-recipient text was confirmed once in
  the kiosk UI, verified by exact outgoing GUID in read-only Apple state,
  appeared in the phone conversation, and reached the recipient. That
  authorization is consumed; no recipient or message content is documented.

## Current Stage 13 boundary

- The kiosk owns canonical text/media/reaction commands, a private durable
  outbox, HMAC/TLS client, resumable media upload, and an expiring one-shot UI
  confirmation gate.
- The phone owns authenticated endpoints, durable command reservation,
  duplicate/conflict prevention, crash-to-`uncertain` recovery, and private
  verified media staging.
- Production Apple execution is a rootless Theos helper injected only into
  SpringBoard. It exposes a fixed local Unix socket, authenticates the exact
  `pi-bmo` peer with `LOCAL_PEERCRED`, and returns a generated message GUID.
- Local native package `0.1.6` adds single-recipient `send_reply` alongside the
  unchanged `send_text` action. The phone validates the incoming source GUID,
  chat, service, and sole recipient in a read-only transaction. The helper
  resolves that existing chat and message, reuses its thread or derives an
  unambiguous message-part thread, and invokes `sendMessage:` at most once.
  Exact outgoing-GUID evidence is still required. Recorded device package
  `0.1.5` has not been upgraded or physically tested for replies in this task.
- Groups, photo/video sends, and reactions remain rejected before native
  execution. Media/reaction protocol and staging support remain scaffolding.
- Transport loss, malformed output, missing evidence, and exceptions after an
  entered Apple call remain terminal `uncertain`; nothing retries an Apple
  send automatically.
- Failure to construct/preflight the outbound executor degrades to
  incoming-only operation and must not stop BMO or incoming delivery.

## Reply acceptance remaining

The local reply chapter is implemented. Before moving to photo/video and then
reaction add/remove:

1. Review and separately authorize deploying the phone source and native
   package `0.1.6`; keep the working new-text and incoming paths available.
2. Run the updated content-free `springboard-preflight`, which checks text and
   reply readiness. Production startup still preflights text independently.
3. On the kiosk, verify recipient autofill/read-only reply addressing, original
   message preview, draft preservation during refresh, target switching, exact
   confirmation, and cancellation on view close. Touch keyboard/dictation is a
   separately tracked shared input gap in `docs/issues/Issues.txt`.
4. Obtain a new authorization naming the exact reply target and content. Prove
   exact outgoing GUID, correct phone conversation/thread, and recipient receipt;
   an uncertain result does not authorize another send.
5. Multipart sources without an existing thread fail closed when the message
   part is ambiguous. No reply-part field was added to the public wire contract.

Stage 13 is complete only after new text, reply text, photo, video, reaction
add, and reaction remove each pass their applicable invented matrix and
separately authorized physical gate. Group messaging, outbound audio, delivery
receipts, and Stage 14 polish are outside the current acceptance claim.

## Verification baseline

- On 2026-12-01, the existing kiosk-project `.venv` used CPython 3.13.12;
  the Raspberry Pi deployment target remains Python 3.13.5.
- Focused outbound/view checks: `43 passed, 15 subtests passed` using
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider tests/test_imessage_outbound.py tests/test_imessage_runtime.py::IMessageRuntimeViewTests`.
- Complete BMO suite: `890 passed, 2 skipped, 10021 subtests passed` using
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider` with loopback
  access. Both optional local-snapshot tests skipped because their ignored
  snapshots were unavailable. Test subprocesses used `PYTHONDONTWRITEBYTECODE=1`.
- Complete phone suite: `119 tests` passed under its existing CPython 3.9.6
  `.venv`, using `.venv/bin/python -B -m unittest discover -s tests -q`.
  Coverage includes the shared canonical reply vector, authenticated durable
  reservation, duplicates/conflicts, missing targets, lost response/restart,
  exact outgoing evidence, and 12 executable invented native context checks.
- Package `0.1.6` built with Theos/`ldid` for `arm64` and `arm64e`; output is
  `/tmp/be_more_reply_native_20261201/packages/com.bmo.imessage-relay.sender_0.1.6_iphoneos-arm64.deb`.
  Theos data, package output, and module cache were redirected under that task
  directory. No runtime dependency was added or upgraded.
- Composer and confirmation were rendered and inspected at the hosted view's
  800x420 size with invented content. Real Pi touch/audio and physical phone
  reply/thread behavior were not tested. Last physical acceptance stays
  2026-10-02; local tests/builds do not authorize deployment or sending.

## Issue-list review

`docs/issues/Issues.txt` is an existing locally excluded operator list. Its
original reports were retained and a planning review appended; it was not
added to Git. Reply autofill is handled in this chapter, the address book stays
in Stage 14, and keyboard/dictation remains a shared input backlog item with
no assigned relay stage. Other plugin reports remain separate work. Playlist
creation already has Qt/backend controls; missing touch input may explain that
reported limitation.

## Safety and continuation notes

- Do not read, print, or edit private kiosk/phone configuration, keys, secrets,
  message state, or attachment contents. Use tracked examples and invented
  fixtures.
- Do not contact or modify the live phone without explicit authorization for
  the exact action. The prior message authorization cannot be reused.
- Never write Apple Messages databases or attachments. All delivery evidence
  queries stay `mode=ro` plus `query_only`.
- Do not begin Stage 14 until the main Stage 13 acceptance matrix is complete
  and the user explicitly authorizes it.
- Current architecture and callable contracts are in `overview.md`,
  `architecture.md`, `components/production_outbound.md`, and
  `api/outbound_protocol.md`. Superseded Stage 13 experiments are isolated in
  [`history/stage_13.md`](history/stage_13.md).
