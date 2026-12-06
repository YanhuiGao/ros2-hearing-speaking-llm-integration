# Speech Recognition Implementation

## 1. Overview

The speech recognition subsystem converts recorded audio into text using a locally hosted OpenAI Whisper model. It integrates with the asynchronous audio recording subsystem through ROS 2 topics and provides readiness monitoring, structured error handling, and transcription outcome reporting.

The implementation prioritizes offline inference, resource efficiency, predictable lifecycle management, and modular integration with downstream conversational components.

## 2. Architecture

```mermaid
flowchart TD
    A[Manual Recording Request] --> B[RecordingPublisher]
    B --> C[AudioRecorder]
    C --> D[Validated WAV File]
    D --> E["/hearing/recording"]
    E --> F[WordsPublisher]
    F --> G[Single-Worker Executor]
    G --> H[SpeechRecognizer]
    H --> I[WAV Validation]
    I --> J[Whisper Inference]
    J --> K[No-Speech Filtering]
    K --> L{Transcription Outcome}
    L -->|Valid text| M["/hearing/words"]
    L -->|Completed| N[stt_completed]
    L -->|No speech| O[stt_no_text]
    L -->|Failure| P[stt_failed]
    N --> Q["/hearing/status/turn_result"]
    O --> Q
    P --> Q
    F --> R["/hearing/status/stt_ready"]
```

The subsystem separates speech recognition logic from ROS 2 communication and lifecycle management.

| Component | Responsibility |
|---|---|
| `AudioUtils` | WAV format and integrity validation |
| `SpeechRecognizer` | Model loading, inference, result validation, and no-speech filtering |
| `TranscriptionResult` | Structured transcription output and performance metrics |
| `WordsPublisher` | ROS 2 communication, asynchronous execution, readiness monitoring, and outcome reporting |
| `HearingError` | Structured application-level error reporting |

## 3. Model Configuration

The subsystem uses the English-only Whisper `base.en` model with CPU inference.

| Parameter | Default |
|---|---|
| model_name | base.en |
| device | cpu |
| cpu_threads | 2 |
| model_cache_directory | ~/.cache/whisper |
| stt_language | en |
| fp16 | false |
| temperature | 0.0 |
| sample_rate | 16000 |
| channels | 1 |

The model contains approximately 71.8 million parameters. The cached checkpoint occupies approximately 145 MB.

The model is loaded once during node initialization and reused across transcription requests. A model-loading lock prevents concurrent initialization, while a separate inference lock prevents overlapping inference operations within the same recognizer instance.

The checkpoint must already exist in the configured cache directory. Runtime model loading does not automatically download missing checkpoints.

Inference runs in evaluation mode using PyTorch inference mode. Conditioning on previous text is disabled to reduce unwanted repetition across transcription segments.

## 4. SpeechRecognizer Interface

The `SpeechRecognizer` class encapsulates model management and speech-to-text processing independently of ROS 2.

| Interface | Responsibility |
|---|---|
| `load_model()` | Load and initialize the cached Whisper model |
| `transcribe(file_path)` | Validate audio and execute transcription |
| `is_ready` | Report model availability |
| `model_load_duration` | Report model initialization duration |

The transcription operation returns an immutable `TranscriptionResult` containing:

- `text`: normalized transcription text.
- `audio_duration`: validated audio duration in seconds.
- `inference_duration`: Whisper processing duration in seconds.
- `real_time_factor`: inference duration divided by audio duration.
- `has_text`: whether the normalized transcription contains text.

The recognizer does not modify or delete input audio files.

## 5. Audio Validation

Input audio is validated before inference.

The supported format is uncompressed PCM WAV with a sample rate of 16 kHz, one channel, and a 16-bit sample width.

Validation checks include file existence, regular-file status, WAV metadata, frame count, and audio payload integrity.

Missing, malformed, unsupported, or incomplete audio files are rejected before model inference.

## 6. No-Speech Filtering

Whisper can occasionally produce transcription text from silence or background noise.

The implementation applies a post-inference filter using Whisper segment-level `no_speech_prob` metadata.

The configured probability threshold is 0.7.

A nonempty transcription is suppressed when all returned segments have valid no-speech probabilities greater than or equal to the threshold.

Missing or malformed segment metadata is handled conservatively rather than automatically discarding recognized text.

The threshold was selected through empirical testing of normal speech, quiet speech, short utterances, background noise, and digital silence.

This mechanism is a post-inference filter, not a voice activity detection system. It does not reduce the amount of audio processed by Whisper or guarantee the elimination of hallucinated text.

## 7. ROS 2 Communication

The `WordsPublisher` node operates within the `/hearing` namespace.

| Interface | Type | Direction |
|---|---|---|
| `/hearing/recording` | std_msgs/msg/String | Subscription |
| `/hearing/words` | std_msgs/msg/String | Publisher |
| `/hearing/status/stt_ready` | std_msgs/msg/Bool | Publisher |
| `/hearing/status/turn_result` | std_msgs/msg/String | Publisher |

Recording paths, recognized text, and outcome events use reliable, volatile QoS with a KEEP_LAST depth of 10.

Readiness messages use reliable, transient-local QoS with a KEEP_LAST depth of 1.

The readiness heartbeat is published at a default interval of one second.

Readiness represents component availability and resource safety. It does not indicate whether the transcription worker is currently busy.

## 8. Asynchronous Execution

Speech recognition is executed through a single-worker `ThreadPoolExecutor`.

The recording subscription callback validates component availability, reserves the transcription slot, and submits work to the background executor.

A result timer checks the transcription future every 50 milliseconds. Completed results are processed by the ROS 2 executor rather than directly published from the background worker.

This design keeps ROS 2 callbacks responsive while CPU-intensive inference runs in the background.

Overlapping transcription requests are rejected while the worker is busy. The current implementation does not maintain a pending-request queue.

## 9. Transcription Outcomes

| Outcome | Meaning |
|---|---|
| `stt_completed` | Transcription completed with nonempty text |
| `stt_no_text` | Transcription completed without usable text |
| `stt_failed` | An accepted transcription request failed |

Recognized text is published only when a nonempty transcription is available.

Requests rejected because the component is busy, unavailable, or shutting down do not produce an additional transcription outcome event.

## 10. Error Handling

The subsystem uses structured `HearingError` exceptions to distinguish configuration, model-loading, audio-validation, and transcription failures.

| Error Code | Description |
|---|---|
| INVALID_PARAMETER | Invalid configuration or input parameter |
| INVALID_CONFIG | Invalid model-cache configuration or missing checkpoint |
| MODEL_LOAD_FAILED | Whisper model initialization failed |
| MODEL_NOT_READY | Transcription attempted before model initialization |
| FILE_NOT_FOUND | Input audio file does not exist |
| INVALID_WAV | Unsupported or malformed audio file |
| BUSY | Concurrent inference request rejected |
| TRANSCRIPTION_FAILED | Model inference failed |
| INVALID_TRANSCRIPTION | Unexpected transcription result |
| INTERNAL_ERROR | Unexpected internal processing failure |

Recoverable input and transcription failures release the active processing slot so that subsequent requests can be accepted.

Unexpected internal failures or unsafe resource states cause the ROS 2 node to report unavailable readiness rather than continue processing without validation.

## 11. Lifecycle and Resource Management

The node supports controlled shutdown through SIGINT and SIGTERM.

Shutdown prevents new work, publishes unavailable readiness when the ROS context permits, cancels timers, waits for the background executor, and suppresses late transcription publications.

Completed input WAV files remain unchanged during inference and shutdown.

The current implementation waits for active inference to finish. It does not provide forced cancellation or a hard execution deadline for an active Whisper operation.

## 12. Observability

Performance measurements include:

- Model initialization duration.
- Validated audio duration.
- Whisper inference duration.
- Real-time factor.
- Node-level transcription processing duration.

Timing measurements use monotonic performance counters.

Recognized text logging is disabled by default to reduce unnecessary exposure of conversation content. The recognized text remains available through the configured ROS 2 output topic.

## 13. Dependencies

The speech recognition subsystem requires:

- ROS 2 Humble.
- Python 3.10.
- OpenAI Whisper.
- PyTorch.
- NumPy.
- FFmpeg.
- A locally cached Whisper model checkpoint.

Python dependencies are managed through the dedicated hearing virtual environment. FFmpeg is provided as a system-level runtime dependency.

## 14. Current Limitations

- English-only transcription using the selected base.en model.
- Fixed-duration recording inherited from the audio recording subsystem.
- Recognition errors involving technical terminology, quiet speech, and repeated phrases remain possible.
- No streaming transcription or pre-inference voice activity detection.
- No active inference cancellation or hard execution timeout.
- No pending transcription queue or turn identifiers.
- No global conversation-level mutual exclusion at this stage.
- Automatic recording-file retention management remains deferred.
- Runtime model loading assumes a trusted local checkpoint.

These limitations define the current subsystem boundary and provide a basis for subsequent conversational integration.

## 15. Validation

See [Speech Recognition Validation](hearing-stt-validation.md) for automated test results, real-time integration evidence, performance measurements, and workspace isolation verification.
