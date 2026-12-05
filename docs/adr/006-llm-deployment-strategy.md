# ADR-006: LLM Deployment Strategy

## Status

Accepted at design level; implementation and validation pending.

## Context

The reference Ubuntu laptop has a locally operating Ollama runtime, as reported by the developer. ROS integration and model performance remain unverified.

## Alternatives Considered

- Remote Windows host
- local Ubuntu runtime
- cloud-only inference.

## Decision

Use local Ubuntu Ollama at http://localhost:11434, explicit cloud Grok at https://api.x.ai/v1, and deterministic Echo. No automatic provider fallback.

## Rationale

Local deployment avoids a second host; Echo enables repeatable tests; cloud inference remains optional.

## Consequences

Local inference competes for CPU and RAM. Cloud inference transmits text and may incur charges. gTTS requires network access even with local Ollama.

## Validation Evidence

Standalone Ollama operation reported; exact installed model and ROS integration not verified.

## Known Limitations

Confirm model availability, latency, memory and network failure behavior.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
