"""Opt-in BMO lifecycle and status UI for the iMessage Relay receiver."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
import json
from pathlib import Path
import ssl
import threading
from typing import Any

from bmo.features.contracts import (
    DirectAction,
    FeatureMenuContext,
    FeatureMenuItem,
    ToolRequest,
    ToolResult,
)
from bmo.view_factory import NOT_HOSTED, create_hosted_view
from .media_library import PublishedAttachment, ReceivedMediaLibrary
from .conversations import ConversationPage
from .receiver import (
    ReceiverConfigError,
    ReceiverStateStore,
    ReceiverStoreError,
    build_server,
    load_receiver_config,
)
from .phone_control import (
    PhoneControlConfigError,
    PhoneControlCoordinator,
    load_phone_control_config,
)
from .outbound import (
    OutboundCommandClient,
    OutboundStateError,
    OutboundStateStore,
    OutboundTextCoordinator,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
IMESSAGE_RELAY_MENU_ITEM = FeatureMenuItem(
    name="imessage_relay",
    label="iMessage Relay",
    icon_path=PROJECT_ROOT / "graphics" / "icons" / "message.png",
)
DEFAULT_RECEIVER_CONFIG_PATH = Path("config/imessage_receiver.json")
DEFAULT_PHONE_CONTROL_CONFIG_PATH = Path("config/imessage_phone_control.json")
DEFAULT_OUTBOUND_STATE_PATH = Path("config/private/imessage_outbound.db")
DEFAULT_RECENT_DAYS = 7
MAX_RECENT_DAYS = 31

_REACTION_KINDS = (
    "heart",
    "thumbs_up",
    "thumbs_down",
    "haha",
    "emphasize",
    "question",
    "unknown",
)
_REACTION_BADGE_ORDER = {
    reaction_kind: index for index, reaction_kind in enumerate(_REACTION_KINDS)
}

StatusCallback = Callable[[], None]
RelayAppFactory = Callable[..., Any]


@dataclass(frozen=True, slots=True)
class RelayFeatureConfig:
    """Resource-free receiver settings supplied by the feature entry."""

    receiver_config_path: Path
    phone_control_config_path: Path = DEFAULT_PHONE_CONTROL_CONFIG_PATH
    reconciliation_recent_days: int = DEFAULT_RECENT_DAYS
    outbound_enabled: bool = False
    outbound_state_path: Path = DEFAULT_OUTBOUND_STATE_PATH


@dataclass(frozen=True, slots=True)
class RelayRuntimeStatus:
    """Content-free status safe for UI and tests."""

    service_state: str
    service_error_code: str | None
    listening: bool
    received_events: int
    pending_events: int
    complete_attachments: int
    partial_attachments: int
    reconciliation_state: str
    reconciliation_error_code: str | None
    reconciliation_available: bool
    last_reconciliation: Mapping[str, int | str] | None
    incoming_state: str = "unavailable"
    incoming_error_code: str | None = None
    phone_backlog_count: int | None = None


@dataclass(frozen=True, slots=True)
class ReactionBadge:
    kind: str
    count: int


@dataclass(frozen=True, slots=True)
class IncomingFeedItem:
    kind: str
    sender: str
    timestamp: str
    text: str
    attachments: tuple[PublishedAttachment, ...]
    reactions: tuple[ReactionBadge, ...] = ()
    message_id: str = ""
    chat_id: str = ""
    participant_ids: tuple[str, ...] = ()
    entry_id: str = ""
    conversation_id: str = ""
    direction: str = "incoming"
    send_state: str = ""
    is_send_record: bool = False
    can_reply: bool = True
    timestamp_ns: int = 0


def load_feature_config(settings: Mapping[str, Any]) -> RelayFeatureConfig:
    """Validate only feature-owned settings without opening a resource."""

    if not isinstance(settings, Mapping):
        raise TypeError("iMessage Relay settings must be an object")
    receiver_path = _path_setting(
        settings,
        "receiver_config_path",
        DEFAULT_RECEIVER_CONFIG_PATH,
    )
    phone_control_path = _path_setting(
        settings,
        "phone_control_config_path",
        DEFAULT_PHONE_CONTROL_CONFIG_PATH,
    )
    recent_days = settings.get("reconciliation_recent_days", DEFAULT_RECENT_DAYS)
    if (
        isinstance(recent_days, bool)
        or not isinstance(recent_days, int)
        or not 1 <= recent_days <= MAX_RECENT_DAYS
    ):
        raise ValueError(
            "iMessage Relay reconciliation_recent_days must be from 1 through 31"
        )
    outbound_enabled = settings.get("outbound_enabled", False)
    if not isinstance(outbound_enabled, bool):
        raise ValueError("iMessage Relay outbound_enabled must be true or false")
    outbound_state_path = _path_setting(
        settings,
        "outbound_state_path",
        DEFAULT_OUTBOUND_STATE_PATH,
    )
    return RelayFeatureConfig(
        receiver_config_path=receiver_path,
        phone_control_config_path=phone_control_path,
        reconciliation_recent_days=recent_days,
        outbound_enabled=outbound_enabled,
        outbound_state_path=outbound_state_path,
    )


class RelayRuntimeService:
    """Own the kiosk receiver and failure-isolated Stage 12 phone control."""

    def __init__(self, config: RelayFeatureConfig) -> None:
        if not isinstance(config, RelayFeatureConfig):
            raise TypeError("config must be RelayFeatureConfig")
        self.config = config
        self._lock = threading.RLock()
        self._closed = False
        self._server: Any | None = None
        self._receiver_store: ReceiverStateStore | None = None
        self._server_thread: threading.Thread | None = None
        self._media_library: ReceivedMediaLibrary | None = None
        self._phone_control: PhoneControlCoordinator | None = None
        self._phone_control_error_code: str | None = None
        self._service_state = "unavailable"
        self._service_error_code: str | None = None
        self._outbound_history: Any | None = None
        self._history_error = False
        self._history_sync_pending = False
        self._start_receiver()
        if self._service_state == "available":
            self._start_phone_control()

    def _start_phone_control(self) -> None:
        coordinator: PhoneControlCoordinator | None = None
        try:
            control_config = load_phone_control_config(
                self.config.phone_control_config_path
            )
            coordinator = PhoneControlCoordinator(
                control_config,
                recent_days=self.config.reconciliation_recent_days,
            )
            coordinator.start()
        except PhoneControlConfigError:
            self._phone_control_error_code = "phone_control_config_invalid"
            return
        except (OSError, ssl.SSLError):
            self._phone_control_error_code = "phone_control_start_failed"
            if coordinator is not None:
                coordinator.close()
            return
        except Exception:
            self._phone_control_error_code = "phone_control_start_failed"
            if coordinator is not None:
                coordinator.close()
            return
        self._phone_control = coordinator

    def _start_receiver(self) -> None:
        server: Any | None = None
        store: ReceiverStateStore | None = None
        try:
            receiver_config = load_receiver_config(self.config.receiver_config_path)
            media_library = ReceivedMediaLibrary(
                photo_directory=receiver_config.photo_directory,
                audio_directory=receiver_config.audio_directory,
                video_directory=receiver_config.video_directory,
            )
            server, store = build_server(receiver_config)
            thread = threading.Thread(
                target=self._serve_receiver,
                args=(server,),
                name="imessage-relay-receiver",
                daemon=True,
            )
            self._server = server
            self._receiver_store = store
            self._media_library = media_library
            self._server_thread = thread
            thread.start()
        except ReceiverConfigError:
            self._service_error_code = "receiver_config_invalid"
            _close_partial_receiver(server, store)
            return
        except ReceiverStoreError:
            self._service_error_code = "receiver_store_unavailable"
            _close_partial_receiver(server, store)
            return
        except (OSError, ssl.SSLError):
            self._service_error_code = "receiver_start_failed"
            _close_partial_receiver(server, store)
            return
        except Exception:
            self._service_error_code = "receiver_start_failed"
            _close_partial_receiver(server, store)
            return
        self._service_state = "available"

    def _serve_receiver(self, server: Any) -> None:
        try:
            server.serve_forever(poll_interval=0.1)
        except Exception:
            with self._lock:
                if not self._closed:
                    self._service_state = "unavailable"
                    self._service_error_code = "receiver_runtime_failed"

    def status(self) -> RelayRuntimeStatus:
        with self._lock:
            state = self._service_state
            error_code = self._service_error_code
            store = self._receiver_store
            phone_control = self._phone_control
            control_error = self._phone_control_error_code
            closed = self._closed
        received = pending = complete = partial = 0
        if store is not None and state == "available":
            try:
                summary = store.summary()
            except ReceiverStoreError:
                state = "unavailable"
                error_code = "receiver_store_unavailable"
            else:
                received = summary.event_count
                pending = summary.pending_event_count
                complete = summary.complete_attachment_count
                partial = summary.partial_attachment_count
        reconciliation_state = "unavailable"
        reconciliation_error = control_error or "phone_control_config_invalid"
        reconciliation_available = False
        last_reconciliation: Mapping[str, int | str] | None = None
        phone_backlog_count: int | None = None
        phone_state = None
        phone_error = None
        if phone_control is not None and not closed:
            control_status = phone_control.status()
            phone_state = control_status.phone_state
            phone_error = control_status.error_code
            phone_backlog_count = control_status.backlog_count
            reconciliation_state = control_status.reconciliation_state
            reconciliation_error = control_status.reconciliation_error_code
            reconciliation_available = (
                state == "available" and phone_state == "available"
            )
            last_reconciliation = control_status.last_reconciliation

        if closed:
            incoming_state = "closed"
            incoming_error = None
        elif state != "available":
            incoming_state = "unavailable"
            incoming_error = error_code
        elif phone_state == "available":
            incoming_state = "connected"
            incoming_error = None
        elif phone_control is not None:
            incoming_state = "waiting"
            incoming_error = phone_error
        else:
            incoming_state = "ready"
            incoming_error = control_error
        return RelayRuntimeStatus(
            service_state=state,
            service_error_code=error_code,
            listening=state == "available" and store is not None,
            received_events=received,
            pending_events=pending,
            complete_attachments=complete,
            partial_attachments=partial,
            reconciliation_state=reconciliation_state,
            reconciliation_error_code=reconciliation_error,
            reconciliation_available=reconciliation_available,
            last_reconciliation=last_reconciliation,
            incoming_state=incoming_state,
            incoming_error_code=incoming_error,
            phone_backlog_count=phone_backlog_count,
        )

    def set_outbound_history(self, source) -> None:
        self._outbound_history = source
        self._history_error = False
        self._history_sync_pending = False

    def _sync_outbound_history(self) -> None:
        source, store = self._outbound_history, self._receiver_store
        if source is None or store is None or self._closed:
            return
        try:
            generation = source.history_generation
            if not isinstance(generation, str) or not generation:
                raise ValueError("outgoing history unavailable")
            self._history_sync_pending = False
            # Bounded work per local refresh; additional batches follow on the
            # next refresh, without a new background worker or send operation.
            for _ in range(5):
                revision = store.outbox_history_checkpoint(generation)
                changes = source.history_changes(revision, limit=100)
                if not changes:
                    break
                store.sync_outbox_history(generation, changes)
                if len(changes) < 100:
                    break
            else:
                self._history_sync_pending = True
            self._history_error = False
        except Exception:
            self._history_error = True

    def conversation_history_status(self):
        store = self._receiver_store
        return {
            "sync_pending": self._history_sync_pending,
            "outbox_unavailable": self._history_error,
            "local_outbox_available": self._outbound_history is not None,
            "phone_outgoing_observed": bool(not self._closed and store and store.has_observed_outgoing()),
        }

    def conversations(self, *, before=None, after=None, limit=30):
        self._sync_outbound_history()
        if self._closed or self._receiver_store is None:
            return ConversationPage(())
        return self._receiver_store.conversations(before=before, after=after, limit=limit)

    def conversation(self, conversation_id):
        self._sync_outbound_history()
        if self._closed or self._receiver_store is None:
            return None
        return self._receiver_store.conversation(conversation_id)

    def thread_items(self, conversation_id, *, before=None, after=None, limit=30):
        self._sync_outbound_history()
        store = self._receiver_store
        if self._closed or store is None:
            return ConversationPage(())
        page = store.conversation_page(conversation_id, before=before, after=after, limit=limit)
        info = store.conversation(conversation_id)
        return ConversationPage(tuple(self._history_item(item, info) for item in page.items),
                                page.older_cursor, page.newer_cursor, page.read_sequence)

    def message_item(self, message_id):
        store = self._receiver_store
        if self._closed or store is None:
            return None
        item = store.conversation_message(message_id)
        return self._history_item(item) if item is not None else None

    def mark_conversation_read(self, conversation_id, sequence):
        if not self._closed and self._receiver_store is not None:
            self._receiver_store.mark_conversation_read(conversation_id, sequence)

    def _history_item(self, item, info=None):
        value = item["payload"]
        store = self._receiver_store
        if info is None:
            info = store.conversation(item["conversation_id"])
        is_event = item["payload_kind"] == "event"
        incoming = item["direction"] == "incoming"
        if is_event:
            attachments = (self._media_library.attachments_for_event(store, value)
                           if self._media_library is not None else ())
            reactions = tuple(ReactionBadge(**badge) for badge in
                              store.conversation_reactions(value["message_id"]))
            participants = tuple(value["participant_ids"])
            message_id, chat_id = value["message_id"], value["chat_id"]
            sender = value["sender"].get("identifier") if incoming else "You"
        else:
            attachments = tuple(PublishedAttachment(
                media["transfer_name"], media["media_category"], None, False,
            ) for media in value.get("media", []))
            reactions = ()
            participants = tuple(value["destination"]["recipient_ids"])
            message_id, chat_id, sender = "", value["destination"].get("chat_id") or "", "You"
        return IncomingFeedItem(
            kind="message", sender=sender or "Unknown sender", timestamp=item["timestamp"],
            text=value.get("text") or "", attachments=attachments, reactions=reactions,
            message_id=message_id, chat_id=chat_id, participant_ids=participants,
            entry_id=item["entry_id"], conversation_id=item["conversation_id"],
            direction=item["direction"], send_state=item["command_state"] or ("on_phone" if not incoming else ""),
            is_send_record=not is_event,
            can_reply=is_event and incoming and info is not None and not info["is_group"],
            timestamp_ns=item["timestamp_ns"],
        )

    def recent_items(self, limit: int = 20) -> tuple[IncomingFeedItem, ...]:
        """Return private incoming content only to the dedicated relay view."""

        with self._lock:
            store = self._receiver_store
            media_library = self._media_library
            closed = self._closed
        if closed or store is None:
            return ()
        try:
            stored = store.recent_events(100)
            events: list[dict[str, Any]] = []
            for row in stored:
                raw = row.event_json.encode("utf-8")
                if not hmac.compare_digest(
                    hashlib.sha256(raw).hexdigest(),
                    row.event_digest,
                ):
                    continue
                event = json.loads(row.event_json)
                if (
                    isinstance(event, dict)
                    and isinstance(event.get("timestamp_utc"), str)
                ):
                    events.append(event)

            active_reactions: dict[str, dict[tuple[str, int, str, str], str]] = {}
            resolved_reaction_slots: set[tuple[str, int, str, str]] = set()
            for event in events:
                event_kind = event.get("event_kind")
                if event_kind in {"reaction_added", "reaction_removed"}:
                    slot = _reaction_slot(event)
                    if slot is None or slot in resolved_reaction_slots:
                        continue
                    resolved_reaction_slots.add(slot)
                    if event_kind == "reaction_removed":
                        continue
                    target_message_id = slot[0]
                    active_reactions.setdefault(target_message_id, {}).setdefault(
                        slot,
                        _reaction_badge_kind(event),
                    )

            items: list[IncomingFeedItem] = []
            for event in events:
                if (
                    event.get("event_kind") != "message"
                    or event.get("direction") != "incoming"
                ):
                    continue
                sender_mapping = event.get("sender")
                sender = (
                    sender_mapping.get("identifier")
                    if isinstance(sender_mapping, dict)
                    else None
                )
                timestamp = str(event["timestamp_utc"])
                raw_text = event.get("text")
                text = raw_text.strip() if isinstance(raw_text, str) else ""
                attachments = (
                    media_library.attachments_for_event(store, event)
                    if media_library is not None
                    else ()
                )
                if not text:
                    text = "" if attachments else "Message"
                message_id = event.get("message_id")
                chat_id = event.get("chat_id")
                raw_participants = event.get("participant_ids")
                participant_ids = (
                    tuple(
                        participant
                        for participant in raw_participants
                        if isinstance(participant, str) and participant
                    )
                    if isinstance(raw_participants, list)
                    else ()
                )
                reactions = _aggregate_reaction_badges(
                    active_reactions.get(message_id, {}).values()
                    if isinstance(message_id, str)
                    else ()
                )
                items.append(
                    IncomingFeedItem(
                        kind="message",
                        sender=(
                            sender
                            if isinstance(sender, str) and sender
                            else "Unknown sender"
                        ),
                        timestamp=timestamp,
                        text=text[:2_000],
                        attachments=attachments,
                        reactions=reactions,
                        message_id=message_id if isinstance(message_id, str) else "",
                        chat_id=chat_id if isinstance(chat_id, str) else "",
                        participant_ids=participant_ids,
                    )
                )
                if len(items) >= limit:
                    break
            return tuple(items)
        except Exception:
            return ()

    def reconcile_recent(self, on_complete: StatusCallback | None = None) -> bool:
        if on_complete is not None and not callable(on_complete):
            raise TypeError("reconciliation completion must be callable")
        with self._lock:
            control = self._phone_control
            closed = self._closed
        return False if closed or control is None else control.reconcile_recent(on_complete)

    def reconcile_month(
        self,
        year: int,
        month: int,
        on_complete: StatusCallback | None = None,
    ) -> bool:
        if on_complete is not None and not callable(on_complete):
            raise TypeError("reconciliation completion must be callable")
        datetime(year, month, 1)
        with self._lock:
            control = self._phone_control
            closed = self._closed
        return (
            False
            if closed or control is None
            else control.reconcile_month(year, month, on_complete)
        )

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            server_thread = self._server_thread
            server = self._server
            store = self._receiver_store
            phone_control = self._phone_control
            self._service_state = "closed"
        if phone_control is not None:
            phone_control.close()
        if server is not None:
            if server_thread is not None and server_thread.is_alive():
                server.shutdown()
            server.server_close()
        if server_thread is not None and server_thread is not threading.current_thread():
            server_thread.join(timeout=5)
        if store is not None:
            store.close()


def _create_relay_app(*args: Any, **kwargs: Any) -> Any:
    hosted = create_hosted_view("imessage_relay", args, kwargs)
    if hosted is not NOT_HOSTED:
        return hosted
    raise RuntimeError("iMessage Relay status requires the Qt hosted view")


class IMessageRelayTool:
    """Menu-owned lifecycle anchor for the receiver and status surface."""

    action = "imessage_relay"
    aliases: tuple[str, ...] = ()
    menu_only = True
    description = ""
    schemas: tuple[str, ...] = ()
    prompt_guidance: tuple[str, ...] = ()
    prompt_examples: tuple[tuple[str, str], ...] = ()

    def __init__(
        self,
        service: RelayRuntimeService,
        *,
        app_factory: RelayAppFactory = _create_relay_app,
        menu_item: FeatureMenuItem = IMESSAGE_RELAY_MENU_ITEM,
        outbound_controller: Any | None = None,
    ) -> None:
        self.service = service
        self.menu_item = menu_item
        self._app_factory = app_factory
        self._outbound_controller = outbound_controller
        if callable(getattr(type(service), "set_outbound_history", None)):
            service.set_outbound_history(outbound_controller)
        self._menu_ui: Any | None = None

    def execute(self, request: ToolRequest) -> ToolResult:
        del request
        return ToolResult.invalid_action()

    def match_direct_action(self, user_text: str) -> DirectAction | None:
        del user_text
        return None

    def open_menu(self, context: FeatureMenuContext) -> None:
        if self._menu_ui is not None:
            return

        def handle_close() -> None:
            self._menu_ui = None
            context.on_close()

        try:
            outbound = self._outbound_controller
            outbound_callbacks = (
                {
                    "prepare_outbound_text": outbound.prepare_text,
                    "prepare_outbound_media": outbound.prepare_media,
                    "outbound_confirmation_provider": outbound.pending_confirmation,
                    "cancel_outbound_preparation": outbound.cancel_preparation,
                    "confirm_outbound": outbound.confirm,
                    "cancel_outbound": outbound.cancel,
                    "outbound_status_provider": outbound.status,
                    "microphone": context.microphone,
                }
                if outbound is not None
                else {}
            )
            self._menu_ui = self._app_factory(
                context.master,
                status_provider=self.service.status,
                feed_provider=self.service.recent_items,
                reconcile_recent=self.service.reconcile_recent,
                reconcile_month=self.service.reconcile_month,
                on_close=handle_close,
                **({
                    "conversations_provider": self.service.conversations,
                    "conversation_provider": self.service.conversation,
                    "history_provider": self.service.thread_items,
                    "message_provider": self.service.message_item,
                    "mark_read": self.service.mark_conversation_read,
                    "history_status_provider": self.service.conversation_history_status,
                } if callable(getattr(type(self.service), "conversations", None)) else {}),
                **outbound_callbacks,
            )
        except Exception:
            self._menu_ui = None
            context.on_close()
            raise

    def close(self) -> None:
        menu = self._menu_ui
        if menu is not None:
            menu.close()
        outbound = self._outbound_controller
        if outbound is not None:
            outbound.close()
        self.service.close()


class _MetadataTool:
    """Resource-free registry placeholder for metadata-only routing loads."""

    action = "imessage_relay"
    aliases: tuple[str, ...] = ()
    menu_only = True
    menu_item = IMESSAGE_RELAY_MENU_ITEM
    description = ""
    schemas: tuple[str, ...] = ()
    prompt_guidance: tuple[str, ...] = ()
    prompt_examples: tuple[tuple[str, str], ...] = ()

    def execute(self, request: ToolRequest) -> ToolResult:
        del request
        return ToolResult.invalid_action()

    def match_direct_action(self, user_text: str) -> DirectAction | None:
        del user_text
        return None

    def open_menu(self, context: FeatureMenuContext) -> None:
        context.on_close()

    def close(self) -> None:
        return


def register(registry: Any, settings: Mapping[str, Any]) -> None:
    """Register and start the explicitly enabled kiosk receiver."""

    config = load_feature_config(settings)
    service = RelayRuntimeService(config)
    outbound = _create_outbound_controller(config)
    registry.register(
        IMessageRelayTool(service, outbound_controller=outbound)
    )


def _create_outbound_controller(
    config: RelayFeatureConfig,
) -> OutboundTextCoordinator | None:
    """Create the opt-in sender without coupling it to receiver startup."""

    if not config.outbound_enabled:
        return None
    store: OutboundStateStore | None = None
    try:
        control_config = load_phone_control_config(config.phone_control_config_path)
        store = OutboundStateStore(config.outbound_state_path)
        client = OutboundCommandClient(
            control_config,
            store,
            owns_store=True,
        )
        return OutboundTextCoordinator(client)
    except (PhoneControlConfigError, OutboundStateError, OSError, ssl.SSLError):
        if store is not None:
            store.close()
        return None
    except Exception:
        if store is not None:
            store.close()
        return None


def register_metadata(registry: Any, settings: Mapping[str, Any]) -> None:
    """Register resource-free metadata without reading private config."""

    del settings
    registry.register(_MetadataTool())


def register_menu_metadata(registry: Any, settings: Mapping[str, Any]) -> None:
    """Contribute resource-free menu metadata."""

    del settings
    registry.register(IMESSAGE_RELAY_MENU_ITEM)


def _reaction_slot(
    event: Mapping[str, Any],
) -> tuple[str, int, str, str] | None:
    target_message_id = event.get("target_message_id")
    target_part = event.get("target_part")
    reaction_kind = event.get("reaction_kind")
    sender = event.get("sender")
    if not (
        isinstance(target_message_id, str)
        and target_message_id
        and type(target_part) is int
        and target_part >= 0
        and isinstance(reaction_kind, str)
        and reaction_kind in _REACTION_KINDS
        and isinstance(sender, dict)
    ):
        return None
    sender_kind = sender.get("kind")
    sender_identifier = sender.get("identifier")
    if not (
        isinstance(sender_kind, str)
        and sender_kind
        and isinstance(sender_identifier, str)
        and sender_identifier
    ):
        return None
    return (
        target_message_id,
        target_part,
        sender_kind,
        sender_identifier,
    )


def _reaction_badge_kind(event: Mapping[str, Any]) -> str:
    reaction_kind = event.get("reaction_kind")
    return str(reaction_kind) if reaction_kind in _REACTION_KINDS else "unknown"


def _aggregate_reaction_badges(badges: Any) -> tuple[ReactionBadge, ...]:
    counts = Counter(str(reaction_kind) for reaction_kind in badges)
    ordered = sorted(
        counts,
        key=lambda kind: (_REACTION_BADGE_ORDER.get(kind, 999), kind),
    )
    return tuple(
        ReactionBadge(kind=kind, count=counts[kind]) for kind in ordered
    )


def _path_setting(settings: Mapping[str, Any], key: str, default: Path) -> Path:
    value = settings.get(key, default)
    if not isinstance(value, (str, Path)):
        raise TypeError(f"iMessage Relay {key} must be a path string")
    if isinstance(value, str) and not value.strip():
        raise ValueError(f"iMessage Relay {key} must not be empty")
    return Path(value).expanduser()


def _close_partial_receiver(
    server: Any | None,
    store: ReceiverStateStore | None,
) -> None:
    if server is not None:
        server.server_close()
    if store is not None:
        store.close()


__all__ = [
    "DEFAULT_OUTBOUND_STATE_PATH",
    "DEFAULT_PHONE_CONTROL_CONFIG_PATH",
    "DEFAULT_RECEIVER_CONFIG_PATH",
    "IMESSAGE_RELAY_MENU_ITEM",
    "IMessageRelayTool",
    "IncomingFeedItem",
    "RelayFeatureConfig",
    "RelayRuntimeService",
    "RelayRuntimeStatus",
    "load_feature_config",
    "register",
    "register_menu_metadata",
    "register_metadata",
]
