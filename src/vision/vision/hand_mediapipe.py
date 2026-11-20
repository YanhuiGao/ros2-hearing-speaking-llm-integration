import math

import cv2
import mediapipe as mp
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
from std_msgs.msg import String
from cv_bridge import CvBridge


class HandMediaPipe(Node):
    """Hand-gesture recognition node.

    Subscribes to /camera/image_raw and publishes one of
    FORWARD, BACKWARD, LEFT, RIGHT, STOP, UNKNOWN, or NO_HAND on
    /gesture_command. Also publishes an annotated image on
    /camera/annotated.

    Finger-extension detection and direction estimation are decoupled:
      1. Per-finger bend angle at the PIP joint (180 deg = straight).
      2. Weighted mean of MCP->TIP vectors from sufficiently extended fingers.

    STOP is decided only from positive evidence of a closed fist
    (several clearly curled fingers, no extended fingers, thumb not
    pointing away). It is never inferred from the mere absence of
    extended fingers; that case is reported as UNKNOWN.
    """

    # MediaPipe hand landmark indices
    WRIST = 0
    THUMB_TIP = 4
    MIDDLE_MCP = 9
    PALM_MCP = (5, 9, 13, 17)

    # (MCP, PIP, TIP) for the four non-thumb fingers.
    FINGERS = {
        'index':  (5, 6, 8),
        'middle': (9, 10, 12),
        'ring':   (13, 14, 16),
        'pinky':  (17, 18, 20),
    }

    # --- Tunable thresholds ---------------------------------------------
    EXTENDED_ANGLE = 140.0        # angle >= this -> finger is extended
    CURLED_ANGLE = 110.0          # angle < this  -> finger is curled
    WEAK_CURL_ANGLE = 140.0       # angle < this AND tip near palm -> curled
    WEAK_CURL_TIP_DIST = 1.2      # tip-to-palm distance in hand-scales
    DIRECTION_MIN_ANGLE = 120.0   # fingers above this contribute direction
    DIRECTION_MIN_WEIGHT = 0.5    # minimum total weight to decide direction
    DIRECTION_MIN_MAGNITUDE = 0.3 # min avg vector magnitude (hand-scales)
    STOP_THUMB_MAX_DIST = 1.5     # thumb-to-palm distance for STOP

    # Set True if the camera feed is mirrored (user's left/right swapped).
    FLIP_HORIZONTAL = False
    # Set True while tuning to log per-frame bend angles.
    DEBUG = False

    # ------------------------------------------------------------------
    def __init__(self):
        super().__init__('hand_mediapipe')
        self.bridge = CvBridge()
        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils

        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

        self.image_subscriber = self.create_subscription(
            Image, '/camera/image_raw', self.image_callback, 10)
        self.gesture_publisher = self.create_publisher(
            String, '/gesture_command', 10)
        self.annotated_publisher = self.create_publisher(
            Image, '/camera/annotated', 10)

        self.last_gesture = None
        self.frame_count = 0

        self.get_logger().info(
            'MediaPipe hand tracking subscriber started.')

    # ------------------------------------------------------------------
    @staticmethod
    def _bend_angle(lm, mcp, pip, tip):
        """Angle at the PIP joint in degrees.

        180 deg -> perfectly straight finger.
        ~90 deg -> strongly curled finger.
        """
        v1x = lm[mcp].x - lm[pip].x
        v1y = lm[mcp].y - lm[pip].y
        v2x = lm[tip].x - lm[pip].x
        v2y = lm[tip].y - lm[pip].y
        n1 = math.hypot(v1x, v1y)
        n2 = math.hypot(v2x, v2y)
        if n1 < 1e-6 or n2 < 1e-6:
            return 0.0
        c = (v1x * v2x + v1y * v2y) / (n1 * n2)
        return math.degrees(math.acos(max(-1.0, min(1.0, c))))

    # ------------------------------------------------------------------
    def _collect_fingers(self, lm, scale):
        """Return (info, n_extended, n_curled) for the four non-thumb fingers.

        A finger counts as curled either because its bend angle is
        clearly small, or because it is moderately bent AND its tip is
        close to the palm centre. This adds a second piece of evidence
        for a closed fist without misclassifying a fully open hand.
        """
        palm_x = sum(lm[i].x for i in self.PALM_MCP) / 4.0
        palm_y = sum(lm[i].y for i in self.PALM_MCP) / 4.0

        info = {}
        n_ext = 0
        n_curl = 0
        for name, (mcp, pip, tip) in self.FINGERS.items():
            angle = self._bend_angle(lm, mcp, pip, tip)
            dx = lm[tip].x - lm[mcp].x
            dy = lm[tip].y - lm[mcp].y
            tip_d = math.hypot(lm[tip].x - palm_x,
                               lm[tip].y - palm_y) / scale
            info[name] = {
                'angle': angle, 'dx': dx, 'dy': dy, 'tip_d': tip_d}

            if angle >= self.EXTENDED_ANGLE:
                n_ext += 1
            elif angle < self.CURLED_ANGLE:
                n_curl += 1
            elif angle < self.WEAK_CURL_ANGLE and tip_d < self.WEAK_CURL_TIP_DIST:
                n_curl += 1
        return info, n_ext, n_curl

    # ------------------------------------------------------------------
    def recognize_gesture(self, landmarks):
        """Return (gesture, per-finger diagnostic info)."""
        lm = landmarks
        scale = math.hypot(lm[self.MIDDLE_MCP].x - lm[self.WRIST].x,
                           lm[self.MIDDLE_MCP].y - lm[self.WRIST].y)
        if scale < 1e-6:
            return 'UNKNOWN', {}

        info, n_ext, n_curl = self._collect_fingers(lm, scale)

        # ---- STOP: positive evidence of a closed fist ----
        if n_ext == 0 and n_curl >= 3:
            palm_x = sum(lm[i].x for i in self.PALM_MCP) / 4.0
            palm_y = sum(lm[i].y for i in self.PALM_MCP) / 4.0
            thumb_d = math.hypot(lm[self.THUMB_TIP].x - palm_x,
                                 lm[self.THUMB_TIP].y - palm_y) / scale
            if thumb_d < self.STOP_THUMB_MAX_DIST:
                return 'STOP', info
            # Thumb pointing far away -> likely thumbs-up, not a fist.
            return 'UNKNOWN', info

        # ---- Direction from weighted mean of extended-finger vectors ----
        span = 180.0 - self.DIRECTION_MIN_ANGLE
        sum_x = sum_y = total_w = 0.0
        for d in info.values():
            w = (d['angle'] - self.DIRECTION_MIN_ANGLE) / span
            w = max(0.0, min(1.0, w))
            if w > 0.0:
                sum_x += d['dx'] * w
                sum_y += d['dy'] * w
                total_w += w

        if total_w < self.DIRECTION_MIN_WEIGHT:
            return 'UNKNOWN', info

        avg_x = sum_x / total_w
        avg_y = sum_y / total_w
        if math.hypot(avg_x, avg_y) / scale < self.DIRECTION_MIN_MAGNITUDE:
            return 'UNKNOWN', info

        # MediaPipe normalized image coordinates: +y points DOWN.
        if abs(avg_x) > abs(avg_y):
            right = avg_x > 0
            if self.FLIP_HORIZONTAL:
                right = not right
            return ('RIGHT' if right else 'LEFT'), info
        return ('BACKWARD' if avg_y > 0 else 'FORWARD'), info

    # ------------------------------------------------------------------
    def image_callback(self, msg):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False
            results = self.hands.process(rgb)

            gesture = 'NO_HAND'
            info = {}

            if results.multi_hand_landmarks:
                hand = results.multi_hand_landmarks[0]
                gesture, info = self.recognize_gesture(hand.landmark)
                self.mp_drawing.draw_landmarks(
                    frame, hand, self.mp_hands.HAND_CONNECTIONS)

            cmd = String()
            cmd.data = gesture
            self.gesture_publisher.publish(cmd)

            cv2.putText(frame, f'Gesture: {gesture}', (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            if self.DEBUG and info:
                y = 80
                for name, d in info.items():
                    cv2.putText(frame,
                                f"{name}: {d['angle']:.0f}deg "
                                f"tip={d['tip_d']:.2f}",
                                (20, y),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                0.5, (255, 255, 0), 1)
                    y += 20

            annotated = self.bridge.cv2_to_imgmsg(frame, encoding='bgr8')
            annotated.header = msg.header
            self.annotated_publisher.publish(annotated)

            if gesture != self.last_gesture:
                self.get_logger().info(f'Gesture: {gesture}')
                self.last_gesture = gesture

            self.frame_count += 1
            if self.DEBUG and info and self.frame_count % 10 == 0:
                diag = ', '.join(
                    f"{n}={d['angle']:.0f}" for n, d in info.items())
                self.get_logger().info(f'[diag] {diag}')

        except Exception as error:
            self.get_logger().error(f'Processing error: {error}')
            cmd = String()
            cmd.data = 'NO_HAND'
            self.gesture_publisher.publish(cmd)

    # ------------------------------------------------------------------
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