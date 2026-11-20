
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class CommandPublisher(Node):
    def __init__(self):
        super().__init__('command_publisher')

        self.publisher_ = self.create_publisher(
            String,
            '/gesture_command',
            10
        )

        self.commands = ['FORWARD', 'LEFT', 'STOP']
        self.index = 0

        self.timer = self.create_timer(2.0, self.publish_command)

    def publish_command(self):
        msg = String()
        msg.data = self.commands[self.index]

        self.publisher_.publish(msg)
        self.get_logger().info(f'Published: {msg.data}')

        self.index = (self.index + 1) % len(self.commands)


def main(args=None):
    rclpy.init(args=args)
    node = CommandPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
