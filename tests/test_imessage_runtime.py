"""Opt-in kiosk receiver lifecycle, feed, and status UI coverage."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import ANY, Mock, patch

import bmo.features.imessage_relay.feature as relay_feature

from bmo.features import FeatureMenuContext, ToolRegistry
from bmo.features.imessage_relay import (
    IMESSAGE_RELAY_MENU_ITEM,
    IMessageRelayTool,
    RelayFeatureConfig,
    RelayRuntimeService,
    RelayRuntimeStatus,
    register_metadata,
)
from bmo.features.imessage_relay.receiver import (
    EVENT_PATH,
    decode_event_envelope,
    encode_event_envelope,
    sign_request,
)
from bmo.features.imessage_relay.phone_control import PhoneControlRuntimeStatus
from bmo.features.imessage_relay.outbound import OutboundConfirmation, OutboundTextCoordinator
from bmo.features.imessage_relay.relay import (
    Direction,
    EventKind,
    MessagesReader,
    ReactionEvent,
    ReactionKind,
    Sender,
    SenderKind,
    apple_nanoseconds_to_datetime,
)
from bmo.features.imessage_relay.relay.sender import HTTPEventTransport
from bmo.features.imessage_relay.relay.timestamps import APPLE_EPOCH
from bmo.features.loader import DEFAULT_FEATURE_MODULES, load_feature_registry
from bmo.menu_loader import load_menu_catalog
from bmo.qt.views.imessage_relay import QtIMessageRelayView


SECRET_ENV = "TEST_IMESSAGE_RUNTIME_SECRET"
SECRET_TEXT = "invented-runtime-secret-material-1234567890"


class RuntimeMessagesFixture:
    def __init__(self, root: Path) -> None:
        self.messages_root = root / "SMS"
        self.messages_root.mkdir()
        self.database_path = self.messages_root / "sms.db"
        self.connection = sqlite3.connect(self.database_path)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.executescript(
            """
            CREATE TABLE message (
                guid TEXT, text TEXT, attributedBody BLOB, handle_id INTEGER,
                service TEXT, account_guid TEXT, date INTEGER,
                is_from_me INTEGER, associated_message_guid TEXT,
                associated_message_type INTEGER NOT NULL DEFAULT 0,
                associated_message_range_location INTEGER,
                associated_message_range_length INTEGER, reply_to_guid TEXT
            );
            CREATE TABLE handle (id TEXT, service TEXT);
            CREATE TABLE chat (guid TEXT, service_name TEXT);
            CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
            CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER);
            CREATE TABLE attachment (
                guid TEXT, filename TEXT, uti TEXT, mime_type TEXT,
                transfer_name TEXT, total_bytes INTEGER
            );
            CREATE TABLE message_attachment_join (
                message_id INTEGER, attachment_id INTEGER
            );
            INSERT INTO handle(ROWID, id, service)
                VALUES (1, 'invented-runtime-handle', 'iMessage');
            INSERT INTO chat(ROWID, guid, service_name)
                VALUES (1, 'invented-runtime-chat', 'iMessage');
            INSERT INTO chat_handle_join(chat_id, handle_id) VALUES (1, 1);
            """
        )
        now = datetime.now(timezone.utc)
        delta = now - APPLE_EPOCH
        timestamp_ns = (
            delta.days * 86_400 * 1_000_000_000
            + delta.seconds * 1_000_000_000
            + delta.microseconds * 1_000
        )
        self.connection.execute(
            """
            INSERT INTO message(
                ROWID, guid, text, handle_id, service, date, is_from_me,
                associated_message_type
            ) VALUES (
                1, 'invented-runtime-message', 'invented runtime text',
                1, 'iMessage', ?, 0, 0
            )
            """,
            (timestamp_ns,),
        )
        self.connection.execute(
            "INSERT INTO chat_message_join(chat_id, message_id) VALUES (1, 1)"
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


def write_receiver_config(root: Path) -> Path:
    receiver_config = root / "receiver.json"
    receiver_config.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "bind_host": "127.0.0.1",
                "port": 0,
                "state_path": str(root / "receiver.db"),
                "tls_cert_path": None,
                "tls_key_path": None,
                "allow_insecure_loopback": True,
                "key_id": "invented-runtime-key",
                "shared_secret_env": SECRET_ENV,
                "max_clock_skew_seconds": 300,
                "max_request_bytes": 2 * 1024 * 1024,
                "request_timeout_seconds": 2,
                "photo_directory": str(root / "Pictures"),
                "audio_directory": str(root / "Music"),
                "video_directory": str(root / "Videos"),
            }
        ),
        encoding="utf-8",
    )
    return receiver_config


class IMessageRuntimeRegistrationTests(unittest.TestCase):
    def test_outbound_registration_is_explicit_and_failure_isolated(self) -> None:
        disabled = RelayFeatureConfig(receiver_config_path=Path("receiver.json"))
        with patch.object(
            relay_feature, "load_phone_control_config"
        ) as load_control:
            self.assertIsNone(relay_feature._create_outbound_controller(disabled))
        load_control.assert_not_called()

        enabled = replace(
            disabled,
            outbound_enabled=True,
            outbound_state_path=Path("private/outbound.db"),
        )
        store = Mock()
        client = Mock()
        coordinator = Mock()
        with (
            patch.object(
                relay_feature,
                "load_phone_control_config",
                return_value=Mock(),
            ),
            patch.object(
                relay_feature, "OutboundStateStore", return_value=store
            ) as store_factory,
            patch.object(
                relay_feature, "OutboundCommandClient", return_value=client
            ) as client_factory,
            patch.object(
                relay_feature, "OutboundTextCoordinator", return_value=coordinator
            ),
        ):
            result = relay_feature._create_outbound_controller(enabled)

        self.assertIs(result, coordinator)
        store_factory.assert_called_once_with(Path("private/outbound.db"))
        client_factory.assert_called_once_with(
            ANY,
            store,
            owns_store=True,
        )

    def test_invalid_outbound_setting_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "outbound_enabled"):
            relay_feature.load_feature_config({"outbound_enabled": "yes"})

    def test_feature_is_opt_in_and_disabled_entry_is_not_imported(self) -> None:
        self.assertNotIn("bmo.features.imessage_relay", DEFAULT_FEATURE_MODULES)
        config = {
            "features": [
                {
                    "module": "bmo.features.imessage_relay",
                    "enabled": False,
                    "settings": {"receiver_config_path": "not validated"},
                }
            ]
        }

        with patch("bmo.features.loader._load_module") as load_module:
            result = load_feature_registry(config)

        load_module.assert_not_called()
        self.assertEqual(result.registry.menu_items, ())
        self.assertEqual(result.failures, ())

    def test_metadata_and_menu_discovery_are_resource_free(self) -> None:
        registry = ToolRegistry()
        with (
            patch("bmo.features.imessage_relay.feature.load_receiver_config") as receiver,
            patch("bmo.features.imessage_relay.feature.build_server") as server,
        ):
            register_metadata(registry, {"invalid": object()})
            menu = load_menu_catalog(
                {
                    "features": [
                        {
                            "module": "bmo.features.imessage_relay",
                            "enabled": True,
                            "settings": {"receiver_config_path": object()},
                        }
                    ],
                    "modes": [],
                }
            )

        receiver.assert_not_called()
        server.assert_not_called()
        self.assertEqual(registry.menu_items, (IMESSAGE_RELAY_MENU_ITEM,))
        self.assertEqual(
            IMESSAGE_RELAY_MENU_ITEM.icon_path.parts[-3:],
            ("graphics", "icons", "message.png"),
        )
        self.assertEqual(menu.catalog.items[0].name, "feature:imessage_relay")
        registry.close()

    def test_invalid_settings_are_isolated_and_later_feature_loads(self) -> None:
        result = load_feature_registry(
            {
                "features": [
                    {
                        "module": "bmo.features.imessage_relay",
                        "enabled": True,
                        "settings": {"reconciliation_recent_days": 0},
                    },
                    {
                        "module": "bmo.features.get_time",
                        "enabled": True,
                        "settings": {},
                    },
                ]
            },
            reporter=lambda _message: None,
        )

        self.assertEqual(result.registry.actions, {"get_time"})
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(result.failures[0].module, "bmo.features.imessage_relay")
        result.registry.close()

    def test_missing_private_config_registers_visible_degraded_status(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = load_feature_registry(
                {
                    "features": [
                        {
                            "module": "bmo.features.imessage_relay",
                            "enabled": True,
                            "settings": {
                                "receiver_config_path": root / "missing.json"
                            },
                        },
                        {
                            "module": "bmo.features.get_time",
                            "enabled": True,
                            "settings": {},
                        },
                    ]
                }
            )
            tool = result.registry.get("imessage_relay")
            assert isinstance(tool, IMessageRelayTool)

            status = tool.service.status()

            self.assertEqual(result.failures, ())
            self.assertEqual(result.registry.actions, {"get_time"})
            self.assertEqual(status.service_state, "unavailable")
            self.assertEqual(status.service_error_code, "receiver_config_invalid")
            self.assertFalse(status.listening)
            result.registry.close()

    def test_enabled_service_starts_and_registry_close_releases_port(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receiver_config = write_receiver_config(root)
            with patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}):
                result = load_feature_registry(
                    {
                        "features": [
                            {
                                "module": "bmo.features.imessage_relay",
                                "enabled": True,
                                "settings": {
                                    "receiver_config_path": receiver_config,
                                    "relay_config_path": "retired-value-is-ignored",
                                    "source_config_path": "retired-value-is-ignored",
                                },
                            }
                        ]
                    }
                )
                tool = result.registry.get("imessage_relay")
                assert isinstance(tool, IMessageRelayTool)
                status = tool.service.status()
                port = int(tool.service._server.server_address[1])

                self.assertEqual(result.failures, ())
                self.assertTrue(status.listening)
                self.assertEqual(status.incoming_state, "ready")
                self.assertEqual(
                    status.reconciliation_error_code,
                    "phone_control_config_invalid",
                )
                result.registry.close()
                result.registry.close()

            self.assertEqual(tool.service.status().service_state, "closed")
            self.assertFalse(tool.service._server_thread.is_alive())
            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(("127.0.0.1", port))
            finally:
                probe.close()


class IMessageRuntimeReceiverTests(unittest.TestCase):
    def test_listener_receipt_updates_runtime_status_and_feed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = RuntimeMessagesFixture(root)
            receiver_config = write_receiver_config(root)
            event = MessagesReader(
                fixture.database_path,
                messages_root=fixture.messages_root,
            ).scan(limit=10).events[0]
            request_id = "invented-runtime-request"
            body = encode_event_envelope(event, request_id)
            headers = sign_request(
                SECRET_TEXT.encode("utf-8"),
                key_id="invented-runtime-key",
                method="POST",
                path=EVENT_PATH,
                timestamp=int(time.time()),
                nonce="invented-runtime-nonce",
                body=body,
            )
            headers.update(
                {"Content-Type": "application/json", "Accept": "application/json"}
            )

            with patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}):
                service = RelayRuntimeService(
                    RelayFeatureConfig(receiver_config_path=receiver_config)
                )
                transport = HTTPEventTransport(
                    f"http://127.0.0.1:{service._server.server_address[1]}",
                    allow_insecure_loopback=True,
                )
                try:
                    response = transport.send(body=body, headers=headers)
                    status = service.status()
                    feed = service.recent_items()
                finally:
                    transport.close()
                    service.close()
                    fixture.close()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(status.received_events, 1)
        self.assertEqual(len(feed), 1)
        self.assertEqual(feed[0].sender, "invented-runtime-handle")
        self.assertEqual(feed[0].text, "invented runtime text")
        self.assertEqual(feed[0].message_id, "invented-runtime-message")
        self.assertEqual(feed[0].chat_id, "invented-runtime-chat")
        self.assertEqual(feed[0].participant_ids, ("invented-runtime-handle",))
        self.assertIsNone(status.last_reconciliation)

    def test_feed_renders_same_receipt_batch_in_source_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = RuntimeMessagesFixture(root)
            receiver_config = write_receiver_config(root)
            first = MessagesReader(
                fixture.database_path,
                messages_root=fixture.messages_root,
            ).scan(limit=10).events[0]
            with patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}):
                service = RelayRuntimeService(
                    RelayFeatureConfig(receiver_config_path=receiver_config)
                )
                try:
                    for index, text in enumerate(("first", "second", "third"), 1):
                        timestamp = first.timestamp_raw_ns + index * 1_000_000_000
                        event = replace(
                            first,
                            event_id=f"EVENT-{4 - index}",
                            message_id=f"EVENT-{4 - index}",
                            source_rowid=index,
                            timestamp_raw_ns=timestamp,
                            timestamp_utc=apple_nanoseconds_to_datetime(timestamp),
                            text=text,
                        )
                        envelope = decode_event_envelope(
                            encode_event_envelope(event, f"REQUEST-{index}")
                        )
                        service._receiver_store.ingest(envelope, received_at_ms=100)
                    feed = service.recent_items()
                finally:
                    service.close()
                    fixture.close()

        self.assertEqual([item.text for item in feed], ["third", "second", "first"])

    def test_feed_applies_and_removes_reaction_badge_on_target_message(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = RuntimeMessagesFixture(root)
            receiver_config = write_receiver_config(root)
            message = MessagesReader(
                fixture.database_path,
                messages_root=fixture.messages_root,
            ).scan(limit=10).events[0]
            # Apple does not guarantee that a reaction sorts before its target.
            # Keep this addition older to verify order-independent folding.
            added_timestamp = message.timestamp_raw_ns - 1_000_000_000
            removed_timestamp = message.timestamp_raw_ns + 2_000_000_000
            added = ReactionEvent(
                schema_version=1,
                event_kind=EventKind.REACTION_ADDED,
                event_id="REACTION-ADDED",
                source_rowid=2,
                chat_id=message.chat_id,
                participant_ids=message.participant_ids,
                sender=Sender(kind=SenderKind.SELF, identifier="self"),
                direction=Direction.OUTGOING,
                timestamp_raw_ns=added_timestamp,
                timestamp_utc=apple_nanoseconds_to_datetime(added_timestamp),
                target_message_id=message.message_id,
                target_part=0,
                reaction_kind=ReactionKind.THUMBS_UP,
                source_reaction_type=2001,
            )
            replacement_timestamp = message.timestamp_raw_ns + 1_000_000_000
            replacement = ReactionEvent(
                schema_version=1,
                event_kind=EventKind.REACTION_ADDED,
                event_id="REACTION-REPLACEMENT",
                source_rowid=3,
                chat_id=message.chat_id,
                participant_ids=message.participant_ids,
                sender=Sender(kind=SenderKind.SELF, identifier="self"),
                direction=Direction.OUTGOING,
                timestamp_raw_ns=replacement_timestamp,
                timestamp_utc=apple_nanoseconds_to_datetime(replacement_timestamp),
                target_message_id=message.message_id,
                target_part=0,
                reaction_kind=ReactionKind.THUMBS_DOWN,
                source_reaction_type=2002,
            )
            removed = ReactionEvent(
                schema_version=1,
                event_kind=EventKind.REACTION_REMOVED,
                event_id="REACTION-REMOVED",
                source_rowid=4,
                chat_id=message.chat_id,
                participant_ids=message.participant_ids,
                sender=Sender(kind=SenderKind.SELF, identifier="self"),
                direction=Direction.OUTGOING,
                timestamp_raw_ns=removed_timestamp,
                timestamp_utc=apple_nanoseconds_to_datetime(removed_timestamp),
                target_message_id=message.message_id,
                target_part=0,
                reaction_kind=ReactionKind.UNKNOWN,
                source_reaction_type=3002,
                removed_event_id=replacement.event_id,
            )
            with patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}):
                service = RelayRuntimeService(
                    RelayFeatureConfig(receiver_config_path=receiver_config)
                )
                try:
                    for event in (message, added):
                        envelope = decode_event_envelope(
                            encode_event_envelope(event, "REQUEST-" + event.event_id)
                        )
                        service._receiver_store.ingest(envelope, received_at_ms=100)
                    added_feed = service.recent_items()
                    service._receiver_store.ingest(
                        decode_event_envelope(
                            encode_event_envelope(replacement, "REQUEST-REPLACEMENT")
                        ),
                        received_at_ms=100,
                    )
                    replaced_feed = service.recent_items()
                    service._receiver_store.ingest(
                        decode_event_envelope(
                            encode_event_envelope(removed, "REQUEST-REMOVED")
                        ),
                        received_at_ms=100,
                    )
                    removed_feed = service.recent_items()
                finally:
                    service.close()
                    fixture.close()

        self.assertEqual(len(added_feed), 1)
        self.assertEqual(
            [(badge.kind, badge.count) for badge in added_feed[0].reactions],
            [("thumbs_up", 1)],
        )
        self.assertEqual(len(replaced_feed), 1)
        self.assertEqual(
            [(badge.kind, badge.count) for badge in replaced_feed[0].reactions],
            [("thumbs_down", 1)],
        )
        self.assertEqual(len(removed_feed), 1)
        self.assertEqual(removed_feed[0].reactions, ())

    def test_reconciliation_is_unavailable_until_phone_control_exists(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receiver_config = write_receiver_config(root)
            with patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}):
                service = RelayRuntimeService(
                    RelayFeatureConfig(receiver_config_path=receiver_config)
                )
                try:
                    self.assertFalse(service.reconcile_recent())
                    self.assertFalse(service.reconcile_month(2026, 9))
                    status = service.status()
                finally:
                    service.close()

        self.assertFalse(status.reconciliation_available)
        self.assertEqual(
            status.reconciliation_error_code,
            "phone_control_config_invalid",
        )

    def test_phone_control_starts_resumes_and_owns_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receiver_config = write_receiver_config(root)
            coordinator = Mock()
            coordinator.status.return_value = PhoneControlRuntimeStatus(
                phone_state="available",
                error_code=None,
                backlog_count=5,
                reconciliation_state="idle",
                reconciliation_error_code=None,
                last_reconciliation=None,
            )
            coordinator.reconcile_recent.return_value = True
            coordinator.reconcile_month.return_value = True
            with (
                patch.dict(os.environ, {SECRET_ENV: SECRET_TEXT}),
                patch(
                    "bmo.features.imessage_relay.feature.load_phone_control_config",
                    return_value=Mock(),
                ),
                patch(
                    "bmo.features.imessage_relay.feature.PhoneControlCoordinator",
                    return_value=coordinator,
                ),
            ):
                service = RelayRuntimeService(
                    RelayFeatureConfig(
                        receiver_config_path=receiver_config,
                        phone_control_config_path=root / "control.json",
                    )
                )
                try:
                    status = service.status()
                    self.assertTrue(service.reconcile_recent())
                    self.assertTrue(service.reconcile_month(2026, 9))
                finally:
                    service.close()

        coordinator.start.assert_called_once_with()
        self.assertEqual(status.incoming_state, "connected")
        self.assertTrue(status.reconciliation_available)
        self.assertEqual(status.phone_backlog_count, 5)
        coordinator.reconcile_recent.assert_called_once_with(None)
        coordinator.reconcile_month.assert_called_once_with(2026, 9, None)
        coordinator.close.assert_called_once_with()


class IMessageRuntimeViewTests(unittest.TestCase):
    def test_qml_keeps_a_stable_feed_model_between_status_refreshes(self) -> None:
        qml_root = Path(__file__).resolve().parents[1] / "bmo/qt/qml"
        source = (qml_root / "IMessageRelayView.qml").read_text(encoding="utf-8")
        hosted = (qml_root / "HostedView.qml").read_text(encoding="utf-8")
        adapter = (
            Path(__file__).resolve().parents[1]
            / "bmo/qt/views/imessage_relay.py"
        ).read_text(encoding="utf-8")

        self.assertIn("function syncMessages()", source)
        self.assertIn("model: root.displayedMessages", source)
        self.assertNotIn("model: viewModel.messages", source)
        self.assertIn("previousY = messageList.contentY", source)
        self.assertIn("id: reactionBadges", source)
        self.assertIn("model: messageCard.modelData.reactions || []", source)
        self.assertIn("function reactionIcon(kind)", source)
        self.assertIn('"relay_open_attachment",', source)
        self.assertIn("attachmentPreview.modelData.path", source)
        self.assertIn('objectName: "relayPhotoThumbnail"', source)
        self.assertIn('objectName: "relayVideoThumbnail"', source)
        self.assertIn('objectName: "relayAudioTile"', source)
        self.assertIn("MouseArea {", source)
        self.assertIn("import QtMultimedia", source)
        self.assertIn('objectName: "relayMediaViewer"', source)
        self.assertIn('objectName: "relayPhotoViewer"', source)
        self.assertIn('objectName: "relayVideoViewer"', source)
        self.assertIn('objectName: "relayMediaPlayer"', source)
        self.assertIn('objectName: "relayNewMessageButton"', source)
        self.assertIn('objectName: "relayReplyButton"', source)
        self.assertIn('objectName: "relayComposePanel"', source)
        self.assertIn('objectName: "relayConfirmationPanel"', source)
        self.assertIn('objectName: "relayConfirmSendButton"', source)
        self.assertIn('mediaViewer.mediaCategory === "photo"', source)
        self.assertIn('? (mediaViewer.selected.source || "")', source)
        self.assertIn("MediaPlayer {", source)
        self.assertIn('root.send("relay_close_attachment")', source)
        self.assertNotIn("QDesktopServices", adapter)
        self.assertNotIn("RECEIVER AVAILABLE", source)
        self.assertNotIn("RECEIVED", source)
        self.assertNotIn("RECONCILIATION", source)
        self.assertNotIn("INCOMING MESSAGES", source)
        self.assertIn('objectName: "relayConnectionIndicator"', hosted)
        self.assertIn('controller.viewKind === "imessage_relay"', hosted)
        self.assertIn(
            'viewModel.healthy === true && viewModel.incomingState === "connected"',
            hosted,
        )
        for name in (
            "heart.svg",
            "thumbs-up.svg",
            "thumbs-down.svg",
            "haha.svg",
            "emphasize.svg",
            "question.svg",
            "unknown.svg",
        ):
            self.assertTrue(
                (qml_root / "assets/imessage_reactions" / name).is_file(),
                name,
            )

    def status(self, **changes: object) -> RelayRuntimeStatus:
        values: dict[str, object] = {
            "service_state": "available",
            "service_error_code": None,
            "listening": True,
            "received_events": 4,
            "pending_events": 1,
            "complete_attachments": 2,
            "partial_attachments": 0,
            "reconciliation_state": "unavailable",
            "reconciliation_error_code": "phone_control_not_configured",
            "reconciliation_available": False,
            "last_reconciliation": None,
            "incoming_state": "ready",
            "incoming_error_code": None,
            "phone_backlog_count": None,
        }
        values.update(changes)
        return RelayRuntimeStatus(**values)

    def test_qt_view_payload_and_actions_select_only_current_attachments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            attachment = Path(directory) / "invented.jpg"
            attachment.write_bytes(b"invented")
            host = Mock()
            recent = Mock(return_value=False)
            month = Mock(return_value=False)
            closed = Mock()
            view = QtIMessageRelayView(
                host,
                status_provider=self.status,
                reconcile_recent=recent,
                reconcile_month=month,
                on_close=closed,
                feed_provider=lambda: (
                    {
                        "kind": "message",
                        "sender": "invented sender",
                        "timestamp": "2026-09-05T00:00:00+00:00",
                        "text": "invented message",
                        "attachments": (
                            {
                                "label": "invented.jpg",
                                "media_category": "photo",
                                "path": str(attachment),
                                "available": True,
                            },
                        ),
                        "reactions": ({"kind": "thumbs_up", "count": 1},),
                        "message_id": "invented-message-id",
                        "chat_id": "invented-chat-id",
                        "participant_ids": ("+15555550100",),
                    },
                ),
            )

            payload = view.payload()
            view.handle_action("relay_open_attachment", str(attachment))
            selected_payload = view.payload()
            view.handle_action("relay_close_attachment", "")
            closed_payload = view.payload()
            view.handle_action(
                "relay_open_attachment",
                str(attachment.parent / "other"),
            )
            unavailable_attachment_payload = view.payload()
            view.handle_action("relay_reconcile_recent", "")
            unavailable_payload = view.payload()
            view.handle_action("relay_reconcile_month", "private-value")
            invalid_payload = view.payload()
            view.close()

        self.assertEqual(payload["receivedEvents"], 4)
        self.assertEqual(payload["messages"][0]["attachments"][0]["path"], str(attachment))
        self.assertEqual(
            Path(
                payload["messages"][0]["attachments"][0]["source"].toLocalFile()
            ),
            attachment.resolve(),
        )
        self.assertEqual(
            payload["messages"][0]["reactions"],
            [{"kind": "thumbs_up", "count": 1}],
        )
        self.assertEqual(
            Path(selected_payload["selectedAttachment"]["source"].toLocalFile()),
            attachment.resolve(),
        )
        self.assertEqual(
            selected_payload["selectedAttachment"]["mediaCategory"],
            "photo",
        )
        self.assertIsNone(closed_payload["selectedAttachment"])
        self.assertEqual(
            unavailable_attachment_payload["error"],
            "Attachment is unavailable.",
        )
        self.assertEqual(unavailable_payload["error"], "Reconciliation is unavailable.")
        self.assertEqual(invalid_payload["error"], "Enter a UTC month as YYYY-MM.")
        recent.assert_called_once()
        month.assert_not_called()
        closed.assert_called_once_with()

    def test_qt_view_requires_exact_review_before_confirming_new_text(self) -> None:
        host = Mock()
        prepare = Mock(
            return_value=OutboundConfirmation(
                confirmation_id="confirmation123",
                command_id="command123",
                kind="text",
                recipient_ids=("+15555550100",),
                is_reply=False,
                text="Invented outbound text",
                media_names=(),
                reaction_kind=None,
                reaction_operation=None,
                expires_in_seconds=120,
            )
        )
        confirm = Mock(return_value=True)
        cancel = Mock()
        outbound_status = Mock(
            return_value=type(
                "Status",
                (),
                {"state": "idle", "error_code": None},
            )()
        )
        view = QtIMessageRelayView(
            host,
            status_provider=self.status,
            reconcile_recent=Mock(),
            reconcile_month=Mock(),
            on_close=Mock(),
            prepare_outbound_text=prepare,
            confirm_outbound=confirm,
            cancel_outbound=cancel,
            outbound_status_provider=outbound_status,
        )

        view.handle_action("relay_new_message", "")
        self.assertEqual(view.payload()["composer"]["mode"], "new")
        view.handle_action(
            "relay_review_text",
            json.dumps(
                {
                    "recipient": "+15555550100",
                    "text": "Invented outbound text",
                }
            ),
        )
        confirmation = view.payload()["outboundConfirmation"]
        self.assertEqual(confirmation["confirmation_id"], "confirmation123")
        self.assertEqual(confirmation["text"], "Invented outbound text")
        confirm.assert_not_called()

        view.handle_action("relay_confirm_outbound", "wrong")
        confirm.assert_not_called()
        view.handle_action("relay_confirm_outbound", "confirmation123")

        prepare.assert_called_once_with(
            recipient_ids=("+15555550100",),
            text="Invented outbound text",
            chat_id=None,
            reply_to_message_id=None,
        )
        confirm.assert_called_once()
        outbound_status.return_value = type(
            "Status",
            (),
            {"state": "sent", "error_code": None},
        )()
        self.assertEqual(view.payload()["outboundState"], "sent")
        self.assertEqual(
            view.payload()["outboundMessage"],
            "Message accepted by the phone.",
        )
        self.assertIsNone(view.payload()["outboundConfirmation"])

    def test_reply_lookup_failures_show_the_actual_failure_without_claiming_deletion(self) -> None:
        messages = {
            "apple_reply_target_unavailable": "The phone could not find the selected original message. Nothing was sent.",
            "apple_reply_database_unavailable": "The phone could not check the original message. Nothing was sent.",
            "apple_reply_lookup_timeout": "The phone timed out loading the original message. Nothing was sent.",
            "apple_reply_lookup_failed": "The phone could not load the original message. Nothing was sent.",
        }
        status = Mock()
        view = QtIMessageRelayView(
            Mock(), status_provider=self.status, reconcile_recent=Mock(),
            reconcile_month=Mock(), on_close=Mock(), prepare_outbound_text=Mock(),
            confirm_outbound=Mock(), cancel_outbound=Mock(), outbound_status_provider=status,
        )
        self.addCleanup(view.close)
        for code, message in messages.items():
            with self.subTest(code=code):
                status.return_value = type("Status", (), {"state": "failed", "error_code": code})()
                self.assertEqual(view.payload()["outboundMessage"], message)
                status.return_value = type("Status", (), {"state": "uncertain", "error_code": code})()
                self.assertEqual(view.payload()["outboundMessage"],
                    "Message result is uncertain; it will not be sent again automatically.")

    def test_qt_view_resolves_reply_context_from_current_feed(self) -> None:
        host = Mock()
        prepare = Mock(
            return_value=OutboundConfirmation(
                confirmation_id="reply123",
                command_id="reply-command",
                kind="text",
                recipient_ids=("+15555550100",),
                is_reply=True,
                text="Invented reply",
                media_names=(),
                reaction_kind=None,
                reaction_operation=None,
                expires_in_seconds=120,
            )
        )
        view = QtIMessageRelayView(
            host,
            status_provider=self.status,
            reconcile_recent=Mock(),
            reconcile_month=Mock(),
            on_close=Mock(),
            feed_provider=lambda: (
                {
                    "kind": "message",
                    "sender": "+15555550100",
                    "timestamp": "2026-09-12T00:00:00+00:00",
                    "text": "Invented incoming text",
                    "attachments": (),
                    "reactions": (),
                    "message_id": "message123",
                    "chat_id": "chat123",
                    "participant_ids": ("+15555550100",),
                },
            ),
            prepare_outbound_text=prepare,
            confirm_outbound=Mock(),
            cancel_outbound=Mock(),
            outbound_status_provider=lambda: type(
                "Status", (), {"state": "idle", "error_code": None}
            )(),
        )

        view.payload()
        view.handle_action("relay_reply", "message123")
        composer = view.payload()["composer"]
        self.assertEqual(composer["mode"], "reply")
        self.assertEqual(composer["recipient"], "+15555550100")
        view.handle_action(
            "relay_review_text",
            json.dumps({"recipient": "tampered", "text": "Invented reply"}),
        )

        prepare.assert_called_once_with(
            recipient_ids=("+15555550100",),
            text="Invented reply",
            chat_id="chat123",
            reply_to_message_id="message123",
        )

    def test_qt_view_without_outbound_callbacks_cannot_compose(self) -> None:
        view = QtIMessageRelayView(
            Mock(),
            status_provider=self.status,
            reconcile_recent=Mock(),
            reconcile_month=Mock(),
            on_close=Mock(),
        )

        self.assertFalse(view.payload()["outboundAvailable"])
        view.handle_action("relay_new_message", "")

        self.assertEqual(view.payload()["error"], "Outbound messaging is unavailable.")
        self.assertIsNone(view.payload()["composer"])

    def _reply_view(self):
        feed = [{
            "kind": "message", "message_id": "message123", "chat_id": "chat123",
            "participant_ids": ("+15555550100",), "sender": "+15555550100",
            "text": "Invented original message", "attachments": (), "reactions": (),
        }]
        coordinator = OutboundTextCoordinator(Mock())
        self.addCleanup(coordinator.close)
        view = QtIMessageRelayView(
            Mock(), status_provider=self.status, reconcile_recent=Mock(),
            reconcile_month=Mock(), on_close=Mock(), feed_provider=lambda: tuple(feed),
            prepare_outbound_text=coordinator.prepare_text,
            confirm_outbound=coordinator.confirm, cancel_outbound=coordinator.cancel,
            outbound_status_provider=coordinator.status,
        )
        self.addCleanup(view.close)
        view.payload()
        return view, feed, coordinator

    def test_reply_selection_rejects_a_removed_target_before_display_refresh(self) -> None:
        view, feed, coordinator = self._reply_view()
        feed.clear()
        view.handle_action("relay_reply", "message123")
        self.assertIsNone(view.payload()["composer"])
        self.assertEqual(view.payload()["error"], "That reply target is unavailable.")
        self.assertEqual(coordinator.status().state, "idle")

    def test_reply_review_rejects_destination_changes_and_never_submits(self) -> None:
        for field, value in (("chat_id", "changed-chat"), ("participant_ids", ("+15555550199",))):
            with self.subTest(field=field):
                view, feed, coordinator = self._reply_view()
                view.handle_action("relay_reply", "message123")
                feed[0][field] = value
                view.handle_action("relay_review_text", json.dumps({
                    "recipient": "+15555550100", "text": "Invented reply",
                }))
                payload = view.payload()
                self.assertIsNone(payload["composer"])
                self.assertIsNone(payload["outboundConfirmation"])
                self.assertIn("target changed", payload["error"])
                self.assertEqual(coordinator.status().state, "idle")
                coordinator._client.submit.assert_not_called()

    def test_reply_review_rejects_a_target_removed_after_composing(self) -> None:
        view, feed, coordinator = self._reply_view()
        view.handle_action("relay_reply", "message123")
        feed.clear()
        view.handle_action("relay_review_text", json.dumps({
            "recipient": "+15555550100", "text": "Invented reply",
        }))
        self.assertIsNone(view.payload()["outboundConfirmation"])
        self.assertIsNone(view.payload()["composer"])
        coordinator._client.submit.assert_not_called()

    def test_reply_review_shows_original_context_and_view_close_cancels_gate(self) -> None:
        view, feed, coordinator = self._reply_view()
        view.handle_action("relay_reply", "message123")
        composer = view.payload()["composer"]
        self.assertEqual(composer["recipient"], "+15555550100")
        self.assertEqual(composer["replyPreview"], feed[0]["text"])
        self.assertEqual(composer["chatId"], "chat123")
        view.handle_action("relay_review_text", json.dumps({
            "recipient": "forged-recipient", "text": "Invented reply",
        }))
        payload = view.payload()
        self.assertEqual(payload["replyPreview"], feed[0]["text"])
        self.assertTrue(payload["outboundConfirmation"]["is_reply"])
        self.assertEqual(coordinator.status().state, "awaiting_confirmation")
        view.close()
        view.close()
        self.assertEqual(coordinator.status().state, "idle")
        coordinator.prepare_text(recipient_ids=("+15555550100",), text="Another invented draft")
        coordinator._client.submit.assert_not_called()

    def test_group_reply_is_unavailable_without_creating_a_confirmation(self) -> None:
        view, feed, coordinator = self._reply_view()
        feed[0]["participant_ids"] = ("+15555550100", "+15555550101")
        view.handle_action("relay_reply", "message123")
        self.assertEqual(view.payload()["error"], "Group replies are not available.")
        self.assertIsNone(view.payload()["composer"])
        coordinator._client.submit.assert_not_called()

    def test_qml_reply_recipient_switch_and_draft_refresh(self) -> None:
        script = r'''
from pathlib import Path
from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView

class Controller(QObject):
    def __init__(self):
        super().__init__()
        self.requests = []

    @Slot(str, str)
    def requestViewAction(self, action, value):
        self.requests.append((action, value))

app = QGuiApplication([])
controller = Controller()
window = QQuickView()
base = {"messages": [], "composer": None, "outboundConfirmation": None}
window.setInitialProperties({"controller": controller, "viewModel": base})
window.setSource(QUrl.fromLocalFile(str(Path("bmo/qt/qml/IMessageRelayView.qml").resolve())))
assert window.status() == QQuickView.Ready, window.errors()
window.resize(800, 420)
window.show()
root = window.rootObject()
recipient = root.findChild(QObject, "relayRecipientField")
message = root.findChild(QObject, "relayMessageField")

def compose(draft):
    root.setProperty("viewModel", dict(base, composer=draft))
    for _ in range(3):
        app.processEvents()

first = {"mode": "reply", "draftId": "first", "messageId": "message-1", "recipient": "+15555550100"}
compose(first)
assert recipient.property("text") == "+15555550100"
assert recipient.property("readOnly") is True
message.setProperty("text", "Invented user draft")
compose(dict(first))
assert message.property("text") == "Invented user draft"
second = dict(first, draftId="second", messageId="message-2", recipient="+15555550101")
compose(second)
assert recipient.property("text") == "+15555550101", recipient.property("text")
assert message.property("text") == ""
compose(None)
compose({"mode": "new", "draftId": "new", "recipient": ""})
recipient.setProperty("text", "+15555550199")
message.setProperty("text", "Invented new text")
compose({"mode": "new", "draftId": "new", "recipient": ""})
assert recipient.property("text") == "+15555550199"
assert message.property("text") == "Invented new text"
assert all(action == "relay_refresh" for action, value in controller.requests), controller.requests
window.close()
'''
        environment = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(
            [sys.executable, "-B", "-c", script],
            cwd=Path(__file__).resolve().parents[1], env=environment,
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_tool_closes_view_before_service(self) -> None:
        service = Mock()
        menu = Mock()
        factory = Mock(return_value=menu)
        context = FeatureMenuContext(master=object(), on_close=Mock())
        tool = IMessageRelayTool(service, app_factory=factory)
        tool.open_menu(context)

        tool.close()

        menu.close.assert_called_once_with()
        service.close.assert_called_once_with()

    def test_tool_passes_and_closes_an_explicit_outbound_controller(self) -> None:
        service = Mock()
        outbound = Mock()
        menu = Mock()
        factory = Mock(return_value=menu)
        context = FeatureMenuContext(master=object(), on_close=Mock(), microphone=Mock(capture=Mock()))
        tool = IMessageRelayTool(
            service,
            app_factory=factory,
            outbound_controller=outbound,
        )

        tool.open_menu(context)
        supplied = factory.call_args.kwargs
        self.assertIs(supplied["prepare_outbound_text"], outbound.prepare_text)
        self.assertIs(supplied["confirm_outbound"], outbound.confirm)
        self.assertIs(supplied["cancel_outbound"], outbound.cancel)
        self.assertIs(supplied["outbound_status_provider"], outbound.status)
        self.assertIs(supplied["microphone"], context.microphone)
        tool.close()

        outbound.close.assert_called_once_with()
        service.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
