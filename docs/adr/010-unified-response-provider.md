# ADR-010: Unified Response Provider Architecture

## Status

Accepted at design level; implementation and validation pending.

## Context

Echo, local inference and cloud inference should share one application boundary.

## Alternatives Considered

- Provider-specific nodes
- framework-based orchestration
- small strategy interface.

## Decision

Use ResponseProvider.generate_response(text), EchoProvider, OllamaProvider and GrokProvider with a startup factory. Echo formats I heard: "text" once. Use requests for HTTP providers; no automatic cross-provider fallback.

## Rationale

Limits coupling and allows deterministic provider tests.

## Consequences

Provider-specific validation, timeout and response parsing remain necessary. No conversation memory or streaming initially.

## Validation Evidence

Standalone echo behavior established; provider classes not implemented.

## Known Limitations

Verify actual model IDs, HTTP contracts, text limits, errors and provider isolation.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
