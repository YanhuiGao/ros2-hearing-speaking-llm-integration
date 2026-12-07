
"""Launch hearing, speaking, LLM, and optional motion."""

from ament_index_python.packages import (
    get_package_share_directory,
)

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration

from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

import os


from launch_ros.parameter_descriptions import ParameterValue
from launch.substitutions import PythonExpression


def generate_launch_description():
    """Create the unified conversation launch description."""

    config_file = os.path.join(
        get_package_share_directory("hearing_bringup"),
        "config",
        "hearing.yaml",
    )

    conversation_mode = LaunchConfiguration(
        "conversation_mode"
    )

    provider = LaunchConfiguration("provider")
    ollama_model = LaunchConfiguration("ollama_model")
    ollama_base_url = LaunchConfiguration("ollama_base_url")
    groq_model = LaunchConfiguration("groq_model")

    recording_duration = LaunchConfiguration(
        "recording_duration"
    )

    recording_mode = LaunchConfiguration("recording_mode")

    enable_motion = LaunchConfiguration("enable_motion")
    dry_run = LaunchConfiguration("dry_run")

    motion_enabled_value = ParameterValue(
        enable_motion,
        value_type=bool,
    )

    dry_run_value = ParameterValue(
        dry_run,
        value_type=bool,
    )

    recording_duration_value = ParameterValue(
        recording_duration,
        value_type=float,
    )

    arguments = [
        DeclareLaunchArgument(
            "simulation_mode",
            default_value="false",
            choices=["true", "false"],
        ),
        DeclareLaunchArgument(
            "conversation_mode",
            default_value="manual",
            choices=["manual", "continuous"],
        ),

        DeclareLaunchArgument(
            "provider",
            default_value="echo",
            choices=["echo", "ollama", "groq"],
        ),

        DeclareLaunchArgument(
            "ollama_model",
            default_value="qwen2.5:0.5b",
        ),

        DeclareLaunchArgument(
            "ollama_base_url",
            default_value="http://localhost:11434",
        ),

        DeclareLaunchArgument(
            "groq_model",
            default_value="openai/gpt-oss-20b",
        ),

        DeclareLaunchArgument(
            "recording_duration",
            default_value="8.0",
        ),

        DeclareLaunchArgument(
            "recording_mode",
            default_value="fixed",
            choices=["fixed", "vad"],
        ),

        DeclareLaunchArgument(
            "enable_motion",
            default_value="false",
            choices=["true", "false"],
        ),

        DeclareLaunchArgument(
            "dry_run",
            default_value="true",
            choices=["true", "false"],
        ),
    ]

    nodes = [
        Node(
            package="speaking",
            executable="speak",
            name="speaking_service",
            namespace="hearing",
            output="screen",
            parameters=[config_file],
        ),

        Node(
            package="speaking",
            executable="speak_client",
            name="speak_client",
            namespace="hearing",
            output="screen",
            parameters=[
                config_file,
                {
                    "input_topic": "response",
                    "echo_enabled": False,
                },
            ],
        ),

        Node(
            package="hearing",
            executable="response_node",
            name="response_node",
            namespace="hearing",
            output="screen",
            parameters=[
                config_file,
                {
                    "provider": provider,
                    "ollama_model": ollama_model,
                    "ollama_base_url": ollama_base_url,
                    "groq_model": groq_model,
                    "enable_motion": motion_enabled_value,
                },
            ],
        ),

        Node(
            package="hearing",
            executable="words_publisher",
            name="words_publisher",
            namespace="hearing",
            output="screen",
            parameters=[config_file],
        ),

        Node(
            package="hearing",
            executable="recording_publisher",
            name="recording_publisher",
            namespace="hearing",
            output="screen",
            parameters=[
                config_file,
                {
                    "conversation_mode": "manual",
                    "trigger_service": "record_once_internal",
                    "recording_duration": recording_duration_value,
                    "recording_mode": recording_mode,
                },
            ],
        ),

        Node(
            package="hearing",
            executable="voice_motion",
            name="voice_motion",
            namespace="hearing",
            output="screen",
            condition=IfCondition(enable_motion),
            parameters=[
                config_file,
                {
                    "enable_motion": motion_enabled_value,
                    "dry_run": dry_run_value,
                    "simulation_mode": ParameterValue(
                        LaunchConfiguration("simulation_mode"),
                        value_type=bool,
                    ),
                    "linear_speed": ParameterValue(
                        PythonExpression([
                            "0.5 if '",
                            LaunchConfiguration("simulation_mode"),
                            "' == 'true' else 0.1",
                        ]),
                        value_type=float,
                    ),
                },
            ],
        ),

    ]

    # Calculate the recording timeout as a numeric expression.

    nodes.append(Node(
        package="hearing",
        executable="conversation_controller",
        name="conversation_controller",
        namespace="hearing",
        output="screen",
        parameters=[
            config_file,
            {
                "conversation_mode": conversation_mode,
                "enable_motion": motion_enabled_value,
                "recording_stage_timeout": ParameterValue(
                    PythonExpression([
                        recording_duration,
                        " + 12.0",
                    ]),
                    value_type=float,
                ),
            },
        ],
    ))

    return LaunchDescription(arguments + nodes)
