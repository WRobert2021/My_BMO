"""Invented PCM for adaptive/PTT capture and transition to transcription."""

from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import wave
import json

import numpy as np

from bmo.audio import AudioRecorder


class AudioRecorderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "invented.wav"
        self.recorder = AudioRecorder(7, 44100)
        self.clock = 0.0
        self.frames = []
        self.calls = 0
        self.after_read = lambda: None

    def backend(self, *, speech_blocks=4, overflow_at=None, read_seconds=0.05):
        stream = Mock(latency=0.25)
        def read(frames):
            self.calls += 1
            self.clock += read_seconds
            level = 1000 if speech_blocks is None or self.calls <= speech_blocks else 0
            data = np.full(frames, level, dtype=np.int16).tobytes()
            self.frames.append(data)
            self.after_read()
            return data, self.calls == overflow_at
        stream.read.side_effect = read
        context = Mock(__enter__=Mock(return_value=stream), __exit__=Mock(return_value=False))
        return stream, context

    def capture(self, backend, method="record_adaptive", *args, **kwargs):
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", return_value=backend) as raw, \
             patch("bmo.audio.sd.InputStream", side_effect=AssertionError("callback capture must not be used")), \
             patch("bmo.audio.sd.stop") as stop, \
             patch("bmo.audio.time.sleep") as sleep, \
             patch("bmo.audio.time.monotonic", side_effect=lambda: self.clock), \
             patch("builtins.print") as printed:
            result = getattr(self.recorder, method)(*args, filename=str(self.path), **kwargs)
        return result, raw, stop, sleep, printed

    def summary(self, printed):
        lines = [call.args[0] for call in printed.call_args_list
                 if str(call.args[0]).startswith("[AUDIO] Capture complete: ")]
        self.assertEqual(len(lines), 1)
        return json.loads(lines[0].split(": ", 1)[1])

    def test_speech_then_silence_returns_exact_pcm_for_transcription(self):
        stream, backend = self.backend()
        result, raw, stop, sleep, printed = self.capture(backend)
        self.assertEqual(result, str(self.path))
        self.assertEqual(self.calls, 34)  # 200 ms speech and 1.5 s silence.
        with wave.open(str(self.path), "rb") as recording:
            self.assertEqual((recording.getnchannels(), recording.getsampwidth(), recording.getframerate()), (1, 2, 44100))
            self.assertEqual(recording.readframes(recording.getnframes()), b"".join(self.frames))
        raw.assert_called_once_with(device=7, samplerate=44100, channels=1,
                                    dtype="int16", blocksize=0, latency=0.25)
        stop.assert_not_called()
        sleep.assert_not_called()
        backend.__exit__.assert_called_once()
        summary = self.summary(printed)
        self.assertEqual((summary["reason"], summary["captured_ms"]), ("silence", 1700))

    def test_short_request_is_not_ignored_by_a_warmup_gate(self):
        stream, backend = self.backend(speech_blocks=1)
        result, *_unused, printed = self.capture(backend)
        self.assertEqual(result, str(self.path))
        self.assertEqual(self.calls, 31)
        self.assertTrue(self.summary(printed)["speech_detected"])

    def test_quiet_input_ends_without_invoking_transcription(self):
        stream, backend = self.backend(speech_blocks=0)
        result, *_unused, printed = self.capture(backend)
        self.assertIsNone(result)
        self.assertEqual(self.calls, 30)
        self.assertEqual(self.summary(printed)["reason"], "no_speech")
        backend.__exit__.assert_called_once()

    def test_mode_initial_silence_timeout_remains_supported(self):
        stream, backend = self.backend(speech_blocks=0)
        result, *_unused, printed = self.capture(backend, initial_silence_timeout=3.0)
        self.assertIsNone(result)
        self.assertEqual(self.calls, 60)

    def test_continuous_sound_is_bounded_by_captured_sample_count(self):
        stream, backend = self.backend(speech_blocks=None)
        result, *_unused, printed = self.capture(backend)
        self.assertEqual(result, str(self.path))
        with wave.open(str(self.path), "rb") as recording:
            self.assertLessEqual(recording.getnframes(), 30 * 44100)
        self.assertEqual(self.summary(printed)["reason"], "limit")

    def test_wall_clock_limit_ends_slow_reads_instead_of_waiting_for_600_callbacks(self):
        stream, backend = self.backend(speech_blocks=None, read_seconds=1.0)
        result, *_unused, printed = self.capture(backend)
        self.assertEqual(result, str(self.path))
        self.assertLessEqual(self.calls, 30)
        self.assertEqual(self.summary(printed)["reason"], "deadline")
        backend.__exit__.assert_called_once()

    def test_gap_or_malformed_input_never_returns_partial_audio(self):
        for malformed in (False, True):
            with self.subTest(malformed=malformed):
                self.calls = 0
                self.frames = []
                self.path.unlink(missing_ok=True)
                stream, backend = self.backend(speech_blocks=None, overflow_at=2)
                if malformed:
                    stream.read.side_effect = [(b"\x01\x00" * 2205, False), (b"\x01", False)]
                result, *_unused, printed = self.capture(backend)
                self.assertIsNone(result)
                self.assertFalse(self.path.exists())
                backend.__exit__.assert_called_once()
                self.assertIn(self.summary(printed)["reason"], ("microphone_input_overflow", "microphone_input_incomplete"))

    def test_cancellation_returns_no_partial_utterance_and_closes_stream(self):
        cancelled = threading.Event()
        stream, backend = self.backend(speech_blocks=None)
        self.after_read = lambda: cancelled.set() if self.calls == 2 else None
        result, *_unused, printed = self.capture(backend, shutdown_event=cancelled)
        self.assertIsNone(result)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.summary(printed)["reason"], "microphone_cancelled")
        backend.__exit__.assert_called_once()

    def test_ptt_stops_on_release_and_uses_the_same_buffered_device(self):
        active = threading.Event()
        active.set()
        stream, backend = self.backend(speech_blocks=None)
        self.after_read = lambda: active.clear() if self.calls == 3 else None
        result, raw, stop, sleep, printed = self.capture(backend, "record_ptt", active)
        self.assertEqual(result, str(self.path))
        self.assertEqual(self.calls, 3)
        self.assertEqual(self.summary(printed)["reason"], "released")
        backend.__exit__.assert_called_once()

    def test_diagnostics_have_only_counts_levels_and_reason_without_private_paths(self):
        stream, backend = self.backend()
        result, *_unused, printed = self.capture(backend)
        summary = self.summary(printed)
        self.assertEqual(set(summary), {"owner", "reason", "sample_rate", "captured_ms",
            "elapsed_ms", "speech_detected", "peak_rms", "last_rms", "silence_ms"})
        self.assertNotIn(str(self.path), str(printed.call_args_list))

    def test_real_recorder_finalizes_then_runtime_transcribes_and_routes_once(self):
        from bmo.audio_input import CoordinatedAudioRecorder, MicrophoneCoordinator
        from bmo.modes import InputPolicy
        from bmo.runtime_loop import RuntimeTurn
        from bmo.runtime_voice import RuntimeVoiceTurnExecutor
        from bmo.state import BotStates
        microphone = MicrophoneCoordinator(7, 44100)
        self.addCleanup(microphone.close)
        stream, backend = self.backend()
        states, chat = Mock(), Mock()
        def transcribe(filename, **kwargs):
            states.assert_called_once_with(BotStates.THINKING, "Transcribing...")
            backend.__exit__.assert_called_once()
            with wave.open(filename, "rb") as recording:
                self.assertEqual(recording.getnframes(), 34 * 2205)
            return "invented request"
        transcriber = Mock(transcribe=Mock(side_effect=transcribe))
        executor = RuntimeVoiceTurnExecutor(
            recorder=CoordinatedAudioRecorder(self.recorder, microphone), transcriber=transcriber,
            recording_active_event=threading.Event(), shutdown_event=threading.Event(),
            interrupted_event=threading.Event(), start_interaction=Mock(),
            current_archive=lambda: Mock(audio_path=self.path, path=Path(self.directory.name)),
            finish_interaction=Mock(), play_acknowledgement=Mock(), mode_is_active=lambda: False,
            set_state=states, present_transcript=Mock(), chat=chat,
        )
        with patch("bmo.audio.choose_input_samplerate", return_value=44100), \
             patch("sounddevice.RawInputStream", return_value=backend), \
             patch("bmo.audio.sd.InputStream", side_effect=AssertionError("legacy callback opened")), \
             patch("bmo.audio.time.monotonic", side_effect=lambda: self.clock):
            self.assertTrue(executor.execute(RuntimeTurn.ready(InputPolicy.wake_word(), "WAKE")))
        transcriber.transcribe.assert_called_once()
        chat.assert_called_once_with("invented request")
        with microphone.runtime_input() as released:
            self.assertTrue(released)

