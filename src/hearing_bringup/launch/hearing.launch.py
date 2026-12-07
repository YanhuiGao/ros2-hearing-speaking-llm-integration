"""Launch the core hearing and speaking application."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import OpaqueFunction
from launch.substitutions import LaunchConfiguration

from launch_ros.actions import Node


def launch_setup(context):
    """Validate launch arguments and configure application nodes."""

    profile = LaunchConfiguration("profile").perform(context)

    conversation_mode = LaunchConfiguration(
        "conversation_mode"
    ).perform(context)

    config_file = LaunchConfiguration(
        "config_file"
    ).perform(context)

    log_level = LaunchConfiguration(
        "log_level"
    ).perform(context)

    # Only the core profile is enabled during initial development.
    if profile != "core_echo":
        raise RuntimeError(
            f"Profile '{profile}' is not implemented yet."
        )

    # Continuous recording requires the complete conversation controller.
    if conversation_mode != "manual":
        raise RuntimeError(
            "The core_echo profile requires manual conversation mode."
        )

    config_path = Path(config_file).expanduser().resolve()

    if not config_path.is_file():
        raise RuntimeError(
            f"Configuration file not found: {config_path}"
        )

    # Keep the namespace consistent with the YAML node names.
    namespace = "hearing"

    common_arguments = [
        "--ros-args",
        "--log-level",
        log_level,
    ]

    return [

        # Audio recording and file publication.
        Node(
            package="hearing",
            executable="recording_publisher",
            name="recording_publisher",
            namespace=namespace,
            output="screen",
            parameters=[
                str(config_path),
                {
                    "conversation_mode": conversation_mode,
                },
            ],
            arguments=common_arguments,
        ),

        # Whisper speech recognition.
        Node(
            package="hearing",
            executable="words_publisher",
            name="words_publisher",
            namespace=namespace,
            output="screen",
            parameters=[str(config_path)],
            arguments=common_arguments,
        ),

        # Asynchronous speaking service client.
        Node(
            package="speaking",
            executable="speak_client",
            name="speak_client",
            namespace=namespace,
            output="screen",
            parameters=[
                str(config_path),
                {
                    "input_topic": "words",
                    "echo_enabled": True,
                },
            ],
            arguments=common_arguments,
        ),

        # Speech synthesis and audio playback.
        Node(
            package="speaking",
            executable="speak",
            name="speaking_service",
            namespace=namespace,
            output="screen",
            parameters=[str(config_path)],
            arguments=common_arguments,
        ),
    ]


def generate_launch_description():
    """Declare launch arguments and configure the application."""

    package_share = Path(
        get_package_share_directory("hearing_bringup")
    )

    default_config = package_share / "config" / "hearing.yaml"

    return LaunchDescription([

        DeclareLaunchArgument(
            "profile",
            default_value="core_echo",
            description="Application execution profile.",
            choices=[
                "core_echo",
                "unified_echo",
                "ollama",
                "grok",
            ],
        ),

        DeclareLaunchArgument(
            "conversation_mode",
            default_value="manual",
            description="Conversation activation mode.",
            choices=[
                "manual",
                "continuous",
            ],
        ),

        DeclareLaunchArgument(
            "config_file",
            default_value=str(default_config),
            description="Path to the ROS 2 parameter YAML file.",
        ),

        DeclareLaunchArgument(
            "log_level",
            default_value="info",
            description="ROS 2 logging level.",
            choices=[
                "debug",
                "info",
                "warn",
                "error",
                "fatal",
            ],
        ),

        OpaqueFunction(function=launch_setup),
    ])
