"""Exclusive, cooperative microphone access for runtime and hosted features.

Importing this module does not query/open devices or start a worker. Capture
uses the runtime's device settings; consumers own recording files and workers.
"""

from __future__ import annotations

from contextlib import AbstractContextManager, contextmanager
import json
import math
import threading
import time
from typing import Protocol


# The Pi's USB device negotiated only 80 ms for the previous wake settings.
# Explicit blocking-I/O headroom is independent of model/file chunk duration.
BLOCKING_INPUT_LATENCY_SECONDS = 0.25


def report_input_buffering(stream, *, owner: str, sample_rate: int, read_frames: int) -> None:
    """Best-effort negotiated timing metadata; never log audio/device paths."""
    actual_ms = None
    try:
        actual = stream.latency
        if isinstance(actual, (int, float)) and math.isfinite(actual) and 0 <= actual <= 60:
            actual_ms = round(actual * 1000, 1)
    except Exception:
        pass
    try:
        print("[AUDIO] Input buffering: " + json.dumps({
            "owner": owner,
            "requested_latency_ms": BLOCKING_INPUT_LATENCY_SECONDS * 1000,
            "actual_latency_ms": actual_ms,
            "sample_rate": sample_rate,
            "read_frames": read_frames,
        }, sort_keys=True, allow_nan=False), flush=True)
    except (OSError, ValueError):
        pass


class MicrophoneError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class InputCancellation:
    """Read-only cancellation view; never clear/set another owner's event."""

    def __init__(self, *events) -> None:
        self._events = tuple(event for event in events if event is not None)

    def is_set(self) -> bool:
        return any(event.is_set() for event in self._events)


class MicrophoneStream(Protocol):
    """Mono signed 16-bit PCM at the actual supported device sample rate."""

    sample_rate: int

    def read(self) -> bytes:
        """Read one bounded block; a gap/cancellation raises MicrophoneError."""


class MicrophoneProvider(Protocol):
    def capture(self, cancelled: threading.Event) -> AbstractContextManager[MicrophoneStream]:
        """Request exclusive capture; call only from a consumer-owned worker."""


class _PCMInput:
    def __init__(self, stream, sample_rate: int, cancelled: InputCancellation) -> None:
        self._stream = stream
        self.sample_rate = sample_rate
        self._frames = max(1, sample_rate // 20)
        self._cancelled = cancelled

    def read(self) -> bytes:
        if self._cancelled.is_set():
            raise MicrophoneError("microphone_cancelled")
        data, overflow = self._stream.read(self._frames)
        if self._cancelled.is_set():
            raise MicrophoneError("microphone_cancelled")
        if overflow:
            raise MicrophoneError("microphone_input_overflow")
        data = bytes(data)
        if len(data) != self._frames * 2:
            raise MicrophoneError("microphone_input_incomplete")
        return data


@contextmanager
def open_pcm_input(input_device: int | None, sample_rate: int, cancelled=None, *, owner: str):
    """Open buffered PCM under a caller-owned device lease, on its worker."""
    cancellation = InputCancellation(cancelled)
    if cancellation.is_set():
        raise MicrophoneError("microphone_cancelled")
    import sounddevice as sd

    with sd.RawInputStream(device=input_device, samplerate=sample_rate,
                           channels=1, dtype="int16", blocksize=0,
                           latency=BLOCKING_INPUT_LATENCY_SECONDS) as stream:
        report_input_buffering(stream, owner=owner, sample_rate=sample_rate,
                               read_frames=max(1, sample_rate // 20))
        yield _PCMInput(stream, sample_rate, cancellation)


class MicrophoneCoordinator:
    """Yield runtime input to one explicit capture, then resume it on release."""

    def __init__(self, input_device: int | None, preferred_rate: int | None) -> None:
        self._device = input_device
        self._preferred_rate = preferred_rate
        self._device_lock = threading.Lock()
        self._capture_lock = threading.Lock()
        self.capture_requested = threading.Event()
        self._closed = threading.Event()

    @contextmanager
    def runtime_input(self):
        acquired = False
        try:
            if not self._closed.is_set() and not self.capture_requested.is_set():
                acquired = self._device_lock.acquire(blocking=False)
            yield acquired
        finally:
            if acquired:
                self._device_lock.release()

    @contextmanager
    def capture(self, cancelled):
        if not self._capture_lock.acquire(blocking=False):
            raise MicrophoneError("microphone_busy")
        acquired = False
        cancellation = InputCancellation(cancelled, self._closed)
        self.capture_requested.set()
        try:
            deadline = time.monotonic() + 5.0
            while not acquired:
                if cancellation.is_set():
                    raise MicrophoneError("microphone_cancelled")
                acquired = self._device_lock.acquire(timeout=0.05)
                if not acquired and time.monotonic() >= deadline:
                    raise MicrophoneError("microphone_busy")
            if cancellation.is_set():
                raise MicrophoneError("microphone_cancelled")
            from bmo.audio import choose_input_samplerate

            sample_rate = choose_input_samplerate(self._device, self._preferred_rate)
            if cancellation.is_set():
                raise MicrophoneError("microphone_cancelled")
            with open_pcm_input(self._device, sample_rate, cancellation, owner="voice") as stream:
                yield stream
        finally:
            if acquired:
                self._device_lock.release()
            self.capture_requested.clear()
            self._capture_lock.release()

    def scoped(self) -> ScopedMicrophone:
        return ScopedMicrophone(self)

    def close(self) -> None:
        # The thread that opened the stream owns closing it. Cancellation wakes
        # normal block reads and pending acquisition without cross-thread abort.
        self._closed.set()


class ScopedMicrophone:
    """A menu's lifetime cancels capture even if its consumer fails to close."""

    def __init__(self, coordinator: MicrophoneCoordinator) -> None:
        self._coordinator = coordinator
        self._closed = threading.Event()

    def capture(self, cancelled):
        return self._coordinator.capture(InputCancellation(cancelled, self._closed))

    def close(self) -> None:
        self._closed.set()


class CoordinatedAudioRecorder:
    """Keep existing adaptive/PTT capture within the same device lease."""

    def __init__(self, recorder, microphone: MicrophoneCoordinator) -> None:
        self._recorder = recorder
        self._microphone = microphone

    def _record(self, method: str, *args, shutdown_event=None, **kwargs):
        with self._microphone.runtime_input() as acquired:
            if not acquired:
                return None
            cancelled = InputCancellation(shutdown_event, self._microphone.capture_requested)
            if cancelled.is_set():
                return None
            result = getattr(self._recorder, method)(
                *args, shutdown_event=cancelled, **kwargs)
            return None if cancelled.is_set() else result

    def record_adaptive(self, filename="input.wav", shutdown_event=None,
                        initial_silence_timeout=1.5):
        return self._record("record_adaptive", filename=filename,
            shutdown_event=shutdown_event, initial_silence_timeout=initial_silence_timeout)

    def record_ptt(self, recording_active, filename="input.wav", shutdown_event=None):
        return self._record("record_ptt", recording_active,
            filename=filename, shutdown_event=shutdown_event)
