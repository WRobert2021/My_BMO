"""Invented retained conversation history; no phone or private data access."""

from datetime import datetime, timedelta, timezone
from dataclasses import replace
import json
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from bmo.features.imessage_relay.receiver import ReceiverStateStore, decode_event_envelope
from bmo.features.imessage_relay.conversations import CONVERSATION_TABLES, normalized_identifier
from bmo.features.imessage_relay.outbound import (
    OutboundCommandAck, OutboundDestination, OutboundProtocolError, OutboundStateError,
    OutboundStateStore, OutboundTextCommand, decode_command_response, encode_command_response,
)


def message(number, *, sender="+15555550100", participants=None, outgoing=False,
            chat="invented-direct", text=None, at=None):
    seconds = number + 1 if at is None else at
    raw = seconds * 1_000_000_000
    timestamp = datetime(2001, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    event = {
        "schema_version": 1, "event_kind": "message", "event_id": f"message-{number}",
        "message_id": f"message-{number}", "chat_id": chat,
        "participant_ids": participants if participants is not None else [sender],
        "sender": {"kind": "self" if outgoing else "remote_handle",
                   "identifier": "invented-account" if outgoing else sender},
        "direction": "outgoing" if outgoing else "incoming",
        "timestamp_raw_ns": raw, "timestamp_utc": timestamp.isoformat(),
        "text": text if text is not None else f"Invented message {number}", "attachments": [],
    }
    return decode_event_envelope(json.dumps({
        "protocol_version": 1, "request_id": f"request-{number}", "event": event,
    }).encode())


def text_command(command_id="command-1"):
    return OutboundTextCommand(command_id, "2026-12-03T12:00:00+00:00",
                               OutboundDestination(("+15555550100",)), "Invented text")


class ConversationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "receiver.db"
        self.store = ReceiverStateStore(self.path)
        self.addCleanup(self.store.close)

    def test_every_retained_message_is_paged_in_one_sender_thread(self):
        for number in range(155):
            self.store.ingest(message(number), received_at_ms=number)
        threads = self.store.conversations(limit=10)
        self.assertEqual(len(threads.items), 1)
        conversation_id = threads.items[0]["conversation_id"]
        cursor = None
        seen = []
        while True:
            page = self.store.conversation_page(conversation_id, before=cursor, limit=30)
            self.assertEqual(page.items, tuple(sorted(page.items, key=lambda item: item["timestamp_ns"])))
            seen.extend(item["source_event_id"] for item in page.items)
            cursor = page.older_cursor
            if cursor is None:
                break
        self.assertEqual(len(seen), 155)
        self.assertEqual(len(set(seen)), 155)
        self.assertEqual(set(seen), {f"message-{number}" for number in range(155)})

    def test_unread_is_local_durable_and_duplicate_receipts_do_not_increment_it(self):
        first = message(1)
        self.store.ingest(first)
        self.store.ingest(first)
        summary = self.store.conversations().items[0]
        self.assertEqual(summary["unread_count"], 1)
        page = self.store.conversation_page(summary["conversation_id"])
        self.store.mark_conversation_read(summary["conversation_id"], page.read_sequence)
        self.store.ingest(message(2, outgoing=True))
        self.store.close()
        self.store = ReceiverStateStore(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.conversations().items[0]["unread_count"], 0)
        self.store.ingest(message(3))
        self.assertEqual(self.store.conversations().items[0]["unread_count"], 1)

    def test_direct_chats_merge_by_identifier_but_group_membership_stays_separate(self):
        self.store.ingest(message(1, chat="invented-direct-a"))
        self.store.ingest(message(2, chat="invented-direct-b"))
        self.store.ingest(message(3, participants=["+15555550100", "+15555550200"], chat="group-a"))
        self.store.ingest(message(4, participants=["+15555550100", "+15555550300"], chat="group-b"))
        threads = self.store.conversations().items
        self.assertEqual(len(threads), 3)
        self.assertEqual(sum(not item["is_group"] for item in threads), 1)
        for item in threads:
            if item["is_group"]:
                self.assertIsNone(item["recipient_id"])

    def test_open_page_cannot_mark_a_later_unseen_message_read(self):
        self.store.ingest(message(1))
        thread = self.store.conversations().items[0]
        page = self.store.conversation_page(thread["conversation_id"])
        self.store.ingest(message(2))
        self.store.mark_conversation_read(thread["conversation_id"], page.read_sequence)
        self.assertEqual(self.store.conversations().items[0]["unread_count"], 1)

    def test_equal_timestamps_page_both_directions_without_drops(self):
        for number in range(8):
            self.store.ingest(message(number, at=10))
        key = self.store.conversations().items[0]["conversation_id"]
        latest = self.store.conversation_page(key, limit=3)
        middle = self.store.conversation_page(key, before=latest.older_cursor, limit=3)
        oldest = self.store.conversation_page(key, before=middle.older_cursor, limit=3)
        forward = self.store.conversation_page(key, after=oldest.newer_cursor, limit=3)
        self.assertEqual(forward.items, middle.items)
        self.assertEqual(len({item["entry_id"] for page in (latest, middle, oldest) for item in page.items}), 8)
        self.assertEqual(middle.read_sequence, 0)
        self.assertEqual(oldest.read_sequence, 0)

    def test_inbox_pages_are_activity_ordered_and_separate_same_named_handles(self):
        for number in range(7):
            self.store.ingest(message(number, sender=f"person{number}@example.invalid", at=10,
                                      text="Same displayed text"))
        latest = self.store.conversations(limit=3)
        middle = self.store.conversations(before=latest.older_cursor, limit=3)
        oldest = self.store.conversations(before=middle.older_cursor, limit=3)
        forward = self.store.conversations(after=oldest.newer_cursor, limit=3)
        self.assertEqual(forward.items, middle.items)
        self.assertEqual(len({item["conversation_id"] for page in (latest, middle, oldest) for item in page.items}), 7)
        self.store.ingest(message(30, sender="person0@example.invalid", at=20))
        self.assertEqual(self.store.conversations().items[0]["recipient_id"], "person0@example.invalid")

    def test_identifier_normalization_merges_only_explicit_equivalents(self):
        self.assertEqual(normalized_identifier(" +1 (555) 555-0100 "), "+15555550100")
        self.assertEqual(normalized_identifier("Person@Example.invalid"), "person@example.invalid")
        self.assertNotEqual(normalized_identifier("5555550100"), normalized_identifier("+15555550100"))
        self.assertNotEqual(normalized_identifier("OpaqueA"), normalized_identifier("opaquea"))
        self.store.ingest(message(1, sender="Person@Example.invalid"))
        self.store.ingest(message(2, sender="person@example.invalid", outgoing=True))
        self.assertEqual(len(self.store.conversations().items), 1)

    def test_invalid_cursors_limits_and_read_positions_fail_without_changing_unread(self):
        self.store.ingest(message(1))
        key = self.store.conversations().items[0]["conversation_id"]
        for kwargs in ({"before": "bad"}, {"before": "a", "after": "b"}, {"limit": 0},
                       {"limit": 101}, {"limit": True}, {"before": "A" * 2049}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.store.conversation_page(key, **kwargs)
        for value in (-1, 10000, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.mark_conversation_read(key, value)
        self.assertEqual(self.store.conversation(key)["unread_count"], 1)

    def test_reactions_to_old_messages_survive_out_of_order_backfill(self):
        for number in range(120):
            self.store.ingest(message(number))
        def reaction(number, removed=False):
            event = json.loads(message(number).event_json)
            event.update(event_kind="reaction_removed" if removed else "reaction_added",
                         target_message_id="message-0", target_part=0, reaction_kind="thumbs_up",
                         source_reaction_type=3001 if removed else 2001, emoji=None, removed_event_id=None)
            for field in ("message_id", "text", "attachments"):
                event.pop(field)
            if removed:
                event["removed_event_id"] = "message-121"
            return decode_event_envelope(json.dumps({"protocol_version": 1,
                "request_id": f"reaction-{number}", "event": event}).encode())
        self.store.ingest(reaction(122, True))
        self.store.ingest(reaction(121))
        self.assertEqual(self.store.conversation_reactions("message-0"), ())
        self.store.ingest(reaction(123))
        self.assertEqual(self.store.conversation_reactions("message-0"), ({"kind": "thumbs_up", "count": 1},))
        self.assertIsNotNone(self.store.conversation_message("message-0"))

    def test_schema_two_upgrade_retains_canonical_receipts_and_backfills_all_history(self):
        for number in range(125):
            self.store.ingest(message(number))
        self.store.close()
        with sqlite3.connect(self.path) as db:
            original = db.execute("SELECT event_id,event_json,event_digest FROM received_events ORDER BY event_id").fetchall()
            for table in ("conversation_entries", "conversation_threads", "conversation_reactions", "conversation_sync"):
                db.execute(f"DROP TABLE {table}")
            db.execute("PRAGMA user_version=2")
        self.store = ReceiverStateStore(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual(len(self.store.conversations().items), 1)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(original, db.execute("SELECT event_id,event_json,event_digest FROM received_events ORDER BY event_id").fetchall())
            self.assertEqual(db.execute("SELECT count(*) FROM conversation_entries").fetchone()[0], 125)
        self.assertEqual(self.store.ingest(message(0)).value, "duplicate")

    def test_bad_legacy_receipt_stays_durable_but_is_not_projected_as_content(self):
        self.store.ingest(message(1))
        self.store.close()
        with sqlite3.connect(self.path) as db:
            for table in CONVERSATION_TABLES:
                db.execute(f"DROP TABLE {table}")
            db.execute("UPDATE received_events SET event_json='{}'")
            db.execute("PRAGMA user_version=2")
        self.store = ReceiverStateStore(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.conversations().items, ())
        self.assertEqual(self.store.summary().event_count, 1)

    def test_projection_failure_never_leaves_an_acknowledgeable_receipt(self):
        from bmo.features.imessage_relay.receiver import ReceiverStoreError
        with patch("bmo.features.imessage_relay.receiver.store.ConversationIndex.event", side_effect=ValueError("invented")):
            with self.assertRaises(ReceiverStoreError):
                self.store.ingest(message(1))
        self.assertEqual(self.store.summary().event_count, 0)
        self.assertEqual(self.store.ingest(message(1)).value, "accepted")


class OutgoingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.store = ReceiverStateStore(self.root / "receiver.db")
        self.addCleanup(self.store.close)
        self.outbox = OutboundStateStore(self.root / "outbound.db")
        self.addCleanup(self.outbox.close)

    def sync(self):
        generation = self.outbox.history_generation
        changes = self.outbox.history_changes(self.store.outbox_history_checkpoint(generation))
        self.store.sync_outbox_history(generation, changes)
        return changes

    def test_exact_phone_guid_links_in_either_arrival_order_and_survives_restart(self):
        for ack_first in (True, False):
            with self.subTest(ack_first=ack_first):
                number = int(ack_first) + 10
                command = text_command(f"command-{number}")
                self.outbox.enqueue(command)
                self.sync()
                event = message(number, outgoing=True, text="Invented text")
                ack = OutboundCommandAck(command.command_id, "accepted", "sent",
                                         source_message_id=f"message-{number}")
                if not ack_first:
                    self.store.ingest(event)
                self.outbox.apply_ack(ack)
                self.sync()
                if ack_first:
                    self.store.ingest(event)
                linked = self.store.conversation_message(f"message-{number}")
                self.assertEqual(linked["outbound_command_id"], command.command_id)
                self.assertEqual(linked["command_state"], "sent")
                self.assertEqual(linked["payload"]["chat_id"], "invented-direct")
        key = self.store.conversations().items[0]["conversation_id"]
        self.assertEqual(len(self.store.conversation_page(key).items), 2)
        self.store.close()
        self.store = ReceiverStateStore(self.root / "receiver.db")
        self.addCleanup(self.store.close)
        self.assertEqual(len(self.store.conversation_page(key).items), 2)
        self.assertEqual(self.sync(), ())

    def test_legacy_ack_and_same_text_never_guess_phone_identity(self):
        self.outbox.enqueue(text_command())
        self.outbox.apply_ack(OutboundCommandAck("command-1", "accepted", "sent"))
        self.sync()
        self.store.ingest(message(1, outgoing=True, text="Invented text"))
        key = self.store.conversations().items[0]["conversation_id"]
        page = self.store.conversation_page(key)
        self.assertEqual(len(page.items), 2)
        self.assertEqual({item["payload_kind"] for item in page.items}, {"event", "outbox"})

    def test_monotonic_changes_catch_clock_rewind_and_preserve_native_id(self):
        self.outbox.enqueue(text_command(), now_ms=1000)
        first = self.sync()
        self.outbox.apply_ack(OutboundCommandAck("command-1", "accepted", "sent",
                                               source_message_id="message-1"), now_ms=5)
        changes = self.sync()
        self.assertGreater(changes[-1][0], first[-1][0])
        self.outbox.apply_ack(OutboundCommandAck("command-1", "duplicate", "sent"), now_ms=1)
        self.assertEqual(self.outbox.get("command-1").source_message_id, "message-1")
        with self.assertRaises(OutboundStateError):
            self.outbox.apply_ack(OutboundCommandAck("command-1", "duplicate", "sent",
                                                   source_message_id="different-message"))

    def test_projection_failure_rolls_back_batch_and_checkpoint_then_can_retry(self):
        first = self.outbox.enqueue(text_command())
        second = self.outbox.enqueue(text_command("command-2"))
        generation = self.outbox.history_generation
        with self.assertRaises(Exception):
            self.store.sync_outbox_history(generation, ((1, first), (2, replace(second, command_digest="0" * 64))))
        self.assertEqual(self.store.outbox_history_checkpoint(generation), 0)
        self.assertEqual(self.store.conversations().items, ())
        self.sync()
        self.assertEqual(len(self.store.conversation_page(self.store.conversations().items[0]["conversation_id"]).items), 2)

    def test_optional_ack_identity_preserves_legacy_bytes_and_is_strict(self):
        ack = OutboundCommandAck("command-1", "accepted", "sent")
        legacy = encode_command_response(request_id="request-1", ack=ack)
        self.assertNotIn(b"source_message_id", legacy)
        enhanced = encode_command_response(request_id="request-1", ack=replace(ack, source_message_id="native-1"))
        self.assertEqual(enhanced, b'{"command_id":"command-1","command_state":"sent","protocol_version":1,'
            b'"request_id":"request-1","result":"ack","source_message_id":"native-1","status":"accepted"}')
        self.assertEqual(decode_command_response(enhanced, expected_request_id="request-1",
                         expected_command_id="command-1").source_message_id, "native-1")
        for bad in ("", "a" * 513, "bad\x00id", 42):
            with self.subTest(bad=bad), self.assertRaises(OutboundProtocolError):
                replace(ack, source_message_id=bad)
        with self.assertRaises(OutboundProtocolError):
            OutboundCommandAck("command-1", "accepted", "queued", source_message_id="native-1")
        invalid = json.loads(enhanced)
        invalid["source_message_id"] = None
        with self.assertRaises(OutboundProtocolError):
            decode_command_response(json.dumps(invalid).encode(), expected_request_id="request-1",
                                    expected_command_id="command-1")

    def test_old_outbox_migrates_without_changing_command_bytes_or_retry_state(self):
        original = self.outbox.enqueue(text_command())
        self.outbox.apply_ack(OutboundCommandAck("command-1", "accepted", "uncertain", "execution_interrupted"))
        self.outbox.close()
        with sqlite3.connect(self.root / "outbound.db") as db:
            db.execute("DROP TRIGGER outbound_history_insert")
            db.execute("DROP TRIGGER outbound_history_update")
            db.execute("DROP TABLE outbound_changes")
            db.execute("DROP TABLE outbound_meta")
            db.execute("ALTER TABLE outbound_commands DROP COLUMN source_message_id")
            db.execute("PRAGMA user_version=1")
        self.outbox = OutboundStateStore(self.root / "outbound.db")
        self.addCleanup(self.outbox.close)
        current = self.outbox.get("command-1")
        self.assertEqual(current.command_json, original.command_json)
        self.assertEqual(current.command_digest, original.command_digest)
        self.assertEqual(current.state, "uncertain")
        generation = self.outbox.history_generation
        self.assertEqual(len(self.sync()), 1)
        self.outbox.close()
        self.outbox = OutboundStateStore(self.root / "outbound.db")
        self.addCleanup(self.outbox.close)
        self.assertEqual(self.outbox.history_generation, generation)
        self.assertEqual(self.sync(), ())

    def test_history_rejects_cross_recipient_native_link_without_acknowledging_it(self):
        self.store.ingest(message(1, outgoing=True, sender="+15555550200"))
        self.outbox.enqueue(text_command())
        self.outbox.apply_ack(OutboundCommandAck("command-1", "accepted", "sent", source_message_id="message-1"))
        from bmo.features.imessage_relay.receiver import ReceiverStoreError
        with self.assertRaises(ReceiverStoreError):
            self.sync()
        self.assertEqual(self.store.outbox_history_checkpoint(self.outbox.history_generation), 0)
        self.assertIsNone(self.store.conversation_message("message-1")["outbound_command_id"])

    def test_legacy_outbox_sync_is_bounded_and_resumes_from_durable_revision(self):
        from bmo.features.imessage_relay.feature import RelayRuntimeService, load_feature_config
        for number in range(507):
            self.outbox.enqueue(text_command(f"command-{number}"))
        with patch.object(RelayRuntimeService, "_start_receiver"):
            service = RelayRuntimeService(load_feature_config({}))
        service._receiver_store = self.store
        self.addCleanup(service.close)
        service.set_outbound_history(self.outbox)
        service.conversations()
        self.assertTrue(service.conversation_history_status()["sync_pending"])
        self.assertEqual(self.store.outbox_history_checkpoint(self.outbox.history_generation), 500)
        service.conversations()
        self.assertFalse(service.conversation_history_status()["sync_pending"])
        self.assertEqual(self.store.outbox_history_checkpoint(self.outbox.history_generation), 507)

    def test_bad_optional_outbox_association_cannot_block_a_later_source_receipt(self):
        self.outbox.enqueue(text_command())
        self.outbox.apply_ack(OutboundCommandAck("command-1", "accepted", "sent", source_message_id="message-1"))
        self.sync()
        self.assertEqual(self.store.ingest(message(1, sender="+15555550200")).value, "accepted")
        incoming = self.store.conversation_message("message-1")
        self.assertEqual(incoming["direction"], "incoming")
        self.assertIsNone(incoming["outbound_command_id"])

    def test_qml_conversations_page_and_thread_controls_preserve_scroll(self):
        import os
        import subprocess
        import sys
        result = subprocess.run([sys.executable, "tests/imessage_conversations_qml_probe.py"],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_QUICK_CONTROLS_STYLE="Basic"),
            capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("conversation probe passed", result.stdout)


class ConversationViewTests(unittest.TestCase):
    def setUp(self):
        from bmo.features.imessage_relay.feature import RelayRuntimeService, load_feature_config
        from bmo.qt.views.imessage_relay import QtIMessageRelayView
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = ReceiverStateStore(Path(self.temporary.name) / "receiver.db")
        self.addCleanup(self.store.close)
        for number in range(125):
            self.store.ingest(message(number))
        self.store.ingest(message(200, sender="+15555550200"))
        with patch.object(RelayRuntimeService, "_start_receiver"):
            self.service = RelayRuntimeService(load_feature_config({}))
        self.service._receiver_store = self.store
        self.addCleanup(self.service.close)
        self.prepare = Mock(return_value={"confirmation_id": "confirmation-1", "kind": "text",
                                          "recipient_ids": ["+15555550100"], "text": "Invented text"})
        class Host:
            def present(host, view):
                host.update(view)
            def update(host, view):
                host.model = view.payload()
            def dismiss(host, view):
                pass
        self.host = Host()
        self.view = QtIMessageRelayView(self.host,
            status_provider=lambda: Mock(last_reconciliation=None, service_state="available"),
            reconcile_recent=Mock(), reconcile_month=Mock(), on_close=Mock(),
            conversations_provider=self.service.conversations, conversation_provider=self.service.conversation,
            history_provider=self.service.thread_items, message_provider=self.service.message_item,
            mark_read=self.service.mark_conversation_read,
            prepare_outbound_text=self.prepare, confirm_outbound=Mock(return_value=True), cancel_outbound=Mock(),
            cancel_outbound_preparation=Mock(), outbound_status_provider=lambda: Mock(state="idle", error_code=None))
        self.addCleanup(self.view.close)
        self.key = self.store.conversation_message("message-0")["conversation_id"]
        self.other = self.store.conversation_message("message-200")["conversation_id"]
        self.view.handle_action("relay_open_conversation", self.key)

    def test_old_reply_uses_original_chat_guid_and_ignores_untrusted_recipient(self):
        self.assertNotIn("message-0", [item["message_id"] for item in self.host.model["messages"]])
        self.view.handle_action("relay_reply", "message-0")
        self.view.handle_action("relay_review_text", json.dumps({"recipient": "+15555550999", "text": "Reply"}))
        self.assertEqual(self.prepare.call_args.kwargs["recipient_ids"], ("+15555550100",))
        self.assertEqual(self.prepare.call_args.kwargs["chat_id"], "invented-direct")
        self.assertEqual(self.prepare.call_args.kwargs["reply_to_message_id"], "message-0")

    def test_thread_composer_uses_current_thread_and_switch_cancels_unconsumed_confirmation(self):
        self.view.handle_action("relay_compose_conversation", "")
        self.view.handle_action("relay_review_text", json.dumps({"recipient": "+15555550999", "text": "Text"}))
        self.assertEqual(self.prepare.call_args.kwargs["recipient_ids"], ("+15555550100",))
        self.view.handle_action("relay_open_conversation", self.other)
        self.view.cancel_outbound.assert_called_once_with("confirmation-1")
        self.assertIsNone(self.host.model["composer"])
        self.assertIsNone(self.host.model["outboundConfirmation"])

    def test_switch_closes_recorder_preparation_preview_even_when_cancel_callback_fails(self):
        recorder = Mock()
        self.view._voice_recorder = recorder
        self.view._media_preparing = True
        self.view._confirmation = {"confirmation_id": "pending"}
        self.view._draft_preview = {"label": "Invented voice"}
        self.view.cancel_outbound.side_effect = RuntimeError("invented failure")
        self.view.handle_action("relay_open_conversation", self.other)
        recorder.close.assert_called_once_with()
        self.view.cancel_outbound_preparation.assert_called_once_with()
        self.assertIsNone(self.view._voice_recorder)
        self.assertIsNone(self.view._draft_preview)
        self.assertFalse(self.view._media_preparing)
        self.view.confirm_outbound.assert_not_called()

    def test_confirmed_send_is_not_cancelled_or_retargeted_on_switch(self):
        self.view.handle_action("relay_reply", "message-0")
        self.view.handle_action("relay_review_text", json.dumps({"recipient": "", "text": "Reply"}))
        self.view.handle_action("relay_confirm_outbound", "confirmation-1")
        self.view.handle_action("relay_open_conversation", self.other)
        self.view.confirm_outbound.assert_called_once()
        self.view.cancel_outbound.assert_not_called()
        self.assertEqual(self.prepare.call_args.kwargs["reply_to_message_id"], "message-0")

    def test_scrolling_away_freezes_latest_page_until_follow_resumes(self):
        original = [item["message_id"] for item in self.host.model["messages"]]
        self.view.handle_action("relay_history_follow", "0")
        self.store.ingest(message(500))
        self.view.refresh()
        self.assertEqual([item["message_id"] for item in self.host.model["messages"]], original)
        self.assertEqual(self.store.conversation(self.key)["unread_count"], 1)
        self.view.handle_action("relay_history_follow", "1")
        self.assertEqual(self.host.model["messages"][-1]["message_id"], "message-500")

    def test_group_outgoing_and_other_thread_messages_cannot_be_reply_targets(self):
        self.view.handle_action("relay_reply", "message-200")
        self.assertIsNone(self.view._composer)
        self.store.ingest(message(300, outgoing=True))
        self.view.handle_action("relay_reply", "message-300")
        self.assertIsNone(self.view._composer)
        self.store.ingest(message(301, participants=["+15555550100", "+15555550200"], chat="group"))
        group = self.store.conversation_message("message-301")["conversation_id"]
        self.view.handle_action("relay_open_conversation", group)
        self.view.handle_action("relay_compose_conversation", "")
        self.view.handle_action("relay_reply", "message-301")
        self.assertIsNone(self.view._composer)
        self.prepare.assert_not_called()

    def test_failed_thread_load_cannot_reuse_a_previous_threads_read_checkpoint(self):
        self.view.history_provider = Mock(side_effect=RuntimeError("invented history failure"))
        self.view.mark_read = Mock()
        self.view.handle_action("relay_open_conversation", self.other)
        self.view.mark_read.assert_not_called()
        self.assertIsNone(self.view._history_page)
        self.assertEqual(self.host.model["messages"], [])
        self.assertIn("unavailable", self.host.model["historyMessage"])
        self.assertEqual(self.store.conversation(self.other)["unread_count"], 1)

    def test_failed_optional_outbox_does_not_block_incoming_history_and_no_provider_opens_no_store(self):
        provider = Mock()
        provider.history_changes.side_effect = RuntimeError("invented unavailable source")
        provider.history_generation = "invented-generation"
        self.service.set_outbound_history(provider)
        self.assertEqual(len(self.service.conversations().items), 2)
        self.assertTrue(self.service.conversation_history_status()["outbox_unavailable"])
        self.service.set_outbound_history(None)
        with patch("bmo.features.imessage_relay.outbound.state.OutboundStateStore") as outbox:
            self.assertEqual(len(self.service.thread_items(self.key).items), 30)
        outbox.assert_not_called()

    def test_incoming_and_outgoing_media_history_preserves_verified_bytes_and_missing_availability(self):
        from bmo.features.imessage_relay.media_library import ReceivedMediaLibrary
        from bmo.features.imessage_relay.receiver.protocol import decode_upload_session_request, encode_upload_session_request
        root = Path(self.temporary.name)
        self.service._media_library = ReceivedMediaLibrary(photo_directory=root / "Pictures",
            audio_directory=root / "Music", video_directory=root / "Videos")
        for number, category, mime in ((601, "photo", "image/jpeg"), (602, "video", "video/mp4"),
                                       (603, "unknown", "audio/mp4")):
            content = b"invented media bytes"
            event = json.loads(message(number, outgoing=number % 2 == 0).event_json)
            event.update(text=None, attachments=[{"attachment_id": f"attachment-{number}",
                "parent_message_id": f"message-{number}", "transfer_name": f"Invented media {number}",
                "uti": None, "mime_type": mime, "media_category": category, "declared_bytes": len(content),
                "actual_bytes": len(content), "availability": "available", "components": []}])
            envelope = decode_event_envelope(json.dumps({"protocol_version": 1,
                "request_id": f"request-{number}", "event": event}).encode())
            self.assertEqual(self.store.ingest(envelope).value, "attachments_pending")
            self.assertIsNone(self.store.conversation_message(f"message-{number}"))
            session = self.store.begin_attachment_upload(decode_upload_session_request(encode_upload_session_request(
                request_id=f"upload-{number}", event_id=f"message-{number}", blob_id=f"attachment-{number}",
                expected_bytes=len(content), content_sha256=hashlib.sha256(content).hexdigest())))
            self.store.append_attachment_chunk(upload_id=session.upload_id, offset=0, chunk=content)
            self.assertEqual(self.store.ingest(envelope).value, "accepted")
            item = self.service.message_item(f"message-{number}")
            self.assertEqual(item.attachments[0].label, f"Invented media {number}")
            self.assertTrue(item.attachments[0].available)
            self.assertEqual(Path(item.attachments[0].path).read_bytes(), content)
            self.assertEqual(item.message_id, f"message-{number}")
            self.assertEqual(item.chat_id, "invented-direct")
            self.store.get_attachment(f"message-{number}", f"attachment-{number}").storage_path.unlink()
            self.assertFalse(self.service.message_item(f"message-{number}").attachments[0].available)
        self.assertEqual(self.store.conversation(self.key)["preview"], "Voice message")


if __name__ == "__main__":
    unittest.main()
