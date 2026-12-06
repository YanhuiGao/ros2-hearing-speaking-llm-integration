# Hearing Package Infrastructure Validation

## Scope and environment

Reference platform: Ubuntu 22.04, ROS 2 Humble, Python 3.10.12, hearing virtual environment. Four package skeletons were built using explicit interpreter selection, sequential Colcon execution and independent build, install and log directories. This report records observed infrastructure results, not application readiness.

## Build results

| Package | Build duration | Result |
|---|---:|---|
| hearing_interfaces | 8.73 s | PASS |
| hearing | 1.57 s | PASS |
| speaking | 1.57 s | PASS |
| hearing_bringup | 1.59 s | PASS |

Colcon reported four packages finished in 13.8 seconds. No errors or warnings were shown in the supplied build output.

## Acceptance results

| ID | Check | Observed result |
|---|---|---|
| 01 | Build environment | PASS: hearing venv and Humble underlay |
| 02 | Gesture baseline | PASS: 178 file hashes and 271 tree entries |
| 03 | Independent build | PASS: 4/4 packages |
| 04 | Installed prefixes | PASS: 4/4 under independent install root |
| 05 | Speak interface discovery | PASS: string words / string response |
| 06 | Generated objects and type support | PASS: request, response and ROS type support |
| 07 | Installed module imports | PASS: 19/19 |
| 08 | Executable discovery | PASS: 5/5 |
| 09 | Entry points and interpreter | PASS: 5/5 bound to hearing venv |
| 10 | Placeholder execution | PASS: 5/5 expected exit code 1 and pending message |
| 11 | Installed resources | PASS: launch and YAML byte-identical; 5 node configurations, 75 parameters |
| 12 | Launch arguments | PASS: profile, conversation_mode, config_file, log_level |
| 13 | Launch rejection | PASS: 5/5 unsupported configurations |
| 14 | Gesture artifact content | PASS: 178/178 checksums unchanged |
| 15 | Gesture artifact tree | PASS: 271/271 entries unchanged |
| 16 | Gesture tracked source | PASS: no diff against HEAD |

All 16 infrastructure acceptance checks passed. A subsequent inspection confirmed all three recorded CMake Python executable variables pointed to the hearing virtual environment.

## Reproduction

Follow the [Build and Runtime Guide](hearing-build-guide.md). Compare original gesture artifact SHA-256 manifests and filesystem tree manifests before and after building. Verify installed package prefixes, generated service objects and type support, module locations, console script entry points and interpreter paths. Compare installed launch and YAML resources byte-for-byte with their source files. Inspect launch arguments using `--show-args`.

The rejection checks covered unified_echo, ollama, grok, continuous mode and a nonexistent configuration path. The normal core_echo application launch was not executed.

## Limitations

The executable modules remain placeholders. ROS topic and service exchanges, runtime parameter binding, audio processing, LLM inference, resource cleanup and conversation control are not validated by this build. The generated package tests have not been run. Artifact comparison covers regular-file contents and tree entries including symlink targets, not all filesystem metadata or concurrent hardware/DDS operation. Gesture runtime regression and fresh-machine deployment remain separate validation tasks. Code provenance and final licensing remain unresolved.

See [ADR-003](adr/003-explicit-python-build-interpreter.md) and [ADR-004](adr/004-independent-build-artifact-isolation.md).
