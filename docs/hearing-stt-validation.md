# Speech Recognition Validation

## 1. Validation Objectives

The validation process evaluates speech recognition functionality, model reuse, audio integrity, asynchronous ROS 2 communication, error recovery, lifecycle management, and compatibility with the existing gesture-control workspace.

Testing combines automated functional tests, actual Whisper inference, ROS 2 integration tests, and physical microphone recordings.

## 2. Test Environment

| Component | Configuration |
|---|---|
| Operating system | Ubuntu 22.04.5 LTS |
| ROS distribution | ROS 2 Humble |
| Python | 3.10.12 |
| Processor | Intel Core i5-5200U |
| Memory | Approximately 7.7 GiB |
| GPU acceleration | Disabled |
| Whisper model | base.en |
| Whisper version | 20250625 |
| PyTorch | 2.14.1+cpu |
| NumPy | 1.26.4 |
| CPU inference threads | 2 |
| Audio format | 16 kHz, mono, PCM16 WAV |
| Recording duration | 8 seconds |
| Test ROS domain | 73 |

The hearing subsystem uses an independent Python virtual environment and dedicated build, install, and log directories.

## 3. Automated Functional Testing

The final installed-package regression completed successfully.

| Test Module | Tests Passed |
|---|---:|
| AudioUtils | 17 |
| AudioRecorder | 21 |
| RecordingPublisher | 20 |
| SpeechRecognizer | 82 |
| WordsPublisher | 73 |
| **Total** | **213** |

Final execution result: 213 passed in 5.30 seconds.

The tests exercise configuration validation, model initialization, model reuse, WAV validation, transcription results, no-speech filtering, asynchronous execution, concurrent request rejection, readiness reporting, error recovery, file preservation, and shutdown behavior.

The test count represents functional test cases rather than measured code coverage.

## 4. Model Initialization and Reuse

Model validation confirmed that the cached Whisper model could be loaded successfully using CPU inference.

Repeated initialization requests reused the existing model instance. Concurrent initialization testing confirmed that the underlying model loader was invoked only once.

Missing and corrupted checkpoint tests produced controlled failures. Recovery testing demonstrated that model initialization could succeed after the checkpoint configuration was restored.

The final integrated error-recovery test loaded the model in 0.876 seconds and reused the same model throughout all scenarios.

## 5. No-Speech Filter Validation

The no-speech threshold was evaluated using 12 audio samples.

| Audio Category | Samples | Expected Behavior | Result |
|---|---:|---|---|
| Normal speech | 5 | Preserve transcription | PASS |
| Quiet speech | 2 | Preserve transcription | PASS |
| Short utterance | 1 | Preserve transcription | PASS |
| Background noise | 3 | Suppress unusable text | PASS |
| Digital silence | 1 | Suppress unusable text | PASS |
| **Total** | **12** | | **PASS** |

The selected no-speech probability threshold of 0.7 preserved nonempty output for all eight speech-labelled samples and suppressed output for all four no-speech samples.

Some quiet-speech samples retained repeated or inaccurate text. Preserving nonempty output does not establish transcription accuracy.

The threshold was calibrated and evaluated using the available samples rather than an independent held-out dataset. Broader validation is required before generalizing these results.

## 6. ROS 2 Integration Validation

The installed WordsPublisher node successfully processed five existing WAV recordings through ROS 2 communication.

All five requests produced recognized text and a corresponding stt_completed event.

The average observed DDS input-to-result latency was approximately 1.535 seconds.

The readiness heartbeat remained active during transcription, with an observed maximum interval of approximately 1.001 seconds.

Input WAV checksums remained unchanged, and no duplicate results were observed within the test observation windows.

## 7. Runtime Error Handling

The runtime error-handling suite completed 18 processing scenarios successfully, including nine recovery cases.

The scenarios covered empty input paths, missing files, corrupted WAV files, invalid sample rates, silence, background noise, and overlapping transcription requests.

Observed outcome events:

| Outcome | Count |
|---|---:|
| stt_completed | 10 |
| stt_no_text | 4 |
| stt_failed | 4 |
| **Total** | **18** |

Ten recognized-text messages were published.

The overlapping request test confirmed that a busy transcription request was rejected without producing an additional result event.

Eight invalid startup configurations were also tested successfully.

No unexpected node termination, duplicate output, or input-file modification was observed during these tests.

## 8. Real-Time Microphone Integration

Six real-time microphone recording and transcription cycles completed successfully.

| Test | Recording (s) | STT Stage (s) | Total (s) |
|---|---:|---:|---:|
| INT-01 | 8.096 | 1.795 | 9.892 |
| INT-02 | 8.100 | 1.495 | 9.594 |
| INT-03 | 8.100 | 1.495 | 9.595 |
| INT-04 | 8.105 | 1.545 | 9.650 |
| INT-05 | 8.096 | 1.445 | 9.541 |
| Regression | 8.094 | 1.789 | 9.883 |
| **Mean** | **8.099** | **1.594** | **9.693** |

All six recordings contained valid eight-second WAV audio and produced nonempty transcription results.

The observed end-to-end latency ranged from 9.541 to 9.892 seconds.

The final regression recording produced the exact reference text.

These results demonstrate successful recording-to-transcription integration, not a measured speech recognition accuracy rate.

## 9. Integrated Error Handling and Recovery

Five additional integration scenarios evaluated error isolation between RecordingPublisher and WordsPublisher.

| ID | Scenario | Result |
|---|---|---|
| IE01 | Invalid recording device and failure isolation | PASS |
| IE02 | Concurrent recording request rejection | PASS |
| IE03 | Physical microphone recording without speech | PASS |
| IE04 | Invalid WAV input isolation | PASS |
| IE05 | Complete pipeline recovery | PASS |

The invalid recording device produced a controlled RECORDING_FAILED error without publishing an audio path or triggering speech recognition.

The recording node was restarted with the correct device configuration. The speech recognition node remained running throughout the test.

Concurrent recording requests produced one ACCEPTED response and one BUSY response.

The silent recording produced stt_no_text without publishing recognized text.

The invalid WAV input produced stt_failed without affecting subsequent processing.

The final recovery recording produced the expected transcription while reusing the original Whisper model.

### Performance During Error-Recovery Testing

| Metric | IE02 | IE03 | IE05 |
|---|---:|---:|---:|
| Recording processing (s) | 8.103 | 8.101 | 8.105 |
| Whisper inference (s) | 1.751 | 1.491 | 1.393 |
| STT processing (s) | 1.793 | 1.543 | 1.444 |
| Real-time factor | 0.219 | 0.186 | 0.174 |

All three completed WAV files and the injected invalid input file retained their original checksums.

The test produced two recognized-text messages and four transcription outcome events. The model was loaded exactly once.

## 10. Lifecycle and Shutdown Validation

The WordsPublisher lifecycle was tested using SIGINT and SIGTERM during idle and active-request conditions.

| Scenario | Exit Code | Shutdown Duration |
|---|---:|---:|
| Idle SIGINT | 0 | 0.577 s |
| Idle SIGTERM | 0 | 0.578 s |
| Active-request SIGINT | 0 | 2.414 s |
| Active-request SIGTERM | 0 | 2.392 s |

All four lifecycle scenarios completed successfully.

The tests observed unavailable readiness during shutdown, no late transcription results, preserved input files, and removal of ROS 2 communication endpoints.

Active-request tests establish shutdown behavior for the observed workloads. They do not establish a hard shutdown deadline or forced cancellation of active inference.

The final recording-to-STT regression also verified graceful shutdown of both nodes.

| Node | Exit Code | Shutdown Duration |
|---|---:|---:|
| RecordingPublisher | 0 | 0.215 s |
| WordsPublisher | 0 | 0.565 s |

No residual node processes or unexpected shutdown publications were observed.

Temporary test directories were removed successfully by the validation harness.

## 11. Final Build Validation

The four hearing-related packages were rebuilt successfully using the independent hearing build environment.

| Package | Build Duration |
|---|---:|
| hearing_interfaces | 0.95 s |
| hearing | 1.72 s |
| speaking | 1.56 s |
| hearing_bringup | 1.60 s |

Total build duration: 6.19 seconds.

Additional verification results:

- Source-to-install SHA-256 comparison: 22 of 22 Python modules matched.
- ROS 2 executable discovery: five expected executables available.
- Speak service interface: verified.
- Installed-package regression: 213 of 213 tests passed.
- Python syntax and basic formatting: four of four changed files passed.
- Git whitespace validation: passed.

The build was incremental. Speaking and response-generation components were verified at the build and interface level only.

## 12. Gesture Workspace Isolation

The original gesture-control workspace was compared against its historical build and source-code baselines.

| Validation | Result |
|---|---|
| Build artifact checksums | 178 of 178 unchanged |
| Filesystem structure records | 271 of 271 unchanged |
| Original ROS 2 source files | 31 of 31 unchanged |
| Original main branch | Unchanged |
| Local main and origin/main references | Consistent |

The original gesture-control baseline commit was:

`6939eee9d2a8b0533eb8bdd09fe234a9ff9cdc79`

These results confirm source and build-artifact isolation for the inspected workspace. They do not replace physical robot or gesture-control runtime regression testing.

## 13. Issue Resolution

| Issue | Description | Status |
|---|---|---|
| STT-001 | No-speech hallucination in evaluated samples | Resolved within tested samples |
| STT-TEST-001 | Unresolved mock Future during test teardown | Resolved |
| INT-TEST-001 | Incorrect node-specific shutdown assertion | Resolved |

The two test-harness issues were corrected without modifying production behavior.

Recognition accuracy improvements remain deferred.

## 14. Validation Boundaries

The completed tests establish functional correctness and observed runtime behavior within the tested environment.

They do not establish general speech recognition accuracy, production-scale reliability, hard real-time guarantees, or compatibility with all microphones and background-noise conditions.

Global conversation-level concurrency control, automatic audio-retention management, speaking integration, and LLM response generation remain outside the current validation scope.

## 15. Conclusion

The speech recognition subsystem successfully integrates asynchronous audio recording, local Whisper inference, ROS 2 communication, readiness monitoring, and recoverable error handling.

The completed automated and runtime tests provide a validated foundation for subsequent speech synthesis and conversational response integration.

The original gesture-control workspace remains unchanged within the verified source and build-artifact boundaries.
