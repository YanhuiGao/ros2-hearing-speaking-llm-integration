# ADR-012: Configuration, Error Handling and Observability

## Status

Accepted at design level; implementation and validation pending.

## Context

Hardcoded settings and unrestricted logs make deployment and diagnosis difficult.

## Alternatives Considered

- Hardcoded settings
- multiple duplicated YAML files
- single configuration with launch profiles.

## Decision

Use hearing.yaml with explicit launch overrides, startup-only validated parameters, stable error codes, private runtime directories and bounded metrics. Read XAI_API_KEY from environment only. Default to manual core_echo and disable transcript logging.

## Rationale

Reproducible configuration and privacy-aware diagnostics without extra infrastructure.

## Consequences

Cross-node configuration and metrics transport require validation. Environment variables are not a complete secret store.

## Validation Evidence

Historical standalone metrics provide a baseline only.

## Known Limitations

Validate namespace matching, watchdog budgets, log redaction, cleanup and shutdown; no production tests run.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
