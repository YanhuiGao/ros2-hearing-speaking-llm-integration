# ROS 2 Vision-Based Gesture Robot Control

**Real-time hand-gesture control for a differential-drive robot in Gazebo simulation and on a physical iRobot Create 3.**

This project integrates **computer vision, hand-landmark analysis, and ROS 2 motion control**. A webcam supplies images to an OpenCV/MediaPipe perception node, which translates hand gestures into commands. A separate ROS 2 controller converts those commands into velocity messages. The same launch file supports both a simulated robot and a physical iRobot Create 3.

## Key Features

- **Five gesture commands:** forward, backward, left, right, and stop.
- **Landmark-based gesture recognition:** MediaPipe Hands with geometric rules for finger extension and pointing direction.
- **Modular ROS 2 architecture:** independent image, perception, motion, and launch components.
- **Two execution modes:** Gazebo simulation (`mode:=sim`) and physical Create 3 (`mode:=robot`).
- **Control safeguards:** startup arming, STOP priority, direction confirmation, uncertainty handling, and a command timeout.
- **Visual feedback:** annotated camera images published on `/camera/annotated`.

## System Architecture

The system follows a modular ROS 2 architecture, separating camera input, hand gesture recognition, and robot motion control.

```mermaid
flowchart TD
    A["Webcam"] --> B["vision: image_publisher"]
    B -->|"/camera/image_raw"| C["vision: hand_mediapipe"]
    C -->|"/camera/annotated"| D["Annotated Video"]
    C -->|"/gesture_command"| E["motion: move"]

    E --> F{"Launch Mode"}

    F -->|"Simulation"| G["/cmd_vel_test"]
    G --> H["ros_gz_bridge"]
    H --> I["Gazebo Differential-Drive Robot"]

    F -->|"Physical Robot"| J["/cmd_vel"]
    J --> K["iRobot Create 3"]
```

| ROS 2 package | Responsibility | Main executable |
| --- | --- | --- |
| `vision` | Camera image publishing and hand-gesture recognition | `image_publisher`, `hand_mediapipe` |
| `motion` | Gesture-to-velocity conversion and control safeguards | `move` |
| `gesture_bringup` | Unified launch configuration for simulation and robot modes | `gesture.launch.py` |

### ROS 2 Topics

| Topic | Message type | Purpose |
| --- | --- | --- |
| `/camera/image_raw` | `sensor_msgs/msg/Image` | Input camera frames |
| `/camera/annotated` | `sensor_msgs/msg/Image` | Images with gesture annotations |
| `/gesture_command` | `std_msgs/msg/String` | Recognized gesture command |
| `/cmd_vel_test` | `geometry_msgs/msg/Twist` | Simulated robot velocity |
| `/cmd_vel` | `geometry_msgs/msg/Twist` | Physical robot velocity |

## Gesture Controls

![Five hand gestures used to control the robot](docs/screenshots/gesture_recognition.png)

| Gesture | ROS 2 command | Robot behavior |
| --- | --- | --- |
| Closed fist | `STOP` | Stop |
| Extended fingers pointing upward | `FORWARD` | Move forward |
| Extended fingers pointing downward | `BACKWARD` | Move backward |
| Extended fingers pointing left | `LEFT` | Rotate left |
| Extended fingers pointing right | `RIGHT` | Rotate right |

The perception node uses finger-joint angles and hand-landmark vectors to classify gestures. A pose that cannot be classified is reported as `UNKNOWN`; an absent hand is reported as `NO_HAND`.

## Motion Control and Safety

| Mechanism | Implementation |
| --- | --- |
| Startup lock | Movement is disabled until a closed-fist `STOP` gesture arms the controller. |
| STOP priority | `STOP` is accepted immediately, without direction confirmation. |
| Direction confirmation | A new direction requires two consecutive matching gesture messages. |
| Hand-loss handling | `NO_HAND` uses a 0.2-second grace threshold before stopping. |
| Uncertain detection | `UNKNOWN` uses a 0.3-second grace threshold before stopping. |
| Communication timeout | The controller stops when no new gesture message arrives for 0.5 seconds. |
| Command publishing | Velocity messages are published at 10 Hz. |
| Shutdown | Normal node shutdown sends a zero-velocity command. |

After the first successful arming, STOP and NO_HAND events stop motion **without re-locking** the controller. The current linear speed is **0.10 m/s**, and the turning speed is **0.50 rad/s**. Grace thresholds are evaluated against the time of the last accepted motion command; they are not guaranteed delays measured from the first uncertain frame.

> **Safety:** These are software safeguards, not a certified emergency-stop system. Physical robot demonstrations require supervision, a clear operating area, and appropriate robot-side safety controls.

## Project Structure

```text
ros2-vision-gesture-robot-control/
├── src/
│   ├── vision/                  # Camera and MediaPipe ROS 2 nodes
│   ├── motion/                  # Gesture-driven motion controller
│   └── gesture_bringup/         # Unified launch file
├── simulation/
│   └── worlds/
│       └── diff_drive.sdf       # Gazebo world and robot model
├── assets/
│   └── screenshots/
│       ├── gesture-controls.png
│       ├── gazebo-simulation.png
│       └── physical-robot.png
├── requirements.txt             # MediaPipe Python dependency
├── .gitignore
└── README.md
```

The generated `build/`, `install/`, and `log/` directories are excluded from Git. Machine-specific Fast DDS settings are not included in the repository.

## Development Environment

The working development environment uses:

| Component | Version |
| --- | --- |
| Ubuntu | 22.04.5 LTS |
| ROS 2 | Humble |
| Python | 3.10.12 |
| Gazebo Sim | 6.18.0 (Fortress) |
| MediaPipe | 0.10.21 |
| OpenCV | 4.5.4 (Ubuntu system package) |

ROS 2 dependencies are declared in the packages' `package.xml` files. The separate MediaPipe Python environment uses `requirements.txt`. OpenCV was loaded from Ubuntu's `/usr/lib/python3/dist-packages`, rather than a pip-installed OpenCV wheel.

**Important:** This is a record of the working environment, not a fully automated clean-machine installation. The current MediaPipe environment has access to system Python packages; a fresh environment may require additional compatible packages and configuration.

## Build and Run

### 1. Set up the ROS 2 workspace

The current launch file expects the project to be located at `~/ros2_ws`:

```bash
cd ~
git clone https://github.com/YanhuiGao/ros2-vision-gesture-robot-control.git ros2_ws
cd ~/ros2_ws
```

Use this clone command **only if `~/ros2_ws` does not already exist**. If you already have a ROS 2 workspace, copy the repository's `src/` packages and `simulation/` directory into the expected workspace layout instead.

### 2. Install ROS 2 dependencies and build

On a system with ROS 2 Humble, Gazebo Fortress, `ros_gz_bridge`, and `colcon` installed:

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
rosdep install --from-paths src --ignore-src -r -y --rosdistro humble
colcon build --symlink-install
source install/setup.bash
```

The launch file also expects a working MediaPipe environment at `~/ros2_mediapipe_venv` and runs `~/ros2_mediapipe_venv/bin/python` directly. Configure this environment with access to the required ROS 2 and OpenCV packages before launching. Installing `requirements.txt` alone does not configure ROS 2, Gazebo, or the physical robot's network.

### 3. Launch Gazebo simulation

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 launch gesture_bringup gesture.launch.py mode:=sim
```

This mode starts the Gazebo world and ROS–Gazebo bridges. The motion controller publishes to `/cmd_vel_test`, which is bridged to the simulated robot.

![Gesture-controlled robot in Gazebo simulation](docs/screenshots/gazebo_simulation.png)

### 4. Launch the physical iRobot Create 3

Connect the robot and confirm the Ethernet/DDS configuration and ROS 2 communication before running:

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 launch gesture_bringup gesture.launch.py mode:=robot
```

This mode publishes to `/cmd_vel` for the physical robot. `robot` is the launch file's default mode; specify the mode explicitly to avoid launching the wrong target.

![Physical iRobot Create 3 demonstration](docs/screenshots/physical_robot.jpg)

### Environment-specific paths

The current launch file uses these paths:

```text
~/ros2_ws/simulation/worlds/diff_drive.sdf
~/ros2_ws/src/vision/vision/hand_mediapipe.py
~/ros2_mediapipe_venv/bin/python
```

If you use a different workspace or virtual-environment location, update `src/gesture_bringup/launch/gesture.launch.py`. Physical robot DDS/network settings are machine-specific and should be configured locally rather than committed to Git.

## Limitations and Future Improvements

- Gesture recognition can be affected by lighting, occlusion, and camera orientation.
- Classification uses hand-landmark geometry and rules; it is **not** a separately trained gesture-classification model.
- Launch paths and Python environment setup are currently tailored to the development machine.
- Future work could include configurable gesture thresholds, automated tests, latency measurements, and additional robot-side safety checks.

## Project Context

Developed as an extension of a ROS 2 vision and motion-control assignment, with a unified workflow for Gazebo simulation and physical iRobot Create 3 demonstrations.
