# Hearing, Speaking & LLM Integration — Build and Runtime Guide

## 1. Overview

This guide describes the build and runtime architecture for
the ROS 2 Hearing, Speaking & LLM Integration project.

The project extends an existing gesture-based robot control
system while preserving its source code, Python environment,
and generated build artifacts.

The build architecture is designed to provide:

- Independent Python runtime environments.
- Explicit build interpreter selection.
- Separate build, install, and log directories.
- Controlled ROS 2 underlay and overlay configuration.
- Preservation of the existing gesture control system.
- Reproducible build procedures within the validated
  development environment.

Before proceeding, complete the environment configuration
described in the [Environment Setup Guide](hearing-environment-setup.md).

The build strategy has been validated using a temporary runtime probe and the four hearing package skeletons. Application node behavior remains under development.

## 2. Workspace and Branch Architecture

### 2.1 Shared Development Workspace

The reference development environment uses a single
local source workspace:

```text
~/ros2_ws/
├── .git/
├── docs/
├── src/
├── build/
├── install/
└── log/
```

The existing gesture project and the hearing project
are maintained through separate local Git branches.

| Local Branch | Project |
|---|---|
| main | Vision-based gesture robot control |
| hearing | Hearing, speaking, and LLM integration |

Each local branch tracks its corresponding GitHub
repository.

| Local Branch | Remote Tracking Branch |
|---|---|
| main | origin/main |
| hearing | hearing/main |

This branch arrangement is specific to the reference
dual-project development workspace.

A separate clone of the hearing repository normally
uses its remote default branch, `main`.

### 2.2 Package Organization

The existing gesture packages are preserved:

| Package | Responsibility |
|---|---|
| vision | Image publishing and gesture recognition |
| motion | Gesture-based motion control |
| gesture_bringup | Gesture system launch configuration |

The following hearing packages have been created and built:

| Package | Responsibility |
|---|---|
| hearing_interfaces | Shared ROS 2 interfaces |
| hearing | Recording, transcription and response coordination |
| speaking | Speech synthesis and playback |
| hearing_bringup | Launch and configuration |

## 3. Python Runtime Isolation

### 3.1 Runtime Environments

The development architecture uses separate Python
environments for gesture and hearing functionality.

| Environment | Purpose |
|---|---|
| System Python | ROS 2 and existing gesture package builds |
| ros2_mediapipe_venv | MediaPipe gesture recognition |
| ros2_hearing_venv | Speech recognition, speech synthesis, and LLM integration |

The reference platform uses Python 3.10.12.

Both application environments are maintained separately
from the system Python installation.

### 3.2 Explicit Build Interpreter

The system-installed Colcon executable uses the
system Python interpreter:

```bash
head -n 1 /usr/bin/colcon
```

Expected output:

```text
#!/usr/bin/python3
```

Activating a virtual environment does not automatically
change the interpreter specified by this executable.

For hearing package builds, invoke Colcon explicitly
through the active virtual environment:

```bash
python /usr/bin/colcon
```

When used with the appropriate build arguments, this
approach allows generated Python console scripts to
bind to the hearing virtual environment.

This behavior has been verified using an ament_python
runtime probe.

The four-package build also verified ament_cmake ROSIDL generation using explicit CMake Python interpreter arguments.

### 3.3 Gesture Runtime Compatibility

The existing gesture console scripts retain their
system Python interpreter bindings.

The gesture launch configuration explicitly invokes
the MediaPipe node through its dedicated virtual
environment.

The generated console script interpreter and the
interpreter selected by a launch process are separate
runtime configuration mechanisms.

The existing gesture launch configuration should
not be changed solely to accommodate hearing development.

## 4. Build Artifact Isolation

### 4.1 Directory Layout

The gesture project retains its original build
directories inside the source workspace.

The hearing project uses independent directories
outside the source workspace.

```text
~/
├── ros2_ws/
│   ├── src/
│   ├── build/
│   ├── install/
│   └── log/
│
├── ros2_builds/
│   └── hearing/
│       ├── build/
│       ├── install/
│       └── log/
│
├── ros2_mediapipe_venv/
└── ros2_hearing_venv/
```

| Artifact | Gesture Project | Hearing Project |
|---|---|---|
| Build | ~/ros2_ws/build | ~/ros2_builds/hearing/build |
| Install | ~/ros2_ws/install | ~/ros2_builds/hearing/install |
| Log | ~/ros2_ws/log | ~/ros2_builds/hearing/log |

Switching Git branches does not automatically isolate
generated build artifacts.

Explicit directory configuration is therefore required
when building hearing packages.

### 4.2 Configure Hearing Build Paths

Define the hearing build directory variables:

```bash
export HEARING_BUILD_ROOT="$HOME/ros2_builds/hearing"

export HEARING_BUILD_BASE="$HEARING_BUILD_ROOT/build"
export HEARING_INSTALL_BASE="$HEARING_BUILD_ROOT/install"
export HEARING_LOG_BASE="$HEARING_BUILD_ROOT/log"
```

Create the directories if they do not already exist:

```bash
mkdir -p \
    "$HEARING_BUILD_BASE" \
    "$HEARING_INSTALL_BASE" \
    "$HEARING_LOG_BASE"
```

These environment variables apply to the current shell.

Define them again when opening a new terminal unless
they have been configured through a dedicated environment
setup script.

Avoid globally activating either project environment
through shared shell configuration.

## 5. ROS 2 Underlay and Overlay Management

### 5.1 System Underlay

Both projects use the ROS 2 Humble system installation
as their common underlay:

```bash
source /opt/ros/humble/setup.bash
```

The system underlay provides ROS 2 libraries, tools,
message definitions, and Python packages.

### 5.2 Clean Build Environment

Open a fresh terminal before configuring the hearing
build environment.

Ensure that the gesture workspace overlay has not
already been sourced.

Activate the hearing environment and ROS 2 underlay:

```bash
source ~/ros2_hearing_venv/bin/activate
source /opt/ros/humble/setup.bash
```

Verify the active environment:

```bash
which python
echo "$VIRTUAL_ENV"
echo "$ROS_DISTRO"
echo "$AMENT_PREFIX_PATH"
echo "${COLCON_PREFIX_PATH:-Not set}"
```

Before sourcing a project overlay, the reference
environment reports:

```text
ROS_DISTRO: humble
AMENT_PREFIX_PATH: /opt/ros/humble
COLCON_PREFIX_PATH: Not set
```

Do not source the gesture workspace install directory
when preparing an isolated hearing build.

If an unrelated overlay is already present, start
a fresh terminal and configure the environment again.

A new terminal must also be checked for overlays
automatically sourced by shell startup scripts.

### 5.3 Hearing Overlay

After a successful hearing package build, source
the hearing overlay:

```bash
source "$HEARING_INSTALL_BASE/local_setup.bash"
```

The ROS 2 Humble underlay must already be active.

The `local_setup.bash` script adds the selected
workspace overlay without explicitly sourcing its
recorded parent underlays.

The overlay setup file is generated during the build
process and is unavailable before the first successful
build.

### 5.4 Gesture Overlay

The gesture project uses its original overlay:

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/local_setup.bash
```

Use a separate terminal with the appropriate gesture
runtime configuration.

Do not combine both project overlays unless their
interaction is explicitly required and tested.

## 6. Build Procedure

### 6.1 Prepare the Source Workspace

For the reference dual-project workspace, verify
that the hearing branch is active:

```bash
cd ~/ros2_ws

git branch --show-current
git status --short --branch
```

If a different branch is active, review any uncommitted
changes before switching branches.

For a standalone hearing repository clone, use the
appropriate local branch instead.

Activate the hearing Python environment and configure
the build paths described in Sections 4 and 5.

### 6.2 Verify Package Discovery

Inspect the available source packages:

```bash
python /usr/bin/colcon list --base-paths src
```

The existing gesture packages are available in the
shared source workspace.

All four hearing packages should be listed alongside the three existing gesture packages.

### 6.3 Build Hearing Packages

The following command was validated for the four package skeletons. Use a clean underlay and the active hearing virtual environment with the build paths defined in Section 4.

```bash
python /usr/bin/colcon \
    --log-base "$HEARING_LOG_BASE" \
    build \
    --base-paths src \
    --build-base "$HEARING_BUILD_BASE" \
    --install-base "$HEARING_INSTALL_BASE" \
    --packages-select hearing_interfaces hearing speaking hearing_bringup \
    --executor sequential \
    --cmake-args \
        -DPython3_EXECUTABLE="$VIRTUAL_ENV/bin/python" \
        -DPYTHON_EXECUTABLE="$VIRTUAL_ENV/bin/python"
```

The command isolates all generated artifacts, selects only hearing packages and binds CMake Python discovery to the hearing environment. Sequential execution limits package-level concurrency. Standard installation (without `--symlink-install`) allows installed resource integrity checks. The reference build completed all four packages in 13.8 seconds.

### 6.4 Build Result Verification

Immediately after a build, inspect its exit status:

```bash
echo "Build Exit Code: $?"
```

A successful build should return exit code `0`.

Review the generated artifacts:

```bash
du -sh \
    "$HEARING_BUILD_BASE" \
    "$HEARING_INSTALL_BASE" \
    "$HEARING_LOG_BASE"
```

Inspect package-specific build logs if errors or
warnings are reported.

A successful build does not independently establish
that every application node works correctly.

## 7. Runtime Configuration and Verification

### 7.1 Activate the Hearing Runtime

After the hearing packages have been built:

```bash
source ~/ros2_hearing_venv/bin/activate
source /opt/ros/humble/setup.bash
source "$HEARING_INSTALL_BASE/local_setup.bash"
```

The hearing build path variables must be defined
before sourcing the overlay.

Verify the runtime environment:

```bash
which python
echo "$VIRTUAL_ENV"
echo "$AMENT_PREFIX_PATH"
```

### 7.2 Package and Executable Discovery

After building and sourcing the hearing overlay, inspect the installed packages:

```bash
for pkg in hearing_interfaces hearing speaking hearing_bringup; do
    ros2 pkg prefix "$pkg"
done
ros2 pkg executables hearing
ros2 pkg executables speaking
ros2 interface show hearing_interfaces/srv/Speak
```

All four prefixes should resolve under the independent hearing install directory. Five executable entry points and the generated Speak interface have been validated.

### 7.3 Python Interpreter Binding

Inspect the generated Python console scripts:

```bash
find "$HEARING_INSTALL_BASE" \
    -type f \
    -path '*/lib/*/*' \
    -executable \
    -exec sh -c 'printf "%s\n" "$1"; head -n 1 "$1"' _ {} \;
```

For the hearing Python console scripts, the expected
interpreter binding is:

```text
#!/home/<username>/ros2_hearing_venv/bin/python
```

The actual path depends on the virtual environment
location.

This check applies to Python console scripts, not
arbitrary compiled executables.

### 7.4 Runtime Dependency Verification

Verify the active Python environment:

```bash
python -c "import sys; print(sys.executable); print(sys.prefix)"

python -c "import rclpy, torch, whisper, pyaudio, gtts, requests; print('Runtime imports: PASS')"
```

The application runtime must have access to both
ROS 2 packages and hearing-specific dependencies.

### 7.5 Application Launch

Inspect the installed launch configuration without starting nodes:

```bash
ros2 launch hearing_bringup hearing.launch.py --show-args
```

The default profile is `core_echo` with manual activation. The other profiles and continuous mode are rejected at this stage. Do not launch the complete application yet: all five executable entry points remain fail-fast placeholders. Runtime parameter binding, half-duplex control and end-to-end communication remain unvalidated.

## 8. Switching Between Projects

### 8.1 Hearing Development Session

Before starting a hearing development session:

1. Stop any previously running application nodes.
2. Review the Git working tree.
3. Select the appropriate hearing source branch.
4. Open a fresh terminal.
5. Activate the hearing virtual environment.
6. Source the ROS 2 Humble underlay.
7. Configure the independent hearing build paths.
8. Source the hearing overlay if it exists.
9. Verify the active Python interpreter and package paths.

### 8.2 Gesture Development Session

Before returning to gesture development:

1. Stop any running hearing application nodes.
2. Review and preserve uncommitted hearing changes.
3. Switch to the gesture branch in the reference workspace.
4. Open a fresh terminal without the hearing environment.
5. Verify the system Python interpreter.
6. Source the ROS 2 Humble underlay.
7. Source the original gesture workspace overlay.
8. Verify the MediaPipe environment when required.

The original gesture project retains its existing
build and launch procedures.

When testing gesture functionality without a physical
robot, use the documented simulation or dry-run mode.

Do not launch physical robot motion unintentionally.

### 8.3 Important Isolation Boundaries

Git branch isolation, Python environment isolation,
and ROS 2 overlay isolation address different aspects
of development.

They do not automatically isolate:

- ROS 2 DDS communication.
- ROS topic and service names.
- Microphone and speaker access.
- Camera access.
- Physical robot control.
- CPU and memory resources.

Concurrent operation requires additional coordination
and validation.

## 9. Troubleshooting and Safe Cleanup

### 9.1 Common Build and Runtime Issues

| Issue | Recommended Action |
|---|---|
| Incorrect Python interpreter | Activate the correct virtual environment and verify `which python`. |
| Hearing executable uses system Python | Rebuild using the hearing Python interpreter to invoke Colcon. |
| Gesture executable uses hearing Python | Restore the gesture build environment and rebuild its packages using system Python. |
| ROS 2 package not found | Verify that the package has been built and the correct overlay has been sourced. |
| Unexpected gesture packages in hearing overlay | Inspect `AMENT_PREFIX_PATH` and start a clean terminal. |
| Missing hearing dependencies | Follow the Environment Setup Guide and verify the active interpreter. |
| Unexpected build output location | Verify all three hearing build directory variables. |
| Setuptools compatibility warning | Review the validated dependency constraints and package configuration. |

### 9.2 Inspect Build Paths Before Cleanup

Before cleaning or archiving generated artifacts,
inspect the resolved hearing build paths:

```bash
printf '%s\n' \
    "$HEARING_BUILD_ROOT" \
    "$HEARING_BUILD_BASE" \
    "$HEARING_INSTALL_BASE" \
    "$HEARING_LOG_BASE"

ls -ld "$HOME/ros2_builds/hearing/"{build,install,log}
```

Confirm that the directories belong exclusively to
the hearing project.

Never remove the original gesture build directories
as part of routine hearing cleanup.

### 9.3 Archive Hearing Build Artifacts

When a clean hearing rebuild is necessary, stop
running nodes and leave the active project overlay.

The following procedure archives the existing hearing
artifacts instead of permanently deleting them.

```bash
HEARING_ROOT="$HOME/ros2_builds/hearing"

BACKUP_DIR="$HOME/ros2_backups/hearing_$(date +%Y%m%d_%H%M%S)"

if [ -d "$HEARING_ROOT/build" ] &&
   [ -d "$HEARING_ROOT/install" ] &&
   [ -d "$HEARING_ROOT/log" ] &&
   mkdir -p "$HOME/ros2_backups" &&
   mkdir "$BACKUP_DIR"
then
    if mv -- \
        "$HEARING_ROOT/build" \
        "$HEARING_ROOT/install" \
        "$HEARING_ROOT/log" \
        "$BACKUP_DIR/"
    then
        mkdir -p \
            "$HEARING_ROOT/build" \
            "$HEARING_ROOT/install" \
            "$HEARING_ROOT/log"
    else
        echo "Archive operation failed. Inspect both locations."
    fi
else
    echo "Required directories unavailable or backup creation failed."
fi
```

Inspect the archive and recreated directories before
starting a new build.

Archived ROS 2 installation artifacts may contain
absolute paths and should not be assumed to remain
directly executable after relocation.

This procedure is intended for deliberate maintenance,
not routine application startup.

## 10. Validation Summary and Known Limitations

### 10.1 Build Strategy Validation

The build and runtime strategy was validated using
a temporary ament_python runtime probe.

The validation covered:

| Verification | Observed Result |
|---|---|
| Hearing virtual environment imports | PASS |
| Explicit Colcon interpreter selection | PASS |
| Generated hearing executable binding | PASS |
| ROS 2 node initialization | PASS |
| Runtime probe timer callbacks | 3/3 |
| Node destruction and shutdown | PASS |
| Hearing overlay package discovery | PASS |
| Gesture overlay package discovery | PASS |
| Gesture executable interpreter bindings | 5/5 |
| Gesture artifact SHA-256 verification | 171/171 |
| Gesture artifact directory entries | 257/257 unchanged |

The hearing runtime probe successfully imported
ROS 2 and the hearing-specific Python dependencies.

The original gesture build artifacts remained unchanged
during the isolated hearing build, according to the
recorded file checksums and directory tree comparison.

The subsequent four-package build passed all 16 infrastructure checks, including 19 module imports, five executable bindings, generated Speak type support, installed launch resources, and preservation of 178 file checksums and 271 tree entries. See the [Package Validation Report](hearing-package-validation.md).

### 10.2 Existing Gesture Compatibility

The existing gesture environment was also checked
through individual component tests:

- Camera capture and image publishing.
- MediaPipe gesture recognition.
- Motion controller dry-run behavior.
- Motion command safety and timeout handling.

These were component-level regression tests rather
than a complete simultaneous end-to-end system test.

### 10.3 Known Limitations

- Package skeletons have been built and their fail-fast entry points executed; business logic remains unimplemented.
- The runtime probe validates Python and ROS 2 runtime
  compatibility, not complete application functionality.
- The build strategy was validated for ament_python and the hearing_interfaces ament_cmake package on the reference platform, not all possible build types.
- File checksum verification does not cover every
  filesystem metadata attribute.
- Build artifact isolation does not provide DDS or
  hardware resource isolation.
- Concurrent gesture and hearing operation has not
  yet been validated.
- Archived installation artifacts may require rebuilding
  before reuse.
- Full fresh-environment deployment has not yet been
  independently verified.
- Physical robot integration and LLM provider testing
  remain part of subsequent development.

The validated build architecture provides an independent
development foundation for the hearing application while
preserving the existing gesture control project.
