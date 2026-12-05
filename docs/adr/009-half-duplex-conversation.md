# ADR-009: Half-duplex Conversation State Management

## Status

Accepted at design level; implementation and validation pending.

## Context

Recording during playback can capture the application’s own output. Distributed tasks may finish late or fail.

## Alternatives Considered

- Independent periodic recording
- full duplex
- centralized half-duplex controller.

## Decision

Host a pure Python ConversationController in RecordingPublisher. Authorize one turn at a time. P0 manual only; P1 correlated UUID turns and optional continuous mode. Require confirmed resource release and cooldown before new recording.

## Rationale

Single state authority simplifies coordination without a sixth process.

## Consequences

Controller is a single point of coordination. Fail closed on uncertain resource state; restart the pipeline when safe recovery cannot be established.

## Validation Evidence

Standalone sequential pipeline completed three rounds; distributed state machine not tested.

## Known Limitations

P1 server authorization, event ordering, duplicate rejection and acoustic cooldown require implementation and tests.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
