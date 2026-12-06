# ADR-003: Explicit Python Interpreter Build Strategy

## Status

Accepted

## Context

System Colcon uses a `/usr/bin/python3` shebang. Activating the hearing virtual environment alone does not guarantee that generated console scripts bind to that environment.

## Alternatives Considered

- Invoke system Colcon normally: may generate system-Python console scripts.
- Install another Colcon distribution in the virtual environment: adds dependency management overhead.
- Invoke system Colcon through the active hearing Python: reuses installed ROS tooling.

## Decision

Use the hearing virtual environment created with system-site-packages and invoke Colcon as `python /usr/bin/colcon` with the independent build paths defined in ADR-004. Verify the generated console script shebang and runtime interpreter.

## Rationale

Explicit interpreter selection was verified using an ament_python runtime probe without reinstalling system ROS tools.

## Consequences

### Positive Consequences

- Hearing dependencies are available to generated Python entry points.
- Existing system ROS tooling is reused.

### Negative Consequences

- Builds require correct virtual environment activation.
- Generated scripts depend on the virtual environment path.

## Validation Evidence

The isolated runtime probe used the hearing virtual environment interpreter, imported ROS 2 and hearing dependencies, initialized a node, completed three timer callbacks and shut down successfully.

The subsequent four-package build verified all five Python console script interpreter bindings. CMake cache entries `PYTHON_EXECUTABLE`, `Python3_EXECUTABLE` and `_Python3_EXECUTABLE` all pointed to the hearing virtual environment Python. Generated Speak type support loaded successfully. See the [Package Validation Report](../hearing-package-validation.md).

## Known Limitations

Validated for ament_python and the hearing_interfaces ament_cmake package on the reference platform, not all build types. Application behavior remains unverified. Never run an unrestricted hearing build into the original gesture artifact directories.

## Related Documentation

- [ADR Index](README.md)
- [Environment Setup Guide](../hearing-environment-setup.md)
- [Build and Runtime Guide](../hearing-build-guide.md)
