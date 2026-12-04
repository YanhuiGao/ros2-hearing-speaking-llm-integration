# Hearing, Speaking & LLM Integration — Environment Validation Report

## 1. Executive Summary

**Status: PASS with known limitations.**

The reference development environment supports CPU-based speech recognition, ALSA recording, network-based speech synthesis, and ROS 2 Python execution. An isolated hearing build strategy was verified using a temporary runtime probe. Existing gesture components passed individual regression tests.

This report consolidates historical development test results. It is not a new test run, a fresh-install certification, or acceptance of the production hearing application.

## 2. Reference Platform

| Component | Validated configuration |
|---|---|
| Operating system | Ubuntu 22.04.5 LTS, x86_64 |
| ROS distribution | ROS 2 Humble |
| Python | 3.10.12 |
| Processor | Intel Core i5-5200U, 2 cores, 4 logical threads |
| Memory | 7.7 GiB total |
| Compute backend | CPU; CUDA unavailable |
| Hearing environment | `~/ros2_hearing_venv` |
| Gesture environment | `~/ros2_mediapipe_venv` |
| Source workspace | `~/ros2_ws` |
| Hearing artifact root | `~/ros2_builds/hearing` |

## 3. Dependency Validation

System packages required for Python development and audio processing were verified or installed: python3-venv, python3.10-venv, python3-dev, build-essential, ffmpeg, portaudio19-dev, libportaudio2, alsa-utils and mpg123.

| Python dependency | Validated version |
|---|---|
| PyTorch | 2.14.1+cpu |
| OpenAI Whisper | 20250625 |
| PyAudio | 0.2.14 |
| gTTS | 2.5.4 |
| Requests | 2.34.2 |
| NumPy | 1.26.4 |
| SciPy | 1.13.1 |
| coverage | 7.10.7 |
| setuptools | 78.1.0 |

The hearing environment uses system-site-packages for ROS 2 compatibility. All 28 locally installed distributions matched the recorded constraints. All nine explicit application requirements were covered by the constraints. An offline resolver dry run against the installed environment succeeded.

PyTorch tensor operations, NumPy interoperability, Numba JIT execution and combined application imports passed. HTTP and HTTPS connectivity tests returned successful responses; JSON GET and POST tests also passed. These were generic HTTP tests, not LLM provider tests.

`pip check` continued to report an inherited PyGObject/Pycairo dependency issue. The system environment was not modified to resolve it. The hearing runtime tests passed despite this warning. A clean installation from the dependency files has not yet been independently verified.

See [requirements](../requirements-hearing.txt) and [constraints](../constraints-hearing.txt).

## 4. Audio Recording Validation

The reference analog device is `plughw:CARD=PCH,DEV=0`. Speaker and microphone playback tests passed after mixer adjustment. The default PortAudio output pointed to HDMI, so explicit analog device selection was adopted.

PyAudio repeatedly experienced input overflow during blocking and callback recording tests, including changes to sample rate, channel count and buffer size. The root cause was not established. ALSA `arecord` was selected as the default backend; PyAudio remains a future compatibility option.

| Recording check | Observed result |
|---|---|
| Python subprocess recording | PASS |
| Repeated recordings | 5/5 |
| Duration per recording | 8 seconds |
| Total recorded duration | 40 seconds |
| WAV format | Signed 16-bit PCM, 16 kHz, mono |
| Samples inspected | 640,000 |
| Full-scale clipped samples | 0 |
| Mean RMS level across recordings | -24.37 dBFS |
| Subjective playback review | 5/5 recordings accepted |

The sample inspection does not establish absence of analog clipping, dropped samples or long-duration recording failures. Mixer persistence across reboot was not verified.

## 5. Speech Recognition Validation

Whisper `base.en` was downloaded and its cached model checksum matched the expected checksum. The provisional configuration uses CPU, FP32, two CPU threads, English and temperature zero. The model is loaded once and reused.

| Metric | Observed result |
|---|---|
| Independent cached model loads | 5/5 |
| Mean cached loading time | 1.296 s |
| Mean peak RSS during loading tests | 707.45 MiB |
| Batch transcriptions completed | 5/5 |
| Total input audio | 40 s |
| Total inference time | 7.507 s |
| Mean inference time | 1.501 s |
| Aggregate real-time factor | 0.188 |
| Batch peak RSS | 708.78 MiB |

One nine-word reference utterance produced three substitutions (33.33% WER). Other transcription errors were observed, and one single-file test produced a segment timestamp beyond the recording duration. Functional success must not be interpreted as recognition accuracy. Formal accuracy evaluation and comparative model benchmarking are deferred. Accent-related causes have not been established.

## 6. Speech Synthesis Validation

English gTTS synthesis and explicit ALSA playback through mpg123 passed. gTTS requires network access even when a future LLM provider runs locally.

| Metric | Observed result |
|---|---|
| Batch synthesis and playback | 3/3 |
| Mean synthesis time | 0.536 s |
| Mean playback time | 6.896 s |

These results cover short English test messages, not offline speech synthesis or network outage recovery.

## 7. Standalone Integrated Audio Pipeline

The standalone Python test combined fixed-duration ALSA recording, Whisper transcription, echo response generation, gTTS synthesis and blocking audio playback. The model was loaded once for three conversation rounds.

| Round | Recording (s) | STT (s) | TTS (s) | Playback (s) | Response latency (s) | Total (s) |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 8.102 | 1.682 | 0.662 | 3.027 | 2.344 | 13.474 |
| 2 | 8.103 | 1.453 | 0.469 | 5.138 | 1.923 | 15.163 |
| 3 | 8.104 | 1.493 | 0.733 | 5.337 | 2.226 | 15.667 |
| Mean | 8.103 | 1.543 | 0.621 | 4.501 | 2.164 | 14.768 |

All three rounds completed successfully. Peak process RSS was 715.24 MiB. Response latency measures recording completion to player invocation, not audible speech onset. Total time excludes countdown and inter-round pauses. The test used echo responses, not LLM inference or production ROS 2 nodes.

## 8. ROS 2 Runtime and Build Validation

| Test | Observed result |
|---|---|
| ROS 2 and hearing dependency imports | PASS |
| ROS message/service type support | PASS |
| Standalone ROS timer callbacks | 5/5 |
| Local String publisher/subscriber messages | 5/5, in order |
| Temporary ament_python probe build | PASS |
| Generated probe interpreter binding | Hearing virtual environment |
| Installed probe runtime callbacks | 3/3 |
| Probe node destruction and shutdown | PASS |
| Hearing and gesture overlay discovery | PASS |

Explicit invocation of system Colcon through the hearing Python interpreter was verified. The temporary probe established runtime compatibility, not production application behavior. Local publisher/subscriber tests do not establish distributed DDS reliability.

## 9. Build Isolation and Gesture Regression

An initial hearing-interpreter build replaced the original generated gesture artifacts. Those affected artifacts were archived, and the gesture packages were rebuilt using system Python. Subsequent hearing builds used independent external build, install and log directories.

| Isolation check | Observed result |
|---|---|
| Gesture baseline file SHA-256 checks | 171/171 passed |
| Gesture directory tree entries | 257/257 unchanged |
| Gesture executable interpreter bindings | 5/5 system Python |
| Hearing probe interpreter binding | Hearing virtual environment |
| Hearing directories after probe archival | Empty and ready for development |

| Gesture regression check | Observed result |
|---|---|
| Camera capture | 50 valid measured frames, approximately 29.83 FPS |
| ROS image publishing | Approximately 10 Hz |
| MediaPipe lifecycle | PASS; initialization 37.256 s |
| Gesture recognition states | 7/7 |
| Motion controller safety tests | 10/10 |

MediaPipe dependency warnings and slow initialization remain unresolved. The existing environment was preserved. Gesture tests were component-level checks; simultaneous end-to-end operation, Gazebo and physical robot regression were not established in this validation stage. Shutdown zero-command delivery was not independently verified.

## 10. Known Limitations and Deferred Work

- PyAudio overflow remains unresolved; instructor acceptance of an ALSA replacement for any mandatory PyAudio requirement must be confirmed.
- Formal speech recognition accuracy and comparative performance testing remain deferred.
- Long-duration recording, memory stability and network failure recovery remain unverified.
- gTTS depends on external network availability.
- Inherited PyGObject/Pycairo and MediaPipe dependency warnings remain.
- Dependency constraints describe the tested environment, not a complete cross-platform lockfile or security audit.
- Fresh-environment installation and production package builds remain unverified.
- Build isolation does not isolate DDS communication, hardware access or compute resources.
- Local Ollama, remote Ollama and Grok integration have not yet been validated.
- Production ROS 2 hearing, speaking, launch and half-duplex conversation behavior remain future application work.

## 11. Acceptance and Related Documentation

The reference environment is accepted for subsequent application development with the limitations above. This acceptance does not establish assignment compliance or production readiness.

- [Environment Setup Guide](hearing-environment-setup.md)
- [Build and Runtime Guide](hearing-build-guide.md)
- [Architecture Decision Records](adr/README.md)
- [Python requirements](../requirements-hearing.txt)
- [Dependency constraints](../constraints-hearing.txt)
