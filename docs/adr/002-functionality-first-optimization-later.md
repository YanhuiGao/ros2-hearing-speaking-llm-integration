# ADR-002: Functionality First, Optimization Later

## Status

Accepted

## Context

Whisper produced usable transcriptions but also recognition errors. The reference CPU has limited resources, and the complete ROS 2 application is not yet implemented.

## Alternatives Considered

- Optimize recognition accuracy before integration: may improve text quality but delays system development.
- Use a larger model immediately: may increase compute and memory requirements.
- Establish a functional baseline first: permits later controlled comparisons.

## Decision

Use Whisper `base.en` on CPU with FP32, two CPU threads, English language and temperature zero as the provisional baseline. Load the model once and reuse it. Preserve raw transcription text. Defer formal accuracy benchmarking and model/provider comparisons until the core application works.

## Rationale

A working end-to-end baseline makes later optimization measurable and separates recognition problems from integration failures.

## Consequences

### Positive Consequences

- Earlier integration feedback.
- A repeatable baseline for future model comparisons.

### Negative Consequences

- Recognition errors may propagate to response generation.
- The provisional model may not be optimal.

## Validation Evidence

Five eight-second recordings were transcribed successfully. Total inference time was 7.507 seconds, mean 1.501 seconds and aggregate real-time factor 0.188. One nine-word reference example had three substitutions (33.33% WER). The standalone echo pipeline completed three rounds.

## Known Limitations

Functional completion is not recognition accuracy. Accent-related causes have not been established. Formal WER evaluation and comparative CPU benchmarking are deferred. LLM text correction is distinct from direct audio transcription; neither has been validated here.

## Related Documentation

- [ADR Index](README.md)
- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
