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
