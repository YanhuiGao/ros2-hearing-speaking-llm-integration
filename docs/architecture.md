# System Architecture

The ROS 2 Intelligent Voice-Controlled Robot integrates
speech perception, hybrid LLM inference, semantic intent
routing, and safety-constrained motion control.

## 1. Package Architecture

| Package | Responsibility |
|---|---|
| hearing_interfaces | Custom Speak service interface |
| hearing | Audio recording, STT, AI response, conversation and motion control |
| speaking | Speech synthesis, playback and asynchronous service client |
| hearing_bringup | Unified launch entry and YAML configuration |

The application separates speech perception, AI reasoning,
conversation coordination, and motion execution into
independent ROS 2 components.

## 2. Application Data Flow

```mermaid
flowchart TD
    A[Microphone] --> B[Recording Publisher]
    B -->|recording| C[Words Publisher]
    C -->|words| D[Response Node]
    D --> E{Response Routing}
    E -->|Conversation| F[Selected Provider]
    E -->|Authorized Motion| G[Voice Motion]
    F -->|response| H[Speak Client]
    G -->|motion_result| D
    D -->|Motion Feedback| H
    H -->|Speak Service| I[Speaking Service]
    I --> J[Speaker]
    G --> K[/cmd_vel_test/]
    L[Conversation Controller] -.-> B
    L -.-> D
    L -.-> G
    H -.-> L
```

The unified application runs six nodes in voice mode
and seven nodes when dry-run motion is enabled.

The independent Core Echo application uses four nodes
without the response node or conversation controller.

## 3. Node Responsibilities

| Node | Responsibility |
|---|---|
| recording_publisher | ALSA capture, fixed recording and adaptive VAD |
| words_publisher | Whisper transcription and no-speech filtering |
| response_node | Provider selection, semantic routing and motion authorization |
| speak_client | Asynchronous speech service requests |
| speaking_service | gTTS synthesis and ALSA playback |
| conversation_controller | Readiness, state transitions and turn coordination |
| voice_motion | Bounded velocity commands and motion safeguards |

## 4. Speech Processing

Audio is captured as 16 kHz mono PCM using ALSA.

Two recording modes are supported:

- Fixed-duration recording.
- Adaptive recording using WebRTC VAD.

The VAD implementation combines speech classification,
RMS filtering, consecutive-frame onset detection,
pre-roll buffering, and silence-based termination.

Whisper base.en runs locally using CPU-only PyTorch.
The model is loaded once and reused across turns.
Transcription runs in a background worker.

Segment-level no-speech probabilities and average
log probabilities are used to reject uncertain output.

> [!NOTE]
> Conservative speech filtering reduces unwanted
> transcriptions but may also reject quiet or short speech.

## 5. Hybrid LLM Architecture

```mermaid
flowchart LR
    A[Response Node] --> B[Provider Interface]
    B --> C[Echo Provider]
    B --> D[Ollama Provider]
    B --> E[Groq Provider]
    D --> F[Local LLM]
    E --> G[Cloud LLM API]
```

| Provider | Execution | Default Model |
|---|---|---|
| Echo | Deterministic local response | Not applicable |
| Ollama | Local HTTP inference | qwen2.5:0.5b |
| Groq | Cloud HTTP inference | openai/gpt-oss-20b |

The provider abstraction separates response generation
from ROS 2 communication and motion execution.

Ollama and Groq support structured semantic intent
generation when motion mode is enabled.

## 6. Semantic Intent Routing

```mermaid
flowchart TD
    A[Recognized Speech] --> B{Safety Rule Match?}
    B -->|Yes| C[STOP]
    B -->|No| D{Direct Motion Command?}
    D -->|Yes| E[Authorized Command]
    D -->|No| F{Semantic Provider Available?}
    F -->|No| G[Standard Response]
    F -->|Yes| H[LLM Structured Intent]
    H --> I{Valid JSON and Intent?}
    I -->|No| J[Clarification]
    I -->|Yes| K{Intent Category}
    K -->|SAFETY_STOP| C
    K -->|MOTION| L{Deterministic Authorization}
    L -->|Accepted| E
    L -->|Rejected| J
    K -->|CONVERSATION| M[Spoken Response]
    K -->|CLARIFICATION| J
```

This routing applies when motion is enabled.
Voice-only mode uses standard provider responses.

The semantic interface uses four fields:

```json
{
    "intent": "MOTION",
    "command": "FORWARD",
    "reason": "The user requests forward movement.",
    "response": "Forward movement requested."
}
```

Supported intent categories:

| Intent | Behavior |
|---|---|
| SAFETY_STOP | Request STOP |
| MOTION | Validate and authorize a motion command |
| CONVERSATION | Generate a spoken response |
| CLARIFICATION | Request clarification without moving |

> [!IMPORTANT]
> The LLM cannot directly generate robot velocity,
> movement duration, or ROS 2 topic names.
> Motion commands are constrained by an allowlist.
> Non-STOP semantic motion requests must also pass
> deterministic authorization against the original speech.

Motion feedback is generated from controller results,
rather than relying on the LLM to claim that movement
has occurred.

## 7. Conversation State Machine

```mermaid
stateDiagram-v2
    [*] --> INITIALIZING
    INITIALIZING --> IDLE: Components ready
    IDLE --> INITIALIZING: Readiness lost
    IDLE --> LISTENING: Start turn
    LISTENING --> TRANSCRIBING: Audio recorded
    TRANSCRIBING --> THINKING: Text recognized
    THINKING --> SPEAKING: Response generated
    THINKING --> MOVING: Motion requested
    LISTENING --> COOLDOWN: No speech
    TRANSCRIBING --> COOLDOWN: No valid text
    THINKING --> COOLDOWN: Response failure
    SPEAKING --> COOLDOWN: Speech completed
    MOVING --> COOLDOWN: Motion and speech completed
    COOLDOWN --> IDLE: Ready for next turn
    INITIALIZING --> ERROR: Startup timeout
    LISTENING --> ERROR: Recording failure
    TRANSCRIBING --> ERROR: STT failure
    THINKING --> ERROR: Stage timeout
    SPEAKING --> ERROR: Speech failure
    MOVING --> ERROR: Motion or speech failure
    ERROR --> SHUTDOWN: Application exit
```

The controller coordinates readiness signals,
heartbeats, asynchronous events, and stage timeouts.

Manual mode starts a turn through a ROS 2 service.
Continuous mode automatically starts the next turn
after cooldown and readiness checks.

Recording and playback are coordinated using
a half-duplex interaction model.

The diagram shows the primary transitions rather
than every failure and shutdown path.

## 8. Concurrent Motion and Speech

```mermaid
sequenceDiagram
    participant R as Response Node
    participant C as Conversation Controller
    participant M as Voice Motion
    participant S as Speaking Pipeline

    R->>C: motion_requested
    C->>C: Enter MOVING
    C-->>R: MOVING heartbeat
    C-->>M: MOVING heartbeat
    R->>M: Authorized command
    M->>M: Publish nonzero Twist
    M-->>R: STARTED
    R->>S: Spoken motion feedback
    par Motion execution
        M->>M: Publish velocity at 10 Hz
        M->>M: Publish zero velocity
        M-->>R: COMPLETED
        R-->>C: motion_completed
    and Speech execution
        S->>S: Synthesize and play audio
        S-->>C: speaking_completed
    end
    C->>C: Enter COOLDOWN
```

For movement commands, the conversation controller
independently tracks motion completion and speech
completion before starting another turn.

STOP follows a separate confirmation path and
does not require nonzero velocity publication.

Speech and motion can execute concurrently, although
network synthesis latency may delay audible feedback.

## 9. ROS 2 Interfaces

### Topics

| Topic | Message Type | Purpose |
|---|---|---|
| /hearing/recording | std_msgs/msg/String | Recorded audio reference |
| /hearing/words | std_msgs/msg/String | Recognized speech |
| /hearing/response | std_msgs/msg/String | Text for speech synthesis |
| /hearing/motion_command | std_msgs/msg/String | Authorized motion command |
| /hearing/motion_result | std_msgs/msg/String | Motion execution status |
| /hearing/status/turn_result | std_msgs/msg/String | Conversation lifecycle events |
| /hearing/status/conversation_state | std_msgs/msg/String | Current conversation state |
| /hearing/status/controller_heartbeat | std_msgs/msg/String | Controller state heartbeat |
| /cmd_vel_test | geometry_msgs/msg/Twist | Dry-run velocity output |

Component readiness is published through Bool messages
under `/hearing/status/`, using reliable transient-local
QoS.

### Services

| Service | Type | Purpose |
|---|---|---|
| /hearing/record_once | std_srvs/srv/Trigger | Start a conversation or Core Echo recording |
| /hearing/record_once_internal | std_srvs/srv/Trigger | Internal recording trigger |
| /hearing/speak | hearing_interfaces/srv/Speak | Speech synthesis and playback |

The Speak service accepts text and returns an
execution status.

## 10. Motion Control and Safety

| Mechanism | Configuration |
|---|---|
| Command allowlist | FORWARD, BACKWARD, LEFT, RIGHT, STOP |
| Linear velocity | 0.10 m/s |
| Angular velocity | 0.50 rad/s |
| Forward duration | 5 seconds |
| Backward duration | 3 seconds |
| Turn duration | 3.14 seconds |
| Velocity publishing | 10 Hz |
| Controller heartbeat timeout | 0.5 seconds |
| Motion request timeout | 8 seconds |
| Motion authorization | Fresh MOVING controller state |
| Dry-run output | /cmd_vel_test |

Motion is bounded by configured durations and
controller-state validation.

STOP commands, expired motion durations, and stale
controller heartbeats cause zero-velocity output
during normal runtime operation.

> [!WARNING]
> The current application supports dry-run motion only.
> It does not automatically launch Gazebo or connect
> to a physical robot.
>
> Semantic safety detection interprets user speech.
> It is not physical obstacle detection or a certified
> emergency-stop system.

## 11. Current Limitations

- English-only speech recognition.
- No formal speech recognition accuracy benchmark.
- Limited semantic capability of the local 0.5B model.
- Internet dependency for gTTS and Groq.
- No simultaneous listening during speech or motion.
- No real-time spoken emergency interruption.
- No explicit turn identifiers for cross-node events.
- No validated physical robot voice-control operation.

The application is an educational robotics and AI
engineering prototype, not a production safety system.

## Related Documentation

- [Project Overview](../README.md)
- [Installation and Setup](setup-guide.md)
- [User Guide](user-guide.md)
