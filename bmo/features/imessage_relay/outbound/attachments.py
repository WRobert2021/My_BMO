"""Local attachment preparation; no networking or Apple access."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

from .media import OutboundMediaError, _digest_descriptor, _file_identity, _open_source
from .protocol import MAX_MEDIA_BYTES, MAX_MEDIA_ITEMS, OutboundMediaReference


FORMATS = {
    ".jpg": ("photo", "image/jpeg"), ".jpeg": ("photo", "image/jpeg"),
    ".png": ("photo", "image/png"), ".gif": ("photo", "image/gif"),
    ".heic": ("photo", "image/heic"), ".heif": ("photo", "image/heif"),
    ".mp4": ("video", "video/mp4"), ".mov": ("video", "video/quicktime"),
    ".m4v": ("video", "video/x-m4v"),
}
MAX_ATTACHMENT_TOTAL = 512 * 1024 * 1024


def attachment_path(value: str | Path) -> Path:
    path = Path(value).expanduser().absolute()
    if path.suffix.lower() not in FORMATS or path.is_symlink():
        raise OutboundMediaError("outbound_media_source_invalid")
    # Local fan-project artwork is never an outbound attachment source.
    artwork = Path(__file__).resolve().parents[4] / "graphics"
    if path.resolve(strict=False).is_relative_to(artwork):
        raise OutboundMediaError("outbound_media_source_invalid")
    return path


class PreparedAttachments:
    """Own only generated voice conversions, never the user's selected files."""

    def __init__(self) -> None:
        self.media: tuple[OutboundMediaReference, ...] = ()
        self.sources: dict[str, Path] = {}
        self._temporary: tempfile.TemporaryDirectory[str] | None = None

    def close(self) -> None:
        self.sources.clear()
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    def prepare(
        self, paths: tuple[Path, ...], voice_path: Path | None,
        cancelled: threading.Event,
    ) -> None:
        if (voice_path is not None and paths) or not 1 <= len(paths) + (voice_path is not None) <= MAX_MEDIA_ITEMS:
            raise OutboundMediaError("outbound_media_sources_invalid")
        items = [(attachment_path(path), *FORMATS[path.suffix.lower()]) for path in paths]
        if voice_path is not None:
            source = self._convert_voice(voice_path, cancelled)
            items = [(source, "audio", "audio/x-caf")]
        references = []
        total = 0
        for path, category, mime in items:
            descriptor = _open_source(path)
            try:
                before = os.fstat(descriptor)
                if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= MAX_MEDIA_BYTES:
                    raise OutboundMediaError("outbound_media_source_invalid")
                total += before.st_size
                if total > MAX_ATTACHMENT_TOTAL:
                    raise OutboundMediaError("outbound_media_too_large")
                digest = _digest_descriptor(descriptor, expected_bytes=before.st_size, cancelled=cancelled)
                if _file_identity(before) != _file_identity(os.fstat(descriptor)):
                    raise OutboundMediaError("outbound_media_source_changed")
                blob_id = uuid4().hex
                references.append(OutboundMediaReference(
                    blob_id, path.name, category, mime, before.st_size, digest,
                ))
                self.sources[blob_id] = path
            finally:
                os.close(descriptor)
        self._check_cancelled(cancelled)
        self.media = tuple(references)

    def _convert_voice(self, source: Path, cancelled: threading.Event) -> Path:
        if source.is_symlink() or not source.is_file() or source.suffix != ".wav":
            raise OutboundMediaError("outbound_voice_unavailable")
        encoder = shutil.which("ffmpeg")
        if encoder is None:
            raise OutboundMediaError("outbound_voice_encoder_unavailable")
        self._temporary = tempfile.TemporaryDirectory(prefix="bmo-relay-voice-send-")
        target = Path(self._temporary.name) / "Voice message.caf"
        process = subprocess.Popen([
            encoder, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-i", str(source), "-map", "0:a:0", "-vn", "-t", "300",
            "-c:a", "libopus", "-ar", "24000", "-ac", "1",
            "-b:a", "24000", "-f", "caf", str(target),
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 60
        try:
            while process.poll() is None:
                if cancelled.wait(0.05) or time.monotonic() >= deadline:
                    process.terminate()
                    raise OutboundMediaError("outbound_prepare_cancelled")
            if process.returncode != 0 or not target.is_file():
                raise OutboundMediaError("outbound_voice_encoding_failed")
            target.chmod(0o600)
            return target
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)

    @staticmethod
    def _check_cancelled(cancelled: threading.Event) -> None:
        if cancelled.is_set():
            raise OutboundMediaError("outbound_prepare_cancelled")
