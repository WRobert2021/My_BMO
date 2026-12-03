"""Invented input streams: exclusive handoff, interruption, and lifetime."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from bmo.audio_input import CoordinatedAudioRecorder, MicrophoneCoordinator, MicrophoneError


class MicrophoneOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.microphone = MicrophoneCoordinator(7, 44100)
        self.addCleanup(self.microphone.close)

    def backend(self, data=None, overflow=False):
        stream = Mock()
        stream.read.return_value = (data if data is not None else b"\x01\x00" * 2205, overflow)
        context = Mock(__enter__=Mock(return_value=stream), __exit__=Mock(return_value=False))
        return stream, context

    def test_runtime_releases_before_capture_uses_the_configured_device_and_resumes(self):
        stream, backend = self.backend()
        opened = threading.Event()
        errors = []
        with patch("bmo.audio.choose_input_samplerate", return_value=44100) as rate, \
             patch("sounddevice.RawInputStream", return_value=backend) as input_stream:
            def record():
                try:
                    with self.microphone.capture(threading.Event()) as capture:
                        opened.set()
                        self.assertEqual(capture.read(), b"\x01\x00" * 2205)
                except BaseException as exc:
                    errors.append(exc)
            with self.microphone.runtime_input() as active:
                self.assertTrue(active)
                worker = threading.Thread(target=record)
                worker.start()
                self.assertTrue(self.microphone.capture_requested.wait(1))
                input_stream.assert_not_called()
                self.assertFalse(opened.is_set())
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])
            self.assertTrue(opened.is_set())
            rate.assert_called_once_with(7, 44100)
            input_stream.assert_called_once_with(device=7, samplerate=44100,
                channels=1, dtype="int16", blocksize=0, latency=0.25)
            backend.__exit__.assert_called_once()
            self.assertFalse(self.microphone.capture_requested.is_set())
            with self.microphone.runtime_input() as resumed:
                self.assertTrue(resumed)

    def test_second_capture_and_runtime_cannot_open_during_an_active_capture(self):
        stream, backend = self.backend()
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", return_value=backend) as input_stream:
            with self.microphone.capture(threading.Event()):
                with self.microphone.runtime_input() as active:
                    self.assertFalse(active)
                with self.assertRaisesRegex(MicrophoneError, "microphone_busy"):
                    with self.microphone.capture(threading.Event()):
                        self.fail("second capture opened")
                self.assertTrue(self.microphone.capture_requested.is_set())
            self.assertEqual(input_stream.call_count, 1)

    def test_input_gap_or_incomplete_block_fails_and_releases_the_device(self):
        for data, overflow, code in ((None, True, "microphone_input_overflow"),
                                     (b"\x01\x00", False, "microphone_input_incomplete")):
            with self.subTest(code=code):
                stream, backend = self.backend(data, overflow)
                with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
                     patch("sounddevice.RawInputStream", return_value=backend):
                    with self.assertRaisesRegex(MicrophoneError, code):
                        with self.microphone.capture(threading.Event()) as capture:
                            capture.read()
                backend.__exit__.assert_called_once()
                self.assertFalse(self.microphone.capture_requested.is_set())
                with self.microphone.runtime_input() as resumed:
                    self.assertTrue(resumed)

    def test_capture_buffer_absorbs_a_consumer_pause_without_losing_samples(self):
        clock = [0.0]
        class BufferedDevice:
            def __init__(self, **settings):
                self.rate = settings["samplerate"]
                requested = settings.get("latency")
                self.latency = (float(requested) if isinstance(requested, (int, float))
                                else max(0.0348, settings["blocksize"] / self.rate))
                self.capacity = round(self.latency * self.rate)
                self.consumed = 0
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, frames):
                produced = round(clock[0] * self.rate)
                overflow = produced - self.consumed > self.capacity
                if overflow:
                    self.consumed = produced - self.capacity
                self.consumed += frames
                clock[0] = max(clock[0], self.consumed / self.rate)
                return b"\x01\x00" * frames, overflow
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", side_effect=BufferedDevice):
            with self.microphone.capture(threading.Event()) as capture:
                self.assertEqual(capture.read(), b"\x01\x00" * 2205)
                # Model a scheduler/filesystem pause outside the audio backend.
                clock[0] += 0.12
                self.assertEqual(capture.read(), b"\x01\x00" * 2205)
        self.assertFalse(self.microphone.capture_requested.is_set())

    def test_cancelled_wait_does_not_open_a_device_or_leave_runtime_suspended(self):
        cancelled = threading.Event()
        cancelled.set()
        with patch("sounddevice.RawInputStream") as input_stream:
            with self.assertRaisesRegex(MicrophoneError, "microphone_cancelled"):
                with self.microphone.capture(cancelled):
                    self.fail("cancelled capture opened")
            input_stream.assert_not_called()
        self.assertFalse(self.microphone.capture_requested.is_set())
        with self.microphone.runtime_input() as resumed:
            self.assertTrue(resumed)

    def test_pending_request_can_be_cancelled_before_runtime_releases_its_stream(self):
        scope = self.microphone.scoped()
        errors = []
        def record():
            try:
                with scope.capture(threading.Event()):
                    errors.append("unexpected capture")
            except MicrophoneError as exc:
                errors.append(exc.code)
        with patch("sounddevice.RawInputStream") as input_stream:
            with self.microphone.runtime_input() as active:
                self.assertTrue(active)
                worker = threading.Thread(target=record)
                worker.start()
                self.assertTrue(self.microphone.capture_requested.wait(1))
                scope.close()
                worker.join(1)
                self.assertFalse(worker.is_alive())
                self.assertEqual(errors, ["microphone_cancelled"])
                input_stream.assert_not_called()
                self.assertFalse(self.microphone.capture_requested.is_set())

    def test_busy_runtime_has_a_bounded_capture_wait_and_recovers(self):
        with patch("bmo.audio_input.time.monotonic", side_effect=[0, 10]), \
             patch("sounddevice.RawInputStream") as input_stream:
            with self.microphone.runtime_input() as active:
                self.assertTrue(active)
                with self.assertRaisesRegex(MicrophoneError, "microphone_busy"):
                    with self.microphone.capture(threading.Event()):
                        self.fail("busy runtime was bypassed")
            input_stream.assert_not_called()
        self.assertFalse(self.microphone.capture_requested.is_set())
        with self.microphone.runtime_input() as resumed:
            self.assertTrue(resumed)

    def test_closed_menu_scope_cancels_capture_and_does_not_close_other_scopes(self):
        stream, backend = self.backend()
        first = self.microphone.scoped()
        second = self.microphone.scoped()
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", return_value=backend):
            with first.capture(threading.Event()) as capture:
                first.close()
                with self.assertRaisesRegex(MicrophoneError, "microphone_cancelled"):
                    capture.read()
                stream.read.assert_not_called()
            with second.capture(threading.Event()) as capture:
                self.assertTrue(capture.read())
        self.assertFalse(self.microphone.capture_requested.is_set())

    def test_backend_failure_cannot_latch_runtime_suspension(self):
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", side_effect=RuntimeError("invented device failure")):
            with self.assertRaisesRegex(RuntimeError, "invented device failure"):
                with self.microphone.capture(threading.Event()):
                    self.fail("broken backend opened")
        self.assertFalse(self.microphone.capture_requested.is_set())
        with self.microphone.runtime_input() as resumed:
            self.assertTrue(resumed)

    def test_runtime_recording_cancels_for_capture_and_never_returns_partial_audio(self):
        backend = Mock()
        def adaptive(**kwargs):
            self.assertFalse(kwargs["shutdown_event"].is_set())
            self.microphone.capture_requested.set()
            self.assertTrue(kwargs["shutdown_event"].is_set())
            return "invented-partial.wav"
        backend.record_adaptive.side_effect = adaptive
        recorder = CoordinatedAudioRecorder(backend, self.microphone)
        self.assertIsNone(recorder.record_adaptive(shutdown_event=threading.Event(), filename="invented.wav"))
        self.microphone.capture_requested.clear()
        backend.record_ptt.return_value = "invented-complete.wav"
        active = threading.Event()
        self.assertEqual(recorder.record_ptt(active, "invented-complete.wav", threading.Event()), "invented-complete.wav")
        self.assertIs(backend.record_ptt.call_args.args[0], active)
        self.assertEqual(backend.record_ptt.call_args.kwargs["filename"], "invented-complete.wav")

    def test_import_and_closed_provider_start_no_device_or_worker(self):
        script = '''import sys, threading
before = set(threading.enumerate())
import bmo.audio_input
assert "sounddevice" not in sys.modules
assert "numpy" not in sys.modules
assert "PySide6" not in sys.modules
assert set(threading.enumerate()) == before
'''
        result = subprocess.run([sys.executable, "-B", "-c", script],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.microphone.close()
        with self.microphone.runtime_input() as active:
            self.assertFalse(active)


class RuntimeMicrophoneIntegrationTests(unittest.TestCase):
    def test_optional_microphone_contract_validates_without_starting_capture(self):
        from bmo.features import FeatureMenuContext
        self.assertIsNone(FeatureMenuContext(master=object(), on_close=Mock()).microphone)
        provider = Mock(capture=Mock())
        context = FeatureMenuContext(master=object(), on_close=Mock(), microphone=provider)
        self.assertIs(context.microphone, provider)
        provider.capture.assert_not_called()
        with self.assertRaisesRegex(TypeError, "MicrophoneProvider"):
            FeatureMenuContext(master=object(), on_close=Mock(), microphone=object())

    def test_active_wake_stream_yields_to_capture_without_losing_menu_or_shutdown(self):
        from bmo.runtime import AssistantRuntime
        runtime = AssistantRuntime.__new__(AssistantRuntime)
        runtime.microphone = MicrophoneCoordinator(None, None)
        runtime.menu_action_event = threading.Event()
        runtime.ptt_event = threading.Event()
        runtime.shutdown_event = threading.Event()
        runtime.wake_word = Mock()
        def wait(*args, alternate_event):
            self.assertFalse(alternate_event.is_set())
            runtime.microphone.capture_requested.set()
            self.assertTrue(alternate_event.is_set())
            return "ALTERNATE"
        runtime.wake_word.wait_for_trigger.side_effect = wait
        self.assertEqual(runtime.detect_wake_word_or_ptt(), "MENU")
        self.assertFalse(runtime.ptt_event.is_set())
        runtime.microphone.capture_requested.clear()
        runtime.menu_action_event.set()
        self.assertEqual(runtime.detect_wake_word_or_ptt(), "MENU")
        self.assertEqual(runtime.wake_word.wait_for_trigger.call_count, 1)
        runtime.shutdown_event.set()
        self.assertEqual(runtime.detect_wake_word_or_ptt(), "STOP")

    def test_feature_context_receives_scoped_microphone_and_closes_it_on_menu_exit(self):
        from bmo.runtime import AssistantRuntime
        runtime = AssistantRuntime.__new__(AssistantRuntime)
        runtime.microphone = MicrophoneCoordinator(None, None)
        runtime.tool_router = Mock()
        runtime.view_host = object()
        with patch("bmo.runtime._FeatureAnnouncer") as announcer:
            runtime._open_feature_menu("invented-feature")
            context = runtime.tool_router.registry.open_menu_item.call_args.args[1]
            self.assertIsNotNone(context.microphone)
            context.on_close()
            announcer.return_value.cancel.assert_called_once()
            with self.assertRaisesRegex(MicrophoneError, "microphone_cancelled"):
                with context.microphone.capture(threading.Event()):
                    self.fail("closed menu captured audio")

    def test_continuous_mode_yields_without_spinning_and_still_handles_queued_work(self):
        from bmo.runtime import AssistantRuntime
        runtime = AssistantRuntime.__new__(AssistantRuntime)
        runtime.microphone = MicrophoneCoordinator(None, None)
        runtime.microphone.capture_requested.set()
        runtime.shutdown_event = Mock(is_set=Mock(return_value=False))
        runtime.recording_active = threading.Event()
        runtime.recording_active.set()
        runtime.ptt_event = threading.Event()
        runtime.ptt_event.set()
        runtime.exiting = False
        runtime._start_pending_menu_action = Mock(return_value=False)
        runtime.runtime_turns = Mock()
        self.assertTrue(runtime._run_voice_interaction())
        runtime.shutdown_event.wait.assert_called_once_with(0.05)
        runtime.runtime_turns.next_turn.assert_not_called()
        self.assertFalse(runtime.recording_active.is_set())
        self.assertFalse(runtime.ptt_event.is_set())
        runtime._start_pending_menu_action.return_value = True
        self.assertTrue(runtime._run_voice_interaction())
        self.assertEqual(runtime.shutdown_event.wait.call_count, 1)

    def test_failed_view_open_cancels_its_scope_before_propagating_failure(self):
        from bmo.runtime import AssistantRuntime
        runtime = AssistantRuntime.__new__(AssistantRuntime)
        runtime.microphone = MicrophoneCoordinator(None, None)
        runtime.tool_router = Mock()
        runtime.view_host = object()
        runtime.tool_router.registry.open_menu_item.side_effect = RuntimeError("invented view failure")
        with patch("bmo.runtime._FeatureAnnouncer"):
            with self.assertRaisesRegex(RuntimeError, "invented view failure"):
                runtime._open_feature_menu("invented-feature")
        context = runtime.tool_router.registry.open_menu_item.call_args.args[1]
        with self.assertRaisesRegex(MicrophoneError, "microphone_cancelled"):
            with context.microphone.capture(threading.Event()):
                self.fail("failed view retained microphone access")


class InputBufferDiagnosticTests(unittest.TestCase):
    def test_only_bounded_requested_and_negotiated_timing_metadata_is_logged(self):
        from bmo.audio_input import report_input_buffering
        with patch("builtins.print") as printed:
            report_input_buffering(Mock(latency=0.25), owner="voice", sample_rate=44100, read_frames=2205)
        printed.assert_called_once()
        payload = json.loads(printed.call_args.args[0].split(": ", 1)[1])
        self.assertEqual(payload, {"owner": "voice", "requested_latency_ms": 250.0,
            "actual_latency_ms": 250.0, "sample_rate": 44100, "read_frames": 2205})

    def test_unavailable_latency_and_broken_output_cannot_fail_capture(self):
        from bmo.audio_input import report_input_buffering
        class UnavailableLatency:
            @property
            def latency(self):
                raise RuntimeError("invented private backend detail")
        for stream in (UnavailableLatency(), Mock(latency=float("nan")), Mock(latency=-1)):
            with self.subTest(stream=type(stream).__name__), patch("builtins.print") as printed:
                report_input_buffering(stream, owner="wake", sample_rate=44100, read_frames=3528)
                payload = json.loads(printed.call_args.args[0].split(": ", 1)[1])
                self.assertIsNone(payload["actual_latency_ms"])
                self.assertNotIn("private", printed.call_args.args[0])
        with patch("builtins.print", side_effect=BrokenPipeError):
            report_input_buffering(Mock(latency=0.25), owner="wake", sample_rate=44100, read_frames=3528)
