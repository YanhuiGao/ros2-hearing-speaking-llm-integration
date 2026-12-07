"""ROS 2 node for asynchronous response generation."""

from concurrent.futures import ThreadPoolExecutor
import signal
import re
from time import monotonic

import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.executors import ExternalShutdownException
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy,
    HistoryPolicy,
)
from rcl_interfaces.msg import ParameterDescriptor
from std_msgs.msg import Bool, String

from .providers import create_provider
from .semantic_intent import (
    MOTION_COMMANDS,
    detect_safety_stop,
    parse_intent,
    clarification_intent,
)


class ResponseNode(Node):
    """Generate responses through a configurable provider."""

    DEFAULTS = {
        "provider": "echo",
        "enable_motion": False,
        "motion_timeout": 8.0,
        "input_topic": "words",
        "output_topic": "response",
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "qwen2.5:0.5b",
        "ollama_timeout": 120.0,
        "temperature": 0.2,
        "num_predict": 128,
        "num_ctx": 2048,
        "groq_base_url": "https://api.groq.com/openai/v1",
        "groq_model": "openai/gpt-oss-20b",
        "groq_timeout": 60.0,
        "groq_max_tokens": 1024,
        "connect_timeout": 5.0,
        "max_input_chars": 2000,
        "max_response_chars": 500,
        "heartbeat_interval": 1.0,
        "log_conversation": False,
        "enable_metrics": True,
    }

    def __init__(self):
        super().__init__("response_node")

        self.config = {}

        for name, default in self.DEFAULTS.items():
            self.declare_parameter(
                name,
                default,
                ParameterDescriptor(read_only=True),
            )

            self.config[name] = (
                self.get_parameter(name).value
            )

        self.provider_name = self.config["provider"]

        self.provider = create_provider(
            self.provider_name,
            self.config,
        )

        self._future = None
        self._started = None
        self._shutting_down = False
        self._semantic_mode = False
        self._semantic_input = ""
        self._pending_motion = None
        self._motion_started = None
        self._motion_sent = False
        self._motion_feedback_sent = False
        self._safety_stop = False
        self._controller_state = ""
        self._controller_seen = None

        if not 2.0 < self.config["motion_timeout"] <= 10.0:
            raise ValueError("Invalid motion timeout")

        self._worker = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="response",
        )

        data_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.VOLATILE,
        )

        readiness_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        self._response_publisher = self.create_publisher(
            String,
            self.config["output_topic"],
            data_qos,
        )

        self._event_publisher = self.create_publisher(
            String,
            "status/turn_result",
            data_qos,
        )

        self._readiness_publisher = self.create_publisher(
            Bool,
            "status/response_ready",
            readiness_qos,
        )

        self._subscription = self.create_subscription(
            String,
            self.config["input_topic"],
            self._text_callback,
            data_qos,
        )

        if self.config["enable_motion"]:
            self._motion_publisher = self.create_publisher(
                String,
                "motion_command",
                data_qos,
            )

            self._motion_subscription = self.create_subscription(
                String,
                "motion_result",
                self._motion_result_callback,
                data_qos,
            )

            self._controller_subscription = self.create_subscription(
                String,
                "status/controller_heartbeat",
                self._controller_callback,
                1,
            )

            self._motion_timer = self.create_timer(
                0.05,
                self._update_motion,
            )

        self._result_timer = self.create_timer(
            0.05,
            self._collect_result,
        )

        self._heartbeat_timer = self.create_timer(
            self.config["heartbeat_interval"],
            self._publish_readiness,
        )

        self._publish_readiness()

        self.get_logger().info(
            f"ResponseNode initialized: "
            f"provider={self.provider_name}"
        )

    def _publish_readiness(self):
        """Publish local node readiness."""
        message = Bool()
        message.data = not self._shutting_down
        self._readiness_publisher.publish(message)

    def _publish_event(self, event):
        """Publish a conversation stage result."""
        if not self._shutting_down:
            message = String()
            message.data = event
            self._event_publisher.publish(message)

    def _text_callback(self, message):
        """Submit recognized text to the response worker."""
        if self._shutting_down:
            return

        if (
            self._future is not None
            or self._pending_motion is not None
        ):
            self.get_logger().warning(
                "Response request ignored: provider busy"
            )
            return

        text = message.data.strip()

        if (
            not text
            or len(text) > self.config["max_input_chars"]
        ):
            self._publish_event("response_failed")
            return

        if self.config["log_conversation"]:
            self.get_logger().info(f"User: {text!r}")

        if self.config["enable_motion"]:
            safety_intent = detect_safety_stop(text)

            if safety_intent is not None:
                self.get_logger().warning(
                    "Safety concern reported by user"
                )
                self._request_motion(
                    "STOP",
                    safety_stop=True,
                )
                return

            command = self._parse_motion(text)

            if command is not None:
                self._request_motion(command)
                return

        self._semantic_mode = (
            self.config["enable_motion"]
            and self.provider.supports_semantic_intent
        )

        self._semantic_input = (
            text if self._semantic_mode else ""
        )

        provider_method = (
            self.provider.generate_intent
            if self._semantic_mode
            else self.provider.generate_response
        )

        self._started = monotonic()

        self.get_logger().info(
            f"Generating response using {self.provider_name}"
        )

        try:
            self._future = self._worker.submit(
                provider_method,
                text,
            )

        except Exception as error:
            self.get_logger().error(
                f"Response submission failed: "
                f"{type(error).__name__}"
            )

            self._started = None
            self._publish_event("response_failed")

    def _request_motion(
        self,
        command,
        safety_stop=False,
    ):
        """Request bounded motion through the Controller."""

        if not self.config["enable_motion"]:
            raise ValueError("Motion is disabled")

        if command not in MOTION_COMMANDS:
            raise ValueError("Unsupported motion command")

        if safety_stop and command != "STOP":
            raise ValueError("Safety request requires STOP")

        if self._pending_motion is not None:
            raise RuntimeError("Motion request already pending")

        self._pending_motion = command
        self._motion_started = monotonic()
        self._motion_sent = False
        self._motion_feedback_sent = False
        self._safety_stop = safety_stop

        self._publish_event("motion_requested")

    @staticmethod
    def _parse_motion(text):
        """Recognize explicit commands without using an LLM."""
        text = " ".join(text.lower().split())

        # Do not interpret questions as movement commands.
        if "?" in text:
            return None

        text = text.rstrip(".!")

        if text.startswith("please "):
            text = text[7:]

        if text.endswith(" please"):
            text = text[:-7]

        commands = {
            "forward": "FORWARD",
            "move forward": "FORWARD",
            "go forward": "FORWARD",
            "move straight": "FORWARD",
            "backward": "BACKWARD",
            "move backward": "BACKWARD",
            "move backwards": "BACKWARD",
            "reverse": "BACKWARD",
            "turn left": "LEFT",
            "rotate left": "LEFT",
            "turn right": "RIGHT",
            "rotate right": "RIGHT",
            "stop": "STOP",
            "stop moving": "STOP",
            "halt": "STOP",
            "emergency stop": "STOP",
        }

        return commands.get(text)

    def _controller_callback(self, message):
        self._controller_state = message.data
        self._controller_seen = monotonic()

    def _controller_allows_motion(self):
        return (
            self._controller_seen is not None
            and monotonic() - self._controller_seen <= 0.5
            and self._controller_state == "MOVING"
        )

    def _send_motion(self, command):
        message = String()
        message.data = command
        self._motion_publisher.publish(message)

    def _clear_motion(self):
        """Reset the current motion request."""
        self._pending_motion = None
        self._motion_started = None
        self._motion_sent = False
        self._motion_feedback_sent = False
        self._safety_stop = False

    def _publish_motion_feedback(self, text):
        """Request speech once per motion command."""
        if self._motion_feedback_sent:
            return

        self._motion_feedback_sent = True

        message = String()
        message.data = text
        self._response_publisher.publish(message)

        self.get_logger().info(
            f"Motion voice feedback: {text}"
        )

    def _finish_motion(self):
        """Report motion completion independently of speech."""
        self._clear_motion()
        self._publish_event("motion_completed")

    def _fail_motion(self, reason):
        """Stop motion and report a safety failure."""
        self._send_motion("STOP")
        self._clear_motion()

        self.get_logger().error(
            f"Motion failed: {reason}"
        )

        self._publish_event("motion_failed")

    def _update_motion(self):
        """Coordinate bounded motion with the Controller."""
        if self._pending_motion is None:
            return

        if self._shutting_down:
            return

        elapsed = monotonic() - self._motion_started

        if elapsed >= self.config["motion_timeout"]:
            self._fail_motion("Motion timeout")
            return

        if self._motion_sent:
            if not self._controller_allows_motion():
                self._fail_motion(
                    "Controller authorization lost"
                )
            return

        # Wait for the Controller to authorize MOVING.
        if not self._controller_allows_motion():
            return

        if self._motion_publisher.get_subscription_count() == 0:
            return

        self._motion_sent = True
        self._send_motion(self._pending_motion)

    def _motion_result_callback(self, message):
        """Handle motion start and completion events."""
        if self._pending_motion is None:
            return

        if not self._motion_sent:
            return

        result = message.data
        command = self._pending_motion

        if not self._controller_allows_motion():
            self._fail_motion(
                "Controller authorization lost"
            )
            return

        if result == f"STARTED:{command}":
            feedback = {
                "FORWARD": "Forward motion test started.",
                "BACKWARD": "Backward motion test started.",
                "LEFT": "Left turn test started.",
                "RIGHT": "Right turn test started.",
            }

            if command in feedback:
                self._publish_motion_feedback(
                    feedback[command]
                )

        elif result == f"COMPLETED:{command}":
            # Fallback if the STARTED event was not received.
            if not self._motion_feedback_sent:
                self._publish_motion_feedback(
                    f"{command.capitalize()} motion test completed."
                )

            self._finish_motion()

        elif result == "STOPPED":
            if command == "STOP":
                feedback = (
                    "Stop! Safety concern reported."
                    if self._safety_stop
                    else "Stopped."
                )

                self._publish_motion_feedback(feedback)
                self._finish_motion()
            else:
                self._fail_motion(
                    "Motion interrupted"
                )

        elif result in (
            "MOTION_ABORTED",
            "MOTION_DISABLED",
            "INVALID_COMMAND",
        ):
            self._fail_motion(result)


    @staticmethod
    def _authorize_semantic_motion(text, command):
        """Authorize only clear, bounded movement requests."""

        text = text.lower().replace("\u2019", "'")
        text = " ".join(text.split())
        text = text.rstrip(".!?")

        # STOP is always the conservative motion choice.
        if command == "STOP":
            return True

        # Require a direct request, not a description.
        prefix = (
            r"(?:(?:please|robot)\s+)*"
            r"(?:(?:could|can|would|will) you\s+)?"
            r"(?:please\s+)?"
        )

        patterns = {
            "FORWARD": (
                r"(?:move|go|drive) "
                r"(?:forward|straight|closer)"
            ),
            "BACKWARD": (
                r"(?:move|go|drive) "
                r"(?:backward|backwards|back|away)"
                r"|back up|reverse"
            ),
            "LEFT": (
                r"(?:turn|rotate) "
                r"(?:to the )?left"
            ),
            "RIGHT": (
                r"(?:turn|rotate) "
                r"(?:to the )?right"
            ),
        }

        pattern = patterns.get(command)

        if pattern is None:
            return False

        suffix = r"(?: a little| a bit)?(?: please)?"

        return re.fullmatch(
            prefix + "(?:" + pattern + ")" + suffix,
            text,
        ) is not None

    def _route_semantic_result(self, raw):
        """Validate and route a completed semantic response."""

        try:
            intent = parse_intent(raw)

        except (ValueError, TypeError):
            self.get_logger().warning(
                "Invalid semantic output; requesting clarification"
            )
            intent = clarification_intent()

        self.get_logger().info(
            f"Semantic intent: {intent.intent}, "
            f"command={intent.command}"
        )

        if intent.intent == "SAFETY_STOP":
            self._request_motion(
                "STOP",
                safety_stop=True,
            )
            return None

        if intent.intent == "MOTION":
            if self._authorize_semantic_motion(
                self._semantic_input,
                intent.command,
            ):
                self._request_motion(intent.command)
                return None

            self.get_logger().warning(
                "Semantic movement not authorized"
            )

            return clarification_intent().response

        return intent.response

    def _collect_result(self):
        """Collect completed work on the ROS executor thread."""
        if self._future is None:
            return

        if not self._future.done():
            return

        future = self._future
        self._future = None

        if self._shutting_down:
            return

        status = "ERROR"
        response_length = 0

        try:
            text = future.result().strip()

            if self._semantic_mode:
                text = self._route_semantic_result(text)

                if text is None:
                    status = "MOTION_REQUESTED"
                    return

            if not text:
                raise ValueError("Empty provider response")

            if len(text) > self.config["max_response_chars"]:
                raise ValueError("Provider response too long")

            response_length = len(text)

            if self.config["log_conversation"]:
                self.get_logger().info(
                    f"Assistant: {text!r}"
                )

            message = String()
            message.data = text

            self._response_publisher.publish(message)
            self._publish_event("response_completed")

            status = "OK"

        except Exception as error:
            http_response = getattr(error, "response", None)

            http_status = (
                http_response.status_code
                if http_response is not None
                else "N/A"
            )

            self.get_logger().error(
                f"Response generation failed: "
                f"{type(error).__name__}, "
                f"http_status={http_status}"
            )

            self._publish_event("response_failed")

        finally:
            if self.config["enable_metrics"]:
                elapsed = monotonic() - self._started

                self.get_logger().info(
                    f"response_metrics "
                    f"provider={self.provider_name} "
                    f"status={status} "
                    f"response_length={response_length} "
                    f"total_duration={elapsed:.3f}"
                )

            self._started = None
            self._semantic_mode = False
            self._semantic_input = ""

    def destroy_node(self):
        """Wait for active response generation during shutdown."""
        self._shutting_down = True

        if rclpy.ok() and self.config["enable_motion"]:
            self._send_motion("STOP")

        if rclpy.ok():
            self._publish_readiness()

        self._worker.shutdown(
            wait=True,
            cancel_futures=True,
        )

        return super().destroy_node()


def main(args=None):
    """Run the node with controlled signal handling."""
    stop_requested = False
    node = None

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True

    rclpy.init(
        args=args,
        signal_handler_options=SignalHandlerOptions.NO,
    )

    previous_sigint = signal.signal(
        signal.SIGINT, request_stop
    )
    previous_sigterm = signal.signal(
        signal.SIGTERM, request_stop
    )

    try:
        node = ResponseNode()

        while rclpy.ok() and not stop_requested:
            rclpy.spin_once(node, timeout_sec=0.1)

    except (KeyboardInterrupt, ExternalShutdownException):
        pass

    finally:
        try:
            if node is not None:
                node.destroy_node()
        finally:
            if rclpy.ok():
                rclpy.shutdown()

            signal.signal(signal.SIGINT, previous_sigint)
            signal.signal(signal.SIGTERM, previous_sigterm)


if __name__ == "__main__":
    main()
