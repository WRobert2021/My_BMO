# Shared Microphone Capture

owner: `bmo.audio_input`; runtime provider:
`bmo.runtime.AssistantRuntime.microphone`

`FeatureMenuContext.microphone` optionally supplies a `MicrophoneProvider` to a
hosted feature. It uses the runtime's resolved `input_device` and
`input_sample_rate`; plugins do not query private configuration or choose a
second toolkit's default device. An absent provider must leave the feature's
other behavior usable and make microphone capture visibly unavailable.

## Callable contract

- `provider.capture(cancelled)` returns a context manager. Enter it only on a
  consumer-owned worker after an explicit user action. `cancelled` is an
  event-like object with `is_set()`; the provider never mutates that event.
- The yielded `MicrophoneStream` exposes `sample_rate` and `read()`. Each read
  supplies one roughly 50 ms block of mono signed 16-bit PCM bytes at the
  actual supported device rate (little endian on supported Pi/macOS targets).
  Empty, incomplete, overflowed, or cancelled reads are errors, not valid audio.
- `MicrophoneError.code` contains a bounded reason: `microphone_busy`,
  `microphone_cancelled`, `microphone_input_overflow`, or
  `microphone_input_incomplete`. Other device/open failures can raise backend
  exceptions; consumers present generic errors without logging private paths
  or exception text.
- The consumer owns its file, duration limit, stop/discard policy, callbacks,
  and worker lifetime. The provider owns device selection and exclusive
  acquisition. It neither stores audio nor knows the plugin's media format,
  message destination, or send state.

## Arbitration and lifetime

`MicrophoneCoordinator.runtime_input()` grants the runtime a nonblocking device
lease. Wake detection and adaptive/PTT capture share this guard. An explicit
feature capture sets `capture_requested`; wake listening cooperatively returns
through its existing alternate-event path and closes its stream before the
feature can open one. Adaptive/PTT capture also cancels and does not return a
partial utterance for transcription. Continuous modes yield without spinning;
queued menu/typed work and shutdown remain responsive. PTT during feature
capture does not queue an unintended utterance afterward.

Only one feature capture may request the device. Waiting for runtime ownership
to end is bounded to five seconds and is cancellable. Device reads/opening use
the installed backend; a malfunctioning hardware driver is not proven safe by
the local fake-stream tests. Closing a menu's `ScopedMicrophone` cancels its
pending/active capture independently of other scopes. Runtime shutdown cancels
all capture. The thread that opened a device owns closing it; no other thread
calls a global device stop/abort.

Imports, provider construction, and menu metadata start no capture or worker.
The provider is optional and independent of every plugin. Primary coverage:
`tests/test_audio_input.py`, relay recorder/view lifecycle in
`tests/test_imessage_outbound_attachments.py`, feature plumbing in
`tests/test_imessage_runtime.py`, and `tests/imessage_attachment_qml_probe.py`.

## Current consumer and Pi check

Relay `outbound/voice.py` owns its explicit recording worker and private WAV
(directory 0700, file 0600). It calculates duration from captured samples,
stops at five minutes, finalizes before LISTEN/review, and rejects empty,
all-zero, interrupted, or malformed captures. On close it cancels promptly;
if a driver read is still returning, the worker retains ownership and cleans
its private file afterward. Qt consumes queued state updates, not a second
QAudioInput/QMediaRecorder. The existing ffmpeg step still converts WAV to
Opus CAF; the phone protocol/package is unchanged.

Update the complete kiosk code and restart BMO. This change spans eight runtime/
UI files: `bmo/audio_input.py`, `bmo/features/contracts.py`, `bmo/runtime.py`,
`bmo/speech.py`, `bmo/features/imessage_relay/feature.py`,
`bmo/features/imessage_relay/outbound/voice.py`,
`bmo/qt/views/imessage_relay.py`, and `bmo/qt/qml/IMessageRelayView.qml`.
Updating only `speech.py` is insufficient. No dependency or iPhone update is
required. Keep the existing trained `wakeword.onnx` when updating code.

1. Before recording, test the existing wake phrase. After 25 model chunks, the
   listener prints one `[AUDIO] Wake input: {...}` summary per listening session.
   It reports input/model rates, model chunk frames/count, peak PCM amplitude,
   highest score, and slowest inference duration. It prints no audio, model
   path, message data, or credentials.
2. The existing 80 ms accumulation/resampling fix remains: the 16 kHz model gets
   1280 samples even when a 44.1 kHz fallback stream reads 1024 at a time. The
   diagnostic distinguishes missing signal, incorrect windowing, low scores,
   and processing delay; it does not establish which applies on a remote Pi.
3. Record a short clip, STOP, then LISTEN. Confirm its duration/audio before a
   separately reviewed one-shot SEND. Discard and close the view; verify wake
   detection resumes. Do not reset outbox/history or automatically resend.

The installer provisions "Hey Jarvis" only when no valid model exists. A custom
model can detect another phrase; its filename does not identify its trained
phrase. The operator reports "Hey BMO" worked previously, so a wrong phrase is
not an established cause. Preserve that model and inspect the input diagnostic.

The portable single-device ownership constraint is described in
[PortAudio's stream contract](https://files.portaudio.com/docs/v19-doxydocs/portaudio_8h.html).
Local validation uses invented PCM and fake devices. Pi microphone audibility,
wake recognition, and recipient voice playback remain physical checks.
