"""Qt/QML adapter for the private relay feed and contained media viewer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from PySide6.QtCore import QCoreApplication, QObject, QThread, QUrl, Signal, Slot, Qt

from bmo.qt.views.base import QtHostedView


_MONTH = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])\Z")
_MAX_COMPOSE_ACTION_BYTES = 40 * 1024


class _RelayRefresh(QObject):
    requested = Signal()

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self.requested.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _deliver(self):
        self._callback()


class QtIMessageRelayView(QtHostedView):
    kind = "imessage_relay"
    title = "iMessage Relay"

    def __init__(
        self,
        host: Any,
        *,
        status_provider: Callable[[], Any],
        reconcile_recent: Callable[[Callable[[], None]], bool],
        reconcile_month: Callable[[int, int, Callable[[], None]], bool],
        on_close: Callable[[], None],
        feed_provider: Callable[[], Any] | None = None,
        prepare_outbound_text: Callable[..., Any] | None = None,
        confirm_outbound: Callable[..., bool] | None = None,
        cancel_outbound: Callable[[str], None] | None = None,
        outbound_status_provider: Callable[[], Any] | None = None,
        prepare_outbound_media: Callable[..., bool] | None = None,
        outbound_confirmation_provider: Callable[[], Any] | None = None,
        cancel_outbound_preparation: Callable[[], None] | None = None,
        voice_recorder_factory: Callable[..., Any] | None = None,
        microphone: Any | None = None,
        conversations_provider: Callable[..., Any] | None = None,
        conversation_provider: Callable[..., Any] | None = None,
        history_provider: Callable[..., Any] | None = None,
        message_provider: Callable[..., Any] | None = None,
        mark_read: Callable[..., Any] | None = None,
        history_status_provider: Callable[..., Any] | None = None,
    ) -> None:
        self.status_provider = status_provider
        self.reconcile_recent = reconcile_recent
        self.reconcile_month = reconcile_month
        self.feed_provider = feed_provider or (lambda: ())
        self.prepare_outbound_text = prepare_outbound_text
        self.confirm_outbound = confirm_outbound
        self.cancel_outbound = cancel_outbound
        self.outbound_status_provider = outbound_status_provider
        self.prepare_outbound_media = prepare_outbound_media
        self.outbound_confirmation_provider = outbound_confirmation_provider
        self.cancel_outbound_preparation = cancel_outbound_preparation
        self._voice_recorder_factory = voice_recorder_factory
        self._microphone = microphone
        self._voice_recorder = None
        self.conversations_provider = conversations_provider
        self.conversation_provider = conversation_provider
        self.history_provider = history_provider
        self.message_provider = message_provider
        self.mark_read = mark_read
        self.history_status_provider = history_status_provider
        self._conversation_id: str | None = None
        self._list_before = self._list_after = None
        self._history_before = self._history_after = None
        self._list_page = self._history_page = None
        self._page_serial = 0
        self._scroll_target = "end"
        self._follow_locked = False
        self._draft_paths: tuple[Path, ...] = ()
        self._draft_preview = None
        self._media_preparing = False
        # Plain adapter/metadata tests can construct this view without a Qt
        # application. Create Qt-owned dispatch state only in an active GUI.
        self._refresh_relay = (_RelayRefresh(lambda: QtHostedView.refresh(self))
                               if QCoreApplication.instance() is not None else None)
        self.error = ""
        self._attachments_by_path: dict[str, dict[str, object]] = {}
        self._selected_attachment_path: str | None = None
        self._reply_targets: dict[str, dict[str, object]] = {}
        self._composer: dict[str, object] | None = None
        self._confirmation: Any | None = None
        self._reply_preview = ""
        self._outbound_state = "idle"
        super().__init__(host, on_close=on_close)

    def refresh(self, *_args, **_kwargs) -> None:
        if self.closed:
            return
        if self._refresh_relay is None or QThread.currentThread() is self._refresh_relay.thread():
            QtHostedView.refresh(self)
        else:
            self._refresh_relay.requested.emit()

    def payload(self) -> dict[str, object]:
        status = self.status_provider()
        report = dict(status.last_reconciliation or {})
        messages = []
        attachments_by_path: dict[str, dict[str, object]] = {}
        reply_targets: dict[str, dict[str, object]] = {}
        conversation_mode = all(callable(provider) for provider in (
            self.conversations_provider, self.conversation_provider, self.history_provider))
        conversations = []
        selected_conversation = None
        history_message = ""
        history_status = {}
        items = ()
        if conversation_mode:
            self._list_page = None
            self._history_page = None
            try:
                self._list_page = self.conversations_provider(before=self._list_before, after=self._list_after)
                conversations = [dict(item) for item in self._list_page.items]
                if self._conversation_id is not None:
                    selected_conversation = self.conversation_provider(self._conversation_id)
                    if selected_conversation is not None:
                        self._history_page = self.history_provider(
                            self._conversation_id, before=self._history_before, after=self._history_after)
                        items = self._history_page.items
                    else:
                        self._leave_conversation_draft()
                        self._conversation_id = None
                if self.history_status_provider is not None:
                    history_status = dict(self.history_status_provider())
                if history_status.get("outbox_unavailable"):
                    history_message = "Outgoing send history is temporarily unavailable."
                elif history_status.get("sync_pending"):
                    history_message = "Loading retained send history…"
                elif not history_status.get("phone_outgoing_observed", True):
                    history_message = "History shows messages retained on BMO. Update the phone relay and sync recent history to include iPhone sends."
            except Exception:
                history_message = "Conversation history is temporarily unavailable."
        else:
            items = self.feed_provider()
        for item in items:
            if is_dataclass(item) and not isinstance(item, type):
                message = asdict(item)
            elif isinstance(item, dict):
                message = dict(item)
            else:
                continue
            for key in ("attachments", "reactions"):
                value = message.get(key)
                if isinstance(value, tuple):
                    message[key] = list(value)
            normalized_attachments: list[dict[str, object]] = []
            for raw_attachment in message.get("attachments", []):
                if not isinstance(raw_attachment, dict):
                    continue
                attachment = dict(raw_attachment)
                path = attachment.get("path")
                if (
                    attachment.get("available") is True
                    and isinstance(path, str)
                    and Path(path).is_absolute()
                ):
                    normalized_path = str(Path(path).resolve(strict=False))
                    attachment["source"] = QUrl.fromLocalFile(normalized_path)
                    attachments_by_path[normalized_path] = attachment
                normalized_attachments.append(attachment)
            message["attachments"] = normalized_attachments
            messages.append(message)
            message_id = message.get("message_id")
            chat_id = message.get("chat_id")
            participants = message.get("participant_ids")
            if (
                isinstance(message_id, str)
                and message_id
                and isinstance(chat_id, str)
                and chat_id
                and isinstance(participants, (tuple, list))
                and message.get("direction", "incoming") == "incoming"
                and message.get("can_reply", True)
            ):
                recipient_ids = tuple(
                    item for item in participants if isinstance(item, str) and item
                )
                if recipient_ids:
                    reply_targets[message_id] = {
                        "recipient_ids": recipient_ids,
                        "chat_id": chat_id,
                        "preview": str(message.get("text") or "")[:300],
                    }
        self._attachments_by_path = attachments_by_path
        self._reply_targets = reply_targets
        if self._selected_attachment_path not in attachments_by_path:
            self._selected_attachment_path = None
        selected_attachment = self._draft_preview or self._selected_attachment()
        outbound_state = self._outbound_state
        outbound_error_code = None
        if self.outbound_status_provider is not None:
            try:
                outbound_status = self.outbound_status_provider()
                outbound_state = str(outbound_status.state)
                outbound_error_code = outbound_status.error_code
            except Exception:
                outbound_state = "unavailable"
                outbound_error_code = "outbound_status_unavailable"
        if self._media_preparing:
            if outbound_state == "awaiting_confirmation" and self.outbound_confirmation_provider is not None:
                self._confirmation = self.outbound_confirmation_provider()
                if self._confirmation is not None:
                    self._composer = None
                    self._media_preparing = False
            elif outbound_state in {"failed", "idle", "closed"}:
                self._media_preparing = False
        if self._confirmation is not None and self.outbound_confirmation_provider is not None:
            confirmation = _confirmation_payload(self._confirmation)
            if confirmation is not None and confirmation.get("kind") == "media":
                pending = self.outbound_confirmation_provider()
                if pending is None:
                    self._confirmation = None
                    self._clear_attachments()
                    self.error = "Message confirmation expired. Compose it again."
        draft_attachments = self._draft_attachments()
        return {
            "serviceState": status.service_state,
            "serviceMessage": _service_message(
                status.service_state,
                status.service_error_code,
            ),
            "listening": status.listening,
            "receivedEvents": status.received_events,
            "pendingEvents": status.pending_events,
            "completeAttachments": status.complete_attachments,
            "partialAttachments": status.partial_attachments,
            "phoneBacklogCount": status.phone_backlog_count,
            "reconciliationState": status.reconciliation_state,
            "reconciliationMessage": _reconciliation_message(
                status.reconciliation_state,
                status.reconciliation_error_code,
                report,
            ),
            "canReconcile": status.reconciliation_available,
            "busy": status.reconciliation_state == "running",
            "currentMonth": datetime.now(timezone.utc).strftime("%Y-%m"),
            "error": self.error,
            "healthy": status.service_state == "available",
            "report": report,
            "incomingState": status.incoming_state,
            "incomingMessage": _incoming_message(
                status.incoming_state,
                status.incoming_error_code,
            ),
            "messages": messages,
            "conversationMode": conversation_mode,
            "conversations": conversations,
            "selectedConversation": selected_conversation,
            "historyMessage": history_message,
            "historyPageKey": f"{self._conversation_id}:{self._page_serial}",
            "historyScrollTarget": self._scroll_target,
            "historyOlder": self._history_page.older_cursor if self._conversation_id and self._history_page else None,
            "historyNewer": self._history_page.newer_cursor if self._conversation_id and self._history_page else None,
            "conversationsOlder": self._list_page.older_cursor if self._list_page else None,
            "conversationsNewer": self._list_page.newer_cursor if self._list_page else None,
            "selectedAttachment": selected_attachment,
            "outboundAvailable": self._outbound_available(),
            "attachmentsAvailable": self.prepare_outbound_media is not None,
            "draftAttachments": draft_attachments,
            "mediaPreparing": self._media_preparing,
            "voiceState": self._voice_recorder.state if self._voice_recorder else "idle",
            "voiceAvailable": self._voice_recorder_factory is not None or self._microphone is not None,
            "voiceMessage": self._voice_message(),
            "voiceDurationSeconds": self._voice_recorder.duration_ms // 1000 if self._voice_recorder else 0,
            "composer": self._composer,
            "outboundConfirmation": _confirmation_payload(self._confirmation),
            "replyPreview": self._reply_preview,
            "outboundState": outbound_state,
            "outboundMessage": _outbound_status_message(
                outbound_state,
                outbound_error_code,
            ),
        }

    def handle_action(self, action: str, value: str) -> None:
        self.error = ""
        if action == "relay_open_conversation":
            self._open_conversation(value)
            return
        if action == "relay_conversations":
            self._leave_conversation_draft()
            self._conversation_id = None
            self._history_page = None
            self._page_serial += 1
            self.refresh()
            return
        if action == "relay_compose_conversation":
            self._compose_conversation()
            return
        if action in {"relay_history_older", "relay_history_newer", "relay_history_latest"}:
            self._page_history(action)
            return
        if action in {"relay_conversations_older", "relay_conversations_newer", "relay_conversations_latest"}:
            page = self._list_page
            self._list_before = page.older_cursor if page and action == "relay_conversations_older" else None
            self._list_after = page.newer_cursor if page and action == "relay_conversations_newer" else None
            self.refresh()
            return
        if action == "relay_mark_read":
            self._mark_current_read()
            self.refresh()
            return
        if action == "relay_history_follow":
            self._follow_history(value == "1")
            return
        if action == "relay_refresh":
            self.refresh()
            return
        if action == "relay_open_attachment":
            self._open_attachment(value)
            return
        if action == "relay_close_attachment":
            self._draft_preview = None
            self._selected_attachment_path = None
            self.refresh()
            return
        if action == "relay_new_message":
            self._open_new_message()
            return
        if action == "relay_reply":
            self._open_reply(value)
            return
        if action == "relay_cancel_compose":
            self._clear_attachments()
            self._composer = None
            self._reply_preview = ""
            self.refresh()
            return
        if action == "relay_choose_attachments":
            self._choose_attachments(value)
            return
        if action == "relay_clear_attachments":
            self._clear_attachments()
            self.refresh()
            return
        if action == "relay_record_voice":
            self._record_voice()
            return
        if action == "relay_stop_voice":
            if self._voice_recorder is not None:
                self._voice_recorder.stop()
            self.refresh()
            return
        if action == "relay_preview_outbound":
            try:
                index = int(value)
                if index < 0:
                    raise ValueError
                selected = self._draft_attachments()[index]
                self._draft_preview = dict(selected, mediaCategory=selected["media_category"])
            except (ValueError, IndexError):
                self.error = "That attachment preview is unavailable."
            self.refresh()
            return
        if action == "relay_review_text":
            self._review_text(value)
            return
        if action == "relay_confirm_outbound":
            self._confirm(value)
            return
        if action == "relay_cancel_outbound":
            self._cancel_confirmation(value)
            return
        if action == "relay_reconcile_recent":
            self._start(self.reconcile_recent(self.refresh))
            return
        if action == "relay_reconcile_month":
            match = _MONTH.fullmatch(value.strip())
            if match is None:
                self.error = "Enter a UTC month as YYYY-MM."
                self.refresh()
                return
            try:
                started = self.reconcile_month(
                    int(match.group(1)),
                    int(match.group(2)),
                    self.refresh,
                )
            except ValueError:
                self.error = "That UTC month is outside the supported range."
                self.refresh()
                return
            self._start(started)
            return
        super().handle_action(action, value)

    def _leave_conversation_draft(self):
        confirmation = _confirmation_payload(self._confirmation)
        if confirmation is not None and self.cancel_outbound is not None:
            try:
                self.cancel_outbound(str(confirmation["confirmation_id"]))
            except Exception:
                self.error = "The previous draft could not be cancelled."
        self._confirmation = None
        self._composer = None
        self._reply_preview = ""
        self._selected_attachment_path = None
        self._clear_attachments()

    def _open_conversation(self, conversation_id):
        if self.conversation_provider is None:
            return
        try:
            info = self.conversation_provider(conversation_id)
        except Exception:
            info = None
        if info is None:
            self.error = "That conversation is unavailable."
        else:
            self._leave_conversation_draft()
            self._conversation_id = conversation_id
            self._history_page = None
            self._history_before = self._history_after = None
            self._follow_locked = False
            self._page_serial += 1
            self._scroll_target = "end"
            self.payload()
            self._mark_current_read()
        self.refresh()

    def _mark_current_read(self):
        page = self._history_page
        if (self._conversation_id and page is not None and page.newer_cursor is None
                and self.mark_read is not None):
            try:
                self.mark_read(self._conversation_id, page.read_sequence)
            except Exception:
                self.error = "The conversation read position could not be saved."

    def _page_history(self, action):
        page = self._history_page
        if not self._conversation_id or page is None:
            return
        self._history_before = page.older_cursor if action == "relay_history_older" else None
        self._history_after = page.newer_cursor if action == "relay_history_newer" else None
        self._follow_locked = False
        self._page_serial += 1
        self._scroll_target = "start" if action == "relay_history_newer" else "end"
        self.refresh()
        self._mark_current_read()

    def _follow_history(self, following):
        if self._conversation_id is None or self._history_page is None:
            return
        if following and self._follow_locked:
            self._history_before = self._history_after = None
            self._follow_locked = False
            self.refresh()
        elif (not following and not self._follow_locked and self._history_before is None
              and self._history_after is None and self._history_page.items):
            from bmo.features.imessage_relay.conversations import _cursor
            last = self._history_page.items[-1]
            value = asdict(last) if is_dataclass(last) else last
            self._history_before = _cursor(value["timestamp_ns"], value["entry_id"] + "\x00")
            self._follow_locked = True

    def _compose_conversation(self):
        try:
            info = self.conversation_provider(self._conversation_id) if self.conversation_provider else None
        except Exception:
            info = None
        if not self._outbound_available() or info is None or info["is_group"]:
            self.error = "Sending in this conversation is unavailable."
        elif self._confirmation is not None:
            self.error = "Finish the current message confirmation first."
        else:
            self._clear_attachments()
            self._reply_preview = ""
            self._composer = {
                "mode": "conversation", "recipient": info["recipient_id"],
                "conversationId": info["conversation_id"], "draftId": uuid4().hex,
            }
        self.refresh()

    def _reply_target(self, message_id):
        if self.message_provider is None:
            return self._reply_targets.get(message_id)
        try:
            item = self.message_provider(message_id)
        except Exception:
            return None
        message = asdict(item) if is_dataclass(item) else item
        if (not isinstance(message, dict) or message.get("conversation_id") != self._conversation_id
                or not message.get("can_reply") or message.get("direction") != "incoming"):
            return None
        return {"recipient_ids": tuple(message["participant_ids"]), "chat_id": message["chat_id"],
                "preview": str(message.get("text") or "")[:300]}

    def _open_new_message(self) -> None:
        if not self._outbound_available():
            self.error = "Outbound messaging is unavailable."
        elif self._confirmation is not None:
            self.error = "Finish the current message confirmation first."
        else:
            self._clear_attachments()
            self._reply_preview = ""
            self._composer = {"mode": "new", "recipient": "", "draftId": uuid4().hex}
        self.refresh()

    def _open_reply(self, message_id: str) -> None:
        # Re-read the local feed at the action boundary, including when the
        # two-second display refresh has not run since a receipt changed.
        self.payload()
        target = self._reply_target(message_id)
        if not self._outbound_available():
            self.error = "Outbound messaging is unavailable."
        elif self._confirmation is not None:
            self.error = "Finish the current message confirmation first."
        elif target is None:
            self.error = "That reply target is unavailable."
        elif len(target["recipient_ids"]) != 1:
            self.error = "Group replies are not available."
        else:
            self._clear_attachments()
            recipients = target["recipient_ids"]
            assert isinstance(recipients, tuple)
            self._composer = {
                "mode": "reply",
                "recipient": ", ".join(recipients),
                "messageId": message_id,
                "chatId": target["chat_id"],
                "recipientIds": list(recipients),
                "replyPreview": target["preview"],
                "draftId": uuid4().hex,
            }
            self._reply_preview = str(target["preview"])
        self.refresh()

    def _review_text(self, value: str) -> None:
        if not self._outbound_available() or self._composer is None:
            self.error = "Outbound messaging is unavailable."
            self.refresh()
            return
        try:
            if len(value.encode("utf-8")) > _MAX_COMPOSE_ACTION_BYTES:
                raise ValueError
            draft = json.loads(value)
            if not isinstance(draft, dict) or set(draft) != {"recipient", "text"}:
                raise ValueError
            recipient = draft["recipient"]
            text = draft["text"]
            if not isinstance(recipient, str) or not isinstance(text, str):
                raise ValueError
            text = text.strip()
            if self._voice_recorder is not None and text:
                self.error = "Send text separately from a voice recording."
                self.refresh()
                return
            has_media = bool(self._draft_paths) or (self._voice_recorder is not None and self._voice_recorder.state == "ready")
            if self._voice_recorder is not None and self._voice_recorder.state in {"starting", "recording", "stopping"}:
                raise ValueError("stop voice recording before review")
            if not text and not has_media:
                self.error = "Enter a message."
                self.refresh()
                return
            mode = self._composer.get("mode")
            if mode == "reply":
                self.payload()
                message_id = self._composer.get("messageId")
                target = self._reply_target(str(message_id))
                if target is None:
                    self.error = "That reply target is unavailable."
                    self._composer = None
                    self._reply_preview = ""
                    self.refresh()
                    return
                if (
                    target["chat_id"] != self._composer.get("chatId")
                    or list(target["recipient_ids"]) != self._composer.get("recipientIds")
                ):
                    self.error = "That reply target changed. Open the message again."
                    self._composer = None
                    self._reply_preview = ""
                    self.refresh()
                    return
                recipient_ids = target["recipient_ids"]
                chat_id = target["chat_id"]
                reply_to_message_id = str(message_id)
            elif mode == "conversation":
                info = self.conversation_provider(self._conversation_id) if self.conversation_provider else None
                if (info is None or info["is_group"]
                        or info["conversation_id"] != self._composer.get("conversationId")
                        or info["recipient_id"] != self._composer.get("recipient")):
                    raise ValueError("conversation destination changed")
                recipient_ids = (info["recipient_id"],)
                chat_id = reply_to_message_id = None
            else:
                recipient_ids = tuple(
                    part.strip() for part in recipient.split(",") if part.strip()
                )
                chat_id = None
                reply_to_message_id = None
            arguments = dict(
                recipient_ids=recipient_ids,
                text=(text or None) if has_media else text,
                chat_id=chat_id,
                reply_to_message_id=reply_to_message_id,
            )
            if has_media:
                if self.prepare_outbound_media is None:
                    raise ValueError
                self._media_preparing = self.prepare_outbound_media(
                    **arguments, paths=self._draft_paths,
                    voice_path=self._voice_recorder.path if self._voice_recorder is not None else None,
                    on_complete=self.refresh,
                )
            else:
                self._confirmation = self.prepare_outbound_text(**arguments)
        except Exception as exc:
            code = getattr(exc, "code", "outbound_draft_invalid")
            self.error = _outbound_error_message(str(code))
        else:
            if not self._media_preparing:
                self._composer = None
            self._outbound_state = "review"
        self.refresh()

    def _draft_attachments(self) -> list[dict[str, Any]]:
        from bmo.features.imessage_relay.outbound.attachments import FORMATS
        values = [{"label": path.name, "media_category": FORMATS[path.suffix.lower()][0],
                   "source": QUrl.fromLocalFile(str(path)), "available": True}
                  for path in self._draft_paths]
        if self._voice_recorder is not None and self._voice_recorder.state == "ready":
            values.append({"label": "Voice message", "media_category": "audio",
                           "source": QUrl.fromLocalFile(str(self._voice_recorder.path)), "available": True})
        return values

    def _choose_attachments(self, value: str) -> None:
        from bmo.features.imessage_relay.outbound.attachments import attachment_path
        try:
            if self._composer is None or self._media_preparing or self.prepare_outbound_media is None:
                raise ValueError
            if self._voice_recorder is not None:
                raise ValueError
            if len(value.encode("utf-8")) > _MAX_COMPOSE_ACTION_BYTES:
                raise ValueError
            raw = json.loads(value)
            if not isinstance(raw, list) or not 1 <= len(raw) <= 10 or not all(isinstance(item, str) for item in raw):
                raise ValueError
            urls = [QUrl(item) for item in raw]
            if not all(url.isLocalFile() for url in urls):
                raise ValueError
            paths = tuple(attachment_path(url.toLocalFile()) for url in urls)
            if len(set(paths)) != len(paths):
                raise ValueError
            self._clear_attachments()
            self._draft_paths = paths
        except Exception:
            self.error = "Choose up to 10 supported photos or videos."
        self.refresh()

    def _record_voice(self) -> None:
        if self._composer is None or self._media_preparing or self.prepare_outbound_media is None:
            return
        if self._draft_paths:
            self.error = "Discard the selected attachments before recording a voice message."
            self.refresh()
            return
        self._clear_attachments()
        try:
            if self._voice_recorder_factory is None:
                if self._microphone is None:
                    raise RuntimeError("outbound_voice_microphone_unavailable")
                from bmo.features.imessage_relay.outbound.voice import VoiceRecorder
                self._voice_recorder = VoiceRecorder(self.refresh, microphone=self._microphone)
            else:
                self._voice_recorder = self._voice_recorder_factory(self.refresh)
            self._voice_recorder.start()
        except Exception:
            if self._voice_recorder is not None:
                self._voice_recorder.close()
                self._voice_recorder = None
            self.error = "The microphone could not start recording."
        self.refresh()

    def _voice_message(self) -> str:
        recorder = self._voice_recorder
        if recorder is None:
            return "" if self._microphone is not None or self._voice_recorder_factory is not None else "Voice recording is unavailable."
        if recorder.state == "starting":
            return "Preparing microphone…"
        if recorder.state == "stopping":
            return "Finishing recording…"
        if recorder.state == "error":
            return {
                "outbound_voice_empty": "No audio was recorded. Try recording again.",
                "outbound_voice_silent": "No sound reached the microphone. Check that it is connected and unmuted.",
                "outbound_voice_microphone_busy": "The microphone is busy. Try again when BMO has finished listening.",
                "outbound_voice_input_overflow": "Recording was interrupted. Please record it again.",
            }.get(recorder.error_code, "Recording failed. Try recording again.")
        return f"Recording: {recorder.duration_ms // 1000} seconds (maximum 5 minutes)"

    def _clear_attachments(self) -> None:
        if self._media_preparing and self.cancel_outbound_preparation is not None:
            try:
                self.cancel_outbound_preparation()
            except Exception:
                self.error = "Attachment preparation could not be cancelled."
        self._media_preparing = False
        self._draft_paths = ()
        self._draft_preview = None
        if self._voice_recorder is not None:
            recorder = self._voice_recorder
            self._voice_recorder = None
            try:
                recorder.close()
            except Exception:
                self.error = "Voice recording could not be closed."

    def _outbound_available(self) -> bool:
        return all(
            callback is not None
            for callback in (
                self.prepare_outbound_text,
                self.confirm_outbound,
                self.cancel_outbound,
                self.outbound_status_provider,
            )
        )

    def close(self) -> None:
        if self.closed:
            return
        self._clear_attachments()
        confirmation = _confirmation_payload(self._confirmation)
        self._confirmation = None
        self._composer = None
        self._reply_preview = ""
        if confirmation is not None and self.cancel_outbound is not None:
            try:
                self.cancel_outbound(str(confirmation["confirmation_id"]))
            except Exception:
                pass
        super().close()

    def _confirm(self, confirmation_id: str) -> None:
        confirmation = _confirmation_payload(self._confirmation)
        if (
            self.confirm_outbound is None
            or confirmation is None
            or confirmation_id != confirmation["confirmation_id"]
        ):
            self.error = "Message confirmation is unavailable."
            self.refresh()
            return
        try:
            started = self.confirm_outbound(confirmation_id, self.refresh)
        except Exception as exc:
            code = getattr(exc, "code", "outbound_send_failed")
            self.error = _outbound_error_message(str(code))
            started = False
        if started:
            self._clear_attachments()
            self._confirmation = None
            self._reply_preview = ""
            self._outbound_state = "submitting"
        elif not self.error:
            self.error = "Message could not be submitted."
        self.refresh()

    def _cancel_confirmation(self, confirmation_id: str) -> None:
        confirmation = _confirmation_payload(self._confirmation)
        if (
            self.cancel_outbound is None
            or confirmation is None
            or confirmation_id != confirmation["confirmation_id"]
        ):
            self.error = "Message confirmation is unavailable."
        else:
            try:
                self.cancel_outbound(confirmation_id)
            except Exception as exc:
                code = getattr(exc, "code", "outbound_cancel_failed")
                self.error = _outbound_error_message(str(code))
            else:
                self._clear_attachments()
                self._confirmation = None
                self._reply_preview = ""
                self._outbound_state = "idle"
        self.refresh()

    def _open_attachment(self, value: str) -> None:
        candidate = Path(value)
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            resolved = None
        if (
            resolved is None
            or not candidate.is_absolute()
            or candidate.is_symlink()
            or not resolved.is_file()
            or str(resolved) not in self._attachments_by_path
        ):
            self.error = "Attachment is unavailable."
        else:
            self._selected_attachment_path = str(resolved)
        self.refresh()

    def _selected_attachment(self) -> dict[str, object] | None:
        path = self._selected_attachment_path
        if path is None:
            return None
        attachment = self._attachments_by_path.get(path)
        if attachment is None:
            return None
        category = attachment.get("media_category")
        if category not in {"photo", "audio", "video"}:
            return None
        label = attachment.get("label")
        return {
            "path": path,
            "source": QUrl.fromLocalFile(path),
            "label": label if isinstance(label, str) else Path(path).name,
            "mediaCategory": category,
        }

    def _start(self, started: bool) -> None:
        if not started:
            status = self.status_provider()
            self.error = (
                "Reconciliation is already running."
                if status.reconciliation_state == "running"
                else "Reconciliation is unavailable."
            )
        self.refresh()


def _service_message(state: str, error_code: str | None) -> str:
    if state == "available":
        return "Receiver is listening."
    if state == "closed":
        return "Receiver is stopped."
    messages = {
        "receiver_config_invalid": "Receiver configuration is unavailable.",
        "receiver_store_unavailable": "Receiver storage is unavailable.",
        "receiver_runtime_failed": "Receiver listener stopped unexpectedly.",
        "receiver_start_failed": "Receiver listener could not start.",
    }
    return messages.get(error_code, "Receiver is unavailable.")


def _reconciliation_message(
    state: str,
    error_code: str | None,
    report: dict[str, object],
) -> str:
    if state == "running":
        return "Checking durable receipts…"
    if state == "complete":
        if int(report.get("scheduled", 0)) == 1:
            return "Phone accepted the bounded receipt check."
        observed = int(report.get("candidate_count", 0))
        repaired = int(report.get("requeued_count", 0))
        return f"Checked {observed}; requeued {repaired}."
    messages = {
        "phone_control_not_configured": "Phone reconciliation is pending Stage 12 implementation.",
        "phone_control_config_invalid": "Phone control configuration is unavailable.",
        "phone_control_start_failed": "Phone control could not start.",
        "phone_control_rejected": "Phone rejected the receipt check.",
        "phone_control_response_invalid": "Phone returned an invalid response.",
        "phone_unreachable": "The phone could not be reached.",
        "reconciliation_timeout": "Receipt check timed out.",
        "reconciliation_unavailable": "Receipt check is unavailable.",
        "reconciliation_failed": "Receipt check failed safely.",
        "reconciliation_start_failed": "Receipt check could not start.",
    }
    if state == "failed" or error_code is not None:
        return messages.get(error_code, "Receipt check is unavailable.")
    return "Choose a bounded receipt check."


def _incoming_message(state: str, error_code: str | None) -> str:
    if state == "connected":
        return "Phone relay is connected and the kiosk is listening."
    if state == "waiting":
        messages = {
            "phone_unreachable": "Kiosk is listening; waiting for the phone.",
            "phone_control_response_invalid": "Phone control response was invalid.",
        }
        return messages.get(
            error_code,
            "Kiosk is listening; phone control is not yet available.",
        )
    if state == "ready":
        if error_code == "phone_control_config_invalid":
            return "Kiosk is listening; phone control configuration is unavailable."
        if error_code == "phone_control_start_failed":
            return "Kiosk is listening; phone control could not start."
        return "Kiosk receiver is ready for the phone relay."
    if state == "closed":
        return "Incoming relay is stopped."
    messages = {
        "receiver_config_invalid": "Receiver configuration is unavailable.",
        "receiver_store_unavailable": "Receiver storage is unavailable.",
        "receiver_runtime_failed": "Receiver listener stopped unexpectedly.",
        "receiver_start_failed": "Receiver listener could not start.",
    }
    return messages.get(error_code, "Incoming relay is unavailable.")


def _confirmation_payload(confirmation: Any | None) -> dict[str, object] | None:
    if confirmation is None:
        return None
    if is_dataclass(confirmation) and not isinstance(confirmation, type):
        value = asdict(confirmation)
    elif isinstance(confirmation, dict):
        value = dict(confirmation)
    else:
        return None
    recipients = value.get("recipient_ids")
    if isinstance(recipients, tuple):
        value["recipient_ids"] = list(recipients)
    return value


def _outbound_error_message(code: str) -> str:
    messages = {
        "confirmation_already_pending": "Finish the current message confirmation first.",
        "confirmation_expired": "Message confirmation expired. Review it again.",
        "confirmation_mismatch": "Message confirmation did not match.",
        "outbound_draft_invalid": "Enter a valid recipient and message.",
        "recipient count is outside the supported range": "Enter a recipient.",
    }
    return messages.get(code, "Outbound message could not be prepared safely.")


def _outbound_status_message(state: str, error_code: str | None) -> str:
    if state == "awaiting_confirmation":
        return "Review this message before sending."
    if state == "preparing":
        return "Preparing attachments…"
    if state == "checking":
        return "Checking attachment result…"
    if state in {"queued", "executing", "submitting"}:
        return "Sending message…"
    if state == "sent":
        return "Message accepted by the phone."
    if state == "uncertain":
        return "Message result is uncertain; it will not be sent again automatically."
    if state == "failed":
        messages = {
            "phone_unreachable": "The phone could not be reached.",
            "apple_send_not_enabled": "Phone outbound messaging is not enabled.",
            "outbound_state_unavailable": "Outbound message state is unavailable.",
            "outbound_media_upload_timeout": "Attachment upload timed out. Nothing was sent.",
            "outbound_media_upload_interrupted": "Attachment upload was interrupted. Nothing was sent.",
            "outbound_media_tls_failed": "Attachment upload could not verify the phone. Nothing was sent.",
            "outbound_media_source_unavailable": "An attachment could not be opened. Choose it again.",
            "outbound_media_source_invalid": "Choose a supported photo or video.",
            "outbound_media_source_changed": "An attachment changed. Choose it and review again.",
            "outbound_media_too_large": "Attachments must total 512 MB or less.",
            "outbound_media_digest_mismatch": "An attachment changed. Choose it and review again.",
            "outbound_voice_encoding_failed": "The voice message could not be prepared. Record it again.",
            "outbound_voice_encoder_unavailable": "Voice message encoding is unavailable.",
            "apple_media_selector_unavailable": "Attachment sending is unavailable on the phone.",
            "apple_media_import_failed": "The phone could not prepare the attachment. Nothing was sent.",
            "apple_media_transfer_unavailable": "The phone could not create an attachment transfer. Nothing was sent.",
            "apple_media_type_unavailable": "The phone could not identify this attachment type. Nothing was sent.",
            "apple_media_import_missing": "The phone did not import the attachment. Nothing was sent.",
            "apple_media_import_outside_store": "The phone returned an unsupported attachment location. Nothing was sent.",
            "apple_media_import_unreadable": "The phone could not read the imported attachment. Nothing was sent.",
            "apple_media_import_changed": "The imported attachment did not match the approved file. Nothing was sent.",
            "apple_media_registration_failed": "The phone could not register the attachment transfer. Nothing was sent.",
            "apple_media_prepare_timeout": "The phone timed out preparing the attachment. Nothing was sent.",
            "apple_reply_target_unavailable": "The phone could not find the selected original message. Nothing was sent.",
            "apple_reply_database_unavailable": "The phone could not check the original message. Nothing was sent.",
            "apple_reply_lookup_timeout": "The phone timed out loading the original message. Nothing was sent.",
            "apple_reply_lookup_failed": "The phone could not load the original message. Nothing was sent.",
            "apple_reply_target_mismatch": "The conversation no longer matches this reply. Open the message again.",
            "apple_reply_destination_mismatch": "The conversation no longer matches this reply. Open the message again.",
            "apple_reply_target_ambiguous": "This message has multiple parts and cannot be replied to yet.",
            "apple_reply_selector_unavailable": "Replying is unavailable on the phone.",
            "apple_reply_thread_unavailable": "The phone could not prepare a reply to this message.",
        }
        return messages.get(error_code, "Message was not sent.")
    if state == "unavailable":
        return "Outbound messaging is unavailable."
    return ""


__all__ = ["QtIMessageRelayView"]
