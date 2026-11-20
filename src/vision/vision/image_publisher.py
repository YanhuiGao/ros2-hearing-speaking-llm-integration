
import cv2
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge


class ImagePublisher(Node):

    def __init__(self):
        super().__init__('image_publisher')

        # ROS 2 publisher
        self.publisher_ = self.create_publisher(
            Image,
            '/camera/image_raw',
            10
        )

        # Convert between OpenCV and ROS images
        self.bridge = CvBridge()

        # Open the Ubuntu laptop's webcam
        self.camera = cv2.VideoCapture(0)

        if not self.camera.isOpened():
            self.get_logger().error(
                'Cannot open webcam. Check camera device.'
            )
            raise RuntimeError('Camera unavailable')

        # Use a modest resolution for initial testing
        self.camera.set(
            cv2.CAP_PROP_FRAME_WIDTH, 640
        )
        self.camera.set(
            cv2.CAP_PROP_FRAME_HEIGHT, 480
        )

        # Publish approximately 10 frames per second
        self.timer = self.create_timer(
            0.1,
            self.publish_image
        )

        self.frame_count = 0

        self.get_logger().info(
            'Image publisher started.'
        )

    def publish_image(self):

        success, frame = self.camera.read()

        if not success:
            self.get_logger().warn(
                'Failed to capture camera frame.'
            )
            return

        # Mirror the image for hand interaction
        frame = cv2.flip(frame, 1)

        # Convert OpenCV BGR image to ROS Image
        msg = self.bridge.cv2_to_imgmsg(
            frame,
            encoding='bgr8'
        )

        # Add timestamp and frame ID
        msg.header.stamp = (
            self.get_clock().now().to_msg()
        )
        msg.header.frame_id = 'camera_frame'

        # Publish the image
        self.publisher_.publish(msg)

        self.frame_count += 1

        # Avoid printing a log for every frame
        if self.frame_count % 50 == 0:
            self.get_logger().info(
                f'Published {self.frame_count} frames'
            )

    def destroy_node(self):
        if self.camera.isOpened():
            self.camera.release()

        return super().destroy_node()


def main(args=None):

    rclpy.init(args=args)
    node = None

    try:
        node = ImagePublisher()
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        if node is not None:
            node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
