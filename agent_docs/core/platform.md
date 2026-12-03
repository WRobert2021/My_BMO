# Platform and Dependencies

## Deployment target

The primary target is Raspberry Pi 5 with 16 GB RAM, 64-bit Raspberry Pi OS
(`aarch64`), and Python 3.13.5. macOS is a development/test environment, not
proof of target compatibility. `setup.sh` is the owned installer and
`tests/test_setup_script.py` verifies its contract.

## Runtime layers

- Python packages are installed into `.venv`; `start_agent.sh` also accepts an
  existing `venv/`.
- PySide6-Essentials 6.11.1 supplies the Qt/QML production UI and has been
  validated on the target baseline. The version-matched PySide6-Addons 6.11.1
  wheel supplies Qt Multimedia for in-process relay photo/video/audio viewing;
  upstream publishes a CPython 3.10+ `manylinux_2_39_aarch64` wheel, compatible
  with the kiosk's CPython 3.13.5 and glibc 2.41 baseline. PySide6 uses the
  LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only/commercial license model.
- Whisper.cpp, Piper binaries/voices, and the wake-word model are project-local
  native/model artifacts, not Python-environment contents.
- Ollama and downloaded text/vision models are system services.
- `ffmpeg`/`ffplay` is a system package used by Music. Qt Multimedia uses its
  packaged FFmpeg backend for relay media inside BMO. Chromium is required only
  by the legacy Tk Weather fallback.
- Linux Python 3.13 uses OpenWakeWord 0.6 in ONNX-only mode; installer
  verification must instantiate the configured model, not merely import the
  package.
- Runtime/feature microphone capture shares the existing sounddevice backend
  and configured device through `bmo.audio_input`. Relay voice no longer opens
  an independent Qt default input; Qt Multimedia remains required for media
  playback. No dependency changed. Real ALSA capture/handoff is still a Pi
  acceptance check; see [microphone capture](../shared/microphone_capture.md).

## Dependency changes

Before adding a dependency, establish upstream Python 3.13 and aarch64 support,
including wheel availability or a practical source build. Record its license,
version bounds, and the necessity/code-reduction/performance/runtime-cleanliness
justification. Update `requirements.txt`, `setup.sh`, docs, and installation
tests that own it. Do not infer compatibility from macOS success.

No new dependency should duplicate a small standard-library solution or create
an unsupported iPhone/Raspberry Pi deployment constraint. The iMessage parser,
state, and current receiver are intentionally standard-library-only.

The retired iMessage pull design used the Raspberry Pi OS `sshfs` package only
for completed live validation. The corrected phone-push design does not need
SSHFS or FUSE, so `setup.sh` no longer installs or verifies either command.

## Platform-owned resources

`setup.sh` validates Linux/aarch64, installs system packages, builds pinned
Whisper.cpp, downloads bounded artifacts, creates `.venv`, installs Python
requirements, pulls Ollama models, provisions wake-word assets, and performs
smoke checks. Local platform directories (`.venv/`, `piper/`, `whisper.cpp/`)
remain untracked.

Physical-device behavior that cannot be proved on macOS—camera commands,
Wayland/V3D rendering, touch/VNC, ALSA/PortAudio, joystick devices, rover LAN,
and long-running cleanup—must be recorded as unverified until target testing.
