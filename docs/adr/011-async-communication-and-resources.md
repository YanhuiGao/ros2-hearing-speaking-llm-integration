# ADR-011: Asynchronous Communication and Resource Management

## Status

Accepted at design level; implementation and validation pending.

## Context

Blocking callbacks and uncorrelated completion can cause stalled executors or unsafe overlap.

## Alternatives Considered

- Blocking pipeline
- unbounded worker queues
- bounded asynchronous operations.

## Decision

Use one in-flight worker per expensive stage, executor-side result handling and asynchronous SpeakClient futures. P0 synchronous speaking service in its own process. P1 adds SpeakTurn and separate heartbeat callback group with two executor threads as a candidate. RecordingPublisher owns WAV cleanup; SpeakingService owns temporary MP3 cleanup.

## Rationale

Preserves executor responsiveness and explicit resource ownership.

## Consequences

Timeout is not cancellation. Threads and remote inference may continue; queued service requests require authorization checks.

## Validation Evidence

Standalone subprocess and ROS messaging tests passed; integrated concurrency not tested.

## Known Limitations

Verify shutdown, callback groups, resource release, stale requests and bounded work.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
