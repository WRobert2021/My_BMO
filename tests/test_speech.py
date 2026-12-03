"""Regression tests for wake-word audio streaming."""

from __future__ import annotations

import threading
import json
import unittest
from unittest.mock import patch

import numpy as np

from bmo.speech import WakeWordDetector, extract_json_from_text


class _TriggeringModel:
    def __init__(self) -> None:
        self.prediction_buffer = {"wakeword": [0.0]}
        self.predict_calls: list[np.ndarray] = []
        self.reset_calls = 0

    def predict(self, audio: np.ndarray) -> None:
        self.predict_calls.append(audio.copy())
        self.prediction_buffer["wakeword"] = [1.0]

    def reset(self) -> None:
        self.reset_calls += 1


class _InputStream:
    def __init__(self, responses: list[tuple[np.ndarray, bool]]) -> None:
        self.responses = iter(responses)
        self.read_calls = 0

    def __enter__(self) -> _InputStream:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, frames: int) -> tuple[np.ndarray, bool]:
        del frames
        self.read_calls += 1
        return next(self.responses)


class WakeWordStreamingTests(unittest.TestCase):
    @staticmethod
    def _detector(model: _TriggeringModel) -> WakeWordDetector:
        detector = WakeWordDetector.__new__(WakeWordDetector)
        detector.threshold = 0.5
        detector.model = model
        return detector

    def _listen(
        self,
        detector: WakeWordDetector,
        stream: _InputStream,
        *,
        input_rate: int,
        input_chunk_size: int,
        use_resampling: bool,
    ) -> None:
        with (
            patch("bmo.speech.sd.InputStream", return_value=stream),
            patch("bmo.speech.select.select", return_value=([], [], [])),
        ):
            detector._listen_loop(
                {
                    "samplerate": input_rate,
                    "channels": 1,
                    "dtype": "int16",
                    "blocksize": input_chunk_size,
                    "device": None,
                },
                input_chunk_size,
                detector.CHUNK_SIZE,
                use_resampling,
                threading.Event(),
            )

    def test_safe_mode_accumulates_real_time_before_resampling(self) -> None:
        model = _TriggeringModel()
        detector = self._detector(model)
        stream = _InputStream(
            [
                (np.full(1024, index + 1, dtype=np.int16), False)
                for index in range(4)
            ]
        )

        self._listen(
            detector,
            stream,
            input_rate=44100,
            input_chunk_size=1024,
            use_resampling=True,
        )

        self.assertEqual(stream.read_calls, 4)
        self.assertEqual(len(model.predict_calls), 1)
        self.assertEqual(len(model.predict_calls[0]), detector.CHUNK_SIZE)

    def test_quiet_chunks_are_sent_to_streaming_model(self) -> None:
        model = _TriggeringModel()
        detector = self._detector(model)
        stream = _InputStream(
            [(np.zeros(detector.CHUNK_SIZE, dtype=np.int16), False)]
        )

        self._listen(
            detector,
            stream,
            input_rate=detector.SAMPLE_RATE,
            input_chunk_size=detector.CHUNK_SIZE,
            use_resampling=False,
        )

        self.assertEqual(len(model.predict_calls), 1)
        np.testing.assert_array_equal(
            model.predict_calls[0],
            np.zeros(detector.CHUNK_SIZE, dtype=np.int16),
        )

    def test_alternate_event_interrupts_active_wake_word_listening(self) -> None:
        model = _TriggeringModel()
        detector = self._detector(model)
        stream = _InputStream([])
        alternate_event = threading.Event()
        alternate_event.set()

        with (
            patch("bmo.speech.sd.InputStream", return_value=stream),
            self.assertRaisesRegex(StopIteration, "ALTERNATE"),
        ):
            detector._listen_loop(
                {
                    "samplerate": detector.SAMPLE_RATE,
                    "channels": 1,
                    "dtype": "int16",
                    "blocksize": detector.CHUNK_SIZE,
                    "device": None,
                },
                detector.CHUNK_SIZE,
                detector.CHUNK_SIZE,
                False,
                threading.Event(),
                alternate_event=alternate_event,
            )

        self.assertEqual(stream.read_calls, 0)

    def test_one_overflow_resets_state_and_keeps_listening(self) -> None:
        model = _TriggeringModel()
        detector = self._detector(model)
        stream = _InputStream(
            [
                (np.ones(detector.CHUNK_SIZE, dtype=np.int16), True),
                (np.ones(detector.CHUNK_SIZE, dtype=np.int16), False),
            ]
        )

        self._listen(
            detector,
            stream,
            input_rate=detector.SAMPLE_RATE,
            input_chunk_size=detector.CHUNK_SIZE,
            use_resampling=False,
        )

        self.assertEqual(stream.read_calls, 2)
        self.assertEqual(len(model.predict_calls), 1)
        self.assertEqual(model.reset_calls, 2)

    def test_overflow_caused_by_model_reset_can_drain_and_recover(self) -> None:
        model = _TriggeringModel()
        detector = self._detector(model)

        class ResetBacklogStream(_InputStream):
            """Simulate input accumulating during an expensive model reset."""

            def __init__(self) -> None:
                super().__init__([])
                self.observed_resets = 0

            def read(self, frames: int) -> tuple[np.ndarray, bool]:
                self.read_calls += 1
                if self.read_calls > 5:
                    raise AssertionError("model resets prevent audio recovery")
                overflow = self.read_calls == 1 or model.reset_calls != self.observed_resets
                self.observed_resets = model.reset_calls
                return np.full(frames, self.read_calls, dtype=np.int16), overflow

        stream = ResetBacklogStream()
        with patch("builtins.print") as printed:
            self._listen(detector, stream, input_rate=detector.SAMPLE_RATE,
                         input_chunk_size=detector.CHUNK_SIZE, use_resampling=False)

        self.assertEqual(stream.read_calls, 3)
        self.assertEqual(model.reset_calls, 2)  # One discontinuity, then the trigger.
        self.assertEqual(len(model.predict_calls), 1)
        np.testing.assert_array_equal(model.predict_calls[0],
                                      np.full(detector.CHUNK_SIZE, 3, dtype=np.int16))
        warnings = [call for call in printed.call_args_list if "Input overflow" in str(call)]
        self.assertEqual(len(warnings), 1)

    def test_separate_overflow_bursts_each_reset_once_without_splicing_audio(self) -> None:
        class SecondPredictionTriggers(_TriggeringModel):
            def predict(self, audio: np.ndarray) -> None:
                super().predict(audio)
                self.prediction_buffer["wakeword"] = [float(len(self.predict_calls) == 2)]

        model = SecondPredictionTriggers()
        detector = self._detector(model)
        half = detector.CHUNK_SIZE // 2
        stream = _InputStream([
            (np.full(half, 1, dtype=np.int16), False),
            (np.full(half, 2, dtype=np.int16), True),
            (np.full(half, 3, dtype=np.int16), True),
            (np.full(half, 4, dtype=np.int16), False),
            (np.full(half, 5, dtype=np.int16), False),
            (np.full(half, 6, dtype=np.int16), True),
            (np.full(half, 7, dtype=np.int16), True),
            (np.full(half, 8, dtype=np.int16), False),
            (np.full(half, 9, dtype=np.int16), False),
        ])
        with patch("builtins.print") as printed:
            self._listen(detector, stream, input_rate=detector.SAMPLE_RATE,
                         input_chunk_size=half, use_resampling=False)

        self.assertEqual(model.reset_calls, 3)  # Two discontinuities, then the trigger.
        self.assertEqual(len(model.predict_calls), 2)
        for audio, values in zip(model.predict_calls, ((4, 5), (8, 9))):
            np.testing.assert_array_equal(audio, np.repeat(values, half).astype(np.int16))
        warnings = [call for call in printed.call_args_list if "Input overflow" in str(call)]
        self.assertEqual(len(warnings), 2)

    def test_menu_can_interrupt_overflow_recovery_before_another_audio_read(self) -> None:
        alternate_event = threading.Event()

        class MenuDuringReset(_TriggeringModel):
            def reset(self) -> None:
                super().reset()
                alternate_event.set()

        model = MenuDuringReset()
        detector = self._detector(model)
        stream = _InputStream([(np.ones(detector.CHUNK_SIZE, dtype=np.int16), True)])
        with (
            patch("bmo.speech.sd.InputStream", return_value=stream),
            patch("bmo.speech.select.select", return_value=([], [], [])),
            self.assertRaisesRegex(StopIteration, "ALTERNATE"),
        ):
            detector._listen_loop(
                {"samplerate": detector.SAMPLE_RATE, "channels": 1, "dtype": "int16",
                 "blocksize": detector.CHUNK_SIZE, "device": None},
                detector.CHUNK_SIZE, detector.CHUNK_SIZE, False, threading.Event(),
                alternate_event=alternate_event,
            )
        self.assertEqual(stream.read_calls, 1)
        self.assertEqual(model.predict_calls, [])

    def test_wake_input_diagnostic_is_bounded_and_reports_full_model_chunks(self) -> None:
        shutdown = threading.Event()
        class ListeningModel(_TriggeringModel):
            def predict(self, audio):
                super().predict(audio)
                self.prediction_buffer["wakeword"] = [0.025]
                if len(self.predict_calls) >= 30:
                    shutdown.set()
        model = ListeningModel()
        detector = self._detector(model)
        # 44.1 kHz fallback reads must still accumulate 80 ms of real input,
        # then deliver exactly 1280 samples at the 16 kHz model rate.
        stream = _InputStream([(np.full(1024, -32768, dtype=np.int16), False)] * 110)
        with patch("bmo.speech.sd.InputStream", return_value=stream), \
             patch("bmo.speech.select.select", return_value=([], [], [])), \
             patch("builtins.print") as printed:
            detector._listen_loop({"samplerate": 44100, "channels": 1,
                "dtype": "int16", "blocksize": 1024, "device": None},
                1024, detector.CHUNK_SIZE, True, threading.Event(), shutdown)
        reports = [call.args[0] for call in printed.call_args_list
                   if str(call.args[0]).startswith("[AUDIO] Wake input: ")]
        self.assertEqual(len(reports), 1)
        report = json.loads(reports[0].split(": ", 1)[1])
        self.assertEqual(set(report), {"input_rate", "model_rate", "model_chunk_frames",
            "model_chunks", "peak_pcm16", "max_score", "max_inference_ms"})
        self.assertEqual((report["input_rate"], report["model_rate"], report["model_chunk_frames"]),
                         (44100, 16000, 1280))
        self.assertEqual(report["model_chunks"], 25)
        self.assertEqual(report["peak_pcm16"], 32768)
        self.assertEqual(report["max_score"], 0.025)
        self.assertTrue(all(len(block) == 1280 for block in model.predict_calls))

    def test_wake_capture_buffer_absorbs_a_scheduler_pause_without_a_gap(self):
        clock = [0.0]
        class BufferedDevice:
            def __init__(self, **settings):
                self.rate = settings["samplerate"]
                requested = settings.get("latency")
                self.latency = (float(requested) if isinstance(requested, (int, float))
                                else max(0.0348, settings["blocksize"] / self.rate))
                self.capacity = round(self.latency * self.rate)
                self.consumed = self.read_calls = 0
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, frames):
                self.read_calls += 1
                produced = round(clock[0] * self.rate)
                overflow = produced - self.consumed > self.capacity
                if overflow:
                    self.consumed = produced - self.capacity
                self.consumed += frames
                clock[0] = max(clock[0], self.consumed / self.rate)
                return np.ones(frames, dtype=np.int16), overflow
        class SecondPredictionTriggers(_TriggeringModel):
            def predict(self, audio):
                super().predict(audio)
                self.prediction_buffer["wakeword"] = [float(len(self.predict_calls) >= 2)]
                if len(self.predict_calls) == 1:
                    clock[0] += 0.12
        model = SecondPredictionTriggers()
        detector = self._detector(model)
        detector.input_device, detector.preferred_rate = 7, 44100
        streams = []
        def open_stream(**settings):
            stream = BufferedDevice(**settings)
            streams.append(stream)
            return stream
        with patch("bmo.speech.choose_input_samplerate", return_value=44100), \
             patch("bmo.speech.sd.InputStream", side_effect=open_stream), \
             patch("bmo.speech.select.select", return_value=([], [], [])), \
             patch("builtins.print") as printed:
            self.assertEqual(detector.wait_for_trigger(threading.Event()), "WAKE")
        self.assertEqual(len(streams), 1)
        self.assertEqual(streams[0].read_calls, 2)
        self.assertTrue(all(len(block) == 1280 for block in model.predict_calls))
        self.assertFalse(any("Input overflow" in str(call) for call in printed.call_args_list))

    def test_loose_read_fallback_keeps_explicit_buffering_and_full_model_window(self):
        model = _TriggeringModel()
        detector = self._detector(model)
        detector.input_device, detector.preferred_rate = 7, 44100
        stream = _InputStream([(np.ones(1024, dtype=np.int16), False)] * 4)
        with patch("bmo.speech.choose_input_samplerate", return_value=44100), \
             patch("bmo.speech.sd.InputStream", side_effect=[RuntimeError("invented initial read failure"), stream]) as opener, \
             patch("bmo.speech.select.select", return_value=([], [], [])):
            self.assertEqual(detector.wait_for_trigger(threading.Event()), "WAKE")
        self.assertEqual(opener.call_count, 2)
        self.assertEqual([call.kwargs["latency"] for call in opener.call_args_list], [0.25, 0.25])
        self.assertEqual([call.kwargs["blocksize"] for call in opener.call_args_list], [0, 1024])
        self.assertEqual(stream.read_calls, 4)
        self.assertEqual(len(model.predict_calls), 1)
        self.assertEqual(len(model.predict_calls[0]), 1280)


class JsonExtractionTests(unittest.TestCase):
    def test_extracts_first_complete_object_from_model_wrapping(self) -> None:
        self.assertEqual(
            extract_json_from_text(
                'Result: {"action":"get_time"}\nExtra: {"action":"chat"}'
            ),
            {"action": "get_time"},
        )

    def test_rejects_duplicate_fields(self) -> None:
        self.assertIsNone(
            extract_json_from_text('{"action":"chat","action":"get_time"}')
        )


if __name__ == "__main__":
    unittest.main()
