# Hearing Application Architecture

Status: package infrastructure built and validated; application behavior and runtime integration pending.

## Scope

P0: manual single-turn echo. P1: unified Echo/Ollama and correlated conversation. P2: Grok and performance optimization. P3: streaming, interruption, offline TTS and remote hosting deferred. Preserve existing vision, motion and gesture_bringup packages, their Python environment and build artifacts.

## Components

| Package | Process / module | Responsibility |
|---|---|---|
| hearing_interfaces | ROSIDL | Service and message contracts |
| hearing | recording_publisher | Recording, trigger and global controller |
| hearing | words_publisher | Whisper model and transcription worker |
| hearing | response_node (P1) | Provider selection and response worker |
| hearing | speak_client | Async service request and completion |
| speaking | speaking_service (executable speak) | Synthesis, playback and cleanup |
| hearing_bringup | launch/config | Profile selection and deployment |

```mermaid
flowchart LR
 R[RecordingPublisher] --> W[WordsPublisher]
 W -->|P0| C[SpeakClient]
 W -->|P1| L[ResponseNode]
 L --> C
 C --> S[SpeakingService]
 S -->|completion| C
 C -->|turn result| R
```

## Module structure

- hearing: audio_utils.py, audio_recorder.py, recording_publisher.py, speech_recognizer.py, words_publisher.py, speak_client.py, response_node.py, conversation_state.py, conversation_controller.py, conversation_metrics.py, errors.py, providers/base.py, providers/echo.py, providers/ollama.py, providers/grok.py, providers/factory.py.
- speaking: speech_synthesizer.py, audio_player.py, speak.py.
- hearing_bringup: launch/hearing.launch.py, config/hearing.yaml.
- hearing_interfaces: Speak.srv initially; four messages and SpeakTurn.srv in P1.

The current skeleton contains 22 primary files (16 hearing, 3 speaking, 2 bringup and 1 interface). Five additional correlated interfaces are planned for P1, bringing the target to 27 primary files. Metadata, package initializers, build declarations and tests are excluded. The current package tree contains 49 version-control candidate files.

## Conversation lifecycle

INITIALIZING → IDLE → LISTENING → TRANSCRIBING → RESPONDING (P0) or THINKING → SYNTHESIZING → SPEAKING (P1) → COOLDOWN → IDLE. ERROR and SHUTDOWN block recording. NO_TEXT completes without speech. Controller alone authorizes a turn; local resource guards remain independent. Use monotonic deadlines, no blocking sleep in callbacks. P0 only supports a controlled single client and single turn. P1 uses UUID correlation. A timeout never proves a worker or remote task stopped.

## Ownership and concurrency

Recorder owns WAV until STT release; P0 manual cleanup after confirmed consumption is acceptable initially. P1 correlated cleanup is automatic. SpeakingService owns MP3 until playback ends. Workers are bounded to one active task per stage. Whisper loads once. Service client uses asynchronous futures. P1 speaking heartbeat requires independent callback groups and verified thread safety.

## Deployment and evidence

Ubuntu 22.04, ROS Humble, Python 3.10; hearing venv and external build directories. Standalone Echo baseline: 3/3 rounds, mean total 14.768 s, STT 1.543 s, RTF 0.193, peak process RSS 715.24 MiB. These are historical measurements, not ROS application results. Local Ollama operation reported; exact model unverified. The four package skeletons built successfully; generated Speak type support, installed modules, entry points and launch resources passed infrastructure checks. No application-level hearing or physical robot voice tests have been completed. See the [Package Validation Report](hearing-package-validation.md).

## Open implementation gates

P1 authorization must be established before accepting SpeakTurn; define an explicit grant/acknowledgment protocol or equivalent and reject expired/consumed grants. Cross-topic events may arrive out of order; terminal results must not regress state. Define metrics transport, startup freshness, shutdown timing and namespace validation before corresponding features are accepted. P0 must fail closed after uncertain completion and must not treat uncorrelated events as safe after a timeout.

See [interfaces](hearing-interfaces.md), [configuration](hearing-configuration.md), and [ADRs](adr/README.md).
