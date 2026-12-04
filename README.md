# ROS 2 Hearing, Speaking & LLM Integration

![ROS 2](https://img.shields.io/badge/ROS_2-Humble-22314E) ![Python](https://img.shields.io/badge/Python-3.10-3776AB) ![Platform](https://img.shields.io/badge/Ubuntu-22.04-E95420) ![Status](https://img.shields.io/badge/Status-In_Development-blue)

A modular voice interaction system for robotics, combining speech recognition, speech synthesis and planned large language model integration within ROS 2.

The project extends an existing vision-based gesture control platform toward multimodal human–robot interaction. Its engineering focus is reproducible development, modular interfaces, measurable performance and preservation of existing robot capabilities.

## Development Status

**Current milestone: development environment validated; ROS 2 application implementation pending.**

| Capability | Status |
| --- | --- |
| ALSA audio recording | Validated in standalone tests |
| Whisper speech recognition | Validated in standalone tests |
| gTTS synthesis and audio playback | Validated in standalone tests |
| End-to-end standalone echo pipeline | Validated |
| ROS 2 runtime, messaging and isolated builds | Validated using test nodes |
| Existing gesture component regression | Validated with limitations |
| Production hearing and speaking nodes | Planned |
| Local and remote Ollama integration | Planned |
| Grok API integration | Planned |
| Half-duplex conversation coordination | Planned |
| Physical robot voice interaction | Not yet validated |

## System Architecture

The following diagram represents the **target architecture**, not a deployed ROS 2 application.

```mermaid
flowchart TD
    A[Microphone] --> B[Recording Publisher]
    B -->|WAV file path| C[Recording Topic]
    C --> D[Whisper Speech Recognition]
    D -->|Recognized text| E[Words Topic]
    E --> F[Conversation Controller]
    F --> G[Response Provider Interface]
    G --> H[Echo]
    G --> I[Local Ollama]
    G --> J[Remote Ollama]
    G --> K[Grok API]
    H --> L[Speaking Service]
    I --> L
    J --> L
    K --> L
    L --> M[gTTS and Audio Playback]
    M --> N[Speaker]
    M -. Playback completion .-> F
    F -. Recording coordination .-> B
```

The planned half-duplex controller coordinates recording and playback to reduce self-triggering. Raw transcription text will be retained separately from any future text correction.

## Interaction Modes

| Mode | Purpose | Status |
| --- | --- | --- |
| Echo | Repeat recognized speech without an LLM | Standalone baseline validated |
| Local Ollama | Run inference on the Ubuntu host | Planned |
| Remote Ollama | Offload inference to another computer | Planned |
| Grok API | Use a hosted LLM provider | Planned |

Local LLM inference does not make the entire pipeline offline: the current gTTS implementation requires internet access.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Robotics middleware | ROS 2 Humble, rclpy, Colcon |
| Runtime | Ubuntu 22.04, Python 3.10, virtual environments |
| Audio capture | ALSA, arecord; optional future PyAudio backend |
| Speech recognition | OpenAI Whisper base.en, CPU-only PyTorch |
| Speech synthesis | gTTS, mpg123 |
| HTTP integration | Requests |
| Planned LLM providers | Ollama, Grok API |
| Development | Git, GitHub, VS Code Remote SSH |
| Existing gesture platform | MediaPipe, OpenCV |

## Engineering Design

- **Modular audio pipeline:** separate recording, transcription, response generation, synthesis and playback responsibilities.
- **ALSA-first recording:** use configurable 16 kHz mono PCM WAV capture after repeated PyAudio overflow failures on the reference hardware.
- **Model reuse:** load Whisper once and reuse it across conversation rounds.
- **Provider abstraction:** planned common interface for echo, local inference, remote inference and hosted APIs.
- **Runtime isolation:** separate Python environments and build artifacts for gesture and hearing development.
- **Traceable decisions:** document alternatives, rationale, validation evidence and unresolved limitations in [Architecture Decision Records](docs/adr/README.md).

## Validation & Performance

Reference platform: Intel Core i5-5200U, approximately 8 GiB RAM, CPU-only inference, Ubuntu 22.04 and ROS 2 Humble.

| Validation | Observed result |
| --- | --- |
| Local Python dependency pins | 28/28 matched |
| ALSA recording | 5/5 eight-second recordings |
| Whisper batch transcription | 5/5 functional completions |
| Whisper mean inference time | 1.501 s per eight-second recording |
| Whisper aggregate real-time factor | 0.188 |
| gTTS batch synthesis and playback | 3/3 completed |
| Standalone integrated echo pipeline | 3/3 rounds completed |
| ROS 2 publisher/subscriber test | 5/5 messages received in order |
| Gesture artifact isolation | 171/171 file checksums unchanged |
| Gesture motion safety tests | 10/10 component-level tests |

### Standalone Echo Pipeline Timing

| Stage | Mean duration |
| --- | ---: |
| Recording | 8.103 s |
| Speech recognition | 1.543 s |
| Speech synthesis | 0.621 s |
| Playback | 4.501 s |
| Total conversation round | 14.768 s |

Mean response latency from recording completion to player invocation was 2.164 s. Peak process RSS was 715.24 MiB. Results are from three standalone echo rounds, excluding countdowns and inter-round pauses; they are not LLM or production ROS 2 latency measurements.

Functional transcription success does not imply recognition accuracy. One nine-word reference example had three substitutions (33.33% word error rate). Formal accuracy evaluation is deferred.

See the [Environment Validation Report](docs/hearing-environment-validation.md) for test scope and limitations.

## Repository Structure

```text
.
├── README.md
├── requirements-gesture.txt         # Existing gesture dependencies
├── requirements-hearing.txt         # Hearing application dependencies
├── constraints-hearing.txt          # Validated local version pins
├── docs/
│   ├── hearing-environment-setup.md
│   ├── hearing-build-guide.md
│   ├── hearing-environment-validation.md
│   ├── adr/                         # Architecture decisions
│   └── screenshots/                 # Existing gesture project assets
├── simulation/                      # Existing simulation assets
└── src/
    ├── vision/                      # Existing vision package
    ├── motion/                      # Existing motion package
    └── gesture_bringup/             # Existing gesture launch package
```

Planned ROS 2 packages: `aisd_hearing`, `aisd_speaking` and `hearing_bringup`.

## Getting Started

### 1. Prepare the environment

Follow the [Environment Setup Guide](docs/hearing-environment-setup.md) for system dependencies, CPU-only PyTorch, Python constraints, audio configuration and Whisper model setup.

### 2. Activate the hearing runtime

After completing the environment setup:

```bash
source ~/ros2_hearing_venv/bin/activate
source /opt/ros/humble/setup.bash
python -c "import rclpy, torch, whisper, gtts, requests; print('Imports OK')"
```

Use a fresh terminal to avoid inheriting an unrelated ROS 2 overlay.

### 3. Build and run

The production hearing packages are not yet available. Follow the [Build and Runtime Guide](docs/hearing-build-guide.md) for the validated interpreter and artifact isolation strategy. Do not build the hearing project into the original gesture artifact directories.

## Technical Documentation

| Document | Description |
| --- | --- |
| [Environment Setup](docs/hearing-environment-setup.md) | Installation and configuration |
| [Build and Runtime Guide](docs/hearing-build-guide.md) | Interpreter binding, overlays and isolated builds |
| [Environment Validation](docs/hearing-environment-validation.md) | Test evidence, benchmarks and limitations |
| [Architecture Decision Records](docs/adr/README.md) | Accepted design decisions |
| [Requirements](requirements-hearing.txt) | Explicit application dependencies |
| [Constraints](constraints-hearing.txt) | Validated local package versions |

## Development Roadmap

- [x] Establish repository and branch isolation
- [x] Configure Python and system dependencies
- [x] Validate standalone audio and speech pipeline
- [x] Validate ROS 2 runtime and independent build artifacts
- [ ] Implement hearing and speaking ROS 2 packages
- [ ] Integrate ROS 2 echo interaction
- [ ] Implement common response provider interface
- [ ] Integrate local Ollama, remote Ollama and Grok API
- [ ] Implement half-duplex conversation coordination
- [ ] Evaluate accuracy, latency and reliability
- [ ] Validate robot interaction and prepare demonstrations

## Known Limitations

PyAudio recording overflow remains unresolved; ALSA is the selected baseline. Fresh-machine installation, long-duration reliability, formal speech recognition accuracy, LLM inference and physical robot voice interaction have not yet been validated. Existing MediaPipe dependency warnings and the inherited PyGObject/Pycairo warning are documented rather than silently repaired. The validation results do not establish production readiness.

## Related Project

[ROS 2 Vision Gesture Robot Control](https://github.com/YanhuiGao/ros2-vision-gesture-robot-control) — the preceding vision and gesture control platform, maintained separately.
