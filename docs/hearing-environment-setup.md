
# Hearing, Speaking & LLM Integration — Environment Setup

## 1. Overview

This guide describes the development environment for the ROS 2
Hearing, Speaking & LLM Integration project.

The project extends an existing ROS 2 gesture-based robot control
system with speech recognition, speech synthesis, and planned
large language model (LLM) integration.

The environment is designed to support:

- CPU-based speech recognition using OpenAI Whisper.
- Audio recording through ALSA.
- Optional PyAudio backend development.
- Text-to-speech generation using gTTS.
- HTTP-based communication with LLM providers.
- ROS 2 Python node development.
- Independent Python environments and build artifacts.

The underlying audio pipeline and ROS 2 runtime compatibility
have been validated. Application-level ROS 2 hearing and speaking
nodes and LLM provider integration are under development.

## 2. System Requirements

### Supported Development Baseline

| Component | Validated Configuration |
|---|---|
| Operating system | Ubuntu 22.04.5 LTS |
| Architecture | x86_64 |
| ROS distribution | ROS 2 Humble |
| Python | 3.10.12 |
| AI runtime | CPU-only PyTorch |
| Audio subsystem | ALSA |
| Development tools | VS Code, Git, Colcon |

### Reference Hardware

The environment was validated on the following hardware:

- Intel Core i5-5200U processor.
- Two physical CPU cores and four logical threads.
- Approximately 8 GB of RAM.
- Integrated microphone and speakers.
- Intel integrated graphics.

This hardware represents the tested development platform,
not a formally established minimum hardware requirement.

An internet connection is required for initial dependency
installation, Whisper model downloads, and gTTS speech generation.

## 3. Workspace and Repository Setup

The project uses a shared ROS 2 source workspace with independent
Git branches and build environments for gesture and hearing
development.

### Existing Development Workspace

For the existing dual-project development environment:

```bash
cd ~/ros2_ws
git switch hearing
git status --short --branch
```

The `hearing` branch is used for hearing and speaking development.
The original `main` branch is retained for gesture-based robot
control in this development workspace.

### New Repository Clone

For a separate checkout of the hearing project:

```bash
git clone \
    https://github.com/YanhuiGao/ros2-hearing-speaking-llm-integration.git \
    ~/ros2_ws

cd ~/ros2_ws
```

The hearing project's remote default branch is `main`.

Only clone into a new or empty destination directory.
Do not overwrite an existing ROS 2 workspace.

The installation instructions below assume that the hearing
dependency files are available in the repository.

## 4. System Dependency Installation


ROS 2 Humble and Colcon must already be installed before
proceeding.

If Colcon is not available, install the standard ROS 2
build tooling:

```bash
sudo apt update
sudo apt install -y python3-colcon-common-extensions
```

The reference environment uses the system-installed Colcon.


Verify the system Python and ROS 2 environment:

```bash
/usr/bin/python3 --version

source /opt/ros/humble/setup.bash

echo "$ROS_DISTRO"
echo "$ROS_VERSION"

command -v ros2
command -v colcon
```

Install the required Ubuntu packages:

```bash
sudo apt update

sudo apt install -y \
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

These packages provide Python environment support, native
compilation tools, audio recording, audio processing, and
audio playback capabilities.

Do not use `sudo pip install` to install project dependencies.

## 5. Python Virtual Environment

Create a dedicated virtual environment using the system
Python interpreter:

```bash
/usr/bin/python3 -m venv \
    --system-site-packages \
    ~/ros2_hearing_venv
```

Activate the environment:

```bash
source ~/ros2_hearing_venv/bin/activate
source /opt/ros/humble/setup.bash
```

Verify the active interpreter:

```bash
which python
python --version
echo "$VIRTUAL_ENV"
```

The expected interpreter is:

```text
$HOME/ros2_hearing_venv/bin/python
```

The `--system-site-packages` option allows the virtual
environment to access system-installed ROS 2 Python packages.

This also means that the environment inherits selected
Ubuntu Python dependencies.

Keep the hearing environment separate from any existing
MediaPipe or gesture recognition environment.

## 6. Python Dependency Installation

The project uses two dependency configuration files:

| File | Purpose |
|---|---|
| `requirements-hearing.txt` | Explicit installation targets |
| `constraints-hearing.txt` | Validated package version constraints |

The `requirements-gesture.txt` file belongs to the gesture
recognition project and is not used for hearing setup.

Run the following commands from the repository root with
the hearing virtual environment activated.

### 6.1 Packaging Tools

Install the validated packaging tool versions:

```bash
cd ~/ros2_ws

python -m pip install \
    --constraint constraints-hearing.txt \
    "pip==26.3" \
    "setuptools==78.1.0" \
    "wheel==0.48.0" \
    "packaging==26.4"
```

The validated setuptools version is `78.1.0`.

Avoid unrestricted setuptools upgrades because the installed
Colcon and PyTorch versions have specific compatibility
requirements.

### 6.2 CPU-only PyTorch

Install PyTorch from the dedicated CPU package index:

```bash
python -m pip install \
    --index-url https://download.pytorch.org/whl/cpu \
    --constraint constraints-hearing.txt \
    "torch==2.14.1+cpu"
```

Verify the installation:

```bash
python -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
```

Expected output:

```text
2.14.1+cpu
False
```

A CUDA-capable GPU is not required for the validated
speech recognition configuration.


The CPU-only PyTorch runtime and its installed dependencies
have been validated on the reference system.

The constrained installation command above has not yet
been independently tested in a clean virtual environment.

Some pinned transitive dependencies may not be available
from the dedicated PyTorch CPU package index. If dependency
resolution fails, review package availability and install
the required dependencies from the appropriate trusted
package index before retrying.

Do not remove version constraints or switch to a CUDA
build solely to bypass dependency resolution errors.


### 6.3 Application Dependencies

Install the hearing application dependencies using the
validated version constraints:

```bash
python -m pip install \
    --requirement requirements-hearing.txt \
    --constraint constraints-hearing.txt
```

The main application dependencies include:

| Package | Purpose |
|---|---|
| openai-whisper | Speech recognition |
| PyAudio | Optional audio backend development |
| gTTS | Text-to-speech generation |
| requests | HTTP communication |
| numpy | Numerical and audio processing |
| scipy | Numerical runtime compatibility |
| coverage | Numba runtime compatibility |
| urllib3 | HTTP dependency compatibility |
| idna | HTTP dependency compatibility |

The constraints file records 28 locally installed package
versions from the validated environment.

### 6.4 Inherited System Dependencies

The validated environment also uses the following
system-installed Python packages:

| Package | Observed Version |
|---|---|
| more-itertools | 8.10.0 |
| click | 8.0.3 |
| Jinja2 | 3.0.3 |

These packages are inherited from Ubuntu rather than
installed independently in the hearing virtual environment.

ROS 2 Python packages such as `rclpy`, `std_msgs`,
`geometry_msgs`, and `std_srvs` are also provided by
the ROS 2 system installation.

The dependency files are a validated environment baseline,
not a complete platform-independent lock file.

## 7. Audio Device Configuration

### 7.1 Device Discovery

List the available audio devices:

```bash
arecord -l
aplay -l
```

The reference laptop uses the following ALSA device:

```text
plughw:CARD=PCH,DEV=0
```

Audio device names and card numbers may differ across systems.

Select the appropriate microphone and speaker device
before running the following tests.

For the reference laptop:

```bash
export AUDIO_INPUT_DEVICE="plughw:CARD=PCH,DEV=0"
export AUDIO_OUTPUT_DEVICE="plughw:CARD=PCH,DEV=0"
```

### 7.2 Mixer Configuration

Inspect the available mixer controls:

```bash
alsamixer
```

Use the appropriate sound card and verify that:

- Speaker and master output channels are not muted.
- Microphone capture is enabled.
- Capture volume is sufficient.
- The correct microphone input is selected.

Mixer control names vary depending on the audio hardware.

Avoid applying hardware-specific mixer settings without
first inspecting the available controls.

### 7.3 Speaker Test

Test stereo speaker playback:

```bash
speaker-test \
    -D "$AUDIO_OUTPUT_DEVICE" \
    -c 2 \
    -t sine \
    -f 440 \
    -l 1
```

Confirm that the expected speaker channels produce sound.

### 7.4 Microphone Recording Test

Record an eight-second WAV file:

```bash
arecord \
    -D "$AUDIO_INPUT_DEVICE" \
    -f S16_LE \
    -r 16000 \
    -c 1 \
    -d 8 \
    -t wav \
    --fatal-errors \
    /tmp/ros2_audio_test.wav
```

Play the recorded audio:

```bash
aplay \
    -D "$AUDIO_OUTPUT_DEVICE" \
    /tmp/ros2_audio_test.wav
```

Inspect the audio format:

```bash
ffprobe -v error \
    -show_entries stream=codec_name,sample_rate,channels \
    -show_entries format=duration \
    /tmp/ros2_audio_test.wav
```

The validated recording format is:

| Parameter | Value |
|---|---|
| Container | WAV |
| Encoding | Signed 16-bit PCM |
| Sample rate | 16,000 Hz |
| Channels | Mono |
| Test duration | 8 seconds |

### 7.5 Audio Backend Selection

ALSA is the selected default recording backend because
it provided stable recording on the reference hardware.

PyAudio was successfully installed and imported, but
sustained recording tests encountered input overflow errors.

PyAudio remains an optional backend development target.
Its sustained recording functionality is not yet validated.

Explicit ALSA device selection is recommended when the
system's default output points to an HDMI audio device.

## 8. Whisper Model Configuration

The initial speech recognition configuration is:

| Parameter | Value |
|---|---|
| Model | base.en |
| Language | English |
| Device | CPU |
| Precision | FP32 |
| FP16 | Disabled |
| CPU threads | 2 |
| Temperature | 0.0 |

The model and thread count may be adjusted for other
hardware configurations.

### 8.1 Model Download and Loading

Download and load the initial Whisper model:

```bash
python -c "import torch, whisper; torch.set_num_threads(2); whisper.load_model('base.en', device='cpu'); print('Model loaded successfully')"
```

The first execution downloads the model.

By default, Whisper stores downloaded models under:

```text
~/.cache/whisper/
```

Model files should not be committed to the Git repository.

### 8.2 Speech Recognition Test

After completing the microphone recording test, run:

```bash
python -c "import torch, whisper; torch.set_num_threads(2); model = whisper.load_model('base.en', device='cpu'); result = model.transcribe('/tmp/ros2_audio_test.wav', language='en', fp16=False, temperature=0.0); print(result['text'])"
```

Confirm that the model produces a transcription.

The application should load the model once and reuse it
across multiple transcription requests.

Speech recognition accuracy and alternative model
selection will be evaluated during later optimization.

### Model Selection Strategy

The validated default model is `base.en`, which provides
a practical starting point for CPU-based English speech
recognition on the reference hardware.

| Model | Intended Role | Validation Status |
|---|---|---|
| `base.en` | Default speech recognition model | Validated |
| `tiny.en` | Lightweight fallback candidate for resource-constrained operation | Not yet tested |
| `small.en` | Candidate for future transcription accuracy comparison | Not yet tested |

Alternative models will be evaluated after the core
application functionality has been implemented.

Model selection will consider transcription accuracy,
inference latency, memory consumption, and overall
conversation responsiveness.

The fallback strategy is currently a design consideration,
not an implemented automatic model-switching mechanism.

## 9. VS Code Configuration

For remote development, connect to the Ubuntu host
using VS Code Remote SSH.

Open the ROS 2 workspace and select the Python interpreter
using the Command Palette:

```text
Python: Select Interpreter
```

Select:

```text
~/ros2_hearing_venv/bin/python
```

Open a new terminal and verify:

```bash
which python
echo "$VIRTUAL_ENV"
```

If automatic activation does not occur, activate the
environment manually.

Switching Git branches does not automatically switch
Python interpreters or ROS 2 overlays.

Always verify the active environment before building
or running project nodes.

## 10. Environment Verification

### 10.1 Python and ROS 2 Imports

```bash
python -c "import rclpy, torch, whisper, pyaudio, gtts, requests, numpy, scipy; print('Core imports: PASS')"
```

### 10.2 Dependency Inventory

```bash
python -m pip freeze --local --all

python -m pip check
```

The reference environment contains 28 locally installed
Python packages, including packaging tools.

### 10.3 Dependency Resolver Verification

```bash
python -m pip install \
    --dry-run \
    --no-index \
    --requirement requirements-hearing.txt \
    --constraint constraints-hearing.txt
```

This verifies compatibility with the currently installed
environment without installing additional packages.

It does not establish that a clean installation will
succeed on another system.

### 10.4 Text-to-Speech Test

Generate a short speech sample:

```bash
python -c "from gtts import gTTS; gTTS(text='Hello, I am your ROS 2 robot.', lang='en', tld='com', timeout=30).save('/tmp/ros2_tts_test.mp3')"
```

Play the generated audio:

```bash
mpg123 \
    -o alsa \
    -a "$AUDIO_OUTPUT_DEVICE" \
    /tmp/ros2_tts_test.mp3
```

An internet connection is required for gTTS generation.

### 10.5 ROS 2 Environment

```bash
echo "$ROS_DISTRO"
echo "$AMENT_PREFIX_PATH"

command -v ros2
command -v colcon

colcon list --base-paths src
```

The hearing development environment should use the ROS 2
Humble underlay and the appropriate hearing overlay when
application packages become available.

Detailed build and runtime instructions are maintained
separately from this environment setup guide.

## 11. Troubleshooting

| Issue | Recommended Action |
|---|---|
| ROS 2 Python imports fail | Verify the system Python version, virtual environment configuration, and ROS 2 setup script. |
| Incorrect Python interpreter | Activate the hearing virtual environment and verify `which python`. |
| Setuptools dependency conflict | Use the validated version constraints instead of unrestricted upgrades. |
| Whisper import errors involving NumPy or SciPy | Verify the pinned numerical dependency versions. |
| Numba import errors involving coverage | Verify the pinned coverage version. |
| PyAudio input overflow | Use the validated ALSA recording backend. |
| No speaker output | Check mixer settings and select the correct ALSA playback device. |
| Incorrect microphone input | Inspect available capture devices and mixer controls. |
| Whisper model download fails | Check network connectivity and available disk space. |
| gTTS generation fails | Check internet connectivity and service availability. |
| PyGObject reports missing Pycairo | Review the inherited system dependency warning described below. |

### Known Inherited Dependency Warning

The reference environment reports:

```text
pygobject 3.42.1 requires pycairo, which is not installed.
```

This warning originates from an inherited Ubuntu Python
package rather than a hearing application dependency.

The tested hearing functionality does not require Pycairo.

The existing system environment was preserved to avoid
unnecessary changes to unrelated applications.

Any additional dependency warnings should be investigated
rather than automatically ignored.

## 12. Known Limitations

- The environment was validated on Ubuntu 22.04 with
  ROS 2 Humble and Python 3.10.
- A complete fresh installation using this guide has
  not yet been independently verified.
- The constraints file does not lock all inherited
  Ubuntu or ROS 2 system dependencies.
- Sustained PyAudio recording remains unresolved.
- Audio mixer persistence after reboot has not been
  verified.
- Whisper transcription accuracy optimization is deferred.
- gTTS requires internet connectivity.
- Long-duration operation and memory stability have
  not yet been established.
- Hybrid LLM integration using local Ollama on Ubuntu and the cloud-based Grok API
  is planned but not yet validated.
- Application-level ROS 2 hearing and speaking nodes
  remain under development.

The validated environment provides the foundation for
subsequent ROS 2 hearing, speaking, and LLM integration
development.
