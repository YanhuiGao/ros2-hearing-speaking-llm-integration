# Architecture Decision Records

This directory records accepted engineering decisions for the ROS 2 Hearing, Speaking & LLM Integration project. Accepted decisions may include implementation work or validation that remains outstanding.

| ADR | Decision | Status |
|---|---|---|
| ADR-001 | [ALSA-first, PyAudio-compatible Architecture](001-alsa-first-audio-recording.md) | Accepted |
| ADR-002 | [Functionality First, Optimization Later](002-functionality-first-optimization-later.md) | Accepted |
| ADR-003 | [Explicit Python Interpreter Build Strategy](003-explicit-python-build-interpreter.md) | Accepted |
| ADR-004 | [Independent Build Artifact Isolation](004-independent-build-artifact-isolation.md) | Accepted |
| ADR-005 | [Preserve Existing MediaPipe Environment](005-preserve-mediapipe-environment.md) | Accepted |

Each record documents context, alternatives, decision, rationale, consequences, validation evidence and known limitations. Future changes should be documented in new records that reference any superseded decision.

## Related Documentation

- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
