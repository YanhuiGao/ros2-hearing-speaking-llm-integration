
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class CommandSubscriber(Node):
    def __init__(self):
        super().__init__('command_subscriber')

        self.subscription = self.create_subscription(
            String,
            '/gesture_command',
            self.command_callback,
            10
        )

    def command_callback(self, msg):
        self.get_logger().info(f'Received: {msg.data}')


def main(args=None):
    rclpy.init(args=args)
    node = CommandSubscriber()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
