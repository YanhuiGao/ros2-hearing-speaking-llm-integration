# ROS 2 Intelligent Voice-Controlled Robot

![Project banner](docs/images/project_banner.svg)

![ROS 2](https://img.shields.io/badge/ROS_2-Humble-22314E) ![Python](https://img.shields.io/badge/Python-3.10-3776AB) ![Whisper](https://img.shields.io/badge/STT-Whisper-0891B2) ![LLM](https://img.shields.io/badge/LLM-Ollama%20%7C%20Groq-6366F1) ![Motion](https://img.shields.io/badge/Motion-Dry_Run-0D9488)

**AI-powered speech interaction, hybrid local–cloud LLM integration, and safety-aware semantic motion control within ROS 2.**

This project extends a vision-based gesture-control platform toward multimodal human–robot interaction. The voice application is independently deployable and combines adaptive audio capture, local speech recognition, configurable AI reasoning, spoken feedback and bounded motion commands. Simultaneous vision and voice fusion is not implemented.

## Key Features

- Adaptive speech acquisition using WebRTC VAD and RMS filtering.
- Local Whisper speech recognition with cached CPU inference and conservative confidence filtering.
- Interchangeable Echo, Ollama and Groq response providers.
- Hybrid semantic routing with deterministic safety rules, direct commands and structured LLM intent classification.
- Concurrent motion execution and spoken feedback with independent completion tracking.
- Event-driven ROS 2 orchestration, readiness heartbeats and watchdogs.
- Unified launch interface for voice-only and dry-run motion demonstrations.

## Quick Start & Demo Commands

Complete the [Setup Guide](docs/setup-guide.md) first. In **every new terminal**, run:

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
source ~/ros2_builds/hearing/install/setup.bash
cd ~/ros2_ws
```

Start only one application instance at a time. Stop with Ctrl+C before switching modes.

| Demo | AI provider | Motion output |
|---|---|---|
| Core Echo | None | Disabled |
| Continuous Echo | Echo | Disabled |
| Local AI | Ollama | Disabled |
| Cloud AI | Groq | Disabled |
| Basic Motion | Echo | Dry run |
| Local AI Motion | Ollama | Dry run |
| Cloud AI Motion | Groq | Dry run |

### 1. Core Echo — assignment baseline

```bash
ros2 launch hearing_bringup core_echo.launch.py
```

In a second sourced terminal, trigger recording:

```bash
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

### 2. Continuous Echo

```bash
ros2 launch hearing_bringup hearing.launch.py
```

### 3. Local AI — Ollama

Ensure Ollama is running and `ollama pull qwen2.5:0.5b` has completed.

```bash
ros2 launch hearing_bringup hearing.launch.py llm:=ollama
```

### 4. Cloud AI — Groq

In the launch terminal, enter your API key without displaying it:

```bash
read -rsp "Groq API Key: " GROQ_API_KEY
export GROQ_API_KEY
echo
```

```bash
ros2 launch hearing_bringup hearing.launch.py llm:=groq
```

### 5. Basic voice motion

```bash
ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=echo
```

### 6. Local AI motion

```bash
ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=ollama
```

### 7. Intelligent AI motion — advanced demo

Set the Groq key as in Demo 4, then run:

```bash
ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=groq
```

Terminal 2 — monitor velocity:

```bash
ros2 topic echo /cmd_vel_test
```

Terminal 3 — monitor conversation state:

```bash
ros2 topic echo /hearing/status/conversation_state
```

Speak when LISTENING. Wait for the response and completion before the next turn.

### Robot vs. simulation

| Target | Current support | Output |
|---|---|---|
| Voice-only | Implemented | Audio only |
| `mode:=sim` | Implemented dry run | `/cmd_vel_test` |
| Gazebo simulation | Not integrated | No supported launch command |
| Physical Create 3 | Not enabled | No supported launch command |

> [!WARNING]
> Keep physical robots and motion bridges disconnected. The sim argument does not start Gazebo. Dry-run output is not a physical safety guarantee.

### Optional launch arguments

| Argument | Default | Options / purpose |
| --- | --- | --- |
| `mode` | `voice` | voice, sim |
| `llm` | `echo` | echo, ollama, groq |
| `conversation` | `continuous` | manual, continuous |
| `recording` | `vad` | fixed, vad |
| `duration` | `8.0` | Fixed or maximum capture duration in seconds |
| `ollama_model` | `qwen2.5:0.5b` | Installed model |
| `ollama_base_url` | `http://localhost:11434` | API endpoint |
| `groq_model` | `openai/gpt-oss-20b` | Available Groq model |

```bash
ros2 launch hearing_bringup hearing.launch.py --show-args
```

In manual mode, trigger a turn from another sourced terminal:

```bash
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

For dry-run motion, observe output with `ros2 topic echo /cmd_vel_test`. Stop the application with Ctrl+C.

## System Architecture

### Extended application

```mermaid
flowchart TD
    subgraph H[Package: hearing]
        R[recording_publisher]
        W[words_publisher]
        A[response_node]
        C[conversation_controller]
        M[voice_motion - optional]
        R -->|/hearing/recording| W
        W -->|/hearing/words| A
        A -->|/hearing/motion_command| M
        M -->|/hearing/motion_result| A
        C -.->|record_once_internal service| R
        C -.->|controller heartbeat| A
        C -.->|controller heartbeat| M
    end
    subgraph S[Package: speaking]
        SC[speak_client]
        SS[speaking_service]
        SC -->|/hearing/speak service| SS
    end
    MIC[Microphone] --> R
    A -->|/hearing/response| SC
    SS --> SP[Speaker]
    M --> V[/cmd_vel_test/]
    P[Echo / Ollama / Groq] <--> A
    I[hearing_interfaces: Speak.srv] -.- SC
    B[hearing_bringup: launch and YAML] -.- C
```

Solid arrows show primary data flow and service calls; dashed lines show coordination or dependencies. Secondary readiness and lifecycle events are listed below rather than drawn. Voice mode runs six nodes; dry-run motion adds a seventh.

### Core Echo — four-node pipeline

```mermaid
flowchart LR
    subgraph H[hearing]
        R[recording_publisher] -->|/hearing/recording| W[words_publisher]
    end
    subgraph S[speaking]
        C[speak_client] -->|/hearing/speak service| P[speaking_service]
    end
    W -->|/hearing/words| C
    I[hearing_interfaces: Speak.srv] -.- C
```

## ROS 2 Packages & Nodes

| Package | Node or component | Responsibility |
|---|---|---|
| hearing | recording_publisher | ALSA capture and VAD |
| hearing | words_publisher | Whisper transcription |
| hearing | response_node | AI response and semantic routing |
| hearing | conversation_controller | Turn coordination and readiness |
| hearing | voice_motion | Bounded dry-run velocity |
| speaking | speak_client | Asynchronous speech service client |
| speaking | speaking_service | gTTS and audio playback; executable `speak` |
| hearing_interfaces | Speak.srv | Custom service interface |
| hearing_bringup | Launch and YAML | Application configuration |

## ROS 2 Topics & Services

| Topic | Publisher | Subscriber | Type |
|---|---|---|---|
| `/hearing/recording` | recording_publisher | words_publisher, conversation_controller | String |
| `/hearing/words` | words_publisher | response_node (extended), speak_client (Core Echo) | String |
| `/hearing/response` | response_node | speak_client | String |
| `/hearing/motion_command` | response_node | voice_motion | String |
| `/hearing/motion_result` | voice_motion | response_node | String |
| `/hearing/status/turn_result` | Pipeline nodes | conversation_controller | String |
| `/hearing/status/controller_heartbeat` | conversation_controller | response_node, voice_motion | String |
| `/hearing/status/conversation_state` | conversation_controller | External monitoring | String |
| `/hearing/status/<component>_ready` | Individual components | conversation_controller | Bool |
| `/cmd_vel_test` | voice_motion | External monitoring | Twist |

String and Bool are `std_msgs/msg` types; Twist is `geometry_msgs/msg/Twist`. Controller connections apply to the extended application only. Readiness uses reliable transient-local QoS.

| Service | Client | Server | Type |
|---|---|---|---|
| `/hearing/speak` | speak_client | speaking_service | hearing_interfaces/srv/Speak |
| `/hearing/record_once` | External caller | conversation_controller or Core Echo recording_publisher | std_srvs/srv/Trigger |
| `/hearing/record_once_internal` | conversation_controller | recording_publisher | std_srvs/srv/Trigger |

## AI Integration & Voice Commands

| Provider | Model | Execution |
|---|---|---|
| Echo | None | Deterministic repetition |
| Ollama | qwen2.5:0.5b | Local inference |
| Groq | openai/gpt-oss-20b | Cloud inference |

In motion mode, safety rules take priority over direct commands and structured LLM intent. Non-STOP semantic movement must pass deterministic authorization. Invalid or ambiguous intent does not authorize movement.

| Example speech | Intended behavior |
|---|---|
| Move forward / Move backward | FORWARD / BACKWARD |
| Turn left / Turn right | LEFT / RIGHT |
| Stop | STOP |
| Could you move closer? | Authorized forward motion |
| How do you turn left? | Answer without movement |
| There is a rock ahead. | STOP and spoken safety feedback |
| Move over there. | Clarification without movement |
| What is artificial intelligence? | Spoken answer |

Semantic examples are intended behavior, not guaranteed model results. Motion feedback is based on execution status, not LLM claims. Local inference does not make the whole application offline: gTTS requires internet access.

## Motion Control and Safety

| Mechanism | Implementation |
| --- | --- |
| Default motion | Disabled in voice mode |
| Dry run | Forced by unified launch entry |
| Command allowlist | FORWARD, BACKWARD, LEFT, RIGHT, STOP |
| Motion authorization | Fresh MOVING heartbeat required for nonzero velocity |
| Heartbeat timeout | 0.5 s |
| Velocity publication | 10 Hz |
| Linear / angular speed | 0.10 m/s / 0.50 rad/s |
| Forward / backward / turn duration | 5 s / 3 s / 3.14 s |
| Motion request timeout | 8 s |
| MOVING stage timeout | 135 s, including spoken feedback |

> [!WARNING]
> `mode:=sim` publishes dry-run commands to `/cmd_vel_test`; it does not start Gazebo or connect a physical robot. Keep external motion bridges disconnected. Spoken STOP is processed only after speech recognition; the half-duplex pipeline cannot listen during motion or playback. This is not a real-time emergency-stop system or sensor-based obstacle detection.

## Performance and Optimization

![Observed fixed and VAD turn latency](docs/images/latency_comparison.svg)

| Metric | Fixed recording | Adaptive VAD |
| --- | ---: | ---: |
| Recording processing | 8.110 s | 2.923 s |
| STT processing | 1.333 s | 2.114 s |
| Speaking | 2.555 s | 3.034 s |
| Total turn | 12.032 s | 8.118 s |

The observed VAD turn was 32.5% shorter. These are two development runs (M08-A and M08-A+), with different utterances and playback durations, not a controlled benchmark or average improvement. No formal accuracy gain is claimed.

## Project Structure

```text
.
├── README.md
├── requirements-hearing.txt
├── constraints-hearing.txt
├── requirements-vad.txt
├── docs/
│   ├── images/
│   ├── architecture.md
│   ├── setup-guide.md
│   └── user-guide.md
└── src/
    ├── hearing_interfaces/
    ├── hearing/
    │   └── hearing/
    │       ├── recording_publisher.py
    │       ├── words_publisher.py
    │       ├── speech_recognizer.py
    │       ├── voice_activity_detector.py
    │       ├── response_node.py
    │       ├── semantic_intent.py
    │       ├── conversation_controller.py
    │       ├── voice_motion.py
    │       └── providers/
    ├── speaking/
    └── hearing_bringup/
        ├── config/hearing.yaml
        └── launch/
            ├── hearing.launch.py
            ├── conversation.launch.py
            └── core_echo.launch.py
```

Existing gesture packages and simulation assets are preserved separately. Hearing builds use an independent overlay.

## Development Environment

| Component | Reference environment |
| --- | --- |
| OS / middleware | Ubuntu 22.04 / ROS 2 Humble |
| Python | 3.10.12 |
| Hardware | Intel Core i5-5200U, approximately 8 GiB RAM, CPU-only |
| Audio | ALSA, arecord, mpg123 |
| STT | Whisper base.en, CPU PyTorch |
| VAD | webrtcvad-wheels 2.0.14 |
| TTS | gTTS |
| AI | Ollama, Groq, Requests |

## Build Instructions

Follow the [Setup Guide](docs/setup-guide.md) for dependencies and model installation. In a fresh terminal without the gesture overlay:

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
cd ~/ros2_ws
python /usr/bin/colcon --log-base "$HOME/ros2_builds/hearing/log" build \
    --base-paths src \
    --build-base "$HOME/ros2_builds/hearing/build" \
    --install-base "$HOME/ros2_builds/hearing/install" \
    --packages-select hearing_interfaces hearing speaking hearing_bringup
source ~/ros2_builds/hearing/install/setup.bash
```

## Independent ROS 2 Node Execution

For the assignment, open four terminals and activate the Quick Start environment in each. Run one command per terminal, in the order shown. Do not run the unified launch simultaneously.

### Terminal 1 — speaking_service

```bash
ros2 run speaking speak --ros-args \
    -r __ns:=/hearing -r __node:=speaking_service \
    --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml"
```

### Terminal 2 — speak_client

```bash
ros2 run speaking speak_client --ros-args \
    -r __ns:=/hearing -r __node:=speak_client \
    --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml" \
    -p input_topic:=words -p echo_enabled:=true
```

### Terminal 3 — words_publisher

```bash
ros2 run hearing words_publisher --ros-args \
    -r __ns:=/hearing -r __node:=words_publisher \
    --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml"
```

### Terminal 4 — recording_publisher

```bash
ros2 run hearing recording_publisher --ros-args \
    -r __ns:=/hearing -r __node:=recording_publisher \
    --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml" \
    -p conversation_mode:=manual -p trigger_service:=record_once -p recording_mode:=fixed
```

### Terminal 5 — trigger recording

```bash
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

Speak during recording and listen for the repeated transcription. Stop each node with Ctrl+C when finished.

## Limitations and Future Improvements

- English CPU-based STT remains sensitive to noise and pronunciation; formal accuracy and long-duration reliability are unmeasured.
- Conservative VAD and confidence thresholds may suppress genuine quiet speech.
- The small local model can produce frequent clarification responses; Groq performed better in informal developer observations.
- LLM motion authorization is intentionally narrow; ambiguous requests do not authorize movement.
- No streaming recognition, independent emergency-stop listening, sensor obstacle detection or physical motion validation.
- Turn events have no unique correlation IDs; stale events and late responses remain potential limitations.
- Automatic audio retention management and clean-machine reproducibility require further verification.

## Documentation

| Document | Purpose |
|---|---|
| [Setup Guide](docs/setup-guide.md) | Installation and configuration |
| [Architecture](docs/architecture.md) | Technical design and interfaces |
| [User Guide](docs/user-guide.md) | Operation and demonstration |

## Project Context & Acknowledgements

Developed for CST8504 robotics coursework at Algonquin College, extending the required hearing and speaking pipeline with adaptive speech processing, hybrid LLM inference and semantic motion. Course templates and third-party implementations served as references. Preserve applicable third-party notices and licenses. The referenced unr_deepspeech BSD-3-Clause notice credits Bryson Lingenfelter, Nate Thom, Sybille Horcholle and Richard Kelley (2018). Package metadata retains `LicenseRef-Undetermined`; no repository-wide license is declared.
