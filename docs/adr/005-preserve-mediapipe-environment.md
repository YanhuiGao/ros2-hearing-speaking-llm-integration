# ADR-005: Preserve Existing MediaPipe Environment

## Status

Accepted

## Context

The existing MediaPipe environment has dependency warnings and slow initialization, but component-level gesture regression tests succeeded. Unnecessary dependency changes could destabilize the earlier project.

## Alternatives Considered

- Upgrade or repair the existing environment now: may resolve warnings but introduces regression risk.
- Recreate the environment: requires additional compatibility testing.
- Preserve the existing environment and document limitations: minimizes unrelated changes.

## Decision

Retain the existing MediaPipe virtual environment and launch interpreter configuration. Do not upgrade or reinstall its dependencies solely for hearing development. Address future gesture-specific issues separately with targeted tests.

## Rationale

The hearing application has an independent environment, so repairing unrelated gesture dependencies is not required for current development.

## Consequences

### Positive Consequences

- Reduces regression risk and preserves existing functionality.
- Keeps hearing development independent.

### Negative Consequences

- Existing dependency warnings and slow startup remain.
- Future maintenance may still require dependency remediation.

## Validation Evidence

A MediaPipe lifecycle test completed with initialization of 37.256 seconds, blank-frame inference of 0.114 seconds and successful cleanup. Camera and image publishing tests passed. Seven gesture states and ten motion safety tests passed in component-level testing.

## Known Limitations

Missing dependency warnings include jax, jaxlib, opencv-contrib-python, sentencepiece and sounddevice, alongside the inherited PyGObject/Pycairo warning. Slow initialization root cause remains unknown. No complete simultaneous gesture pipeline or physical robot regression test was performed in this validation stage.

## Related Documentation

- [ADR Index](README.md)
- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
