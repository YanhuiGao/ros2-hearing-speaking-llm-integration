
import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    mode = LaunchConfiguration('mode')

    is_sim = IfCondition(
        PythonExpression(["'", mode, "' == 'sim'"])
    )

    home = os.path.expanduser('~')

    world = os.path.join(
        home, 'ros2_ws', 'simulation',
        'worlds', 'diff_drive.sdf'
    )

    mediapipe_python = os.path.join(
        home, 'ros2_mediapipe_venv', 'bin', 'python'
    )

    mediapipe_script = os.path.join(
        home, 'ros2_ws', 'src', 'vision',
        'vision', 'hand_mediapipe.py'
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'mode',
            default_value='robot',
            choices=['robot', 'sim'],
            description='robot (default) or sim'
        ),

        # Gazebo: simulation only
        ExecuteProcess(
            cmd=['ign', 'gazebo', '-s', '-r', world],
            condition=is_sim,
            output='screen'
        ),

        # ROS -> Gazebo velocity bridge
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            arguments=[
                '/model/vehicle_blue/cmd_vel'
                '@geometry_msgs/msg/Twist'
                ']ignition.msgs.Twist'
            ],
            remappings=[
                ('/model/vehicle_blue/cmd_vel',
                 '/cmd_vel_test')
            ],
            condition=is_sim,
            output='screen'
        ),

        # Gazebo -> ROS odometry bridge
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            arguments=[
                '/model/vehicle_blue/odometry'
                '@nav_msgs/msg/Odometry'
                '[ignition.msgs.Odometry'
            ],
            condition=is_sim,
            output='screen'
        ),

        # Motion Controller
        Node(
            package='motion',
            executable='move',
            parameters=[{
                'dry_run': PythonExpression(
                    ["'", mode, "' == 'sim'"]
                )
            }],
            output='screen'
        ),

        # Webcam
        Node(
            package='vision',
            executable='image_publisher',
            output='screen'
        ),

        # MediaPipe (virtual environment)
        ExecuteProcess(
            cmd=[mediapipe_python, mediapipe_script],
            output='screen'
        ),
    ])
