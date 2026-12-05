# Hearing ROS 2 Interface Specification

Design baseline; interfaces not yet generated or tested. Default namespace /hearing; relative names below.

| Name | P0 type | P1 type | Direction |
|---|---|---|---|
| recording | std_msgs/String | Recording | Recorder → STT |
| words | std_msgs/String | TurnText | STT → client (P0) or response node (P1) |
| response | — | TurnText | Response node → client |
| speak | Speak | — | Client → speaking service |
| speak_turn | — | SpeakTurn | Client → speaking service |
| record_once | std_srvs/Trigger | same | Operator → recorder |
| status/turn_result | std_msgs/String | TurnEvent | Components → controller |
| status/conversation | — | ConversationStatus | Controller → observers |

Readiness topics: status/recording_ready, status/stt_ready, status/client_ready, status/speaking_ready and P1 status/response_ready; std_msgs/Bool. Trigger success means accepted, not completed. P0 String recording payload is an absolute WAV path; words is recognized text. Echo formatting occurs once in client (P0) or provider (P1).

## Interface schemas

Speak.srv:
```text
string words
---
string response
```
SpeakTurn.srv (P1, proposed):
```text
string turn_id
string words
---
string turn_id
string response
```
Recording.msg:
```text
string turn_id
string file_path
```
TurnText.msg:
```text
string turn_id
string text
```
TurnEvent.msg:
```text
string turn_id
string source
string stage
string event
string error_code
bool resources_released
```
ConversationStatus.msg:
```text
string turn_id
string state
bool ready
bool busy
string error_code
```

## QoS and protocol

Data and event topics: reliable, volatile, keep-last depth 10 candidate. Readiness and observation: reliable, transient-local, keep-last depth 1 candidate. Service QoS uses ROS defaults. Require fresh periodic readiness, not cached true alone. P0 speaking heartbeat may pause during synchronous work; use active request deadline and confirmed outcome. P1 independent heartbeat is planned.

P0 fixed events: recording_failed, stt_completed, stt_no_text, stt_failed, speaking_completed, speaking_failed. Validate event source as far as the controlled deployment allows. No arbitrary external publishers or multiple speech clients in P0. After uncertain completion, block new turns and restart if needed.

P1 validates turn ID, expected source, stage and event; resources_released refers only to the reporting component. Terminal service response and confirmed release govern completion; delayed events cannot regress state. Exact grant/ack protocol and metrics fields remain open P1 gates. Observation status alone is not authorization. Do not expose an unrestricted legacy Speak endpoint in P1 continuous mode. This is a proposed safety constraint, not an implemented access-control mechanism.

Service result OK means playback and cleanup completed. Failure uses stable error codes; exact wire encoding and resource-release semantics must be finalized before implementation. No mixed P0/P1 message types in one pipeline. File-path transport assumes shared local filesystem.
