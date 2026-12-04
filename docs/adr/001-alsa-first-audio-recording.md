# ADR-001: ALSA-first, PyAudio-compatible Architecture

## Status

Accepted

## Context

PyAudio repeatedly reported input overflow on the reference Ubuntu laptop despite changes to sample rate, channel count, buffer size and callback mode. Native ALSA recording succeeded. The precise cause of the PyAudio failures remains unknown.

## Alternatives Considered

- Continue tuning PyAudio: preserves the instructor template approach but further tuning would delay development without an established root cause.
- Use ALSA directly: provides a tested Linux recording path with format conversion.
- Remove PyAudio entirely: reduces dependencies but eliminates the planned compatibility option.

## Decision

Use ALSA `arecord` as the default recording backend, retaining PyAudio as an optional future backend. Expose backend, device, sample rate and channel count as application configuration. Use `plughw:CARD=PCH,DEV=0` on the reference machine and signed 16-bit PCM WAV at 16 kHz, mono. Use a bounded subprocess for fixed-duration recording; dynamic recording remains future work.

## Rationale

ALSA produced repeatable Whisper-compatible recordings without requiring system-wide audio configuration changes.

## Consequences

### Positive Consequences

- Stable recording foundation and explicit device selection.
- A configurable backend boundary supports future portability.

### Negative Consequences

- ALSA is Linux-specific and requires an external executable.
- The optional PyAudio backend still requires implementation and validation.

## Validation Evidence

Five eight-second recordings passed format checks and subjective playback review. All 640,000 samples were inspected; no full-scale clipped samples were detected. The standalone integrated audio pipeline completed three rounds.

## Known Limitations

The PyAudio overflow root cause is unresolved. Five short recordings do not establish long-duration reliability or absence of dropped samples. Compliance with any mandatory instructor PyAudio requirement remains to be confirmed.

## Related Documentation

- [ADR Index](README.md)
- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
