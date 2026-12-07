# Installation and Setup Guide

This guide describes how to configure, build, and run the
ROS 2 Intelligent Voice-Controlled Robot application.

## 1. System Requirements

| Component | Reference Configuration |
|---|---|
| Operating system | Ubuntu 22.04.5 LTS |
| Architecture | x86_64 |
| ROS distribution | ROS 2 Humble |
| Python | 3.10.12 |
| Processor | Intel Core i5-5200U |
| Memory | 8 GB RAM |
| AI runtime | CPU-only PyTorch |
| Audio | ALSA microphone and speakers |

A dedicated GPU is not required.

Internet access is required for dependency installation,
model downloads, gTTS, and cloud-based Groq inference.

The reference configuration is a tested development
platform, not a formal minimum hardware requirement.

## 2. Workspace Setup

For a new installation, clone the repository into a new
or empty workspace:

```bash
git clone \
    https://github.com/YanhuiGao/ros2-hearing-speaking-llm-integration.git \
    ~/ros2_ws

cd ~/ros2_ws
```

For the existing dual-project development workspace:

```bash
cd ~/ros2_ws
git switch hearing
```

> [!IMPORTANT]
> Keep the hearing Python environment and build artifacts
> separate from the gesture-control project.

## 3. System Dependencies

ROS 2 Humble must already be installed.

```bash
sudo apt update

sudo apt install -y \
    python3-colcon-common-extensions \
    python3-rosdep \
    python3-venv \
    python3.10-venv \
    python3-dev \
    build-essential \
    ffmpeg \
    portaudio19-dev \
    libportaudio2 \
    alsa-utils \
    mpg123
```

## 4. Python Environment

Create a dedicated Python virtual environment:

```bash
/usr/bin/python3 -m venv \
    --system-site-packages \
    ~/ros2_hearing_venv

source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate

cd ~/ros2_ws
```

Install the reference packaging tools:

```bash
python -m pip install \
    --constraint constraints-hearing.txt \
    "pip==26.3" \
    "setuptools==78.1.0" \
    "wheel==0.48.0" \
    "packaging==26.4"
```

Install CPU-only PyTorch:

```bash
python -m pip install \
    --index-url https://download.pytorch.org/whl/cpu \
    --constraint constraints-hearing.txt \
    "torch==2.14.1+cpu"
```

Install the application and VAD dependencies:

```bash
python -m pip install \
    -r requirements-hearing.txt \
    -c constraints-hearing.txt

python -m pip install -r requirements-vad.txt
```

| Dependency | Purpose |
|---|---|
| OpenAI Whisper | Speech-to-text |
| PyTorch | Local AI inference |
| WebRTC VAD | Voice activity detection |
| gTTS | Text-to-speech |
| Requests | LLM API communication |
| NumPy | Numerical and audio processing |

> [!NOTE]
> The dependency constraints reflect the working reference
> environment. A complete clean-machine installation has
> not been independently verified.

## 5. Audio Configuration

Identify the available recording and playback devices:

```bash
arecord -l
aplay -l
```

The reference laptop uses:

```text
plughw:CARD=PCH,DEV=0
```

Configure the recording and playback `audio_device`
parameters in:

```text
src/hearing_bringup/config/hearing.yaml
```

Use `alsamixer` to configure microphone capture and
speaker volume if necessary.

The application uses 16 kHz, mono, signed 16-bit PCM audio.
ALSA is the selected recording and playback backend.

## 6. AI Model Configuration

### Whisper

Download the local English speech recognition model:

```bash
python -c "import whisper; whisper.load_model('base.en', device='cpu')"
```

The model is cached in `~/.cache/whisper/`.

The default configuration uses CPU inference,
two CPU threads, and FP32 precision.

### Ollama — Optional Local LLM

Install Ollama using the official instructions:

https://ollama.com/download/linux

Download the default model:

```bash
ollama pull qwen2.5:0.5b
```

Ensure the Ollama service is running.

| Parameter | Default |
|---|---|
| Model | `qwen2.5:0.5b` |
| Endpoint | `http://localhost:11434` |

Ollama inference runs locally, but the current gTTS
implementation still requires internet access.

### Groq — Optional Cloud LLM

Obtain an API key from:

https://console.groq.com/keys

Set the API key in the launch terminal:

```bash
read -rsp "Groq API Key: " GROQ_API_KEY
export GROQ_API_KEY
echo
```

| Parameter | Default |
|---|---|
| Model | `openai/gpt-oss-20b` |
| Endpoint | `https://api.groq.com/openai/v1` |

> [!WARNING]
> Never commit API keys to Git or store them in launch
> files and YAML configuration.

Neither Ollama nor Groq is required for Echo mode.

## 7. Build the Application

Install ROS 2 package dependencies:

```bash
cd ~/ros2_ws

rosdep install \
    --from-paths \
    src/hearing_interfaces \
    src/hearing \
    src/speaking \
    src/hearing_bringup \
    --ignore-src -r -y \
    --rosdistro humble
```

Build the four hearing packages using isolated directories:

```bash
python /usr/bin/colcon \
    --log-base "$HOME/ros2_builds/hearing/log" \
    build \
    --base-paths src \
    --build-base "$HOME/ros2_builds/hearing/build" \
    --install-base "$HOME/ros2_builds/hearing/install" \
    --packages-select \
        hearing_interfaces \
        hearing \
        speaking \
        hearing_bringup
```

Activate the installed overlay:

```bash
source ~/ros2_builds/hearing/install/setup.bash
```

## 8. Runtime Environment

In each new terminal, activate the application environment:

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
source ~/ros2_builds/hearing/install/setup.bash
```

Launch the default voice application:

```bash
ros2 launch hearing_bringup hearing.launch.py
```

For other execution modes, see the
[User Guide](user-guide.md).

## 9. Application Configuration

The shared configuration file is:

```text
src/hearing_bringup/config/hearing.yaml
```

| Configuration | Default |
|---|---|
| Speech recognition | Whisper base.en |
| Sample rate | 16000 Hz |
| Audio channels | 1 |
| Recording duration | 8 seconds |
| VAD aggressiveness | 2 |
| VAD silence duration | 0.8 seconds |
| VAD minimum speech duration | 0.3 seconds |
| VAD frame duration | 30 ms |
| Linear velocity | 0.10 m/s |
| Angular velocity | 0.50 rad/s |
| Velocity publishing rate | 10 Hz |
| Motion controller timeout | 0.5 seconds |
| Dry run | Enabled |

The public launch entry defaults to continuous
conversation with adaptive VAD recording. Direct use of
the internal conversation launch defaults to manual
conversation with fixed-duration recording.

Rebuild `hearing_bringup` after modifying its installed
launch or YAML resources.

## 10. Troubleshooting

| Issue | Recommended Action |
|---|---|
| ROS 2 imports fail | Activate the correct Python environment and ROS 2 underlay. |
| Package not found | Source the hearing installation overlay. |
| Incorrect microphone or speaker | Inspect ALSA devices and update hearing.yaml. |
| Audio device busy | Stop other processes using the audio device. |
| Whisper model unavailable | Download base.en and verify the model cache. |
| Ollama connection fails | Verify the local service and installed model. |
| Groq authentication fails | Verify the GROQ_API_KEY environment variable. |
| Speech synthesis fails | Check internet connectivity and gTTS availability. |
| Conversation enters ERROR | Review node logs and restart the application. |

For system architecture and ROS 2 interfaces, see
[Architecture](architecture.md).

For application usage, see [User Guide](user-guide.md).
