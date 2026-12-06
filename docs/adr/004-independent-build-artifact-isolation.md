# ADR-004: Independent Build Artifact Isolation

## Status

Accepted

## Context

The two local Git branches share one source workspace. An earlier hearing-interpreter build overwrote generated gesture artifacts, although source files were unchanged. The gesture artifacts were subsequently rebuilt with system Python.

## Alternatives Considered

- Share build directories: risks stale artifacts and interpreter conflicts.
- Create a separate source workspace: offers stronger source separation but adds another checkout.
- Share the source workspace while separating generated artifacts: preserves the existing workflow.

## Decision

Keep gesture artifacts in `~/ros2_ws/{build,install,log}` and hearing artifacts in `~/ros2_builds/hearing/{build,install,log}`. Use explicit Colcon build, install and log paths and package selection. Start clean terminal sessions and source only the intended project overlay.

## Rationale

Independent generated artifacts reduce cross-project build interference without requiring another source checkout.

## Consequences

### Positive Consequences

- Preserves the original gesture build layout.
- Allows independent interpreter bindings and rebuilds.

### Negative Consequences

- Developers must manage branch, environment and overlay selection explicitly.
- Separate generated directories consume additional disk space.

## Validation Evidence

After the isolated hearing probe build, all 171 baseline file SHA-256 checks passed and the directory tree comparison showed all 257 entries unchanged. Five gesture console scripts retained system Python bindings. Both overlay discovery directions were checked. Probe artifacts were archived and empty hearing directories recreated.

The subsequent isolated four-package build completed in 13.8 seconds. Before/after SHA-256 manifests matched for 178 original files, and directory tree manifests matched for 271 entries, including symbolic link targets. The tracked gesture source diff was empty. See the [Package Validation Report](../hearing-package-validation.md).

## Known Limitations

Checksums do not cover every filesystem metadata attribute. Isolation does not extend to DDS, topics, services, hardware or CPU resources. Concurrent operation and application-level runtime regression remain unverified.

## Related Documentation

- [ADR Index](README.md)
- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
