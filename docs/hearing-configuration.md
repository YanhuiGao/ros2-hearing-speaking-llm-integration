# Hearing Configuration Reference

Design baseline, not an installed YAML file. Defaults are candidates unless identified as historical test settings.

## Profiles

| profile | Nodes | Provider | Client input | Echo formatting |
|---|---:|---|---|---|
| core_echo | 4 | built-in | words | client |
| unified_echo | 5 | echo | response | provider |
| ollama | 5 | ollama | response | disabled in client |
| grok | 5 | grok | response | disabled in client |

Default manual mode; continuous only in P1/P2 after validation. Launch arguments: profile, conversation_mode, config_file, log_level. Explicit overrides > YAML > Python defaults; credentials separate. Fixed /hearing namespace must match YAML node keys. Startup-only parameters; reject unsupported changes.

## Parameter blueprint

```yaml
/hearing/recording_publisher:
  ros__parameters:
    audio_backend: alsa
    audio_device: "plughw:CARD=PCH,DEV=0"
    sample_rate: 16000
    channels: 1
    recording_duration: 8.0
    recording_timeout_margin: 5.0
    duration_tolerance: 0.1
    recording_directory: "~/.local/state/ros2_hearing/recordings"
    retain_audio: false
    recording_topic: recording
    trigger_service: record_once
    conversation_mode: manual
    cooldown_duration: 0.5
    heartbeat_interval: 1.0
    heartbeat_timeout: 3.0
    startup_timeout: 60.0
    stt_stage_timeout: 30.0
    response_stage_timeout: 150.0
    speaking_stage_timeout: 120.0
    turn_timeout: 330.0
    enable_metrics: true
    log_transcription: false
/hearing/words_publisher:
  ros__parameters:
    model_name: base.en
    device: cpu
    cpu_threads: 2
    model_cache_directory: "~/.cache/whisper"
    stt_language: en
    fp16: false
    temperature: 0.0
    sample_rate: 16000
    channels: 1
    recording_topic: recording
    words_topic: words
    heartbeat_interval: 1.0
    log_transcription: false
    enable_metrics: true
/hearing/response_node:
  ros__parameters:
    provider: echo
    input_topic: words
    output_topic: response
    ollama_base_url: "http://localhost:11434"
    ollama_model: "qwen2.5:0.5b"
    ollama_timeout: 120.0
    ollama_temperature: 0.2
    ollama_num_predict: 128
    ollama_num_ctx: 2048
    grok_base_url: "https://api.x.ai/v1"
    grok_model: ""
    grok_timeout: 60.0
    connect_timeout: 5.0
    max_input_chars: 2000
    max_response_chars: 500
    heartbeat_interval: 1.0
    log_conversation: false
    enable_metrics: true
/hearing/speak_client:
  ros__parameters:
    input_topic: words
    service_name: speak
    echo_enabled: true
    service_check_interval: 1.0
    service_request_timeout: 120.0
    heartbeat_interval: 1.0
    log_transcription: false
    enable_metrics: true
/hearing/speaking_service:
  ros__parameters:
    service_name: speak
    tts_language: en
    tts_domain: com
    tts_slow: false
    tts_timeout: 30.0
    audio_backend: alsa
    audio_device: "plughw:CARD=PCH,DEV=0"
    playback_timeout: 60.0
    max_text_length: 1000
    heartbeat_interval: 1.0
    retain_audio: false
    log_text: false
    enable_metrics: true
```

P1 launch overrides client input to response, echo_enabled to false and both service names to speak_turn. Protocol selection must be implemented consistently. Ollama model is a candidate, not confirmed installed. Grok model and XAI_API_KEY required only for Grok. Do not log credentials or request bodies.

## Validation and recovery

ALSA only initially; PCM16 mono 16 kHz; whole-second recording duration 1–30; tolerance 0–0.5; CPU threads 1–4 on reference laptop; CPU FP16 false; temperature 0–1; finite positive timeouts; cooldown 0–5; heartbeat timeout greater than interval. Validate cross-node audio format, text limits including Echo prefix, profile and protocol consistency. Expand home paths explicitly. Reject missing model/device or invalid configuration before readiness.

330 s watchdog budget = 13 + 30 + 150 + 120 + 0.5 + 16.5 s. Revalidate budget when parameters change; this is fault detection, not a latency target or cancellation guarantee. HTTP read timeout is not total elapsed time. Speaking client and controller deadlines currently both 120 s; coordinate their ordering and margin before implementation. P0 does not require the LLM stage.

Stable error families: INVALID_PARAMETER, INVALID_PROFILE, RECORDING_FAILED, RECORDING_TIMEOUT, FILE_NOT_FOUND, INVALID_WAV, MODEL_LOAD_FAILED, STT_FAILED, INVALID_PROVIDER, MODEL_NOT_FOUND, EMPTY_RESPONSE, CONNECTION_ERROR, TIMEOUT, HTTP_ERROR, AUTHENTICATION_ERROR, RATE_LIMIT, EMPTY_INPUT, INPUT_TOO_LONG, RESPONSE_TOO_LONG, TTS_FAILED, INVALID_AUDIO, PLAYBACK_FAILED, PLAYBACK_TIMEOUT, SERVICE_UNAVAILABLE, SERVICE_TIMEOUT, BUSY, INVALID_STATE, STALE_TURN, COMPONENT_LOST, RESOURCE_NOT_SAFE, INTERNAL_ERROR. NO_TEXT is a normal outcome. Map external exceptions to sanitized errors. Never speak error payloads automatically. Recover only after verified release and readiness; uncertain resources block new turns.

## Storage, metrics and shutdown

Runtime WAV under private ~/.local/state/ros2_hearing/recordings; temporary MP3 via TemporaryDirectory. No blind startup deletion; retain_audio false by default. Use unique names and restricted permissions. Local metrics first; P1 correlated aggregation with bounded history (candidate 100), optional export. Missing stage durations are None; separate successful and failed attempts. Measure local elapsed durations using monotonic clocks; no cross-machine clock subtraction. Metrics transport remains undefined.

On shutdown revoke authorization, stop scheduling, resolve active operations, release resources, destroy nodes and context. Each process must handle independent shutdown. Candidate grace periods: subprocess 3 s, worker join 10 s, ROS process 15 s; validate against actual blocking calls and launch escalation. Never assume thread join timeout stops work. No guarantee of cleanup after SIGKILL.
