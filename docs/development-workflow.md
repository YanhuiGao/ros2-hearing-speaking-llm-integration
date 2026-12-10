# Shared ROS 2 Workspace and Multi-Remote Git Workflow

A practical development architecture for two related robotics applications, using one source workspace, isolated Python and build environments, and independent GitHub repositories.

## 1. Project context

The [ROS 2 Intelligent Voice-Controlled Robot](https://github.com/YanhuiGao/ros2-hearing-speaking-llm-integration) extends the foundation of the [ROS 2 Vision-Based Gesture Robot Control](https://github.com/YanhuiGao/ros2-vision-gesture-robot-control) project. Rather than duplicating the entire workspace, the development setup retains the existing robotics infrastructure while isolating application-specific dependencies, build outputs and publication workflows.

| Resource | Quantity | Purpose |
|---|---:|---|
| ROS 2 source workspace | 1 | Shared development location |
| Python virtual environments | 2 | Dependency isolation |
| Build/install/log environments | 2 | Build artifact isolation |
| Local Git repository | 1 | Shared commit history |
| Project branches | 2 | Independent development histories |
| Git remotes | 2 | Explicit publication destinations |
| GitHub repositories | 2 | Independent project distribution |

## 2. Architecture

```mermaid
flowchart TD
    W["Shared workspace: ~/ros2_ws"] --> G["Gesture Control"]
    W --> H["Hearing & AI"]
    G --> GV["MediaPipe virtual environment"]
    H --> HV["Hearing virtual environment"]
    GV --> GB["Workspace build / install / log"]
    HV --> HB["ros2_builds/hearing build / install / log"]
    W --> R["One local Git repository"]
    R --> M["main branch"]
    R --> B["hearing branch"]
    M --> O["origin remote"]
    B --> P["hearing remote"]
    O --> GR["Gesture GitHub repository"]
    P --> HR["Hearing GitHub repository"]
    classDef gesture fill:#e0f2fe,stroke:#0284c7,color:#172b4d;
    classDef hearing fill:#ede9fe,stroke:#7c3aed,color:#172b4d;
    class G,GV,GB,M,O,GR gesture;
    class H,HV,HB,B,P,HR hearing;
```

The two applications share a source checkout, not a running perception pipeline. The hearing branch inherits the gesture foundation; switching branches changes the checked-out files. Separate virtual environments and build directories do not create separate Git working trees.

## 3. Actual directory layout

```text
/home/aisd/
├── ros2_ws/                         # Shared source checkout
│   ├── .git/                        # One local Git repository
│   ├── src/                         # Packages on hearing branch
│   │   ├── vision/
│   │   ├── motion/
│   │   ├── gesture_bringup/
│   │   ├── hearing/
│   │   ├── speaking/
│   │   ├── hearing_interfaces/
│   │   └── hearing_bringup/
│   ├── simulation/
│   ├── docs/
│   ├── build/                       # Gesture artifacts
│   ├── install/
│   └── log/                         # Generated when needed
├── ros2_builds/
│   └── hearing/
│       ├── build/
│       ├── install/
│       └── log/
├── ros2_mediapipe_venv/
├── ros2_hearing_venv/
└── ros2_backups/
```

| Layer | Gesture | Hearing |
|---|---|---|
| Python environment | `~/ros2_mediapipe_venv` | `~/ros2_hearing_venv` |
| Main dependencies | MediaPipe, OpenCV | Whisper, PyTorch, gTTS, WebRTC VAD |
| Dependency manifest | `requirements-gesture.txt` | `requirements-hearing.txt`, `constraints-hearing.txt`, `src/hearing/requirements-vad.txt` |
| Build root | `~/ros2_ws` | `~/ros2_builds/hearing` |
| ROS overlay | `~/ros2_ws/install` | `~/ros2_builds/hearing/install` |
| Local branch | `main` (original baseline) | `hearing` |
| Remote | `origin` | `hearing` |
| Remote branch | `origin/main` | `hearing/main` |

## 4. How the two-repository configuration works

Git separates local branches from remote destinations. A remote is a named repository URL, not another local checkout. Both GitHub repositories can have a branch named `main` without conflict.

The following commands illustrate the original setup pattern for an existing gesture repository and a new, empty hearing repository. They are reference commands, **not instructions to recreate the already configured workspace**.

```bash
cd ~/ros2_ws
git status -sb
git remote -v
# Start from the intended, clean gesture baseline.
git switch main
git switch -c hearing
# Keep origin unchanged; add a second destination.
git remote add hearing https://github.com/YanhuiGao/ros2-hearing-speaking-llm-integration.git
# Publish the new branch as main in the new repository.
git push -u hearing hearing:main
```

If the destination repository already contains commits, fetch and inspect its history first; do not force-push to resolve a mismatch. The new branch inherits the original Git history, which is intentional for this case. A second remote does not automatically synchronize or merge the projects.

### Inspect the existing configuration

```bash
git branch -vv
git remote -v
git status -sb
git log --oneline --graph --all -15
```

Expected hearing tracking relationship: `hearing` → `hearing/main`. The original `main` branch name follows the recorded baseline; verify its current existence with `git branch -vv` before switching.

## 5. Isolated development and build environments

Use a fresh terminal for each application. A branch switch does not activate a virtual environment or change an already sourced ROS overlay. In VS Code Remote SSH, select the matching virtual environment interpreter as well.

### Gesture runtime

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source ~/ros2_mediapipe_venv/bin/activate
source ~/ros2_ws/install/local_setup.bash
```

### Hearing runtime

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
source ~/ros2_builds/hearing/install/local_setup.bash
```

### Hearing build (fresh terminal)

Use the hearing branch and a clean terminal without either application overlay already sourced. The explicit interpreter and output paths are part of the actual project configuration.

```bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
source ~/ros2_hearing_venv/bin/activate
export HEARING_BUILD_ROOT="$HOME/ros2_builds/hearing"
python /usr/bin/colcon --log-base "$HEARING_BUILD_ROOT/log" build \
  --base-paths src \
  --build-base "$HEARING_BUILD_ROOT/build" \
  --install-base "$HEARING_BUILD_ROOT/install" \
  --packages-select hearing_interfaces hearing speaking hearing_bringup \
  --executor sequential \
  --cmake-args -DPYTHON_EXECUTABLE="$VIRTUAL_ENV/bin/python"
source "$HEARING_BUILD_ROOT/install/local_setup.bash"
```

For gesture builds, use the original gesture environment and workspace build paths, selecting the gesture packages. Avoid building every package indiscriminately in either environment. For installation prerequisites see [Setup Guide](setup-guide.md).

## 6. Daily Git workflow

Before editing, check the active branch and working tree. Commit or safely preserve outstanding changes before switching branches. Do not switch while a build is running; installed symlinks or runtime resources may still refer to the shared checkout.

```bash
cd ~/ros2_ws
git status -sb
git branch --show-current
git switch hearing
# Edit, build and validate the hearing application.
git diff --check
git add <reviewed-files>
git diff --cached --check
git commit -m "feat: describe the change"
```

`<reviewed-files>` is a placeholder, not a literal shell argument. Stage only intended files.

### Publish to the correct repository

| Project | Local branch | Explicit push command |
|---|---|---|
| Gesture | `main` | `git push origin main:main` |
| Hearing | `hearing` | `git push hearing hearing:main` |

For the hearing project, a conservative publication sequence is:

```bash
git fetch hearing && \
git merge-base --is-ancestor hearing/main hearing && \
git push hearing hearing:main
```

If the ancestor check fails, inspect the divergence rather than forcing a push. Explicit branch names reduce the risk of publishing the wrong checked-out branch. Never push hearing changes to `origin` by accident.

Verify publication:

```bash
git rev-parse hearing
git ls-remote --heads hearing main
git status -sb
```

The local hearing commit and remote main commit should match after a successful push. At the documented checkpoint on 2026-12-10, both were `8d98c29eeddd70166b281a7b07ea4effc3d778b0`, and the working tree was clean.

## 7. Repository hygiene and authentication

Keep generated build/install/log directories, virtual environments, caches, recordings, model weights, local DDS configuration and credentials outside version control. Preserve formal tests, dependency manifests, source code and technical documentation. Review staged changes before publishing. `.gitignore` does not remove files that are already tracked.

For HTTPS authentication, use a supported Git credential manager or a suitably scoped GitHub personal access token. Never put tokens in repository files, remote URLs or shell history. If a VS Code Remote SSH authentication socket becomes stale, use a fresh terminal or clear the stale askpass environment and authenticate again. See [GitHub authentication documentation](https://docs.github.com/en/authentication).

## 8. Trade-offs and future evolution

| Benefit | Limitation or safeguard |
|---|---|
| Reuse existing robotics infrastructure | Branches can diverge; shared changes require deliberate integration |
| Isolate Python dependencies | Activate the correct environment and interpreter |
| Isolate build artifacts | Source the correct overlay; rebuild when necessary |
| Publish independently | Verify branch and remote before pushing |
| Maintain a single checkout | Only one branch can be checked out there at a time |

If simultaneous source development becomes necessary, Git worktrees are a possible next step: they provide separate checkouts backed by one Git repository. That is **not** the current setup. Separate clones are another option when stronger repository isolation is needed.

This architecture is best described as **Shared ROS 2 Workspace with Isolated Build Environments and Multi-Remote Git Workflow**. It combines code reuse, dependency management, build isolation and independent version control without introducing unnecessary workspace duplication.
