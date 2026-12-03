"""Kiosk-owned indexed history. Importing this module opens no resources."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import sqlite3
from typing import Any


MAX_PAGE_SIZE = 100
CONVERSATION_TABLES = {
    "conversation_threads", "conversation_entries", "conversation_reactions", "conversation_sync",
}


@dataclass(frozen=True, slots=True)
class ConversationPage:
    items: tuple[Any, ...]
    older_cursor: str | None = None
    newer_cursor: str | None = None
    read_sequence: int = 0


def normalized_identifier(value: str) -> str:
    """Normalize known handle syntax without guessing a country or alias."""
    value = value.strip()
    if "@" in value and value.count("@") == 1 and not any(c.isspace() for c in value):
        return value.casefold()
    if re.fullmatch(r"\+[0-9() .-]+", value):
        digits = re.sub(r"\D", "", value)
        if 7 <= len(digits) <= 15:
            return "+" + digits
    return value


def conversation_identity(event: dict[str, Any]) -> tuple[str, str | None, tuple[str, ...]]:
    participants = tuple(sorted({normalized_identifier(item) for item in event.get("participant_ids", [])}))
    sender = event.get("sender", {}).get("identifier")
    incoming = event.get("direction") == "incoming"
    remote = normalized_identifier(sender) if incoming and isinstance(sender, str) else None
    if len(participants) == 1 and (not incoming or remote == participants[0]):
        recipient = participants[0]
        key = "direct:" + hashlib.sha256(recipient.encode()).hexdigest()
        return key, recipient, participants
    if incoming and remote and not participants:
        key = "direct:" + hashlib.sha256(remote.encode()).hexdigest()
        return key, remote, (remote,)
    context = json.dumps([event.get("chat_id", ""), participants], separators=(",", ":"))
    return "group:" + hashlib.sha256(context.encode()).hexdigest(), None, participants


def create_conversation_schema(connection: sqlite3.Connection) -> None:
    # Individual DDL statements preserve the caller's migration transaction.
    statements = (
        """CREATE TABLE conversation_threads(
            conversation_id TEXT PRIMARY KEY, recipient_id TEXT, participants_json TEXT NOT NULL,
            label TEXT NOT NULL, latest_ns INTEGER NOT NULL DEFAULT 0,
            latest_entry TEXT NOT NULL DEFAULT '', preview TEXT NOT NULL DEFAULT '',
            timestamp TEXT NOT NULL DEFAULT '', read_sequence INTEGER NOT NULL DEFAULT 0
        )""",
        """CREATE TABLE conversation_entries(
            sequence INTEGER PRIMARY KEY AUTOINCREMENT, entry_id TEXT NOT NULL UNIQUE,
            conversation_id TEXT NOT NULL REFERENCES conversation_threads(conversation_id),
            source_event_id TEXT UNIQUE, outbound_command_id TEXT UNIQUE,
            timestamp_ns INTEGER NOT NULL, timestamp TEXT NOT NULL, direction TEXT NOT NULL,
            payload_kind TEXT NOT NULL, payload_json TEXT NOT NULL, payload_digest TEXT NOT NULL,
            command_state TEXT, source_message_id TEXT
        )""",
        """CREATE INDEX conversation_entries_time
            ON conversation_entries(conversation_id, timestamp_ns DESC, entry_id DESC)""",
        """CREATE INDEX conversation_entries_unread
            ON conversation_entries(conversation_id, direction, sequence)""",
        "CREATE INDEX conversation_entries_source ON conversation_entries(source_message_id)",
        "CREATE INDEX conversation_entries_direction ON conversation_entries(direction, payload_kind)",
        """CREATE INDEX conversation_threads_activity
            ON conversation_threads(latest_ns DESC, conversation_id DESC)""",
        """CREATE TABLE conversation_reactions(
            target_id TEXT NOT NULL, part INTEGER NOT NULL, sender_kind TEXT NOT NULL,
            sender_id TEXT NOT NULL, timestamp_ns INTEGER NOT NULL, event_id TEXT NOT NULL,
            reaction_kind TEXT, PRIMARY KEY(target_id, part, sender_kind, sender_id)
        ) WITHOUT ROWID""",
        """CREATE TABLE conversation_sync(
            source_key TEXT PRIMARY KEY, revision INTEGER NOT NULL
        ) WITHOUT ROWID""",
    )
    for statement in statements:
        connection.execute(statement)


def _verified_payload(payload: str, digest: str) -> dict[str, Any]:
    if not hmac.compare_digest(hashlib.sha256(payload.encode()).hexdigest(), digest):
        raise ValueError("conversation source integrity failed")
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError("conversation source is invalid")
    return value


def _timestamp_ns(value: int) -> int:
    return max(-(2**63), min(2**63 - 1, value))


def _preview(value: dict[str, Any]) -> str:
    text = value.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()[:160]
    attachments = value.get("attachments", value.get("media", []))
    if attachments:
        category = attachments[0].get("media_category", "unknown")
        if str(attachments[0].get("mime_type") or "").startswith("audio/"):
            category = "audio"
        return {"photo": "Photo", "video": "Video", "audio": "Voice message"}.get(category, "Attachment")
    return "Message"


def _cursor(timestamp: int, key: str) -> str:
    return base64.urlsafe_b64encode(json.dumps([timestamp, key], separators=(",", ":")).encode()).decode()


def _decode_cursor(value: str | None) -> tuple[int, str] | None:
    if value is None:
        return None
    try:
        if not isinstance(value, str) or len(value) > 2048:
            raise ValueError
        decoded = json.loads(base64.b64decode(value, altchars=b"-_", validate=True))
        if (not isinstance(decoded, list) or len(decoded) != 2
                or type(decoded[0]) is not int or not -(2**63) <= decoded[0] < 2**63
                or not isinstance(decoded[1], str) or not 1 <= len(decoded[1]) <= 700):
            raise ValueError
        return decoded[0], decoded[1]
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ValueError("conversation cursor is invalid") from exc


def _page_arguments(before, after, limit):
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE_SIZE or (before is not None and after is not None):
        raise ValueError("conversation page is invalid")
    return _decode_cursor(before), _decode_cursor(after)


class ConversationIndex:
    """Projection operations run under the receiver store's lock/transaction."""

    def __init__(self, connection: sqlite3.Connection):
        self.db = connection

    def _thread(self, key, recipient, participants):
        label = recipient or ("Group: " + ", ".join(participants) if participants else "Conversation")
        self.db.execute("""INSERT INTO conversation_threads(
            conversation_id, recipient_id, participants_json, label) VALUES (?, ?, ?, ?)
            ON CONFLICT(conversation_id) DO NOTHING""",
            (key, recipient, json.dumps(participants), label))

    def _refresh_thread(self, key):
        latest = self.db.execute("""SELECT entry_id, timestamp_ns, timestamp, payload_json, payload_digest
            FROM conversation_entries WHERE conversation_id = ?
            ORDER BY timestamp_ns DESC, entry_id DESC LIMIT 1""", (key,)).fetchone()
        if latest is None:
            self.db.execute("DELETE FROM conversation_threads WHERE conversation_id = ?", (key,))
            return
        value = _verified_payload(latest["payload_json"], latest["payload_digest"])
        self.db.execute("""UPDATE conversation_threads SET latest_ns = ?, latest_entry = ?,
            preview = ?, timestamp = ? WHERE conversation_id = ?""",
            (latest["timestamp_ns"], latest["entry_id"], _preview(value), latest["timestamp"], key))

    def event(self, payload: str, digest: str) -> None:
        event = _verified_payload(payload, digest)
        kind = event["event_kind"]
        if kind in {"reaction_added", "reaction_removed"}:
            sender = event["sender"]
            self.db.execute("""INSERT INTO conversation_reactions(
                target_id, part, sender_kind, sender_id, timestamp_ns, event_id, reaction_kind)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(target_id, part, sender_kind, sender_id) DO UPDATE SET
                timestamp_ns = excluded.timestamp_ns, event_id = excluded.event_id,
                reaction_kind = excluded.reaction_kind
                WHERE (excluded.timestamp_ns, excluded.event_id) >
                      (conversation_reactions.timestamp_ns, conversation_reactions.event_id)""",
                (event["target_message_id"], event["target_part"], sender["kind"], sender["identifier"] or "",
                 _timestamp_ns(event["timestamp_raw_ns"]), event["event_id"],
                 None if kind == "reaction_removed" else event["reaction_kind"]))
            return
        if kind != "message":
            return
        key, recipient, participants = conversation_identity(event)
        self._thread(key, recipient, participants)
        self.db.execute("""INSERT INTO conversation_entries(
            entry_id, conversation_id, source_event_id, timestamp_ns, timestamp, direction,
            payload_kind, payload_json, payload_digest, source_message_id)
            VALUES (?, ?, ?, ?, ?, ?, 'event', ?, ?, ?) ON CONFLICT(source_event_id) DO NOTHING""",
            ("event:" + event["event_id"], key, event["event_id"], _timestamp_ns(event["timestamp_raw_ns"]),
             event["timestamp_utc"], event["direction"], payload, digest, event["message_id"]))
        # An ACK may precede or follow observation. Match only its exact GUID.
        matches = self.db.execute("""SELECT outbound_command_id FROM conversation_entries
            WHERE payload_kind = 'outbox' AND source_message_id = ?""", (event["message_id"],)).fetchall()
        for match in matches:
            # A bad optional outbox association cannot reject a valid source
            # receipt. Leave it unlinked; outbox sync reports its own conflict.
            self._link_command(match["outbound_command_id"], event["message_id"], strict=False)
        self._refresh_thread(key)

    def _link_command(self, command_id, message_id, *, strict=True):
        local = self.db.execute("SELECT * FROM conversation_entries WHERE outbound_command_id = ?",
                                (command_id,)).fetchone()
        native = self.db.execute("SELECT * FROM conversation_entries WHERE source_event_id = ?",
                                 (message_id,)).fetchone()
        if local is None or native is None or local["sequence"] == native["sequence"]:
            return
        if (local["conversation_id"] != native["conversation_id"] or native["direction"] != "outgoing"
                or native["outbound_command_id"] not in {None, command_id}):
            if strict:
                raise ValueError("outgoing history identity mismatch")
            return
        self.db.execute("DELETE FROM conversation_entries WHERE sequence = ?", (local["sequence"],))
        self.db.execute("""UPDATE conversation_entries SET outbound_command_id = ?,
            command_state = ?, source_message_id = ? WHERE sequence = ?""",
            (command_id, local["command_state"], message_id, native["sequence"]))

    def outbox(self, record) -> None:
        command = _verified_payload(record.command_json, record.command_digest)
        if command.get("kind") not in {"text", "media"}:
            return
        destination = command["destination"]
        recipients = destination["recipient_ids"]
        synthetic = {"direction": "outgoing", "participant_ids": recipients,
                     "chat_id": destination.get("chat_id") or "", "sender": {}}
        key, recipient, participants = conversation_identity(synthetic)
        self._thread(key, recipient, participants)
        current = self.db.execute("SELECT * FROM conversation_entries WHERE outbound_command_id = ?",
                                  (record.command_id,)).fetchone()
        if current is not None and current["payload_kind"] == "event":
            if current["source_event_id"] != record.source_message_id:
                raise ValueError("outgoing history source changed")
            self.db.execute("UPDATE conversation_entries SET command_state = ? WHERE sequence = ?",
                            (record.state, current["sequence"]))
            return
        if current is not None and current["payload_digest"] != record.command_digest:
            raise ValueError("outgoing history command conflict")
        created = datetime.fromisoformat(command["created_at_utc"]).astimezone(timezone.utc)
        delta = created - datetime(2001, 1, 1, tzinfo=timezone.utc)
        ns = _timestamp_ns((delta.days * 86400 + delta.seconds) * 1_000_000_000 + delta.microseconds * 1000)
        self.db.execute("""INSERT INTO conversation_entries(
            entry_id, conversation_id, outbound_command_id, timestamp_ns, timestamp,
            direction, payload_kind, payload_json, payload_digest, command_state, source_message_id)
            VALUES (?, ?, ?, ?, ?, 'outgoing', 'outbox', ?, ?, ?, ?)
            ON CONFLICT(outbound_command_id) DO UPDATE SET command_state = excluded.command_state,
            source_message_id = excluded.source_message_id""",
            ("command:" + record.command_id, key, record.command_id, ns, command["created_at_utc"],
             record.command_json, record.command_digest, record.state, record.source_message_id))
        if record.source_message_id:
            self._link_command(record.command_id, record.source_message_id)
        self._refresh_thread(key)

    def checkpoint(self, source_key: str) -> int:
        row = self.db.execute("SELECT revision FROM conversation_sync WHERE source_key = ?", (source_key,)).fetchone()
        return int(row[0]) if row else 0

    def apply_changes(self, source_key, changes):
        revision = self.checkpoint(source_key)
        for sequence, record in changes:
            if sequence <= revision:
                continue
            self.outbox(record)
            revision = sequence
        self.db.execute("""INSERT INTO conversation_sync(source_key, revision) VALUES (?, ?)
            ON CONFLICT(source_key) DO UPDATE SET revision = excluded.revision""", (source_key, revision))

    def _summary(self, row):
        item = dict(row)
        item["is_group"] = item["recipient_id"] is None
        item["participant_ids"] = json.loads(item.pop("participants_json"))
        item["unread_count"] = self.db.execute("""SELECT count(*) FROM conversation_entries
            WHERE conversation_id = ? AND direction = 'incoming' AND sequence > ?""",
            (item["conversation_id"], item["read_sequence"])).fetchone()[0]
        return item

    def conversation(self, key):
        row = self.db.execute("SELECT * FROM conversation_threads WHERE conversation_id = ?", (key,)).fetchone()
        return self._summary(row) if row is not None else None

    def conversations(self, *, before=None, after=None, limit=30):
        before_value, after_value = _page_arguments(before, after, limit)
        boundary = before_value or after_value
        clause = ""
        arguments: list[Any] = []
        if boundary:
            clause = "WHERE (latest_ns, conversation_id) " + ("<" if before_value else ">") + " (?, ?)"
            arguments.extend(boundary)
        order = "ASC" if after_value else "DESC"
        rows = self.db.execute(f"""SELECT * FROM conversation_threads {clause}
            ORDER BY latest_ns {order}, conversation_id {order} LIMIT ?""", (*arguments, limit)).fetchall()
        if after_value:
            rows = rows[::-1]
        items = tuple(self._summary(row) for row in rows)
        older = newer = None
        if items:
            newest, oldest = items[0], items[-1]
            if self.db.execute("SELECT 1 FROM conversation_threads WHERE (latest_ns, conversation_id) < (?, ?) LIMIT 1",
                               (oldest["latest_ns"], oldest["conversation_id"])).fetchone():
                older = _cursor(oldest["latest_ns"], oldest["conversation_id"])
            if self.db.execute("SELECT 1 FROM conversation_threads WHERE (latest_ns, conversation_id) > (?, ?) LIMIT 1",
                               (newest["latest_ns"], newest["conversation_id"])).fetchone():
                newer = _cursor(newest["latest_ns"], newest["conversation_id"])
        return ConversationPage(items, older, newer)

    def _entry(self, row):
        item = dict(row)
        item["payload"] = _verified_payload(item.pop("payload_json"), item.pop("payload_digest"))
        return item

    def message(self, source_id):
        row = self.db.execute("SELECT * FROM conversation_entries WHERE source_event_id = ?", (source_id,)).fetchone()
        return self._entry(row) if row is not None else None

    def page(self, key, *, before=None, after=None, limit=30):
        before_value, after_value = _page_arguments(before, after, limit)
        read_snapshot = self.db.execute("""SELECT max(sequence) FROM conversation_entries
            WHERE conversation_id = ? AND direction = 'incoming'""", (key,)).fetchone()[0] or 0
        boundary = before_value or after_value
        arguments: list[Any] = [key]
        clause = ""
        if boundary:
            clause = "AND (timestamp_ns, entry_id) " + ("<" if before_value else ">") + " (?, ?)"
            arguments.extend(boundary)
        order = "ASC" if after_value else "DESC"
        rows = self.db.execute(f"""SELECT * FROM conversation_entries WHERE conversation_id = ? {clause}
            ORDER BY timestamp_ns {order}, entry_id {order} LIMIT ?""", (*arguments, limit)).fetchall()
        if not after_value:
            rows = rows[::-1]
        items = tuple(self._entry(row) for row in rows)
        older = newer = None
        if items:
            oldest, newest = items[0], items[-1]
            if self.db.execute("""SELECT 1 FROM conversation_entries WHERE conversation_id = ?
                AND (timestamp_ns, entry_id) < (?, ?) LIMIT 1""",
                (key, oldest["timestamp_ns"], oldest["entry_id"])).fetchone():
                older = _cursor(oldest["timestamp_ns"], oldest["entry_id"])
            if self.db.execute("""SELECT 1 FROM conversation_entries WHERE conversation_id = ?
                AND (timestamp_ns, entry_id) > (?, ?) LIMIT 1""",
                (key, newest["timestamp_ns"], newest["entry_id"])).fetchone():
                newer = _cursor(newest["timestamp_ns"], newest["entry_id"])
        read = read_snapshot if items and newer is None else 0
        return ConversationPage(items, older, newer, read)

    def mark_read(self, key, sequence):
        maximum = self.db.execute("""SELECT max(sequence) FROM conversation_entries
            WHERE conversation_id = ? AND direction = 'incoming'""", (key,)).fetchone()[0] or 0
        if type(sequence) is not int or not 0 <= sequence <= maximum:
            raise ValueError("conversation read checkpoint is invalid")
        self.db.execute("""UPDATE conversation_threads SET read_sequence = max(read_sequence, ?)
            WHERE conversation_id = ?""", (sequence, key))

    def reactions(self, message_id):
        rows = self.db.execute("""SELECT reaction_kind, count(*) AS count FROM conversation_reactions
            WHERE target_id = ? AND reaction_kind IS NOT NULL GROUP BY reaction_kind
            ORDER BY reaction_kind""", (message_id,)).fetchall()
        return tuple({"kind": row["reaction_kind"], "count": row["count"]} for row in rows)
