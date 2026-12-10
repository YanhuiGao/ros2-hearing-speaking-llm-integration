# User guide

Activate the environment in each new terminal as described in the [setup guide](setup-guide.md). Stop the current launch with Ctrl+C before switching modes.

## Launch modes

| Application | Command |
|---|---|
| Echo voice | `ros2 launch hearing_bringup hearing.launch.py` |
| Ollama voice | `ros2 launch hearing_bringup hearing.launch.py llm:=ollama` |
| Groq voice | `ros2 launch hearing_bringup hearing.launch.py llm:=groq` |
| Echo simulation | `ros2 launch hearing_bringup hearing.launch.py mode:=sim` |
| Ollama simulation | `ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=ollama` |
| Groq simulation | `ros2 launch hearing_bringup hearing.launch.py mode:=sim llm:=groq` |
| Physical robot (target)* | `ros2 launch hearing_bringup hearing.launch.py mode:=robot` |
| Physical robot with Groq (target)* | `ros2 launch hearing_bringup hearing.launch.py mode:=robot llm:=groq` |
| Physical robot with Ollama (target)* | `ros2 launch hearing_bringup hearing.launch.py mode:=robot llm:=ollama` |
| Dry-run motion | `ros2 launch hearing_bringup hearing.launch.py mode:=test` |

Default arguments: mode=voice, llm=echo, conversation=continuous, recording=vad, duration=8.0. Optional arguments: ollama_model, ollama_base_url, groq_model. Use `--show-args` with the unified launch to inspect defaults. `duration` is the fixed recording length or VAD maximum length.

For manual interaction append `conversation:=manual`; inspect the active services with `ros2 service list -t`. The documented turn trigger is `/hearing/record_once` (std_srvs/srv/Trigger); confirm it belongs to the active controller before calling. For fixed recording append `recording:=fixed duration:=8.0`.

## Demonstration

In Terminal 1 launch one simulation mode. In Terminal 2 monitor:

```bash
ros2 topic echo /cmd_vel_test
```

This displays commanded velocity, not measured movement. To monitor simulated velocity instead:

```bash
ros2 topic echo /model/vehicle_blue/odometry --field twist.twist
```

Connect the existing Gazebo GUI client to the headless server. `ign gazebo -g` starts a GUI in a compatible configured client environment; Windows connectivity depends on the actual display/transport setup.

Wait for LISTENING before speaking. Example commands:

| Spoken input | Intended action |
|---|---|
| Move forward | Forward for 5 s (0.10 m/s in test, 0.50 m/s in sim) |
| Move backward | Backward for 3 s (0.10 m/s in test, 0.50 m/s in sim) |
| Turn left / Turn right | Turn for 3.14 s |
| Stop | Zero velocity upon processing |
| What is artificial intelligence? | Spoken response in LLM modes |
| There is a rock ahead. | Safety intent, not physical obstacle detection |
| Move over there. | Clarification without motion |

Semantic examples describe intended behavior, not guaranteed recognition or model outcomes. Wait for the next listening state between commands. For physical deployment, complete the commissioning checks below before enabling movement.

## Original four-node Echo pipeline

The independent diagnostic pipeline separates recording, transcription, Speak client and speaking service. The unified default launch is the supported Echo entry point in the current repository; it includes additional conversation and response components. No separate `core_echo.launch.py` is shipped. Individual executables are `hearing/recording_publisher`, `hearing/words_publisher`, `speaking/speak_client` and `speaking/speak`. See the [Core Echo overview in the README](../README.md#core-echo--independent-pipeline-diagnostics). The launch arguments and entry points were checked against source, but this specific final recipe was not rerun after the small.en change.

## Troubleshooting

Monitor `/hearing/status/conversation_state`, `/hearing/recording` and `/hearing/words` with `ros2 topic echo` to identify where a turn stops. Check ALSA devices and competing capture processes if no recording arrives. For Ollama, check the running service and `ollama list`; the latest simulation attempt had no response and its cause was not established. For Groq, check that the key is exported without printing it. For speech playback, check internet access and ALSA output. For simulation, inspect server and bridge logs and verify the odometry topic. In sim mode the headless Gazebo server is launched automatically. In test mode no Gazebo server is launched. The two modes have different linear-speed defaults (sim 0.50 m/s; test 0.10 m/s). Stop with Ctrl+C; review errors before restarting.

Half-duplex speech is not a real-time emergency-stop channel. See [architecture](architecture.md) and [validation](testing.md).

## Independent node execution

Source the hearing environment in each terminal. Run one command per terminal, without the unified launch running.

```bash
# Terminal 1: speech synthesis Service server
ros2 run speaking speak --ros-args \
  -r __ns:=/hearing -r __node:=speaking_service \
  --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml"

# Terminal 2: listens directly to /hearing/words and calls Speak
ros2 run speaking speak_client --ros-args \
  -r __ns:=/hearing -r __node:=speak_client \
  --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml" \
  -p input_topic:=words -p echo_enabled:=true

# Terminal 3: Whisper speech recognition
ros2 run hearing words_publisher --ros-args \
  -r __ns:=/hearing -r __node:=words_publisher \
  --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml"

# Terminal 4: fixed-duration microphone capture
ros2 run hearing recording_publisher --ros-args \
  -r __ns:=/hearing -r __node:=recording_publisher \
  --params-file "$HOME/ros2_ws/src/hearing_bringup/config/hearing.yaml" \
  -p conversation_mode:=manual -p trigger_service:=record_once -p recording_mode:=fixed
```

In terminal 5, trigger recording:

```bash
ros2 service call /hearing/record_once std_srvs/srv/Trigger '{}'
```

## Physical robot commissioning

*Target commands above are not yet available in the pre-M10 code.* Confirm Create 3 connectivity, DDS domain and `/cmd_vel` message type with `ros2 topic info /cmd_vel -v`. Stop other velocity publishers, keep native safety features enabled, establish an independent stop method and verify robot-side timeout before low-speed motion in a clear area. Do not rely on spoken STOP during playback.
