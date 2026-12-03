"""Invented outgoing attachments and microphone-recorder lifecycle coverage."""

from dataclasses import replace
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import wave

from bmo.features.imessage_relay.outbound import (
    OutboundClientError, OutboundCommandRecord, OutboundConfirmationError,
    OutboundDestination, OutboundMediaCommand, OutboundMediaReference,
    OutboundProtocolError, OutboundTextCoordinator, encode_submit_request,
)
from bmo.features.imessage_relay.outbound.attachments import PreparedAttachments
from bmo.features.imessage_relay.outbound.media import OutboundMediaError
from bmo.qt.views.imessage_relay import QtIMessageRelayView


def record(state="sent", code=None):
    return OutboundCommandRecord("attachment-command", "media", "{}", "0" * 64,
        state, 1, "request-1", code, 1, 2)


class AttachmentPreparationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.photo = self.root / "Invented photo.png"
        self.photo.write_bytes(b"invented PNG fixture bytes")
        self.video = self.root / "Invented video.mp4"
        self.video.write_bytes(b"invented MP4 fixture bytes")

    def coordinator(self):
        client = Mock()
        client.submit.return_value = record()
        coordinator = OutboundTextCoordinator(client,
            identifier_factory=lambda: "attachment-command",
            utc_now=lambda: datetime.fromisoformat("2026-09-12T12:34:56+00:00"))
        self.addCleanup(coordinator.close)
        return coordinator, client

    def prepare(self, coordinator, **kwargs):
        done = threading.Event()
        self.assertTrue(coordinator.prepare_media(recipient_ids=("+15555550100",),
            on_complete=done.set, **kwargs))
        self.assertTrue(done.wait(4))
        return coordinator.pending_confirmation()

    def test_photo_video_prepare_locally_and_only_exact_confirmation_uploads_once(self):
        coordinator, client = self.coordinator()
        confirmation = self.prepare(coordinator, paths=(self.photo, self.video), text="Invented caption")
        self.assertEqual(confirmation.media_names, (self.photo.name, self.video.name))
        self.assertEqual(confirmation.text, "Invented caption")
        client.submit.assert_not_called()
        with self.assertRaisesRegex(OutboundConfirmationError, "mismatch"):
            coordinator.confirm("wrong")
        done = threading.Event()
        self.assertTrue(coordinator.confirm(confirmation.confirmation_id, done.set))
        self.assertTrue(done.wait(4))
        command = client.submit.call_args.args[0]
        self.assertEqual(tuple(item.media_category for item in command.media), ("photo", "video"))
        self.assertEqual(command.media[0].sha256, hashlib.sha256(self.photo.read_bytes()).hexdigest())
        self.assertEqual(set(client.submit.call_args.kwargs["media_sources"].values()), {self.photo, self.video})
        with self.assertRaises(OutboundConfirmationError):
            coordinator.confirm(confirmation.confirmation_id)
        self.assertEqual(client.submit.call_count, 1)
        self.assertTrue(self.photo.is_file())

    def test_reply_media_preserves_exact_context(self):
        coordinator, client = self.coordinator()
        confirmation = self.prepare(coordinator, paths=(self.photo,),
            chat_id="chat-invented-1", reply_to_message_id="message-invented-1")
        self.assertTrue(confirmation.is_reply)
        done = threading.Event()
        coordinator.confirm(confirmation.confirmation_id, done.set)
        self.assertTrue(done.wait(4))
        self.assertEqual(client.submit.call_args.args[0].destination,
            OutboundDestination(("+15555550100",), "chat-invented-1", "message-invented-1"))

    def test_ready_confirmation_does_not_wait_for_preparation_notification_to_return(self):
        coordinator, client = self.coordinator()
        ready = threading.Event()
        release_callback = threading.Event()
        def notified():
            ready.set()
            release_callback.wait(2)
        coordinator.prepare_media(recipient_ids=("+15555550100",), paths=(self.photo,), on_complete=notified)
        try:
            self.assertTrue(ready.wait(2))
            pending = coordinator.pending_confirmation()
            finished = threading.Event()
            self.assertTrue(coordinator.confirm(pending.confirmation_id, finished.set))
            self.assertTrue(finished.wait(2))
            client.submit.assert_called_once()
        finally:
            release_callback.set()

    def test_cancel_preserves_selected_files_and_performs_no_upload(self):
        coordinator, client = self.coordinator()
        confirmation = self.prepare(coordinator, paths=(self.photo,))
        coordinator.cancel(confirmation.confirmation_id)
        self.assertIsNone(coordinator.pending_confirmation())
        self.assertTrue(self.photo.is_file())
        client.submit.assert_not_called()

    def test_closing_during_preparation_cancels_a_confirmation_not_yet_read_by_view(self):
        coordinator, client = self.coordinator()
        self.prepare(coordinator, paths=(self.photo,))
        coordinator.cancel_preparation()
        self.assertIsNone(coordinator.pending_confirmation())
        self.assertEqual(coordinator.status().state, "idle")
        coordinator.prepare_text(recipient_ids=("+15555550100",), text="Invented new draft")
        client.submit.assert_not_called()

    def test_symlink_directory_empty_and_unsupported_files_fail_before_network(self):
        link = self.root / "linked.png"
        link.symlink_to(self.photo)
        empty = self.root / "empty.png"
        empty.touch()
        directory = self.root / "folder.mp4"
        directory.mkdir()
        unsupported = self.root / "document.txt"
        unsupported.write_text("invented")
        fifo = self.root / "pipe.png"
        os.mkfifo(fifo)
        for path in (link, empty, directory, unsupported, fifo):
            with self.subTest(path=path.name):
                coordinator, client = self.coordinator()
                self.assertIsNone(self.prepare(coordinator, paths=(path,)))
                self.assertEqual(coordinator.status().state, "failed")
                client.submit.assert_not_called()

    def test_total_size_bound_rejects_before_hashing_large_video(self):
        with self.video.open("wb") as stream:
            stream.truncate(512 * 1024 * 1024 + 1)
        prepared = PreparedAttachments()
        self.addCleanup(prepared.close)
        with self.assertRaisesRegex(OutboundMediaError, "outbound_media_too_large"):
            prepared.prepare((self.video,), None, threading.Event())

    def test_lost_media_response_is_resolved_by_status_without_resubmission(self):
        coordinator, client = self.coordinator()
        confirmation = self.prepare(coordinator, paths=(self.photo,))
        client.submit.side_effect = OutboundClientError("phone_unreachable", uncertain=True)
        client.status.side_effect = [record("executing"), record("sent")]
        done = threading.Event()
        coordinator.confirm(confirmation.confirmation_id, done.set)
        self.assertTrue(done.wait(4))
        self.assertEqual(coordinator.status().state, "sent")
        self.assertEqual(client.submit.call_count, 1)
        self.assertEqual(client.status.call_count, 2)

    def test_terminal_phone_uncertainty_stops_status_resolution_without_retry(self):
        coordinator, client = self.coordinator()
        confirmation = self.prepare(coordinator, paths=(self.photo,))
        client.submit.side_effect = OutboundClientError("phone_unreachable", uncertain=True)
        client.status.return_value = record("uncertain", "apple_media_evidence_empty")
        done = threading.Event()
        coordinator.confirm(confirmation.confirmation_id, done.set)
        self.assertTrue(done.wait(4))
        self.assertEqual(coordinator.status().state, "uncertain")
        self.assertEqual(client.submit.call_count, 1)
        self.assertEqual(client.status.call_count, 1)

    @unittest.skipUnless(shutil.which("ffmpeg"), "project ffmpeg encoder required")
    def test_recorded_wave_converts_to_private_opus_caf_and_cleans_only_generated_file(self):
        source = self.root / "Voice message.wav"
        with wave.open(str(source), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(24000)
            stream.writeframes(b"\x00\x00" * 2400)
        prepared = PreparedAttachments()
        self.addCleanup(prepared.close)
        prepared.prepare((), source, threading.Event())
        self.assertEqual(prepared.media[0].media_category, "audio")
        target = next(iter(prepared.sources.values()))
        data = target.read_bytes()
        self.assertEqual((data[:4], data[28:32]), (b"caff", b"opus"))
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        prepared.close()
        self.assertFalse(target.exists())
        self.assertTrue(source.exists())

    def test_cancelled_preparation_releases_worker_and_never_opens_confirmation(self):
        coordinator, client = self.coordinator()
        started = threading.Event()
        def wait_cancel(prepared, paths, voice, cancelled):
            started.set()
            self.assertTrue(cancelled.wait(2))
            raise OutboundMediaError("outbound_prepare_cancelled")
        with patch.object(PreparedAttachments, "prepare", wait_cancel):
            coordinator.prepare_media(recipient_ids=("+15555550100",), paths=(self.photo,))
            self.assertTrue(started.wait(2))
            coordinator.close()
        self.assertFalse(coordinator._thread.is_alive())
        client.submit.assert_not_called()

    def test_audio_reference_uses_shared_canonical_wire_vector_and_matching_mime(self):
        media = OutboundMediaReference("voice-1", "Voice.caf", "audio", "audio/x-caf", 3,
            hashlib.sha256(b"abc").hexdigest())
        command = OutboundMediaCommand("voice-command", "2026-09-12T12:34:56+00:00",
            OutboundDestination(("+15555550100",)), (media,))
        expected = b'{"command":{"command_id":"voice-command","created_at_utc":"2026-09-12T12:34:56+00:00","destination":{"chat_id":null,"recipient_ids":["+15555550100"],"reply_to_message_id":null},"kind":"media","media":[{"blob_id":"voice-1","expected_bytes":3,"media_category":"audio","mime_type":"audio/x-caf","sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","transfer_name":"Voice.caf"}],"schema_version":1,"text":null},"protocol_version":1,"request_id":"request-1"}'
        self.assertEqual(encode_submit_request(request_id="request-1", command=command), expected)
        with self.assertRaises(OutboundProtocolError):
            replace(media, mime_type="image/png")


class AttachmentViewTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.photo = Path(self.directory.name) / "invented.png"
        self.photo.write_bytes(b"invented photo bytes")
        self.prepare = Mock(return_value=True)
        self.recorder = Mock(state="recording", duration_ms=0, path=Path(self.directory.name) / "voice.wav")
        self.view = QtIMessageRelayView(Mock(), status_provider=lambda: Mock(
            last_reconciliation=None, service_state="available"),
            reconcile_recent=Mock(), reconcile_month=Mock(), on_close=Mock(),
            prepare_outbound_text=Mock(), prepare_outbound_media=self.prepare,
            confirm_outbound=Mock(), cancel_outbound=Mock(),
            outbound_status_provider=lambda: Mock(state="idle", error_code=None),
            voice_recorder_factory=lambda callback: self.recorder)
        self.addCleanup(self.view.close)
        self.view.handle_action("relay_new_message", "")

    def test_phone_import_failure_stages_are_visible_without_sending_again(self):
        messages = set()
        for code in ("apple_media_transfer_unavailable", "apple_media_type_unavailable",
                     "apple_media_import_missing", "apple_media_import_outside_store",
                     "apple_media_import_unreadable", "apple_media_import_changed",
                     "apple_media_registration_failed"):
            with self.subTest(code=code):
                self.view.outbound_status_provider = lambda: record("failed", code)
                payload = self.view.payload()
                self.assertEqual(payload["outboundState"], "failed")
                self.assertIn("Nothing was sent.", payload["outboundMessage"])
                messages.add(payload["outboundMessage"])
                self.view.confirm_outbound.assert_not_called()
        self.assertEqual(len(messages), 7)

    def test_upload_failures_are_distinct_from_phone_offline_and_do_not_resend(self):
        for code, description in (
            ("outbound_media_upload_timeout", "timed out"),
            ("outbound_media_upload_interrupted", "interrupted"),
            ("outbound_media_tls_failed", "verify the phone"),
        ):
            with self.subTest(code=code):
                self.view.outbound_status_provider = lambda: record("failed", code)
                message = self.view.payload()["outboundMessage"]
                self.assertIn(description, message)
                self.assertIn("Nothing was sent.", message)
                self.view.confirm_outbound.assert_not_called()

    def test_file_selection_and_preview_do_not_prepare_or_send(self):
        self.view.handle_action("relay_choose_attachments", json.dumps([self.photo.as_uri()]))
        self.assertEqual(self.view.payload()["draftAttachments"][0]["media_category"], "photo")
        self.view.handle_action("relay_preview_outbound", "0")
        self.assertEqual(self.view.payload()["selectedAttachment"]["mediaCategory"], "photo")
        self.prepare.assert_not_called()

        self.view.confirm_outbound.assert_not_called()

    def test_network_urls_and_unknown_files_are_rejected(self):
        for value in (["https://example.invalid/invented.png"], [(self.photo.parent / "private.db").as_uri()]):
            self.view.handle_action("relay_choose_attachments", json.dumps(value))
            self.assertFalse(self.view.payload()["draftAttachments"])
            self.assertTrue(self.view.payload()["error"])

    def test_adapter_without_qt_application_does_not_construct_dispatch_qobject(self):
        with patch("bmo.qt.views.imessage_relay.QCoreApplication.instance", return_value=None), \
             patch("bmo.qt.views.imessage_relay._RelayRefresh") as dispatcher:
            view = QtIMessageRelayView(Mock(), status_provider=Mock(),
                reconcile_recent=Mock(), reconcile_month=Mock(), on_close=Mock())
            self.addCleanup(view.close)
            self.assertIsNone(view._refresh_relay)
            dispatcher.assert_not_called()

    def test_record_stop_preview_review_and_close_use_only_recorder_owned_path(self):
        self.view.handle_action("relay_record_voice", "")
        self.recorder.start.assert_called_once_with()
        self.view.handle_action("relay_stop_voice", "")
        self.recorder.stop.assert_called_once_with()
        self.recorder.state = "ready"
        self.recorder.duration_ms = 1200
        self.assertEqual(self.view.payload()["draftAttachments"][0]["media_category"], "audio")
        self.view.handle_action("relay_review_text", json.dumps({"recipient": "+15555550100", "text": ""}))
        self.assertEqual(self.prepare.call_args.kwargs["voice_path"], self.recorder.path)
        self.assertEqual(self.prepare.call_args.kwargs["paths"], ())
        self.assertIsNone(self.prepare.call_args.kwargs["text"])
        self.view.close()
        self.recorder.close.assert_called_once_with()
        self.view.confirm_outbound.assert_not_called()

    def test_discard_and_view_close_stop_recorder_without_sending(self):
        self.view.handle_action("relay_record_voice", "")
        self.view.handle_action("relay_clear_attachments", "")
        self.recorder.close.assert_called_once_with()
        self.assertEqual(self.view.payload()["voiceState"], "idle")
        self.prepare.assert_not_called()

    def test_unavailable_microphone_disables_only_voice_and_opens_no_capture(self):
        self.view._voice_recorder_factory = None
        self.assertFalse(self.view.payload()["voiceAvailable"])
        self.assertTrue(self.view.payload()["attachmentsAvailable"])
        self.assertIn("unavailable", self.view.payload()["voiceMessage"])
        with patch("bmo.features.imessage_relay.outbound.voice.VoiceRecorder") as recorder:
            self.view.handle_action("relay_record_voice", "")
            recorder.assert_not_called()
        self.assertEqual(self.view.payload()["voiceState"], "idle")
        self.prepare.assert_not_called()

    def test_runtime_microphone_is_passed_to_capture_and_start_failure_releases_it(self):
        self.view._voice_recorder_factory = None
        self.view._microphone = Mock()
        self.assertTrue(self.view.payload()["voiceAvailable"])
        with patch("bmo.features.imessage_relay.outbound.voice.VoiceRecorder", return_value=self.recorder) as recorder:
            self.recorder.start.side_effect = RuntimeError("invented start failure")
            self.view.handle_action("relay_record_voice", "")
            self.assertIs(recorder.call_args.kwargs["microphone"], self.view._microphone)
        self.recorder.close.assert_called_once_with()
        self.assertEqual(self.view.payload()["voiceState"], "idle")
        self.view.confirm_outbound.assert_not_called()

    def test_starting_capture_can_be_stopped_but_cannot_prepare_a_send(self):
        self.view.handle_action("relay_record_voice", "")
        self.recorder.state = "starting"
        self.assertIn("Preparing", self.view.payload()["voiceMessage"])
        self.view.handle_action("relay_review_text", json.dumps({"recipient": "+15555550100", "text": ""}))
        self.prepare.assert_not_called()
        self.view.handle_action("relay_stop_voice", "")
        self.recorder.stop.assert_called_once_with()

    def test_production_recorder_uses_runtime_device_then_returns_it_after_stop(self):
        from bmo.audio_input import MicrophoneCoordinator
        microphone = MicrophoneCoordinator(7, 44100)
        self.addCleanup(microphone.close)
        self.view._voice_recorder_factory = None
        self.view._microphone = microphone.scoped()
        waiting = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        reads = 0
        def read(frames):
            nonlocal reads
            reads += 1
            if reads > 1:
                waiting.set()
                if not release.wait(2):
                    raise RuntimeError("invented stalled stream")
            return b"\x01\x00" * frames, False
        raw = Mock(read=read)
        backend = Mock(__enter__=Mock(return_value=raw), __exit__=Mock(return_value=False))
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", return_value=backend) as input_stream:
            with microphone.runtime_input() as listening:
                self.assertTrue(listening)
                self.view.handle_action("relay_record_voice", "")
                self.assertTrue(microphone.capture_requested.wait(1))
                input_stream.assert_not_called()
            self.assertTrue(waiting.wait(2))
            self.view.handle_action("relay_stop_voice", "")
            release.set()
            recorder = self.view._voice_recorder
            recorder._thread.join(2)
            self.assertFalse(recorder._thread.is_alive())
            self.assertEqual(recorder.state, "ready")
            self.assertEqual(recorder.duration_ms, 50)
            self.assertEqual(input_stream.call_args.kwargs["device"], 7)
            backend.__exit__.assert_called_once()
            self.assertFalse(microphone.capture_requested.is_set())
            with microphone.runtime_input() as resumed:
                self.assertTrue(resumed)
            self.assertEqual(self.view.payload()["draftAttachments"][0]["media_category"], "audio")
            path = recorder.path
            self.view.handle_action("relay_clear_attachments", "")
            self.assertFalse(path.parent.exists())
        self.prepare.assert_not_called()
        self.view.confirm_outbound.assert_not_called()


class VoiceRecorderLifecycleTests(unittest.TestCase):
    def recorder(self, *, blocks=2, sample=b"\x01\x00", error=None):
        from bmo.features.imessage_relay.outbound.voice import VoiceRecorder
        stream = Mock(sample_rate=8000)
        calls = 0
        released = threading.Event()
        @contextmanager
        def capture(cancelled):
            def read():
                nonlocal calls
                calls += 1
                if error is not None:
                    raise error
                if blocks is not None and calls >= blocks:
                    cancelled.set()
                return sample * 400
            stream.read.side_effect = read
            try:
                yield stream
            finally:
                released.set()
        microphone = Mock(capture=Mock(side_effect=capture))
        changed = Mock()
        recorder = VoiceRecorder(changed, microphone=microphone)
        self.addCleanup(recorder.close)
        return recorder, microphone, released, changed

    def finish(self, recorder):
        recorder.start()
        recorder._thread.join(timeout=2)
        self.assertFalse(recorder._thread.is_alive())

    def test_capture_is_explicit_and_releases_device_and_private_file(self):
        recorder, microphone, released, changed = self.recorder()
        microphone.capture.assert_not_called()
        self.finish(recorder)
        self.assertTrue(released.is_set())
        self.assertEqual(recorder.state, "ready")
        self.assertEqual(recorder.duration_ms, 100)
        self.assertEqual(recorder.path.stat().st_mode & 0o777, 0o600)
        with wave.open(str(recorder.path), "rb") as recording:
            self.assertEqual((recording.getnchannels(), recording.getsampwidth(), recording.getframerate()), (1, 2, 8000))
            self.assertEqual(recording.getnframes(), 800)
        path = recorder.path
        recorder.close()
        recorder.close()
        self.assertFalse(path.exists())
        self.assertFalse(path.parent.exists())
        self.assertGreaterEqual(changed.call_count, 2)

    def test_recording_stops_at_five_minutes_without_waiting_for_backend_duration_signal(self):
        recorder, microphone, released, changed = self.recorder(blocks=None)
        self.finish(recorder)
        self.assertEqual(recorder.state, "ready")
        self.assertEqual(recorder.duration_ms, 300000)
        with wave.open(str(recorder.path), "rb") as recording:
            self.assertEqual(recording.getnframes(), 8000 * 300)
        self.assertTrue(released.is_set())

    def test_input_failure_releases_capture_and_removes_partial_file(self):
        from bmo.audio_input import MicrophoneError
        for failure, code in ((MicrophoneError("microphone_input_overflow"), "outbound_voice_input_overflow"),
                              (RuntimeError("invented private backend detail"), "outbound_voice_recording_failed")):
            with self.subTest(code=code):
                recorder, microphone, released, changed = self.recorder(error=failure)
                self.finish(recorder)
                self.assertEqual((recorder.state, recorder.error_code), ("error", code))
                self.assertTrue(released.is_set())
                self.assertFalse(recorder.path.exists())

    def test_silent_or_empty_capture_is_not_available_for_review(self):
        for sample, code in ((b"\x00\x00", "outbound_voice_silent"), (b"", "outbound_voice_recording_failed")):
            with self.subTest(code=code):
                recorder, microphone, released, changed = self.recorder(sample=sample)
                self.finish(recorder)
                self.assertEqual((recorder.state, recorder.error_code), ("error", code))
                self.assertFalse(recorder.path.exists())
                self.assertTrue(released.is_set())

    def test_close_during_delayed_read_cancels_callbacks_and_worker_cleans_file(self):
        from bmo.features.imessage_relay.outbound.voice import VoiceRecorder
        entered = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        changed = Mock()
        @contextmanager
        def capture(cancelled):
            def read():
                entered.set()
                if not release.wait(2):
                    raise RuntimeError("invented input stalled")
                return b"\x01\x00" * 400
            try:
                yield Mock(sample_rate=8000, read=read)
            finally:
                finished.set()
        recorder = VoiceRecorder(changed, microphone=Mock(capture=capture))
        self.addCleanup(recorder.close)
        self.addCleanup(release.set)
        recorder.start()
        self.assertTrue(entered.wait(2))
        path = recorder.path
        recorder.close()
        callbacks = changed.call_count
        release.set()
        recorder._thread.join(timeout=2)
        self.assertFalse(recorder._thread.is_alive())
        self.assertTrue(finished.is_set())
        self.assertFalse(path.parent.exists())
        self.assertEqual(changed.call_count, callbacks)

    def test_qml_attachment_controls_fit_and_route_only_explicit_actions(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, "-B", str(root / "tests/imessage_attachment_qml_probe.py")],
            cwd=root, env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1"),
            text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
