
#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from geometry_msgs.msg import Twist


class GestureMotion(Node):
    def __init__(self):
        super().__init__('gesture_motion')

        self.declare_parameter('dry_run', True)
        self.dry_run = self.get_parameter('dry_run').value

        self.output_topic = '/cmd_vel_test' if self.dry_run else '/cmd_vel'
        self.publisher = self.create_publisher(Twist, self.output_topic, 10)

        self.subscription = self.create_subscription(
            String, '/gesture_command', self.gesture_callback, 10
        )

        self.armed = False
        self.last_command = 'STOP'
        self.candidate_command = None
        self.candidate_count = 0
        self.required_frames = 2

        now = self.get_clock().now()
        self.last_received_time = now
        self.last_valid_time = now

        self.timeout_seconds = 0.5
        self.unknown_grace = 0.3
        self.no_hand_grace = 0.2
        self.uncertain_command = None

        self.timer = self.create_timer(0.1, self.publish_velocity)

        self.get_logger().info(
            f'Motion node started. dry_run={self.dry_run}, '
            f'output={self.output_topic}'
        )

    def gesture_callback(self, msg):
        command = msg.data.strip().upper()
        now = self.get_clock().now()

        motion_commands = {'FORWARD', 'BACKWARD', 'LEFT', 'RIGHT'}
        valid_commands = motion_commands | {'STOP', 'UNKNOWN', 'NO_HAND'}

        if command not in valid_commands:
            self.last_command = 'STOP'
            self.uncertain_command = None
            self.candidate_command = None
            self.candidate_count = 0
            return

        self.last_received_time = now

        # First STOP gesture enables motion
        if not self.armed:
            if command == 'STOP':
                self.armed = True
                self.get_logger().info('Motion enabled')
            return

        # STOP takes effect immediately
        if command == 'STOP':
            self.last_command = 'STOP'
            self.uncertain_command = None
            self.candidate_command = None
            self.candidate_count = 0
            return

        # Temporary recognition uncertainty
        if command in ('UNKNOWN', 'NO_HAND'):
            self.uncertain_command = command
            self.candidate_command = None
            self.candidate_count = 0
            return

        self.uncertain_command = None

        if command == self.last_command:
            self.last_valid_time = now
            self.candidate_command = None
            self.candidate_count = 0
            return

        # Require two consecutive frames to change direction
        if command == self.candidate_command:
            self.candidate_count += 1
        else:
            self.candidate_command = command
            self.candidate_count = 1

        if self.candidate_count >= self.required_frames:
            self.last_command = command
            self.last_valid_time = now
            self.candidate_command = None
            self.candidate_count = 0

    def publish_velocity(self):
        now = self.get_clock().now()

        received_elapsed = (
            now - self.last_received_time
        ).nanoseconds / 1e9

        valid_elapsed = (
            now - self.last_valid_time
        ).nanoseconds / 1e9

        command = self.last_command

        if received_elapsed > self.timeout_seconds:
            self.last_command = 'STOP'
            self.uncertain_command = None
            self.candidate_command = None
            self.candidate_count = 0
            command = 'STOP'

        elif self.uncertain_command == 'UNKNOWN':
            if valid_elapsed > self.unknown_grace:
                self.last_command = 'STOP'
                command = 'STOP'

        elif self.uncertain_command == 'NO_HAND':
            if valid_elapsed > self.no_hand_grace:
                self.last_command = 'STOP'
                command = 'STOP'

        if not self.armed:
            command = 'STOP'

        twist = Twist()

        if command == 'FORWARD':
            twist.linear.x = 0.10
        elif command == 'BACKWARD':
            twist.linear.x = -0.10
        elif command == 'LEFT':
            twist.angular.z = 0.50
        elif command == 'RIGHT':
            twist.angular.z = -0.50

        self.publisher.publish(twist)

    def stop_robot(self):
        self.publisher.publish(Twist())


def main(args=None):
    rclpy.init(args=args)
    node = GestureMotion()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.stop_robot()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
