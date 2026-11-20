
import cv2
import mediapipe as mp
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String
from cv_bridge import CvBridge


class HandMediaPipe(Node):

    def __init__(self):
        super().__init__('hand_mediapipe')

        self.bridge = CvBridge()

        # Initialize MediaPipe Hands
        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils

        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )

        # Subscribe to webcam images
        self.image_subscriber = self.create_subscription(
            Image,
            '/camera/image_raw',
            self.image_callback,
            10
        )

        # Publish recognized gestures
        self.gesture_publisher = self.create_publisher(
            String,
            '/gesture_command',
            10
        )

        # Publish annotated images
        self.annotated_publisher = self.create_publisher(
            Image,
            '/camera/annotated',
            10
        )

        self.last_gesture = None

        self.get_logger().info(
            'MediaPipe hand tracking subscriber started.'
        )

    def finger_extended(self, landmarks, tip, pip):
        return landmarks[tip].y < landmarks[pip].y

    def recognize_gesture(self, landmarks):
        """
        Recognize FORWARD, BACKWARD, LEFT, RIGHT,
        STOP, and UNKNOWN.

        Movement direction is determined by the index finger.
        """

        def distance(a, b):
            return (
                (landmarks[a].x - landmarks[b].x) ** 2
                + (landmarks[a].y - landmarks[b].y) ** 2
            ) ** 0.5

        # Check whether a finger is extended
        def is_extended(mcp, pip, tip):
            finger_length = (
                distance(mcp, pip) + distance(pip, tip)
            )
            return (
                distance(mcp, tip)
                > finger_length * 0.85
            )

        index_up = is_extended(5, 6, 8)
        middle_up = is_extended(9, 10, 12)
        ring_up = is_extended(13, 14, 16)
        pinky_up = is_extended(17, 18, 20)

        # Open palm: STOP
        if all([
            index_up,
            middle_up,
            ring_up,
            pinky_up
        ]):
            return 'STOP'

        # Uncertain gesture: UNKNOWN
        # Movement requires only the index finger extended
        if (
            not index_up
            or middle_up
            or ring_up
            or pinky_up
        ):
            return 'UNKNOWN'

        # Index finger direction
        index_mcp = landmarks[5]
        index_tip = landmarks[8]

        dx = index_tip.x - index_mcp.x
        dy = index_tip.y - index_mcp.y

        threshold = 0.10

        # Horizontal direction
        if abs(dx) > abs(dy) * 1.3:
            if dx < -threshold:
                return 'LEFT'
            if dx > threshold:
                return 'RIGHT'

        # Vertical direction
        if abs(dy) > abs(dx) * 1.3:
            if dy < -threshold:
                return 'FORWARD'
            if dy > threshold:
                return 'BACKWARD'

        # Direction cannot be determined
        return 'UNKNOWN'

    def image_callback(self, msg):

        try:
            frame = self.bridge.imgmsg_to_cv2(
                msg,
                desired_encoding='bgr8'
            )

            rgb = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2RGB
            )

            rgb.flags.writeable = False
            results = self.hands.process(rgb)

            gesture = 'NO_HAND'

            if results.multi_hand_landmarks:
                hand = results.multi_hand_landmarks[0]

                gesture = self.recognize_gesture(
                    hand.landmark
                )

                self.mp_drawing.draw_landmarks(
                    frame,
                    hand,
                    self.mp_hands.HAND_CONNECTIONS
                )

            # Publish gesture
            command = String()
            command.data = gesture
            self.gesture_publisher.publish(command)

            # Add gesture label to the frame
            cv2.putText(
                frame,
                f'Gesture: {gesture}',
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                2
            )

            # Publish annotated image
            annotated = self.bridge.cv2_to_imgmsg(
                frame,
                encoding='bgr8'
            )
            annotated.header = msg.header

            self.annotated_publisher.publish(
                annotated
            )

            # Log only when gesture changes
            if gesture != self.last_gesture:
                self.get_logger().info(
                    f'Gesture: {gesture}'
                )
                self.last_gesture = gesture

        except Exception as error:
            self.get_logger().error(
                f'Processing error: {error}'
            )

            command = String()
            command.data = 'NO_HAND'
            self.gesture_publisher.publish(command)

    def destroy_node(self):
        self.hands.close()
        return super().destroy_node()


def main(args=None):

    rclpy.init(args=args)
    node = None

    try:
        node = HandMediaPipe()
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
