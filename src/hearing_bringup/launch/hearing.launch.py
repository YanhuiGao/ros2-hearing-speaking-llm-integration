"""Unified launch entry for hearing, speaking and AI voice motion."""

import math
from pathlib import Path

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    OpaqueFunction,
)
from launch.launch_description_sources import (
    PythonLaunchDescriptionSource,
)
from launch.substitutions import LaunchConfiguration


def launch_setup(context):
    """Map user-facing arguments to the conversation application."""

    mode = LaunchConfiguration("mode").perform(context)

    duration = float(
        LaunchConfiguration("duration").perform(context)
    )

    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(
            "Recording duration must be a positive finite number."
        )

    package_share = Path(
        get_package_share_directory("hearing_bringup")
    )

    conversation_launch = (
        package_share / "launch" / "conversation.launch.py"
    )

    enable_motion = "true" if mode in ("sim", "test") else "false"

    actions = []

    if mode == "sim":
        gazebo_launch = (
            package_share / "launch" / "gazebo.launch.py"
        )

        actions.append(
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    str(gazebo_launch)
                )
            )
        )

    actions.append(
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                str(conversation_launch)
            ),
            launch_arguments={
                "provider": LaunchConfiguration("llm"),
                "conversation_mode": LaunchConfiguration(
                    "conversation"
                ),
                "recording_mode": LaunchConfiguration(
                    "recording"
                ),
                "recording_duration": str(duration),
                "enable_motion": enable_motion,
                "dry_run": "true",
                "simulation_mode": (
                    "true" if mode == "sim" else "false"
                ),
                "ollama_model": LaunchConfiguration(
                    "ollama_model"
                ),
                "ollama_base_url": LaunchConfiguration(
                    "ollama_base_url"
                ),
                "groq_model": LaunchConfiguration(
                    "groq_model"
                ),
            }.items(),
        )
    )

    return actions


def generate_launch_description():
    """Declare the public application launch arguments."""

    return LaunchDescription([
        DeclareLaunchArgument(
            "mode",
            default_value="voice",
            choices=["voice", "sim", "test"],
            description=(
                "Application mode: voice only, "
                "Gazebo simulation, or dry-run motion testing."
            ),
        ),

        DeclareLaunchArgument(
            "llm",
            default_value="echo",
            choices=["echo", "ollama", "groq"],
            description="Response provider.",
        ),

        DeclareLaunchArgument(
            "conversation",
            default_value="continuous",
            choices=["manual", "continuous"],
            description="Conversation activation mode.",
        ),

        DeclareLaunchArgument(
            "recording",
            default_value="vad",
            choices=["fixed", "vad"],
            description="Audio recording mode.",
        ),

        DeclareLaunchArgument(
            "duration",
            default_value="8.0",
            description=(
                "Fixed or maximum recording duration "
                "in seconds."
            ),
        ),

        DeclareLaunchArgument(
            "ollama_model",
            default_value="qwen2.5:0.5b",
            description="Local Ollama model.",
        ),

        DeclareLaunchArgument(
            "ollama_base_url",
            default_value="http://localhost:11434",
            description="Ollama API endpoint.",
        ),

        DeclareLaunchArgument(
            "groq_model",
            default_value="openai/gpt-oss-20b",
            description="Cloud Groq model.",
        ),

        OpaqueFunction(function=launch_setup),
    ])
