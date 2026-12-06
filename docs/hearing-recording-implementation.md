# ROS 2 Audio Recording Implementation

## Scope

The recording component implements manually triggered ALSA capture. Speech recognition, playback, response generation and full half-duplex coordination are outside this implementation milestone.

## Components

| Module | Responsibility |
| --- | --- |
| `errors.py` | Structured HearingError with code, message and stage |
| `audio_utils.py` | WAV format, duration and frame-data validation; WavInfo result |
| `audio_recorder.py` | ALSA subprocess, timeout, reserved paths and cleanup |
| `recording_publisher.py` | ROS service, readiness, worker and result publication |

## Runtime interfaces

Under namespace `/hearing`:

| Interface | Type | Behavior |
| --- | --- | --- |
| `/hearing/record_once` | std_srvs/srv/Trigger | ACCEPTED means work submitted, not completed; BUSY rejects overlapping requests |
| `/hearing/recording` | std_msgs/msg/String | Absolute path to a validated WAV; reliable, volatile, depth 10 |
| `/hearing/status/recording_ready` | std_msgs/msg/Bool | Component readiness; reliable, transient local, depth 1; default 1 Hz heartbeat |

The service uses default ROS service QoS. Readiness is not an idle indicator and does not authorize a complete conversation turn.

## Configuration

Startup-only parameters include ALSA device (`plughw:CARD=PCH,DEV=0` on the reference host), sample rate (16000), channels (1), recording duration (8 s), timeout margin (5 s), duration tolerance (0.1 s), recording directory (`~/.local/state/ros2_hearing/recordings`), topic, service and heartbeat interval (1 s). Only ALSA and manual mode are supported. Duration must be a whole number from 1 to 30 seconds. See [Configuration Reference](hearing-configuration.md) for the broader design; not all planned parameters are active yet.

## Lifecycle

1. Validate startup configuration and directory access; publish readiness.
2. Accept one request and reserve the busy state before submitting a single worker.
3. Reserve a unique WAV path and run arecord with bounded subprocess timeout.
4. Validate PCM 16-bit mono WAV data, sample rate and duration; enforce mode 0600.
5. Poll the worker future in the executor (50 ms timer), publish the completed path once and release busy state.
6. On recoverable failure, clean up the reserved partial file and release busy state. Unsafe resource or unexpected worker failures disable readiness.
7. On shutdown, reject further work, stop timers, withdraw readiness when possible and wait for the worker before destroying the node. Suppress result publication during shutdown; preserve completed WAV files.

## Run the recording component

Install the system dependency `alsa-utils` using the [Environment Setup Guide](hearing-environment-setup.md). Build and activate the isolated overlay using the [Build Guide](hearing-build-guide.md). In an activated terminal:

```bash
ros2 run hearing recording_publisher --ros-args \
    -r __ns:=/hearing \
    --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml"
```

In another terminal with the same environment, subscribe before requesting recording:

```bash
ros2 topic echo /hearing/recording
```

In a third activated terminal:

```bash
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

Expect ACCEPTED followed by one WAV path after approximately eight seconds. Stop the node with Ctrl+C. Completed audio remains on disk; remove only files you own and no longer need. Do not launch the full conversation pipeline yet.

See [Recording Validation](hearing-recording-validation.md) for evidence and limitations.
