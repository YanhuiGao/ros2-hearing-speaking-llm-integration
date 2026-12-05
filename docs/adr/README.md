# Architecture Decision Records

This directory records accepted engineering decisions for the ROS 2 Hearing, Speaking & LLM Integration project. Accepted decisions may include implementation work or validation that remains outstanding.

| ADR | Decision | Status |
|---|---|---|
| ADR-001 | [ALSA-first, PyAudio-compatible Architecture](001-alsa-first-audio-recording.md) | Accepted |
| ADR-002 | [Functionality First, Optimization Later](002-functionality-first-optimization-later.md) | Accepted |
| ADR-003 | [Explicit Python Interpreter Build Strategy](003-explicit-python-build-interpreter.md) | Accepted |
| ADR-004 | [Independent Build Artifact Isolation](004-independent-build-artifact-isolation.md) | Accepted |
| ADR-005 | [Preserve Existing MediaPipe Environment](005-preserve-mediapipe-environment.md) | Accepted |
| ADR-006 | [LLM Deployment Strategy](006-llm-deployment-strategy.md) | Design accepted; validation pending |
| ADR-007 | [Domain-oriented Package Naming](007-domain-oriented-package-naming.md) | Design accepted; validation pending |
| ADR-008 | [Third-party Licensing and Code Provenance](008-code-provenance-and-licensing.md) | Design accepted; validation pending |
| ADR-009 | [Half-duplex Conversation State Management](009-half-duplex-conversation.md) | Design accepted; validation pending |
| ADR-010 | [Unified Response Provider Architecture](010-unified-response-provider.md) | Design accepted; validation pending |
| ADR-011 | [Asynchronous Communication and Resource Management](011-async-communication-and-resources.md) | Design accepted; validation pending |
| ADR-012 | [Configuration, Error Handling and Observability](012-configuration-and-observability.md) | Design accepted; validation pending |

Each record documents context, alternatives, decision, rationale, consequences, validation evidence and known limitations. Future changes should be documented in new records that reference any superseded decision.

## Related Documentation

- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)

- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)
