
cmake_minimum_required(VERSION 3.8)
project(hearing_interfaces)

# Locate the ROS 2 build system and interface generators.
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

# Generate language-specific bindings for custom interfaces.
rosidl_generate_interfaces(${PROJECT_NAME}
  "srv/Speak.srv"
)

# Export runtime dependencies to downstream packages.
ament_export_dependencies(rosidl_default_runtime)

ament_package()
