# iMessage Relay Progress

current_stage: 13
current_chapter: outbound reply implementation
state: new_single_recipient_text_physically_accepted
next_action: Extend the reviewed SpringBoard boundary for an explicit reply while keeping new-text behavior unchanged; complete invented tests before requesting any new physical-send authorization.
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
| 13 | in progress | new single-recipient text passed end-to-end; reply, photo/video, and reactions remain gated |
| 14 | planned | media controls, speech, contacts, and kiosk-only deletion/retrieval polish; not authorized |

## Last recorded live acceptance — 2026-10-02

The 2026-12-01 documentation audit checked repository source and local tests.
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
- Package protocol version 1 currently executes only a new, single-recipient
  iMessage text. It uses `NSAttributedString`, treats the already validated
  E.164/email destination as canonical, invokes `sendMessage:` at most once,
  and requires exact outgoing-GUID evidence before reporting `sent`.
- Replies, groups, photo/video sends, and reactions are rejected before the
  native send boundary. Media/reaction protocol and staging support are tested
  scaffolding, not a production Apple-send claim.
- Transport loss, malformed output, missing evidence, and exceptions after an
  entered Apple call remain terminal `uncertain`; nothing retries an Apple
  send automatically.
- Failure to construct/preflight the outbound executor degrades to
  incoming-only operation and must not stop BMO or incoming delivery.

## Next implementation chapter

Implement explicit text reply first, then photo/video, then reaction add/remove:

1. Reuse the existing text destination's `recipient_ids`, `chat_id`, and
   `reply_to_message_id`; never infer the current foreground conversation.
   `target_part` currently belongs only to reaction commands. If native replies
   require additional thread/part context, define the matching kiosk/phone wire
   contract and tests before extending execution.
2. Extend the Python socket client and native request shape narrowly for the
   active kind. Reject every other new shape before framework use.
3. Durably reserve the existing canonical command before Apple execution and
   preserve exact-GUID evidence plus terminal uncertainty semantics.
4. Add local Python 3.9, kiosk, native-source, replay, failure-isolation, and
   invented integration tests before deployment.
5. Run content-free physical preflight after deployment. Every physical reply,
   media send, or reaction requires a new authorization naming its exact
   target/content; current acceptance authorizes none of them.

Stage 13 is complete only after new text, reply text, photo, video, reaction
add, and reaction remove each pass their applicable invented matrix and
separately authorized physical gate. Group messaging, outbound audio, delivery
receipts, and Stage 14 polish are outside the current acceptance claim.

## Verification baseline

- On 2026-12-01, the existing kiosk-project `.venv` used CPython 3.13.12;
  the Raspberry Pi deployment target remains Python 3.13.5.
- Focused outbound/configuration checks: `31 passed, 13 subtests passed`.
- Complete kiosk iMessage suite: `155 passed, 2 skipped, 34 subtests passed`,
  with 10 failures caused by sandbox-denied loopback socket binding. All 10
  affected tests passed when rerun with loopback access. Combined coverage is
  `165 passed, 2 skipped, 34 subtests passed`. The two optional local-snapshot
  tests skipped because their ignored snapshots were unavailable.
- Reproduce from the repository root with
  `.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider tests/test_imessage_*.py`;
  loopback socket binding is required. Use invented fixtures only.
- Documentation checks resolved 71 Markdown links and 20 source/test paths;
  the corrected configurator `--help` and stale-guidance scan passed.
- Last phone-side evidence remains the 2026-10-02 handoff: `103 tests` under
  Python 3.9, `15 tests` for focused deployment/native coverage, and package
  `0.1.5` built for `arm64`/`arm64e` with Theos/`ldid`. The sibling project and
  native build were not reverified in this repository-only audit.
- No complete BMO suite was rerun for these documentation-only changes. Run
  the complete iMessage suites after the next behavior change and the full BMO
  suite if that change crosses plugin boundaries.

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
