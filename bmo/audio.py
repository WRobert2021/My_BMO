"""Audio-device selection, recording, effects, and Piper speech output."""

from __future__ import annotations

import os
import json
import random
import re
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
import scipy.signal
import sounddevice as sd

from bmo.audio_input import MicrophoneError, open_pcm_input

def resolve_input_device(config: dict[str, Any]) -> int | None:
    """Resolve a configured device index or case-insensitive name fragment."""
    requested = config.get("input_device")
    if requested in (None, "", "default"):
        return None

    try:
        devices = sd.query_devices()
    except Exception as exc:
        print(f"[AUDIO] Device query failed: {exc}", flush=True)
        return None

    if isinstance(requested, int) or (
        isinstance(requested, str) and requested.isdigit()
    ):
        index = int(requested)
        if 0 <= index < len(devices):
            return index
        print(f"[AUDIO] Input device index not found: {index}", flush=True)
        return None

    requested_lower = str(requested).lower()
    for index, device in enumerate(devices):
        print(
            f"[AUDIO DEBUG] Index {index}: {device.get('name')} "
            f"(In: {device.get('max_input_channels')})",
            flush=True,
        )
        if (
            device.get("max_input_channels", 0) > 0
            and requested_lower in device.get("name", "").lower()
        ):
            return index

    print(f"[AUDIO] Input device name not found: {requested}", flush=True)
    return None


def describe_input_device(device: int | None) -> None:
    if device is None:
        return
    try:
        info = sd.query_devices(device)
        print(f"[AUDIO] Using input device: {info.get('name', device)}", flush=True)
    except Exception:
        print(f"[AUDIO] Using input device index: {device}", flush=True)


def _query_input_device_info(device: int | None) -> Any:
    """Return one input-device record, including when the default is requested."""
    if device is None:
        return sd.query_devices(kind="input")
    return sd.query_devices(device)


def choose_input_samplerate(device: int | None, preferred: int | None = None) -> int:
    """Return the first supported mono int16 input sample rate."""
    candidates: list[int] = []
    if preferred:
        candidates.append(int(preferred))

    try:
        device_info = _query_input_device_info(device)
        print(f"[AUDIO DEBUG] Device Info: {device_info}", flush=True)
        default_rate = device_info.get("default_samplerate")
        if default_rate:
            candidates.append(int(default_rate))
    except Exception as exc:
        print(f"[AUDIO DEBUG] Query failed: {exc}", flush=True)

    candidates.extend([48000, 44100, 32000, 16000])
    seen: set[int] = set()
    for rate in candidates:
        if not rate or rate in seen:
            continue
        seen.add(rate)
        try:
            sd.check_input_settings(
                device=device,
                samplerate=rate,
                channels=1,
                dtype="int16",
            )
            return rate
        except Exception:
            continue

    return candidates[0] if candidates else 44100


class AudioRecorder:
    """Own microphone recording and WAV serialization."""

    def __init__(self, input_device: int | None, preferred_rate: int | None) -> None:
        self.input_device = input_device
        self.preferred_rate = preferred_rate

    def record_adaptive(
        self,
        filename: str = "input.wav",
        shutdown_event: threading.Event | None = None,
        initial_silence_timeout: float = 1.5,
    ) -> str | None:
        print("Recording (Adaptive)...", flush=True)
        return self._record_input(filename, shutdown_event,
                                  initial_silence_timeout=initial_silence_timeout)

    def record_ptt(
        self,
        recording_active: threading.Event,
        filename: str = "input.wav",
        shutdown_event: threading.Event | None = None,
    ) -> str | None:
        print("Recording (PTT)...", flush=True)
        return self._record_input(filename, shutdown_event, recording_active=recording_active)

    def _record_input(self, filename, shutdown_event, *, initial_silence_timeout=1.5,
                      recording_active=None) -> str | None:
        sample_rate = choose_input_samplerate(self.input_device, self.preferred_rate)
        adaptive = recording_active is None
        owner = "adaptive" if adaptive else "ptt"
        buffer: list[bytes] = []
        recorded_frames = silent_frames = 0
        speech_detected = False
        peak_rms = last_rms = 0.0
        threshold = 0.006
        silence_frames = round(sample_rate * 1.5)
        initial_frames = round(sample_rate * max(1.5, initial_silence_timeout))
        limit_frames = sample_rate * 30
        started = time.monotonic()
        reason = "input_failed"
        reported = False
        result = None
        try:
            with open_pcm_input(self.input_device, sample_rate, shutdown_event, owner=owner) as stream:
                started = time.monotonic()
                while True:
                    if shutdown_event is not None and shutdown_event.is_set():
                        raise MicrophoneError("microphone_cancelled")
                    if not adaptive and not recording_active.is_set():
                        reason = "released"
                        break
                    if adaptive and recorded_frames >= limit_frames:
                        reason = "limit"
                        break
                    if adaptive and time.monotonic() - started >= 30.0:
                        reason = "deadline"
                        break
                    data = stream.read()
                    if adaptive:
                        data = data[: (limit_frames - recorded_frames) * 2]
                    frames = len(data) // 2
                    samples = np.frombuffer(data, dtype=np.int16).astype(np.float64) / 32768.0
                    last_rms = float(np.sqrt(np.mean(samples * samples)))
                    peak_rms = max(peak_rms, last_rms)
                    buffer.append(data)
                    recorded_frames += frames
                    if last_rms >= threshold:
                        speech_detected = True
                        silent_frames = 0
                    else:
                        silent_frames += frames
                    if adaptive and not reported and recorded_frames >= sample_rate:
                        self._report_capture("Adaptive input", {
                            "sample_rate": sample_rate,
                            "captured_ms": recorded_frames * 1000 // sample_rate,
                            "peak_rms": round(peak_rms, 6), "last_rms": round(last_rms, 6),
                            "silence_threshold": threshold, "speech_detected": speech_detected,
                        })
                        reported = True
                    if adaptive and speech_detected and silent_frames >= silence_frames:
                        reason = "silence"
                        break
                    if adaptive and not speech_detected and recorded_frames >= initial_frames:
                        reason = "no_speech"
                        break
            if buffer:
                saved = self._save_pcm_buffer(buffer, filename, sample_rate)
                if speech_detected or not adaptive:
                    result = saved
        except MicrophoneError as exc:
            reason = exc.code
        except Exception:
            reason = "input_failed"
        self._report_capture("Capture complete", {
            "owner": owner, "reason": reason, "sample_rate": sample_rate,
            "captured_ms": recorded_frames * 1000 // sample_rate,
            "elapsed_ms": round((time.monotonic() - started) * 1000),
            "speech_detected": speech_detected, "peak_rms": round(peak_rms, 6),
            "last_rms": round(last_rms, 6), "silence_ms": silent_frames * 1000 // sample_rate,
        })
        return result

    @staticmethod
    def _report_capture(label, values) -> None:
        try:
            print(f"[AUDIO] {label}: " + json.dumps(values, sort_keys=True, allow_nan=False), flush=True)
        except (OSError, ValueError):
            pass

    @staticmethod
    def _save_pcm_buffer(buffer: list[bytes], filename: str, sample_rate: int) -> str:
        with wave.open(filename, "wb") as recording:
            recording.setnchannels(1)
            recording.setsampwidth(2)
            recording.setframerate(sample_rate)
            recording.writeframes(b"".join(buffer))
        return filename

    @staticmethod
    def save_audio_buffer(
        buffer: list[np.ndarray],
        filename: str,
        sample_rate: int = 16000,
    ) -> str | None:
        if not buffer:
            return None

        audio_data = np.concatenate(buffer, axis=0).flatten()
        audio_data = np.nan_to_num(audio_data, nan=0.0, posinf=0.0, neginf=0.0)
        audio_data = (audio_data * 32767).astype(np.int16)
        with wave.open(filename, "wb") as wave_file:
            wave_file.setnchannels(1)
            wave_file.setsampwidth(2)
            wave_file.setframerate(sample_rate)
            wave_file.writeframes(audio_data.tobytes())
        return filename


class SoundPlayer:
    """Play short WAV effects through sounddevice."""

    @staticmethod
    def random_sound(directory: Path) -> str | None:
        if not directory.exists():
            return None
        files = [path for path in directory.iterdir() if path.suffix.lower() == ".wav"]
        return str(random.choice(files)) if files else None

    @staticmethod
    def play(file_path: str | None) -> None:
        if not file_path or not os.path.exists(file_path):
            return
        try:
            with wave.open(file_path, "rb") as wave_file:
                file_rate = wave_file.getframerate()
                data = wave_file.readframes(wave_file.getnframes())
                audio = np.frombuffer(data, dtype=np.int16)

            try:
                device_info = sd.query_devices(kind="output")
                native_rate = int(device_info["default_samplerate"])
            except Exception:
                native_rate = 48000

            playback_rate = file_rate
            try:
                sd.check_output_settings(device=None, samplerate=file_rate)
            except Exception:
                playback_rate = native_rate
                sample_count = int(len(audio) * (native_rate / file_rate))
                audio = scipy.signal.resample(audio, sample_count).astype(np.int16)

            sd.play(audio, playback_rate)
            sd.wait()
        except Exception:
            pass

    @staticmethod
    def stop() -> None:
        """Do not globally abort PortAudio streams owned by other threads."""
        # sounddevice.stop() affects the process-wide convenience stream and can
        # crash Core Audio when another thread owns an active InputStream.
        return


def get_piper_command() -> list[str]:
    """Use the bundled Pi binary when present, otherwise the active Python env."""
    local_binary = Path("piper/piper")
    if local_binary.exists():
        return [str(local_binary)]
    return [sys.executable, "-m", "piper"]


class PiperSpeaker:
    """Stream Piper raw PCM output to the active sounddevice output."""

    PIPER_RATE = 22050

    def __init__(self, voice_model: str) -> None:
        self.voice_model = voice_model
        self.current_process: subprocess.Popen | None = None
        self.current_volume = 0

    def stop(self) -> None:
        if self.current_process and self.current_process.poll() is None:
            try:
                self.current_process.terminate()
                self.current_process.wait(timeout=1)
            except Exception:
                pass

    def speak(
        self,
        text: str,
        interrupted: threading.Event,
        shutdown_event: threading.Event | None = None,
        archive_path: str | Path | None = None,
    ) -> None:
        clean = re.sub(r"[^\w\s,.!?:-]", "", text)
        if not clean.strip():
            return

        print(f"[PIPER SPEAKING] '{clean}'", flush=True)
        archive_wave: wave.Wave_write | None = None
        try:
            self.current_process = subprocess.Popen(
                [
                    *get_piper_command(),
                    "--model",
                    self.voice_model,
                    "--output-raw",
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            if self.current_process.stdin is None or self.current_process.stdout is None:
                raise RuntimeError("Piper process did not expose audio pipes")

            self.current_process.stdin.write(clean.encode() + b"\n")
            self.current_process.stdin.close()

            if archive_path:
                archive_wave = wave.open(str(archive_path), "wb")
                archive_wave.setnchannels(1)
                archive_wave.setsampwidth(2)
                archive_wave.setframerate(self.PIPER_RATE)

            try:
                device_info = sd.query_devices(kind="output")
                native_rate = int(device_info["default_samplerate"])
            except Exception:
                native_rate = 48000

            use_native_rate = False
            try:
                sd.check_output_settings(device=None, samplerate=self.PIPER_RATE)
            except Exception:
                use_native_rate = True

            output_rate = native_rate if use_native_rate else self.PIPER_RATE
            with sd.RawOutputStream(
                samplerate=output_rate,
                channels=1,
                dtype="int16",
                device=None,
                latency="low",
                blocksize=2048,
            ) as stream:
                while True:
                    if interrupted.is_set() or (
                        shutdown_event and shutdown_event.is_set()
                    ):
                        break
                    data = self.current_process.stdout.read(4096)
                    if not data:
                        break
                    if archive_wave:
                        archive_wave.writeframes(data)

                    audio_chunk = np.frombuffer(data, dtype=np.int16)
                    if not len(audio_chunk):
                        self.current_volume = 0
                        continue

                    self.current_volume = int(np.max(np.abs(audio_chunk)))
                    if use_native_rate:
                        sample_count = int(
                            len(audio_chunk) * (native_rate / self.PIPER_RATE)
                        )
                        audio_chunk = scipy.signal.resample(
                            audio_chunk, sample_count
                        ).astype(np.int16)
                    stream.write(audio_chunk.tobytes())
                time.sleep(0.5)
        except Exception as exc:
            print(f"Audio Error: {exc}", flush=True)
        finally:
            if archive_wave:
                archive_wave.close()
            self.current_volume = 0
            if self.current_process:
                if self.current_process.stdout:
                    self.current_process.stdout.close()
                if self.current_process.poll() is None:
                    self.current_process.terminate()
                self.current_process = None
