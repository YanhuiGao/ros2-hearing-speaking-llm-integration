# ROS 2 Hearing, Speaking & LLM Integration

![ROS 2](https://img.shields.io/badge/ROS_2-Humble-22314E) ![Python](https://img.shields.io/badge/Python-3.10-3776AB) ![Platform](https://img.shields.io/badge/Ubuntu-22.04-E95420) ![Status](https://img.shields.io/badge/Status-In_Development-blue)

A modular voice interaction system for robotics, combining speech recognition, speech synthesis and planned hybrid local/cloud large language model integration within ROS 2.

The project extends an existing vision-based gesture control platform toward multimodal human–robot interaction. Its engineering focus is reproducible development, modular interfaces, measurable performance and preservation of existing robot capabilities.

The planned hybrid LLM architecture combines locally hosted Ollama on Ubuntu with the cloud-based Grok API through a unified response interface. This design reduces deployment complexity and avoids requiring a separate LLM host.

## Development Status

**Current milestone: asynchronous audio recording and local speech recognition implemented and validated in ROS 2; speech synthesis and conversational integration pending.**

| Capability | Status |
| --- | --- |
| ALSA audio recording | Implemented and validated in ROS 2 (3/3 real recording cycles) |
| Whisper speech recognition | Implemented and validated in ROS 2 (6/6 real-time recording-to-STT cycles) |
| gTTS synthesis and audio playback | Validated in standalone tests |
| End-to-end standalone echo pipeline | Validated |
| ROS 2 runtime, messaging and isolated builds | Validated using test nodes |
| Existing gesture component regression | Validated with limitations |
| Architecture & interface design | Completed at design level; implementation validation pending |
| ROS 2 package infrastructure | Built and validated; recording and speech recognition implemented |
| Custom Speak service interface | Generated and type support validated |
| RecordingPublisher | Implemented and validated |
| WordsPublisher | Implemented and validated |
| Remaining response and speaking node behavior | Planned |
| Local Ollama runtime on Ubuntu | Standalone operation reported by developer |
| Local Ollama ROS 2 integration | Planned |
| Grok API integration | Planned |
| Half-duplex conversation coordination | Planned |
| Physical robot voice interaction | Not yet validated |

## System Architecture

The following diagram represents the **target architecture**, not a deployed ROS 2 application.

```mermaid
flowchart TD
    A[Microphone] --> R[Recording Publisher]
    R -->|recording| W[Words Publisher - Whisper]
    W -->|words - Core Echo| C[Speak Client]
    W -->|words - Unified profiles| L[Response Node]
    L --> P[Selected Provider]
    P --> E[Echo]
    P --> O[Local Ollama]
    P --> G[Cloud Grok API]
    E --> T[Response text]
    O --> T
    G --> T
    T -->|response| C
    C -->|Async service request| S[Speaking Service]
    S --> B[gTTS and Audio Playback]
    B --> Z[Speaker]
    S -. Service result .-> C
    C -. Turn completion .-> R
    R -. Hosts .-> K[Conversation Controller]
```

### Package Architecture

| Package | Build type | Responsibility |
| --- | --- | --- |
| `hearing_interfaces` | ament_cmake | Shared ROS 2 messages and services |
| `hearing` | ament_python | Recording, transcription, response generation and conversation coordination |
| `speaking` | ament_python | Speech synthesis, playback and resource cleanup |
| `hearing_bringup` | ament_python | Launch profiles, configuration and deployment |

The initial Core Echo profile uses four nodes and a manually triggered single turn. Unified Echo and local Ollama add a response node, correlated interfaces and half-duplex conversation coordination. Cloud Grok integration and performance optimization follow. The controller is hosted by the recording publisher rather than a separate node.

The planned controller prevents overlapping recording and playback, blocks new turns after uncertain completion, and uses explicit readiness and completion signals. Raw transcription remains separate from any future text correction. Existing gesture packages and build artifacts are preserved.

See the [Application Architecture](docs/hearing-architecture.md) and [ROS 2 Interface Specification](docs/hearing-interfaces.md) for the design baseline and open implementation gates.

## Interaction Modes

| Mode | Purpose | Status |
| --- | --- | --- |
| Core Echo | Repeat recognized speech without an LLM | Standalone baseline validated; ROS 2 launch skeleton available |
| Unified Echo | Validate the shared response provider architecture | Planned |
| Local Ollama | Run LLM inference locally on the Ubuntu host | Standalone operation reported by developer; ROS 2 integration planned |
| Grok API | Use a cloud-based LLM provider | Planned |

The hybrid architecture supports local inference for reduced network dependency and local LLM data processing, while cloud inference provides access to additional model capabilities without requiring local LLM computing resources.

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
| Planned LLM providers | Local Ollama (Ubuntu), cloud Grok API |
| Development | Git, GitHub, VS Code Remote SSH |
| Existing gesture platform | MediaPipe, OpenCV |

## Engineering Design

- **Modular audio pipeline:** separate recording, transcription, response generation, synthesis and playback responsibilities.
- **ALSA-first recording:** use configurable 16 kHz mono PCM WAV capture after repeated PyAudio overflow failures on the reference hardware.
- **Model reuse:** load the cached Whisper model once during initialization and reuse it across transcription requests.
- **Asynchronous transcription:** isolate CPU-intensive inference in a single-worker executor while maintaining ROS 2 responsiveness.
- **No-speech filtering:** suppress likely non-speech output using Whisper segment-level probability metadata.
- **STT resource safety:** validate input audio, reject overlapping requests, publish readiness and outcome events, and support cooperative shutdown.
- **Provider abstraction:** planned unified response interface supporting echo, local Ollama inference and the cloud-based Grok API.
- **Hybrid LLM architecture:** combine local and cloud inference without requiring a separate LLM host, reducing deployment complexity and cross-machine dependencies.
- **Configuration and recovery:** planned YAML-driven profiles, bounded workers, asynchronous service clients and fail-closed timeout handling.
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
| Gesture artifact isolation (runtime probe) | 171/171 file checksums unchanged |
| Four-package isolated build | 4/4 packages, 13.8 s |
| Installed modules and executables | 19/19 imports; 5/5 entry points |
| Gesture artifact isolation (package build) | 178/178 checksums; 271/271 tree entries unchanged |
| Gesture motion safety tests | 10/10 component-level tests |
| Recording automated regression | 58/58 installed-package tests passed (1.12 s) |
| ROS 2 recording integration | 3/3 cycles; mean 8.069 s for 8 s audio |
| Final gesture artifact isolation | 178/178 checksums; 271/271 tree entries unchanged |
| Speech recognition automated regression | 155/155 STT-specific tests passed |
| Combined installed-package regression | 213/213 tests passed (5.30 s) |
| No-speech filter evaluation | 8/8 speech samples preserved; 4/4 no-speech samples suppressed |
| STT runtime error handling | 18/18 scenarios passed |
| STT invalid startup configurations | 8/8 passed |
| STT lifecycle validation | 4/4 shutdown scenarios passed |
| Real-time recording-to-STT integration | 6/6 cycles completed |
| Mean recording-to-STT latency | 9.693 s |
| Mean STT stage latency | 1.594 s |
| Integrated error handling and recovery | 5/5 scenarios passed |
| Final hearing package build | 4/4 packages, 6.19 s (incremental) |
| Source-to-install module integrity | 22/22 modules matched |
| Gesture source integrity | 31/31 original files unchanged |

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

See the [Environment Validation Report](docs/hearing-environment-validation.md) for standalone test scope and limitations. See the [Package Validation Report](docs/hearing-package-validation.md) for the installed package checks.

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
│   ├── hearing-package-validation.md
│   ├── hearing-recording-implementation.md
│   ├── hearing-recording-validation.md
│   ├── hearing-environment-validation.md
│   ├── hearing-architecture.md
│   ├── hearing-interfaces.md
│   ├── hearing-configuration.md
│   ├── adr/                         # Architecture decisions
│   └── screenshots/                 # Existing gesture project assets
├── simulation/                      # Existing simulation assets
└── src/
    ├── vision/                      # Existing vision package
    ├── motion/                      # Existing motion package
    ├── gesture_bringup/             # Existing gesture launch package
    ├── hearing_interfaces/          # Generated Speak interface
    ├── hearing/                     # Recording implementation and downstream module skeletons
    ├── speaking/                    # Speaking module skeletons
    └── hearing_bringup/             # Launch and YAML resources
```

The four hearing packages are installed and validated on the reference platform. The recording publisher is functional. The remaining application entry points are implementation-pending placeholders.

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

Follow the [Build and Runtime Guide](docs/hearing-build-guide.md) to build the four packages and source the independent overlay. Do not build into the original gesture artifact directories. Inspect the installed launch arguments with `ros2 launch hearing_bringup hearing.launch.py --show-args`. Do not start the full application yet: downstream nodes are placeholders. For standalone ROS 2 recording, see the [Recording Implementation Guide](docs/hearing-recording-implementation.md).

## Technical Documentation

| Document | Description |
| --- | --- |
| [Environment Setup](docs/hearing-environment-setup.md) | Installation and configuration |
| [Build and Runtime Guide](docs/hearing-build-guide.md) | Interpreter binding, overlays and isolated builds |
| [Package Validation](docs/hearing-package-validation.md) | Build, interface, installation and isolation evidence |
| [Recording Implementation](docs/hearing-recording-implementation.md) | Recording API, lifecycle and usage |
| [Recording Validation](docs/hearing-recording-validation.md) | Regression, hardware tests and known limitations |
| [Speech Recognition Implementation](docs/hearing-stt-implementation.md) | Whisper inference, asynchronous execution and lifecycle |
| [Speech Recognition Validation](docs/hearing-stt-validation.md) | Functional tests, runtime integration and performance evidence |
| [Environment Validation](docs/hearing-environment-validation.md) | Test evidence, benchmarks and limitations |
| [Application Architecture](docs/hearing-architecture.md) | Package structure, node responsibilities and lifecycle |
| [ROS 2 Interface Specification](docs/hearing-interfaces.md) | Topics, services, messages and QoS |
| [Configuration Reference](docs/hearing-configuration.md) | Launch profiles, parameters and error handling |
| [Architecture Decision Records](docs/adr/README.md) | ADR-001 through ADR-012; implementation validation tracked separately |
| [Requirements](requirements-hearing.txt) | Explicit application dependencies |
| [Constraints](constraints-hearing.txt) | Validated local package versions |

## Development Roadmap

- [x] Establish repository and branch isolation
- [x] Configure Python and system dependencies
- [x] Validate standalone audio and speech pipeline
- [x] Validate ROS 2 runtime and independent build artifacts
- [x] Confirm reported standalone Ollama operation on Ubuntu
- [x] Establish architecture, interfaces and configuration design
- [x] Establish and validate four ROS 2 package skeletons
- [x] Implement and validate ROS 2 audio recording
- [x] Implement and validate local Whisper speech recognition
- [x] Validate recording-to-transcription ROS 2 integration
- [ ] Implement remaining response and speaking node behavior
- [ ] Integrate ROS 2 echo interaction
- [ ] Implement common response provider interface
- [ ] Integrate local Ollama into the ROS 2 application
- [ ] Integrate cloud-based Grok API
- [ ] Implement half-duplex conversation coordination
- [ ] Compare local and cloud LLM performance
- [ ] Evaluate accuracy, latency and reliability
- [ ] Validate robot interaction and prepare demonstrations

## Known Limitations

PyAudio recording overflow remains unresolved; ALSA is the selected baseline. Fresh-machine installation, long-duration reliability, formal speech recognition accuracy and physical robot voice interaction have not yet been validated.

Standalone Ollama operation on Ubuntu has been reported by the developer; the exact model and performance remain unverified. However, ROS 2 LLM integration, Grok API operation and resource consumption when running Whisper and Ollama within the same application remain to be evaluated.

Existing MediaPipe dependency warnings and the inherited PyGObject/Pycairo warning are documented rather than silently repaired. The current gTTS implementation also requires internet access.

Recording-local readiness and cooperative shutdown have been validated within tested scenarios. Full conversation readiness, turn authorization, event ordering, downstream resource cleanup and cross-node metrics remain implementation validation gates. Burst request response timeouts and recording ownership limitations are documented in the [Recording Validation Report](docs/hearing-recording-validation.md). The final code provenance audit is pending.

Speech recognition currently uses fixed-duration English audio and CPU-based Whisper inference. The no-speech filter has been evaluated on a limited calibration dataset rather than an independent benchmark. Recognition errors and repeated phrases remain possible.

Active Whisper inference cannot be forcibly cancelled by the current implementation. Streaming transcription, pre-inference voice activity detection, hard inference deadlines, turn identifiers and automatic audio-retention management remain deferred.

Recording and transcription concurrency protection currently operate at the component level. Full conversation-level mutual exclusion remains a subsequent integration objective.

The validation results do not establish production readiness.

## Related Project

[ROS 2 Vision Gesture Robot Control](https://github.com/YanhuiGao/ros2-vision-gesture-robot-control) — the preceding vision and gesture control platform, maintained separately.
