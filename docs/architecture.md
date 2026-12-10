# Architecture and ROS 2 Communication

This guide documents the **implemented** hearing/speaking graph and distinguishes **Topics**, **Services** and **Actions**. It is based on the checked-in `hearing`, `speaking`, `hearing_interfaces`, and `hearing_bringup` source and the later locally confirmed Whisper/Gazebo changes. ROS 2 namespaces are `/hearing` unless a topic is absolute.

> **Deployment status:** Create 3 paths marked * describe the target release; implementation and hardware acceptance are pending.

## 1. Simplified node architecture

The main diagram deliberately shows **functions**, not every coordination Topic. Read it together with the interface-specific diagrams below.

![System Architecture](images/system_architecture.svg)

The `conversation_controller` **coordinates** the six mandatory application nodes and optional `voice_motion`. In `voice` mode there is no motion node or Gazebo bridge. `test` adds motion but does not start Gazebo. `sim` adds motion, a headless Gazebo server and velocity/odometry bridges. The inherited gesture nodes (`vision`, `motion`, `gesture_bringup`) are not included in this graph.

| Runtime component | ROS package | Responsibilities |
|---|---|---|
| `recording_publisher` | hearing | Captures WAV audio via ALSA; supports fixed or VAD recording; publishes file path |
| `words_publisher` | hearing | Loads Whisper once, transcribes in a worker thread, publishes text |
| `response_node` | hearing | Invokes Echo/Ollama/Groq; checks safety and command authorization; publishes speech/motion requests |
| `conversation_controller` | hearing | Starts and sequences turns; tracks readiness, heartbeat, stage deadlines and outcomes |
| `speak_client` | speaking | Converts response text to asynchronous `Speak` requests |
| `speaking_service` | speaking | Synthesizes MP3 via gTTS; validates and plays audio via ALSA |
| `voice_motion` | hearing | Optional bounded Twist publisher, motion status and watchdog |
| `hearing_bringup` | launch/config | Wires runtime nodes and optional simulation |
| `hearing_interfaces` | interfaces | Declares `Speak.srv` |

## ROS 2 communication diagrams

### 2.1 Topics — asynchronous publisher/subscriber links

These **solid arrows** are ROS 2 Topic delivery, not Service calls. To keep the diagram legible, lifecycle coordination is shown separately.

![Topic Flow](images/topic_flow.svg)

`/hearing/recording` carries a **reference/path to a recorded WAV**, not an audio byte stream; `words` and `response` contain text. Motion-related arrows are absent in the default voice-only mode. The ROS→Gazebo velocity bridge exists only in `sim` mode.

| Topic | Type | Publisher → subscriber | Description |
|---|---|---|---|
| `/hearing/recording` | `std_msgs/msg/String` | recording_publisher → words_publisher (also observed by controller) | Recorded WAV file path |
| `/hearing/words` | `std_msgs/msg/String` | words_publisher → response_node | Recognized English text |
| `/hearing/response` | `std_msgs/msg/String` | response_node → speak_client | Response text for TTS |
| `/hearing/motion_command` | `std_msgs/msg/String` | response_node → voice_motion | One of FORWARD, BACKWARD, LEFT, RIGHT, STOP |
| `/hearing/motion_result` | `std_msgs/msg/String` | voice_motion → response_node | STARTED, COMPLETED, STOPPED and error results |
| `/cmd_vel_test` | `geometry_msgs/msg/Twist` | voice_motion → velocity bridge or CLI | Commanded linear/angular velocity |
| `/model/vehicle_blue/odometry` | `nav_msgs/msg/Odometry` | Gazebo → odometry bridge → ROS 2 | Simulated velocity and pose; `sim` only |

The independent **Core Echo** mode routes `/hearing/words` directly from `words_publisher` to `speak_client` rather than through `response_node`.

### 2.2 Coordination Topics — readiness and state

```mermaid
flowchart LR
    R[recording / STT / response / speak / motion nodes] -->|status/*_ready · Bool| C[conversation_controller]
    R -->|status/turn_result · String| C
    C -->|status/controller_heartbeat · String| X[response_node]
    C -->|status/controller_heartbeat · String| M[voice_motion]
    C -->|status/conversation_state · String| O[monitoring / CLI]
```

- Readiness Topics use reliable, transient-local QoS so late subscribers receive the most recent readiness state.
- Lifecycle events are emitted on `/hearing/status/turn_result`, e.g. `stt_completed`, `response_completed`, `speaking_completed`, `motion_completed` and corresponding failures.
- The heartbeat carries the controller's current state (not a velocity command). `voice_motion` requires a **fresh `MOVING` heartbeat** before nonzero output and stops if authorization is lost.
- A `/hearing/status/conversation_state` subscription shows state transitions while debugging. This is distinct from the heartbeat Topic.

### 2.3 Services — request and response

![Service Flow](images/service_flow.svg)

| Service | Type | Client → server | Behaviour |
|---|---|---|---|
| `/hearing/record_once` | `std_srvs/srv/Trigger` | CLI → conversation_controller | Requests one turn in manual mode; returns immediate acceptance/rejection |
| `/hearing/record_once_internal` | `std_srvs/srv/Trigger` | conversation_controller → recording_publisher | Starts a recording worker; immediate response is not the final transcription |
| `/hearing/speak` | `hearing_interfaces/srv/Speak` | speak_client → speaking_service | Sends text for synthesis/playback and receives a completion/error status |

The custom service definition is exactly:

```srv
string words
---
string response
```

The `Speak` client uses an **asynchronous ROS 2 Service call**. Asynchronous does **not** turn it into a ROS Action; the server returns one final Service response. In the four-node Core Echo variant, the recording node exposes `/hearing/record_once` directly instead of the controller doing so.

### 2.4 Actions — not implemented

```mermaid
flowchart LR
    A[Current release] --> B[Topics: data, commands, status]
    A --> C[Services: record trigger, speech playback]
    A -.-> D[ROS 2 Actions: NOT IMPLEMENTED]
```

There is **no Action Server, Action Client, action definition or ROS 2 Action goal/feedback/result flow** in this repository's hearing/speaking implementation. In particular, `/hearing/motion_result` is a **String Topic**, not an Action result. It would be inaccurate to draw a `MoveRobot.action` or `Speak.action` as if it were shipped. An Action might be suitable in a future revision for long-running, cancellable robot manoeuvres with feedback, but that is a *proposal*, not current functionality.

## 3. Core Echo vs coordinated conversation

**Independent four-node pipeline (without an LLM or controller):**

![Core Echo](images/core_echo.svg)

In this configuration, `recording_publisher` itself provides the manual `record_once` Service. The four executables can be started with individual `ros2 run` commands; see the [README Core Echo section](../README.md#core-echo--independent-pipeline-diagnostics). No `core_echo.launch.py` exists.

**Coordinated application:** six mandatory ROS nodes: recording_publisher, words_publisher, response_node, speak_client, speaking_service and conversation_controller. The controller creates and supervises turns; the response node selects the provider. The optional seventh ROS node is voice_motion. Gazebo and its bridges add separate simulation processes when `mode:=sim`.

## 4. Audio capture and STT

The ALSA backend captures 16-kHz, mono, 16-bit PCM audio. Fixed mode records for the configured duration; VAD mode uses WebRTC VAD, minimum RMS energy, three consecutive speech frames for onset, ~0.3-s pre-roll, 0.3-s minimum speech and a 0.8-s silence threshold, subject to an eight-second capture limit. These settings control the **capture stage**, not an LLM response timeout.

Whisper `small.en` is loaded once into a CPU-only model, reused across turns and run on a background worker with two CPU threads and FP32 inference. Local final changes use greedy decoding, `sample_len=64`, `condition_on_previous_text=False`, and a robot-domain initial prompt. Segment metadata is filtered at `no_speech_prob >= 0.6` and `avg_logprob < -1.0`; this reduces low-confidence outputs but can also discard quiet valid speech. 

## Semantic intent and motion authorization

```mermaid
flowchart TD
    X[response_node] --> D{Provider}
    D --> E[Echo: deterministic]
    D --> O[Ollama: local /api/chat]
    D --> G[Groq: cloud /chat/completions]
```

Voice-only mode asks the configured provider to generate a conversational response. Motion-enabled modes process text in a safety-first order:

![Semantic Routing](images/semantic_routing.svg)

The four required JSON fields are `intent`, `command`, `reason`, `response`. The supported intents are `SAFETY_STOP`, `MOTION`, `CONVERSATION`, `CLARIFICATION`; valid commands are `FORWARD`, `BACKWARD`, `LEFT`, `RIGHT`, `STOP` and `NONE` where appropriate. Output shape, lengths and values are validated by `semantic_intent.py`. Even when an LLM suggests `MOTION`, the original recognized speech must match a deterministic motion-request pattern. Non-STOP movement must receive fresh controller authorization.

Language-based “rock ahead” detection is **not sensor obstacle detection**. Local Ollama performance is hardware/model-dependent and its latest attempted simulation run failed to respond; that cause was not diagnosed.

## 6. Conversation lifecycle

![Lifecycle](images/lifecycle.svg)

This is the **primary** lifecycle only; not every timeout/exception edge is drawn. The controller tracks readiness and receives turn events. In the `MOVING` stage, it waits independently for motion completion **and** spoken feedback completion before starting another recording turn. The system is **half-duplex**: it does not provide continuous barge-in listening during playback. A `STOP` utterance must be recorded and transcribed before it can be processed and therefore is not a hard real-time emergency-stop mechanism.

## 7. Motion and Gazebo

In the public launch file, `voice` disables motion, `test` enables dry-run output, and `sim` enables the same output **plus** headless Gazebo/bridges. The target `robot` mode selects direct Create 3 output.

![Motion Deployment](images/motion_deployment.svg)

The world is `simulation/worlds/diff_drive.sdf`, loaded by `gazebo.launch.py`. In the final local change, Gazebo is launched with `ign gazebo -s -r` (server-only). The tracked `main` branch before that change used `ign gazebo -r`; the finalized repository must include the local change. The Windows-side GUI setup and its connection to the server remain environment-specific and were not fully validated.

| Safeguard | `test` | `sim` |
|---|---|---|
| Motion topic | `/cmd_vel_test` | `/cmd_vel_test` → bridge |
| Linear speed | 0.10 m/s | **0.50 m/s** from launch override |
| Angular speed | 0.50 rad/s | 0.50 rad/s |
| Forward / backward / turn duration | 5 / 3 / 3.14 seconds | 5 / 3 / 3.14 seconds |
| Twist publication | 10 Hz | 10 Hz |
| Heartbeat freshness | ≤ 0.5 s and `MOVING` | ≤ 0.5 s and `MOVING` |
| Simulation environment | None | Gazebo Server + velocity/odometry bridges |

The target robot mode explicitly authorizes `dry_run=false` and selects `/cmd_vel`; the current pre-integration source still rejects that configuration. STOP, duration expiry, stale heartbeat, invalid commands and normal shutdown lead to zero-velocity requests where the ROS runtime is available. That is a **software safeguard**, not a certified emergency-stop.

## 8. Operational boundaries and validation

Historical ROS, STT, speaking and integration tests are recorded in [Testing and Validation](testing.md). They are not proof of a post-final-edit full regression. The five-turn `small.en` Echo sample averaged ~4.30 seconds of inference, not complete turn latency or accuracy. Headless server and bridge startup were observed. Groq conversation ran successfully in a later simulation demonstration. Final Windows Gazebo GUI motion, physical robot motion and latest Ollama responsiveness were **not independently established**.

**Next implementation improvements (not shipped):** formal Action interfaces for cancellable motion, persistent turn IDs, independent emergency-stop sensing, controlled WER benchmarks, offline TTS alternative . These should not be represented as current ROS endpoints.

[README](../README.md) · [Setup](setup-guide.md) · [User Guide](user-guide.md) · [Testing](testing.md)

## Physical deployment architecture

![Motion deployment](images/motion_deployment.svg)

Robot mode uses direct Twist output, no Gazebo bridge, and the same controller authorization. Physical command timeout, exclusive publisher ownership and independent stopping must be verified before operation.
