"""Resource-owning kiosk coordinator behind the Stage 13 confirmation UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import threading
import time
from pathlib import Path
from typing import Callable, Protocol
from uuid import uuid4

from .client import OutboundClientError
from .confirmation import (
    OutboundConfirmation,
    OutboundConfirmationError,
    OutboundConfirmationGate,
)
from .attachments import PreparedAttachments
from .media import OutboundMediaError
from .protocol import OutboundCommand, OutboundDestination, OutboundMediaCommand, OutboundTextCommand
from .state import OutboundCommandRecord, OutboundStateError


class TextCommandClient(Protocol):
    def submit(self, command: OutboundCommand, **kwargs: object) -> OutboundCommandRecord:
        """Persist and submit one already-confirmed command."""

    def close(self) -> None:
        """Release client resources."""


@dataclass(frozen=True, slots=True)
class OutboundCoordinatorStatus:
    state: str
    command_id: str | None
    error_code: str | None


class OutboundTextCoordinator:
    """Prepare text/attachments locally and submit once on exact confirmation."""

    def __init__(
        self,
        client: TextCommandClient,
        *,
        confirmation_gate: OutboundConfirmationGate | None = None,
        identifier_factory: Callable[[], str] | None = None,
        utc_now: Callable[[], datetime] | None = None,
    ) -> None:
        if not hasattr(client, "submit") or not hasattr(client, "close"):
            raise TypeError("outbound client is invalid")
        self._client = client
        self._gate = confirmation_gate or OutboundConfirmationGate()
        self._identifier_factory = identifier_factory or (lambda: uuid4().hex)
        self._utc_now = utc_now or (lambda: datetime.now(timezone.utc))
        self._lock = threading.RLock()
        self._closed = False
        self._thread: threading.Thread | None = None
        self._prepared: PreparedAttachments | None = None
        self._cancel_prepare = threading.Event()
        self._shutdown = threading.Event()
        self._status = OutboundCoordinatorStatus("idle", None, None)

    def prepare_text(
        self,
        *,
        recipient_ids: tuple[str, ...],
        text: str,
        chat_id: str | None = None,
        reply_to_message_id: str | None = None,
    ) -> OutboundConfirmation:
        with self._lock:
            self._require_open()
            if self._thread is not None and self._thread.is_alive():
                raise OutboundConfirmationError("outbound_submit_running")
            self._discard_expired_media()
            supplied_now = self._utc_now()
            if supplied_now.tzinfo is None or supplied_now.utcoffset() is None:
                raise ValueError("outbound UTC clock must be timezone-aware")
            now = supplied_now.astimezone(timezone.utc).replace(microsecond=0)
            command = OutboundTextCommand(
                command_id=self._identifier_factory(),
                created_at_utc=now.isoformat(timespec="seconds"),
                destination=OutboundDestination(
                    tuple(recipient_ids),
                    chat_id=chat_id,
                    reply_to_message_id=reply_to_message_id,
                ),
                text=text,
            )
            confirmation = self._gate.prepare(command)
            self._status = OutboundCoordinatorStatus(
                "awaiting_confirmation", command.command_id, None
            )
            return confirmation

    def prepare_media(
        self, *, recipient_ids: tuple[str, ...], paths: tuple[Path, ...] = (),
        voice_path: Path | None = None, text: str | None = None,
        chat_id: str | None = None, reply_to_message_id: str | None = None,
        on_complete: Callable[[], None] | None = None,
    ) -> bool:
        with self._lock:
            self._require_open()
            if (self._thread is not None and self._thread.is_alive()) or self._discard_expired_media() is not None:
                raise OutboundConfirmationError("outbound_submit_running")
            destination = OutboundDestination(tuple(recipient_ids), chat_id, reply_to_message_id)
            if len(destination.recipient_ids) != 1:
                raise OutboundConfirmationError("outbound_group_unavailable")
            now = self._utc_now()
            if now.tzinfo is None or now.utcoffset() is None:
                raise ValueError("outbound UTC clock must be timezone-aware")
            command_id = self._identifier_factory()
            created = now.astimezone(timezone.utc).replace(microsecond=0).isoformat(timespec="seconds")
            self._cancel_prepare = threading.Event()
            self._status = OutboundCoordinatorStatus("preparing", command_id, None)
            self._thread = threading.Thread(
                target=self._prepare_media,
                args=(command_id, created, destination, tuple(paths), voice_path, text,
                      self._cancel_prepare, on_complete),
                name="imessage-relay-prepare-media", daemon=True,
            )
            self._thread.start()
            return True

    def pending_confirmation(self) -> OutboundConfirmation | None:
        with self._lock:
            self._require_open()
            return self._discard_expired_media()

    def _discard_expired_media(self) -> OutboundConfirmation | None:
        pending = self._gate.pending()
        if pending is None and self._prepared is not None:
            self._prepared.close()
            self._prepared = None
            self._status = OutboundCoordinatorStatus("idle", None, None)
        return pending

    def cancel_preparation(self) -> None:
        with self._lock:
            self._cancel_prepare.set()
            if self._prepared is not None:
                pending = self._gate.pending()
                if pending is not None:
                    self._gate.cancel(pending.confirmation_id)
                self._prepared.close()
                self._prepared = None
            if self._status.state in {"preparing", "awaiting_confirmation"}:
                self._status = OutboundCoordinatorStatus("idle", None, None)

    def _prepare_media(self, command_id, created, destination, paths, voice_path,
                       text, cancelled, on_complete) -> None:
        prepared = PreparedAttachments()
        try:
            prepared.prepare(paths, voice_path, cancelled)
            command = OutboundMediaCommand(command_id, created, destination, prepared.media, text)
            with self._lock:
                if self._closed or cancelled.is_set():
                    return
                self._gate.prepare(command)
                self._prepared = prepared
                self._status = OutboundCoordinatorStatus("awaiting_confirmation", command_id, None)
                prepared = None
        except Exception as exc:
            with self._lock:
                if not self._closed and not cancelled.is_set():
                    self._status = OutboundCoordinatorStatus("failed", command_id,
                        getattr(exc, "code", "outbound_media_source_unavailable"))
        finally:
            if prepared is not None:
                prepared.close()
            self._notify(on_complete)

    def confirm(
        self,
        confirmation_id: str,
        on_complete: Callable[[], None] | None = None,
    ) -> bool:
        if on_complete is not None and not callable(on_complete):
            raise TypeError("outbound completion must be callable")
        with self._lock:
            self._require_open()
            if (self._thread is not None and self._thread.is_alive()
                    and self._status.state != "awaiting_confirmation"):
                return False
            try:
                command = self._gate.confirm(confirmation_id)
            except OutboundConfirmationError:
                self._discard_expired_media()
                raise
            prepared = self._prepared
            self._prepared = None
            self._status = OutboundCoordinatorStatus(
                "submitting", command.command_id, None
            )
            thread = threading.Thread(
                target=self._submit,
                args=(command, on_complete, prepared),
                name="imessage-relay-outbound-text",
                daemon=True,
            )
            self._thread = thread
            thread.start()
            return True

    def cancel(self, confirmation_id: str) -> None:
        with self._lock:
            self._require_open()
            try:
                self._gate.cancel(confirmation_id)
            finally:
                self._discard_expired_media()
            if self._prepared is not None:
                self._prepared.close()
                self._prepared = None
            self._status = OutboundCoordinatorStatus("idle", None, None)

    @property
    def history_generation(self) -> str:
        return self._client.history_generation

    def history_changes(self, after_revision: int = 0, *, limit: int = 100):
        return self._client.history_changes(after_revision, limit=limit)

    def status(self) -> OutboundCoordinatorStatus:
        with self._lock:
            return self._status

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._shutdown.set()
            self._cancel_prepare.set()
            self._gate.close()
            if self._prepared is not None:
                self._prepared.close()
                self._prepared = None
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=5)
        self._client.close()
        with self._lock:
            self._status = OutboundCoordinatorStatus("closed", None, None)

    def _submit(
        self,
        command: OutboundCommand,
        on_complete: Callable[[], None] | None,
        prepared: PreparedAttachments | None = None,
    ) -> None:
        try:
            if isinstance(command, OutboundMediaCommand):
                if prepared is None:
                    raise OutboundMediaError("outbound_media_sources_invalid")
                record = self._client.submit(command, media_sources=dict(prepared.sources), cancelled=self._shutdown)
            else:
                record = self._client.submit(command)
        except OutboundClientError as exc:
            state = "uncertain" if exc.uncertain else "failed"
            error_code = exc.code
            if isinstance(command, OutboundMediaCommand) and exc.uncertain:
                resolved = self._resolve_media_status(command.command_id)
                if resolved is not None:
                    state, error_code = resolved.state, resolved.error_code
        except OutboundStateError:
            state = "failed"
            error_code = "outbound_state_unavailable"
        except Exception:
            state = "failed"
            error_code = "outbound_submit_failed"
        else:
            state = record.state
            error_code = record.error_code
        finally:
            if prepared is not None:
                prepared.close()
        with self._lock:
            if not self._closed:
                self._status = OutboundCoordinatorStatus(
                    state, command.command_id, error_code
                )
        self._notify(on_complete)

    def _resolve_media_status(self, command_id: str) -> OutboundCommandRecord | None:
        # A slow native import can outlive the configured HTTP request timeout.
        # Status reads can resolve it; the command is never resubmitted.
        deadline = time.monotonic() + 90
        while not self._shutdown.is_set() and time.monotonic() < deadline:
            try:
                record = self._client.status(command_id)
            except Exception:
                return None
            if record.state in {"sent", "failed", "uncertain"}:
                return record
            with self._lock:
                if not self._closed:
                    self._status = OutboundCoordinatorStatus("checking", command_id, None)
            self._shutdown.wait(0.25)
        return None

    @staticmethod
    def _notify(on_complete: Callable[[], None] | None) -> None:
        if on_complete is not None:
            try:
                on_complete()
            except Exception:
                pass

    def _require_open(self) -> None:
        if self._closed:
            raise OutboundConfirmationError("outbound_coordinator_closed")


__all__ = [
    "OutboundCoordinatorStatus",
    "OutboundTextCoordinator",
    "TextCommandClient",
]
