
"""Launch Gazebo simulation and ROS 2 communication bridges."""

import os

from launch import LaunchDescription
from launch.actions import ExecuteProcess
from launch_ros.actions import Node


def generate_launch_description():
    world = os.path.join(
        os.path.expanduser('~'),
        'ros2_ws',
        'simulation',
        'worlds',
        'diff_drive.sdf'
    )

    return LaunchDescription([
        # Gazebo simulation server only (headless)
        ExecuteProcess(
            cmd=['ign', 'gazebo', '-s', '-r', world],
            output='screen'
        ),

        # ROS 2 -> Gazebo velocity bridge
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            name='hearing_velocity_bridge',
            arguments=[
                '/model/vehicle_blue/cmd_vel'
                '@geometry_msgs/msg/Twist'
                ']ignition.msgs.Twist'
            ],
            remappings=[
                ('/model/vehicle_blue/cmd_vel',
                 '/cmd_vel_test')
            ],
            output='screen'
        ),

        # Gazebo -> ROS 2 odometry bridge
        Node(
            package='ros_gz_bridge',
            executable='parameter_bridge',
            name='hearing_odometry_bridge',
            arguments=[
                '/model/vehicle_blue/odometry'
                '@nav_msgs/msg/Odometry'
                '[ignition.msgs.Odometry'
            ],
            output='screen'
        ),
    ])

