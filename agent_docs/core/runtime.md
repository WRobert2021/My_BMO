# Core Runtime

owner: `bmo.runtime.AssistantRuntime`

## Composition and startup

`agent.py` and `qt_agent.py` call `bmo.qt.app.run_qt_application`. QML loads
before `AssistantRuntime` constructs audio, wake-word, transcription, Ollama,
speech, archive, memory, feature, and mode services. `typed_agent.py` uses the
same production path with typed debug input; `tk_agent.py` is the explicit
legacy fallback.

`bmo.config.load_config()` overlays private user settings and extension wiring
onto in-memory defaults. Missing files are not created. `ToolRouter` loads the
feature registry; the runtime separately loads modes with a constrained
`ModeRuntimeContext`. `RuntimeExtensionCoordinator` owns both registries, the
live menu dispatcher, and worker queues for mode launches and feature vision
requests.

## Interaction flow

1. `RuntimeWorkerLoop` chooses queued menu work, quiet-hours pause, active-mode
   policy, typed input, push-to-talk, or wake-word input.
2. `RuntimeVoiceTurnExecutor` records into a new interaction archive,
   transcribes, records transcript events, and returns text to routing.
3. An active mode receives text first. Otherwise deterministic feature
   matchers run before local-model tool classification; unmatched requests are
   normal local-model conversation.
4. Tool results cross typed presentation/archive contracts. Generic image
   attachments and vision follow-ups do not require core knowledge of the
   producing plugin.
5. Speech is serialized through the runtime queue. Feature-view announcements
   use replaceable scopes and are blocked during Quiet Hours.

`bmo.runtime_loop`, `bmo.runtime_voice`, `bmo.runtime_menu`, and
`bmo.runtime_extensions` remain toolkit-neutral. Concrete audio, model, archive,
and presentation implementations are injected or composed by the runtime.

`bmo.speech.WakeWordDetector` discards discontinuous microphone blocks and any
partial model input. Reset and warn once per consecutive overflow burst, then
drain lost blocks without inference or another reset until an uninterrupted
read arrives. Repeated resets rebuild upstream feature buffers while capture
continues and can sustain an overflow loop on the Pi. Menu/PTT/shutdown checks
remain active during recovery; a later independent burst resets again. This
does not change microphone selection, recording formats, or phone sending.

Wake and feature-voice blocking streams request 250 ms latency and use primary
host-selected block sizing (`0`), independently of their logical 80/50 ms reads.
The smaller-read wake fallback retains the explicit latency and existing full
model-window accumulation. A content-free `Input buffering` line reports actual
negotiated latency per stream; diagnostic failure cannot interrupt capture.
The operator's stopped-BMO comparison had 2 overflows at the former 80 ms setting
and none for either 250 ms stream. They subsequently reported recorded-message
sending and wake activation working in BMO. Long-running acceptance remains
open; actual data loss is still rejected.

`AudioRecorder` also uses the neutral `open_pcm_input` reader for adaptive/PTT
request capture under the runtime's existing device lease. It no longer opens
an independent callback stream, globally stops another audio owner, waits before
opening, or ignores the first 250 ms of possible speech. Silence duration is
counted in actual samples (1.5 s; fixed normalized RMS threshold 0.006), with
mode-specific initial silence preserved. Adaptive capture has a 30 s sample
limit plus an elapsed-time deadline checked between reads; it does not depend
on callback counts. Native driver read/open hangs still require target evidence.
PTT remains controlled by release/cancellation. Cancellation/data gaps return no
partial utterance for transcription. Valid PCM is finalized without changing
its sample rate/bytes; the existing float-buffer serializer remains callable.

One `Adaptive input` snapshot and a `Capture complete` summary report only
counts, levels, and a bounded end reason. They distinguish quiet/no-speech,
continuous sound reaching the limit, cancellation, and input failure without
paths or speech. `RuntimeVoiceTurnExecutor` sets THINKING/`Transcribing...`
after capture closes and before Whisper runs; empty-result mode retry behavior
is retained. On 2026-12-03 the operator reported this request-capture fix working
on the Pi. This is operator acceptance; a new diagnostic trace and long-running
stability were not independently inspected.

The runtime's `MicrophoneCoordinator` and `CoordinatedAudioRecorder` own a
single device lease for wake/adaptive/PTT input and optional menu capture.
`FeatureMenuContext.microphone` supplies only a scoped provider. Feature RECORD
requests cause cooperative wake-stream release before capture opens; runtime
and continuous modes yield without spinning and resume after release. Menu
exit/open failure and shutdown cancel pending/active capture. Device selection
stays with the runtime; plugin workers/files/codecs stay with the plugin. See
[shared microphone capture](../shared/microphone_capture.md) for the API.

One content-free wake-input diagnostic is printed after 25 model chunks per
listening session: input/model rates, model sample count, peak amplitude,
highest score, and slowest inference. The 80 ms accumulation/resampling path
and configured model/threshold are preserved. No audio is persisted by this
diagnostic. It helps distinguish missing signal from model/window/timing issues
without assuming the cause of a remote Pi failure.

## Threads and resources

The runtime owns the assistant worker and speech worker. Audio stream cleanup
is cooperative with the creating thread. Intrinsic plugin workers remain owned
by their plugin and are reached only through registry lifecycle. The Qt event
thread owns controller/QML mutation; `QtRuntimePresentation` and `QtViewHost`
marshal worker callbacks through queued signals.

## Failure boundaries

Extension configuration/import/registration failures are isolated during
loading. A turn-level unexpected failure archives the failure when enabled,
presents a generic retry state, and leaves the worker loop usable. A failing
mode is released, closed, and quarantined. Startup can report a runtime error
without corrupting QML state.

## Shutdown

`bmo.qt.app` stops the Quiet Hours timer, then calls `AssistantRuntime.close()`,
the view host, and controller. The runtime marks exit, interrupts and wakes
waiters, closes the extension coordinator (feature registry then mode registry),
stops audio/speech activity, joins owned threads, saves bounded conversation
memory atomically to `bmo/data/memory.json`, and unloads model state. One plugin cleanup failure is
reported without preventing remaining cleanup.

Primary tests: `tests/test_runtime_loop.py`, `tests/test_runtime_voice.py`,
`tests/test_runtime_extensions.py`, `tests/test_runtime_menu.py`,
`tests/test_interaction_failure_recovery.py`, `tests/test_speech.py`,
`tests/test_audio_input.py`, `tests/test_audio_recorder.py`, and `tests/test_qt_shell.py`.
