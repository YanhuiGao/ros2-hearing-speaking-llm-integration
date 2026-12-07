
"""Bounded voice-controlled robot motion."""

from time import monotonic

import rclpy
from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from rcl_interfaces.msg import ParameterDescriptor

from geometry_msgs.msg import Twist
from std_msgs.msg import Bool, String
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy,
)


class VoiceMotion(Node):
    """Execute validated, time-limited motion commands."""

    VALID_COMMANDS = {
        "FORWARD",
        "BACKWARD",
        "LEFT",
        "RIGHT",
        "STOP",
    }

    DEFAULTS = {
        "enable_motion": False,
        "dry_run": True,
        "linear_speed": 0.10,
        "simulation_mode": False,
        "angular_speed": 0.50,
        "forward_duration": 5.0,
        "backward_duration": 3.0,
        "turn_duration": 3.14,
        "publish_rate": 10.0,
        "controller_timeout": 0.5,
    }

    def __init__(self):
        super().__init__("voice_motion")

        for name, default in self.DEFAULTS.items():
            self.declare_parameter(
                name,
                default,
                ParameterDescriptor(read_only=True),
            )
            setattr(
                self,
                name,
                self.get_parameter(name).value,
            )

        self.validate_parameters()

        # Physical motion is not enabled in this release.
        if not self.dry_run:
            raise ValueError(
                "Physical motion has not been validated"
            )

        self.controller_state = ""
        self.controller_seen = None

        readiness_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        self.readiness_publisher = self.create_publisher(
            Bool,
            "status/motion_ready",
            readiness_qos,
        )

        self.controller_subscription = (
            self.create_subscription(
                String,
                "status/controller_heartbeat",
                self.controller_callback,
                1,
            )
        )

        self.output_topic = (
            "/cmd_vel_test"
            if self.dry_run
            else "/cmd_vel"
        )

        self.publisher = self.create_publisher(
            Twist,
            self.output_topic,
            10,
        )

        self.result_publisher = self.create_publisher(
            String,
            "motion_result",
            10,
        )

        self.subscription = self.create_subscription(
            String,
            "motion_command",
            self.command_callback,
            10,
        )

        self.command = "STOP"
        self.active = False
        self.deadline = 0.0
        self.started_reported = False

        self.heartbeat_timer = self.create_timer(
            1.0,
            self.publish_readiness,
        )

        self.publish_readiness()

        self.timer = self.create_timer(
            1.0 / self.publish_rate,
            self.publish_velocity,
        )

        self.get_logger().info(
            f"VoiceMotion initialized: "
            f"enabled={self.enable_motion}, "
            f"dry_run={self.dry_run}, "
            f"output={self.output_topic}"
        )

    def validate_parameters(self):
        """Reject unsafe motion configurations."""
        max_linear_speed = (
            0.50 if self.simulation_mode and self.dry_run
            else 0.10
        )

        if not 0.0 < self.linear_speed <= max_linear_speed:
            raise ValueError("Invalid linear speed")

        if not 0.0 < self.angular_speed <= 0.50:
            raise ValueError("Invalid angular speed")

        if not 0.0 < self.forward_duration <= 5.0:
            raise ValueError("Invalid forward duration")

        if not 0.0 < self.backward_duration <= 3.0:
            raise ValueError("Invalid backward duration")

        if not 0.0 < self.turn_duration <= 3.14:
            raise ValueError("Invalid turn duration")

        if not 10.0 <= self.publish_rate <= 20.0:
            raise ValueError("Invalid publish rate")

        if not 0.0 < self.controller_timeout <= 0.5:
            raise ValueError("Invalid controller timeout")

    def publish_readiness(self, ready=True):
        message = Bool()
        message.data = ready
        self.readiness_publisher.publish(message)

    def controller_callback(self, message):
        self.controller_state = message.data
        self.controller_seen = monotonic()

        if self.active and not self.controller_allows_motion():
            self.stop_robot()
            self.publish_result("MOTION_ABORTED")

    def controller_allows_motion(self):
        return (
            self.controller_seen is not None
            and monotonic() - self.controller_seen
                <= self.controller_timeout
            and self.controller_state == "MOVING"
        )

    def publish_result(self, result):
        """Report the outcome of a motion request."""
        message = String()
        message.data = result
        self.result_publisher.publish(message)

    def command_callback(self, message):
        """Validate and accept a bounded motion request."""
        command = message.data.strip().upper()

        # STOP always takes priority.
        if command == "STOP":
            self.stop_robot()
            self.publish_result("STOPPED")
            return

        if command not in self.VALID_COMMANDS:
            self.stop_robot()
            self.publish_result("INVALID_COMMAND")
            return

        if not self.enable_motion:
            self.publish_result("MOTION_DISABLED")
            return

        # Repeated commands cannot extend active motion.
        if self.active:
            self.get_logger().warning(
                "Motion request ignored: robot busy"
            )
            return

        if not self.controller_allows_motion():
            self.stop_robot()
            self.publish_result("MOTION_ABORTED")
            return

        self.command = command
        self.active = True
        self.started_reported = False
        durations = {
            "FORWARD": self.forward_duration,
            "BACKWARD": self.backward_duration,
            "LEFT": self.turn_duration,
            "RIGHT": self.turn_duration,
        }

        duration = durations[command]
        self.deadline = monotonic() + duration

        self.get_logger().info(
            f"Executing {command} "
            f"for {duration:.2f}s"
        )

    def publish_velocity(self):
        """Publish bounded velocity at a fixed rate."""
        if not self.active:
            return

        if not self.enable_motion:
            self.stop_robot()
            self.publish_result("MOTION_DISABLED")
            return

        if not self.controller_allows_motion():
            self.stop_robot()
            self.publish_result("MOTION_ABORTED")
            return

        if monotonic() >= self.deadline:
            completed_command = self.command

            self.stop_robot()

            self.publish_result(
                f"COMPLETED:{completed_command}"
            )

            self.get_logger().info(
                f"Motion completed: {completed_command}"
            )
            return

        twist = Twist()

        if self.command == "FORWARD":
            twist.linear.x = self.linear_speed

        elif self.command == "BACKWARD":
            twist.linear.x = -self.linear_speed

        elif self.command == "LEFT":
            twist.angular.z = self.angular_speed

        elif self.command == "RIGHT":
            twist.angular.z = -self.angular_speed

        self.publisher.publish(twist)

        if not self.started_reported:
            self.started_reported = True
            self.publish_result(
                f"STARTED:{self.command}"
            )

    def stop_robot(self):
        """Cancel active motion and publish zero velocity."""
        was_active = self.active

        self.command = "STOP"
        self.active = False
        self.deadline = 0.0
        self.started_reported = False

        if rclpy.ok() and (
            self.enable_motion or was_active
        ):
            self.publisher.publish(Twist())

    def destroy_node(self):
        """Attempt to stop the robot before shutdown."""
        self.stop_robot()

        if rclpy.ok():
            self.publish_readiness(False)
        return super().destroy_node()


def main(args=None):
    """Run the voice motion controller."""
    rclpy.init(args=args)
    node = None

    try:
        node = VoiceMotion()
        rclpy.spin(node)

    except (KeyboardInterrupt, ExternalShutdownException):
        pass

    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
