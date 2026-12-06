# ROS 2 Audio Recording Validation

## Reference environment and results

Ubuntu 22.04, ROS 2 Humble, Python 3.10.12, Intel Core i5-5200U, ALSA 1.2.6. Tests were performed on the reference laptop with an isolated hearing virtual environment and build overlay.

| Check | Observed result |
| --- | --- |
| AudioUtils | 18/18 passed |
| AudioRecorder | 20/20 passed |
| RecordingPublisher | 20/20 passed |
| Installed regression | 58/58 passed in 1.12 s |
| Four-package incremental build | 4/4 in 6.85 s; no reported warnings |
| Installed source comparison | 4/4 modules byte-identical |
| Gesture isolation | 178 checksums and 271 tree entries identical to historical baseline |

## Error handling and regression

| ID | Scenario | Result |
| --- | --- | --- |
| REC-E01 | Invalid startup parameters | PASS |
| REC-E02 | Invalid ALSA device | PASS |
| REC-E03 | Recording timeout | PASS |
| REC-E04 | Invalid recording directory | PASS |
| REC-E05 | File ownership and cleanup | PASS |
| REC-E06 | Recovery after timeout | PASS |
| REC-E07 | Repeated requests | Conditional PASS; see REC-003 |
| REC-E08 | Shutdown robustness | PASS within tested scenarios |
| REC-E09 | Automated node regression | PASS |

Run the functional regression in the activated hearing overlay:

```bash
python -m pytest --import-mode=importlib src/hearing/test/test_audio_utils.py src/hearing/test/test_audio_recorder.py src/hearing/test/test_recording_publisher.py -q
```

The node regression uses real rclpy nodes with mocked recording and worker behavior; it does not replace live ALSA or DDS integration tests. Generated lint tests are outside the 58-test count.

## Real recording integration

Three sequential requests were accepted and produced three unique WAV files, each 8.000 s, 16 kHz, mono PCM16, mode 0600.

| Cycle | Audio duration (s) | Request-to-publication time (s) |
| --- | ---: | ---: |
| 1 | 8.000 | 8.112 |
| 2 | 8.000 | 8.049 |
| 3 | 8.000 | 8.046 |
| Mean | 8.000 | 8.069 |

Mean additional elapsed time was approximately 69 ms (0.86% of audio duration), not isolated CPU time. No duplicate publications or unexpected files were observed. Direct SIGTERM shutdown exited successfully without context errors; completed WAVs were preserved until test-owned temporary directory cleanup. No residual arecord or recording publisher processes or discovered ROS nodes were reported.

## Issue register

| ID | Finding | Status |
| --- | --- | --- |
| ENV-001 | Overlay environment configuration | Resolved |
| TEST-001 | Humble publisher discovery API | Resolved using node.count_publishers |
| TEST-002 | Wrapper process signal targeting | Corrected test method; wrapper exit behavior not fully characterized |
| REC-001 | Invalid ROS context during shutdown | Resolved in tested direct-executable scenarios |
| REC-002 | Active recording shutdown | Resolved in tested scenarios; cooperative wait remains |
| REC-003 | Unpaced burst request response timeout | Deferred |

REC-003: An unpaced burst of 20 requests yielded 11 observed server callbacks (one accepted, ten busy); nine responses were not observed within the test deadline. Controlled 10-request and paced 20-request tests completed all responses with exactly one accepted request per test and no queued recordings. Default service QoS depth 10 may contribute, but the cause is not proven. No QoS change was made.

## Known limitations

- Cooperative shutdown waits for the active worker; it does not guarantee immediate cancellation. Group SIGINT interrupted arecord in testing; node-only SIGTERM allowed an active eight-second recording to finish. These signal scopes are not directly comparable.
- File ownership is path-based, not inode-based; TOCTOU, concurrent external modification and runtime filesystem failures are not fully covered. Existing directory permissions are not automatically tightened.
- Readiness describes the recording component, not the entire conversation. Busy is released after recording result handling, not after downstream playback.
- Completed WAV retention is intentional at this stage; the planned STT resource-release protocol and retain_audio policy are not yet implemented.
- Fresh-machine deployment, long-duration reliability, audio intelligibility, speech accuracy, full half-duplex coordination and physical robot interaction remain unverified.
- Gesture isolation checks establish file-content and tree equivalence, not runtime regression or live remote branch state.
- Code provenance and redistribution permission remain under review; existing third-party notices must be retained. Package license metadata is provisional.

These results establish recording-component acceptance within the tested scope, not production readiness.
