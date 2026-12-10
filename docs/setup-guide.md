# Installation and setup

Reference environment: Ubuntu 22.04.5 Server, ROS 2 Humble, Python 3.10.12, Intel i5-5200U, 8 GB RAM, CPU-only PyTorch, ALSA microphone and speakers. This is a development configuration, not a minimum specification. A fresh installation has not been independently validated.

## Workspace and dependencies

For a new empty workspace:

```bash
git clone https://github.com/YanhuiGao/ros2-hearing-speaking-llm-integration.git ~/ros2_ws
cd ~/ros2_ws
```

For the existing dual-project workspace, use the local `hearing` branch. Do not overwrite the gesture environment.

With ROS 2 Humble already installed:

```bash
sudo apt update
sudo apt install -y python3-colcon-common-extensions python3-rosdep python3-venv python3.10-venv python3-dev build-essential ffmpeg portaudio19-dev libportaudio2 alsa-utils mpg123
/usr/bin/python3 -m venv --system-site-packages ~/ros2_hearing_venv
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
cd ~/ros2_ws
python -m pip install -c constraints-hearing.txt 'pip==26.3' 'setuptools==78.1.0' 'wheel==0.48.0' 'packaging==26.4'
python -m pip install --index-url https://download.pytorch.org/whl/cpu -c constraints-hearing.txt 'torch==2.14.1+cpu'
python -m pip install -r requirements-hearing.txt -c constraints-hearing.txt
python -m pip install -r src/hearing/requirements-vad.txt
```

The pinned versions reproduce the recorded reference environment; availability and fresh-machine compatibility are not verified. For sim mode, install compatible Gazebo Fortress and ROS Humble ros_gz_bridge using the distribution-specific installation instructions. Check `ign gazebo --help` and `ros2 pkg prefix ros_gz_bridge`. The existing development machine already has these dependencies.

## Audio and models

```bash
arecord -l
aplay -l
python -c "import whisper; whisper.load_model('small.en', device='cpu')"
```

Configure recording and playback devices in `src/hearing_bringup/config/hearing.yaml`. The reference device is `plughw:CARD=PCH,DEV=0`. Whisper caches models under `~/.cache/whisper/`.

Optional Ollama: install from https://ollama.com/download/linux, start its service and run `ollama pull qwen2.5:0.5b`. Default endpoint: `http://localhost:11434`.

Optional Groq: register for the free tier at https://console.groq.com/ (subject to [current usage limits](https://console.groq.com/docs/rate-limits)), obtain a key at https://console.groq.com/keys and load it in the launch terminal:

```bash
read -rsp 'Groq API Key: ' GROQ_API_KEY
export GROQ_API_KEY
echo
```

Never commit keys. Echo needs neither LLM service; gTTS still requires internet.

## Build

```bash
cd ~/ros2_ws
rosdep install --from-paths src/hearing_interfaces src/hearing src/speaking src/hearing_bringup --ignore-src -r -y --rosdistro humble
export HEARING_BUILD_ROOT="$HOME/ros2_builds/hearing"
python /usr/bin/colcon --log-base "$HEARING_BUILD_ROOT/log" build --base-paths src --build-base "$HEARING_BUILD_ROOT/build" --install-base "$HEARING_BUILD_ROOT/install" --packages-select hearing_interfaces hearing speaking hearing_bringup --executor sequential
source "$HEARING_BUILD_ROOT/install/local_setup.bash"
```

Rebuild affected packages after changing installed code or YAML/launch resources. Preserve the gesture build and virtual environment separately.

## Runtime

In each new terminal:

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
source ~/ros2_builds/hearing/install/local_setup.bash
ros2 launch hearing_bringup hearing.launch.py
```

Simulation starts the headless server automatically. A compatible GUI client must connect to the existing server; the Windows display/transport configuration is environment-specific. Do not start a second world. See [user guide](user-guide.md) for operation and troubleshooting.

## Create 3 deployment

The physical deployment target uses the existing wired Create 3 network, compatible ROS 2 DDS configuration and direct `/cmd_vel` Twist output. Verify discovery and topic type before enabling motion. Robot mode requires the M10 source changes and hardware commissioning; see the [user guide](user-guide.md#physical-robot-commissioning).
