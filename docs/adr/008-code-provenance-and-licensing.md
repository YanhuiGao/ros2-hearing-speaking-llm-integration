# ADR-008: Third-party Licensing and Code Provenance

## Status

Accepted at design level; implementation and validation pending.

## Context

Reference implementations and inherited code may have different redistribution permissions.

## Alternatives Considered

- Copy reference implementations
- independently implement required behavior
- reuse explicitly licensed components with notices.

## Decision

Prefer independent implementations. Review actual reused code and retain applicable notices. Do not redistribute materials without established permission. Do not assign a repository-wide license until ownership is reviewed.

## Rationale

Protects provenance and avoids unsupported ownership claims.

## Consequences

Requires a source audit before publication. BSD-3-Clause reuse requires preservation of notices and disclaimer, including binary distribution materials, and prohibits unauthorized endorsement.

## Validation Evidence

The supplied unr_deepspeech license was inspected: copyright 2018 Bryson Lingenfelter, Nate Thom, Sybille Horcholle and Richard Kelley.

## Known Limitations

No completed code provenance audit; include the full applicable license if code is reused. Existing repository ownership and other permissions remain unverified.

## Related Documentation

- [ADR Index](README.md)
- [Architecture](../hearing-architecture.md)
- [Interfaces](../hearing-interfaces.md)
- [Configuration](../hearing-configuration.md)

## Interim License Declaration

Apache-2.0 is the candidate license for independently developed project code and documentation.

Until the code provenance and licensing review is complete, package metadata uses `LicenseRef-Undetermined` as a temporary identifier. This identifier does not grant permission to use, modify, or redistribute the code.

A repository-wide license declaration is deferred until ownership, third-party licensing obligations, and redistribution permissions have been verified.

Applicable third-party copyright notices, license terms, and attribution requirements must be preserved.
