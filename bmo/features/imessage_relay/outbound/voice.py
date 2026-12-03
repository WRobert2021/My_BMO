"""Private voice files and bounded capture owned by one relay composer."""

from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
from typing import Callable
import wave

from bmo.audio_input import MicrophoneError, MicrophoneProvider


class VoiceRecorder:
    """Use the runtime's exclusive microphone only after explicit RECORD.

    Capture/file work stays on this recorder's worker. The change callback may
    run on that worker; the Qt adapter already queues refresh to its GUI thread.
    """

    def __init__(self, on_change: Callable[[], None], *, microphone: MicrophoneProvider) -> None:
        self._on_change = on_change
        self._microphone = microphone
        self._temporary = tempfile.TemporaryDirectory(prefix="bmo-relay-voice-record-")
        self.path = Path(self._temporary.name) / "Voice message.wav"
        self._lock = threading.Lock()
        self._state = "idle"
        self._error_code: str | None = None
        self._duration_ms = 0
        self._closed = False
        self._finished = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def error_code(self) -> str | None:
        with self._lock:
            return self._error_code

    @property
    def duration_ms(self) -> int:
        with self._lock:
            return self._duration_ms

    def _update(self, state: str, duration: int = 0, error: str | None = None) -> None:
        with self._lock:
            if self._closed:
                return
            self._state = state
            self._duration_ms = duration
            self._error_code = error
        try:
            self._on_change()
        except Exception:
            # A disappearing view cannot hold the device or fail capture.
            pass

    def start(self) -> None:
        with self._lock:
            if self._closed or self._state != "idle":
                raise RuntimeError("outbound_voice_closed")
            self._state = "starting"
            self._thread = threading.Thread(target=self._capture, name="bmo-relay-voice", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._lock:
            if self._closed or self._state not in {"starting", "recording"}:
                return
            self._state = "stopping"
        self._stop.set()

    def _capture(self) -> None:
        frames = 0
        sample_rate = 0
        heard_samples = False
        error = None
        try:
            with self._microphone.capture(self._stop) as stream:
                sample_rate = stream.sample_rate
                if not 8000 <= sample_rate <= 192000:
                    raise MicrophoneError("microphone_input_incomplete")
                limit = sample_rate * 300
                self._update("recording")
                descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as output, wave.open(output, "wb") as recording:
                    recording.setnchannels(1)
                    recording.setsampwidth(2)
                    recording.setframerate(sample_rate)
                    while not self._stop.is_set() and frames < limit:
                        block = stream.read()
                        if not block or len(block) % 2:
                            raise MicrophoneError("microphone_input_incomplete")
                        block = block[: (limit - frames) * 2]
                        heard_samples = heard_samples or any(block)
                        previous_second = frames // sample_rate
                        recording.writeframesraw(block)
                        frames += len(block) // 2
                        if frames // sample_rate != previous_second:
                            self._update("recording", frames * 1000 // sample_rate)
        except MicrophoneError as exc:
            if exc.code != "microphone_cancelled" or not self._stop.is_set():
                error = {
                    "microphone_busy": "outbound_voice_microphone_busy",
                    "microphone_input_overflow": "outbound_voice_input_overflow",
                }.get(exc.code, "outbound_voice_recording_failed")
        except Exception:
            error = "outbound_voice_recording_failed"
        try:
            if error is None and (not frames or not heard_samples):
                error = "outbound_voice_empty" if not frames else "outbound_voice_silent"
            if error is not None:
                self.path.unlink(missing_ok=True)
                self._update("error", error=error)
            else:
                self._update("ready", frames * 1000 // sample_rate)
        finally:
            with self._lock:
                self._finished = True
                closed = self._closed
            if closed:
                self._temporary.cleanup()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._state = "closed"
        self._stop.set()
        worker = self._thread
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=0.25)
        # Never unlink a file while its worker may still be writing it. That
        # worker owns final cleanup if a device read takes longer to return.
        with self._lock:
            finished = self._finished
        if worker is None or finished or not worker.is_alive():
            self._temporary.cleanup()
