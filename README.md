# ROS 2 Intelligent Voice-Controlled Robot

![ROS 2 Intelligent Voice-Controlled Robot](docs/images/project_banner.svg)

![ROS 2 Humble](https://img.shields.io/badge/ROS_2-Humble-22314E) ![Python 3.10](https://img.shields.io/badge/Python-3.10-3776AB) ![Whisper](https://img.shields.io/badge/STT-Whisper_small.en-0891B2) ![AI Providers](https://img.shields.io/badge/AI-Echo%20%7C%20Ollama%20%7C%20Groq-6366F1) ![Simulation](https://img.shields.io/badge/Gazebo-Fortress-0D9488)

**A ROS 2 speech-interaction system combining microphone capture, local speech recognition, interchangeable LLM providers, spoken responses, and controlled motion across headless Gazebo and the iRobot Create 3 deployment architecture.**

This project builds on [ROS 2 Vision-Based Gesture Robot Control](https://github.com/YanhuiGao/ros2-vision-gesture-robot-control), introducing hearing, speaking, conversation orchestration and language-based robot commands. The earlier gesture-control packages remain in the workspace, but the two perception pipelines are **not fused**: voice mode does not listen to the camera, and gesture mode is not a voice-and-vision arbitration system.


**Shared workspace, independent project delivery.** A single ROS 2 source workspace and local Git repository support both robotics applications, while separate Python virtual environments, build/install/log directories, Git branches and remotes isolate their development and publication workflows. This engineering approach enables reuse of the existing robotics infrastructure without mixing application dependencies or overwriting the other project’s GitHub repository. See the [Shared Workspace and Multi-Remote Git Workflow](docs/development-workflow.md) for the architecture, configuration and reproducible development commands.

> **Deployment status:** This document describes the target integrated release. An asterisk (*) marks the physical robot path and launch commands awaiting implementation and hardware acceptance (M10). Existing voice, test and simulation paths are unchanged.

## Highlights

- **Two recording strategies:** fixed-duration microphone capture or adaptive WebRTC Voice Activity Detection (VAD), with RMS filtering, pre-roll and silence-based end-of-speech detection.
- **Local STT:** OpenAI Whisper `small.en` on a CPU-only Ubuntu laptop; the model is cached and reused, with optimized decoding and conservative no-speech filtering.
- **Three response providers:** deterministic Echo, local **Ollama** (`qwen2.5:0.5b`), and cloud **Groq** (`openai/gpt-oss-20b`).
- **ROS 2-native communication:** Topics move asynchronous text, status, and velocity data; Services trigger recording and speech playback. **No ROS 2 Actions are implemented in the current release.**
- **Conversation lifecycle:** readiness signals, heartbeats, timeouts and a half-duplex state machine orchestrate listening, transcription, reasoning, playback and motion.
- **Bounded voice motion:** a fixed command allowlist, deterministic authorization, heartbeat checks, maximum durations and zero-velocity shutdown behaviour.
- **Headless simulation:** `mode:=sim` starts the Gazebo Fortress server and ROS–Gazebo velocity/odometry bridges; `mode:=test` publishes velocity without launching Gazebo.

## System architecture

The primary pipeline is intentionally short. The Conversation Controller supervises the nodes but does not carry their audio or text messages.

![System Architecture](docs/images/system_architecture.svg)

`voice_motion` and the bridge are used only when motion is enabled. The bridge and Gazebo server are launched for `mode:=sim`, not `mode:=test`. See the separate [Topic, Service and Action diagrams](docs/architecture.md#ros-2-communication-diagrams) for exact interface names, message types and control paths.

### ROS 2 packages

| Package | Key nodes / resources | Responsibility |
|---|---|---|
| `hearing` | `recording_publisher`, `words_publisher` | ALSA capture, VAD and Whisper transcription |
| `hearing` | `response_node`, `conversation_controller`, `voice_motion` | Provider selection, intent routing, lifecycle and bounded motion |
| `speaking` | `speak_client`, `speaking_service` (executable `speak`) | Asynchronous speech request, gTTS synthesis and audio playback |
| `hearing_interfaces` | `srv/Speak.srv` | Custom speech service interface |
| `hearing_bringup` | `hearing.launch.py`, `conversation.launch.py`, `gazebo.launch.py`, `hearing.yaml` | Launch configuration and optional Gazebo bridges |

In addition, `vision`, `motion` and `gesture_bringup` remain as source packages inherited from the earlier project. They are not part of the hearing application's runtime pipeline.

## ROS 2 communication at a glance

**Topic-based data flow** (publish/subscribe):

![Topic Flow](docs/images/topic_flow.svg)

**Service-based request/response** (separate from Topics):

![Service Flow](docs/images/service_flow.svg)

The original independent **Core Echo** variant uses the same recording/transcription and `Speak` interfaces, but sends `/hearing/words` directly to `speak_client`; it does not require the conversation controller or LLM. It uses four independently started nodes; **`core_echo.launch.py` is not present**. For the detailed interface tables, including lifecycle Topics and the precise Service request/response sequence, see [Architecture](docs/architecture.md).

**ROS 2 Actions:** None are declared by these packages. Motion completion is reported via a Topic, and speech completion is returned by a Service; these are **not** Action feedback/results. An Action-based design is discussed in the architecture guide only as a possible future alternative.

## Development environment

| Component | Recorded development setup |
|---|---|
| Host | Ubuntu Server 22.04.5 LTS (headless) |
| ROS 2 | Humble |
| Python | 3.10.12; separate `ros2_hearing_venv` |
| CPU / memory | Intel Core i5-5200U, approximately 8 GB RAM; no dedicated GPU |
| Simulation | Gazebo Fortress / Ignition (`ign gazebo`) with `ros_gz_bridge` |
| Input / output | ALSA `plughw:CARD=PCH,DEV=0`, 16-kHz mono PCM recording, mpg123/ALSA playback |
| Speech recognition | Whisper `small.en`, CPU FP32, two inference threads |
| Speech synthesis | gTTS (network-dependent) |
| LLMs | Ollama `qwen2.5:0.5b`; Groq `openai/gpt-oss-20b` |

This is a **recorded working setup**, not a guaranteed clean-machine installation recipe. See [Setup Guide](docs/setup-guide.md) for packages, model downloads, build commands and configuration.

## Build and launch

### 1. Prepare a terminal

The commands below assume the repository is located at `~/ros2_ws` and its hearing packages have been built into the isolated overlay. **If your current terminal is already sourced, do not repeat these steps.**

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
source ~/ros2_builds/hearing/install/local_setup.bash
```

For a first-time build, see [Installation and Setup](docs/setup-guide.md). The generated `build/`, `install/` and `log/` trees are not tracked in Git; the separate hearing installation overlay **must remain installed** to run without rebuilding.

### 2. Run the application

All application scenarios use one launch entry point:

```bash
ros2 launch hearing_bringup hearing.launch.py
```

With no arguments, the robot listens continuously, detects speech boundaries automatically, transcribes locally and echoes the recognized text. Motion is disabled. To select another scenario, append only the parameters shown below; a dash means no override is needed.

| Scenario | `mode` | `llm` | Parameters to append |
|---|---|---|---|
| Voice Echo (default) | voice | echo | — |
| Local AI conversation | voice | ollama | `llm:=ollama` |
| Cloud AI conversation | voice | groq | `llm:=groq` |
| Motion interface testing | test | echo | `mode:=test` |
| Basic robot simulation | sim | echo | `mode:=sim` |
| Local AI robot simulation | sim | ollama | `mode:=sim llm:=ollama` |
| Cloud AI robot simulation | sim | groq | `mode:=sim llm:=groq` |
| Physical robot (Echo)* | robot | echo | `mode:=robot` |
| Physical robot (Ollama)* | robot | ollama | `mode:=robot llm:=ollama` |
| Physical robot (Groq)* | robot | groq | `mode:=robot llm:=groq` |
| Manual voice interaction | voice | echo | `conversation:=manual` |

`voice` disables motion; `test` publishes bounded velocity commands without launching Gazebo; `sim` launches the headless Gazebo server and bridges. `robot`* selects the physical `/cmd_vel` deployment path without Gazebo. The provider selection is independent of the operating mode. Stop with Ctrl+C before switching scenarios.

For example, to run cloud AI robot simulation:

```bash
ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=groq
```

### AI provider preparation

| Provider | Preparation | Inference location |
|---|---|---|
| Echo | No LLM setup | Local deterministic response |
| Ollama | Start Ollama and run `ollama pull qwen2.5:0.5b` | Local |
| Groq | Create an API key and export it | Cloud |

GroqCloud offers a free API tier for development within its usage limits. Register at [GroqCloud](https://console.groq.com/), create a key on the [API Keys page](https://console.groq.com/keys), and check the current [rate limits](https://console.groq.com/docs/rate-limits). Model availability and free quotas may change.

Enter the key in the launch terminal without displaying it:

```bash
read -rsp 'Groq API Key: ' GROQ_API_KEY
export GROQ_API_KEY
echo
```

Never commit credentials. Whisper and Ollama inference can run locally; gTTS still requires internet access.

### 3. Monitor communication and motion

In separate sourced terminals:

```bash
ros2 topic echo /hearing/status/conversation_state
ros2 topic echo /hearing/words
ros2 topic echo /cmd_vel_test
```

`/cmd_vel_test` measures **commanded** velocity; it is not odometry. In simulation mode, inspect actual simulated movement using:

```bash
ros2 topic echo /model/vehicle_blue/odometry --field twist.twist
ros2 topic echo /model/vehicle_blue/odometry --field pose.pose
```

The Ubuntu server runs headless. A compatible GUI client can attach to the running simulation server; `ign gazebo -g` is an option **only in a separately configured compatible GUI environment**. Windows GUI connectivity was not fully verified and should not be assumed automatically available. Avoid starting a second world/server.

### Advanced configuration and fine-tuning

All launch arguments have defaults. They are optional for normal operation; override them only to select a different scenario or fine-tune capture and provider settings.

| Argument | Default | Options / meaning |
|---|---|---|
| `mode` | `voice` | `voice`, `test`, `sim`, `robot`* |
| `llm` | `echo` | `echo`, `ollama`, `groq` |
| `conversation` | `continuous` | `continuous`, `manual` |
| `recording` | `vad` | `vad`, `fixed` |
| `duration` | `8.0` | Positive seconds; fixed recording length or VAD maximum |
| `ollama_model` | `qwen2.5:0.5b` | Locally installed model |
| `ollama_base_url` | `http://localhost:11434` | Ollama endpoint |
| `groq_model` | `openai/gpt-oss-20b` | Cloud model identifier |

```bash
ros2 launch hearing_bringup hearing.launch.py --show-args
```

To trigger one turn in manual conversation mode:

```bash
ros2 launch hearing_bringup hearing.launch.py conversation:=manual
# From another sourced terminal:
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

## Core Echo — independent pipeline diagnostics

The four-node pipeline isolates audio capture, transcription and speech playback from AI reasoning and lifecycle orchestration. It is useful for component-level troubleshooting.

![Core Echo](docs/images/core_echo.svg)

| Terminal | Component | Diagnostic purpose |
|---|---|---|
| 1 | `speaking_service` | Synthesis and playback |
| 2 | `speak_client` | Text-to-service forwarding |
| 3 | `words_publisher` | Whisper transcription |
| 4 | `recording_publisher` | Microphone capture |
| 5 | Trigger CLI | Initiate a recording |

See [independent node execution](docs/user-guide.md#independent-node-execution) for the exact commands. For normal operation use the unified launch instead.

## Voice commands and semantic routing

The system automatically routes recognized natural language rather than requiring a separate chat or command mode for each utterance. In motion-enabled modes, a hybrid decision pipeline combines deterministic recognition with LLM-based semantic interpretation. The user does not need to select the intent manually.

![Semantic Routing](docs/images/semantic_routing.svg)

| Language category | Illustrative input | Decision mechanism |
|---|---|---|
| Conversation | What is artificial intelligence? | LLM generates a spoken answer |
| Direct motion | Move forward; turn left | Deterministic command recognition |
| Indirect motion request | Could you move closer? | LLM proposes FORWARD; original wording must authorize it |
| Safety implication | There is a rock ahead. | Safety rules recognize the reported hazard and request STOP; LLM can also classify safety intent for other phrasing |
| Ambiguous request | Move over there. | Clarification without movement |
| Question about motion | How do you turn left? | Conversation, not a movement authorization |

These are illustrative inputs, not a lookup table of scripted answers. Direct commands and recognized hazard patterns are intentionally rule-based; other inputs can be interpreted by Ollama or Groq. Echo does not perform LLM classification. A reported rock is a language-based safety signal, not sensor detection or evidence of autonomous obstacle avoidance.

The LLM returns structured `intent`, `command`, `reason`, and `response` fields. The supported intents are `SAFETY_STOP`, `MOTION`, `CONVERSATION`, and `CLARIFICATION`. A model cannot set arbitrary velocity, distance or trajectory. Non-STOP movement must pass deterministic authorization against the original utterance and receive fresh controller authorization. See [semantic intent and motion authorization](docs/architecture.md#semantic-intent-and-motion-authorization).

### Motion bounds

| Behaviour | `test` mode | `sim` mode |
|---|---:|---:|
| Linear speed | 0.10 m/s | **0.50 m/s** (launch override) |
| Angular speed | 0.50 rad/s | 0.50 rad/s |
| FORWARD | 5 s | 5 s |
| BACKWARD | 3 s | 3 s |
| LEFT / RIGHT | 3.14 s | 3.14 s |
| Velocity publishing | 10 Hz | 10 Hz |
| Controller heartbeat timeout | 0.5 s | 0.5 s |

The simulation override is set in `conversation.launch.py`: the YAML default `linear_speed: 0.1` does **not** describe actual `mode:=sim` linear speed. Test and simulation publish to `/cmd_vel_test`; the target robot mode publishes to `/cmd_vel`. STOP, motion expiry and lost controller authorization attempt to publish zero velocity.

> **Safety boundary:** This is a robotics research and development prototype, not a certified emergency-stop or obstacle-avoidance system. The microphone does not continuously listen during playback/motion; spoken STOP cannot be used as a guaranteed instantaneous brake. Physical deployment acceptance remains pending.

### Physical robot deployment

![Motion deployment](docs/images/motion_deployment.svg)

The Create 3 deployment uses the same speech, AI and motion nodes as simulation, with direct ROS 2 Twist output on `/cmd_vel`. The physical path requires an explicit robot-mode selection, compatible DDS discovery, exclusive velocity publisher ownership and verified robot-side command timeout and independent stop controls. The design retains a 0.10 m/s maximum linear speed and 0.50 rad/s maximum angular speed; initial hardware commissioning uses shorter, slower movements.

## Performance and validation

The development history includes multiple speech, audio and ROS integration test runs. These are historical observations, **not a freshly executed full regression after the final four source edits**.

| Observation | Recorded result | Interpretation |
|---|---:|---|
| Whisper `small.en`, five completed Echo turns | ~4.30 s mean STT inference | STT-only mean, not full conversational latency |
| Earlier `small.en` configuration | ~6.56 s mean inference | Different utterances/conditions; not a controlled comparison |
| Intermediate optimized prompt | ~4.15 s mean inference | Historical run; no formal WER conclusion |
| Latest Groq + Gazebo conversational turn | STT ~6.27 s; provider ~0.52 s | One observed turn; not an overall throughput benchmark |
| Headless Gazebo Server / bridges | Startup observed | Does not establish verified Windows GUI movement |
| Latest Ollama simulation attempt | Did not respond | Root cause not established |

Earlier fixed-recording versus adaptive-VAD observations are shown in [Latency comparison](docs/images/latency_comparison.svg). The runs used **different utterances and playback lengths** and should not be interpreted as a controlled percentage improvement. Additional historical unit-test evidence, known unknowns and acceptance limitations are recorded in [Testing and Validation](docs/testing.md).

## Repository layout

```text
ros2-hearing-speaking-llm-integration/
├── README.md
├── .gitignore
├── requirements-hearing.txt
├── constraints-hearing.txt
├── requirements-gesture.txt                 # inherited gesture environment
├── simulation/worlds/diff_drive.sdf
├── docs/
│   ├── architecture.md                     # topic / service / action diagrams
│   ├── setup-guide.md
│   ├── user-guide.md
│   ├── testing.md
│   ├── development-workflow.md            # shared workspace and multi-remote Git
│   └── images/                             # all project visuals in one directory
└── src/
    ├── hearing/                            # recording, Whisper, response, safety, controller
    │   └── requirements-vad.txt
    ├── speaking/                           # Speak client/server, gTTS, playback
    ├── hearing_interfaces/                 # Speak.srv
    ├── hearing_bringup/                    # three launch files + hearing.yaml
    ├── vision/                             # inherited gesture project
    ├── motion/                             # inherited gesture project
    └── gesture_bringup/                    # inherited gesture project
```

All visual assets are stored in `docs/images/`. Generated build artifacts, credentials and local models are excluded from Git.

## Design choices and limitations

- **Separate processes and ROS interfaces:** modular nodes permit selective testing and make the data path inspectable using `ros2 topic` and `ros2 service` CLI commands.
- **Services for bounded operations:** the recording trigger and `Speak` request each return a response. Voice motion uses Topics and internal lifecycle state, **not** ROS Actions.
- **Conservative motion authorization:** LLM classification is advisory, with deterministic command validation against the actual recognized words. A model cannot choose raw Twist values.
- **Network dependencies remain:** Whisper inference and Ollama can run locally, but gTTS and Groq need external services.
- **English-focused STT:** low volume, accent, room noise and VAD timing may affect recognition; no controlled word-error-rate study is available.
- **Operational restrictions:** only one half-duplex turn at a time, no separate barge-in listener, no obstacle sensors and no cross-node turn correlation ID.
- **Reproducibility:** package constraints and setup notes describe the working Ubuntu machine. A completely clean-machine deployment and the final post-change full test suite were not independently verified.

## Documentation

| Document | Purpose |
|---|---|
| [Architecture and ROS interfaces](docs/architecture.md) | Clear diagrams for Topics, Services, and unimplemented Actions; node responsibilities, lifecycle and motion safeguards |
| [Installation and Setup](docs/setup-guide.md) | Python, ROS 2, ALSA, models, Gazebo, build and troubleshooting |
| [User Guide](docs/user-guide.md) | Modes, spoken commands, Core Echo, CLI diagnostics and demonstrations |
| **[Development Architecture and Git Workflow](docs/development-workflow.md)** | Shared workspace, isolated environments, independent GitHub repositories and safe publication workflow |
| [Testing and Validation](docs/testing.md) | Historical evidence, benchmark interpretation and remaining gaps |

## Acknowledgements

Special thanks to Professor Ali Mohamed Ali for his valuable guidance and technical insights throughout the development of this robotics project.
