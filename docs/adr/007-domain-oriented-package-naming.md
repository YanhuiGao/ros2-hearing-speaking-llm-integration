# ADR-007: Domain-oriented Package Naming

## Status

Accepted at design level; implementation and validation pending.

## Context

The existing vision and motion packages must remain intact. A compatible speech interface is needed.

## Alternatives Considered

- Reuse existing packages
- create one monolithic package
- separate domain packages.

## Decision

Create hearing_interfaces (ament_cmake), hearing, speaking and hearing_bringup (ament_python). Keep the existing gesture packages unchanged. Define Speak.srv with string words and string response.

## Rationale

Separates interface generation, recognition, speech output and deployment.

## Consequences

Additional package metadata and dependency management are required.

## Validation Evidence

ROS interface generation tools were found in the reference environment; new packages have not been built.

## Known Limitations

Verify generated Python imports, isolated build and compatibility with expected external clients.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
