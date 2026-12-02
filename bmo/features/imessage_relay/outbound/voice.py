"""Explicit microphone capture owned by one relay composer/view."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Callable


class VoiceRecorder:
    """Create Qt capture resources only after the user presses RECORD."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import (
            QAudioInput, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder,
        )
        if QMediaDevices.defaultAudioInput().isNull():
            raise RuntimeError("outbound_voice_microphone_unavailable")
        self._on_change = on_change
        self._temporary = tempfile.TemporaryDirectory(prefix="bmo-relay-voice-record-")
        self.path = Path(self._temporary.name) / "Voice message.wav"
        self.state = "idle"
        self.error_code: str | None = None
        self.duration_ms = 0
        self._closed = False
        self._session = QMediaCaptureSession()
        self._input = QAudioInput()
        self._recorder = QMediaRecorder()
        self._session.setAudioInput(self._input)
        self._session.setRecorder(self._recorder)
        media_format = QMediaFormat(QMediaFormat.FileFormat.Wave)
        media_format.setAudioCodec(QMediaFormat.AudioCodec.Wave)
        self._recorder.setMediaFormat(media_format)
        self._recorder.setAudioChannelCount(1)
        self._recorder.setAudioSampleRate(24000)
        self._recorder.setOutputLocation(QUrl.fromLocalFile(str(self.path)))
        self._recorder.recorderStateChanged.connect(self._state_changed)
        self._recorder.durationChanged.connect(self._duration_changed)
        self._recorder.errorOccurred.connect(self._failed)

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("outbound_voice_closed")
        self.state = "recording"
        self._recorder.record()

    def stop(self) -> None:
        if not self._closed and self.state == "recording":
            self.state = "stopping"
            self._recorder.stop()

    def _state_changed(self, state) -> None:
        from PySide6.QtMultimedia import QMediaRecorder
        if self._closed:
            return
        if state == QMediaRecorder.RecorderState.StoppedState and self.state != "error":
            if self.path.is_file() and self.duration_ms > 0:
                self.path.chmod(0o600)
                self.state = "ready"
            else:
                self.state = "error"
                self.error_code = "outbound_voice_empty"
        self._on_change()

    def _duration_changed(self, duration: int) -> None:
        if self._closed:
            return
        self.duration_ms = duration
        if duration >= 300000 and self.state == "recording":
            self.stop()
        self._on_change()

    def _failed(self, *unused) -> None:
        if not self._closed:
            was_error = self.state == "error"
            self.state = "error"
            self.error_code = "outbound_voice_recording_failed"
            if not was_error:
                self._recorder.stop()
            self._on_change()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._recorder.stop()
        self._session.setRecorder(None)
        self._session.setAudioInput(None)
        self._recorder.deleteLater()
        self._input.deleteLater()
        self._session.deleteLater()
        self._temporary.cleanup()
