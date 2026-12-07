"""Asynchronous ROS 2 client for speech playback."""

import signal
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

from hearing_interfaces.srv import Speak


class SpeakClient(Node):
    """Forward recognized text or LLM responses to SpeakingService."""

    PARAMETER_DEFAULTS = {
        "input_topic": "words",
        "service_name": "speak",
        "echo_enabled": True,
        "service_check_interval": 1.0,
        "service_request_timeout": 120.0,
        "heartbeat_interval": 1.0,
        "log_transcription": False,
        "enable_metrics": True,
    }

    def __init__(self):
        super().__init__("speak_client")

        self._future = None
        self._started = None
        self._resource_safe = True
        self._shutting_down = False

        # Declare startup-only parameters.
        for name, default in self.PARAMETER_DEFAULTS.items():
            self.declare_parameter(
                name,
                default,
                ParameterDescriptor(read_only=True),
            )
            setattr(self, name, self.get_parameter(name).value)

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

        self._client = self.create_client(
            Speak,
            self.service_name,
        )

        self._event_publisher = self.create_publisher(
            String,
            "status/turn_result",
            data_qos,
        )

        self._readiness_publisher = self.create_publisher(
            Bool,
            "status/speak_client_ready",
            readiness_qos,
        )

        self._subscription = self.create_subscription(
            String,
            self.input_topic,
            self._text_callback,
            data_qos,
        )

        self._service_timer = self.create_timer(
            self.service_check_interval,
            self._publish_readiness,
        )

        self._heartbeat_timer = self.create_timer(
            self.heartbeat_interval,
            self._publish_readiness,
        )

        self._timeout_timer = self.create_timer(
            0.1,
            self._check_timeout,
        )

        self._publish_readiness()

        self.get_logger().info(
            f"SpeakClient initialized: "
            f"input={self.input_topic}, "
            f"service={self.service_name}, "
            f"echo_enabled={self.echo_enabled}"
        )

    def _is_ready(self):
        """Check whether the client can operate safely."""
        return (
            self._resource_safe
            and not self._shutting_down
            and self._client.service_is_ready()
        )

    def _publish_readiness(self):
        """Publish the current readiness state."""
        message = Bool()
        message.data = self._is_ready()
        self._readiness_publisher.publish(message)

    def _publish_event(self, event):
        """Notify the conversation controller."""
        if not self._shutting_down:
            message = String()
            message.data = event
            self._event_publisher.publish(message)

    def _text_callback(self, message):
        """Submit a single asynchronous speech request."""
        if self._shutting_down:
            return

        if self._future is not None:
            self.get_logger().warning(
                "Speech request ignored: client busy"
            )
            return

        text = message.data.strip()

        if not text or not self._is_ready():
            self._publish_event("speaking_failed")
            return

        if self.echo_enabled:
            text = f'I heard: "{text}"'

        if self.log_transcription:
            self.get_logger().info(f"Speaking: {text!r}")

        request = Speak.Request()
        request.words = text

        self._started = monotonic()

        try:
            self._future = self._client.call_async(request)

            self._future.add_done_callback(
                self._response_callback
            )

        except Exception as error:
            self._future = None
            self._resource_safe = False

            self.get_logger().error(
                f"Service submission failed: "
                f"{type(error).__name__}"
            )

            self._finish("ERROR_CLIENT_REQUEST")

    def _response_callback(self, future):
        """Handle the asynchronous service response."""
        if future is not self._future:
            return

        self._future = None

        if self._shutting_down:
            return

        try:
            result = future.result()
            status = result.response

        except Exception:
            status = "ERROR_CLIENT_RESPONSE"
            self._resource_safe = False

        if status not in (
            "OK",
            "ERROR_EMPTY_TEXT",
            "ERROR_TEXT_TOO_LONG",
            "ERROR_INVALID_PARAMETER",
            "ERROR_TTS_FAILED",
            "ERROR_INVALID_AUDIO",
            "ERROR_PLAYBACK_FAILED",
            "ERROR_PLAYBACK_TIMEOUT",
            "ERROR_NOT_READY",
        ):
            self._resource_safe = False

        self._finish(status)

    def _finish(self, status):
        """Publish the request outcome and performance metrics."""
        if status == "OK":
            self.get_logger().info("Speech completed")
            event = "speaking_completed"
        else:
            self.get_logger().warning(
                f"Speech failed: {status}"
            )
            event = "speaking_failed"

        if self.enable_metrics and self._started is not None:
            elapsed = monotonic() - self._started

            self.get_logger().info(
                f"speak_client_metrics "
                f"status={status} "
                f"total_duration={elapsed:.3f} "
                f"resource_safe={self._resource_safe}"
            )

        self._started = None
        self._publish_readiness()
        self._publish_event(event)

    def _check_timeout(self):
        """Fail closed when the remote outcome is uncertain."""
        if self._future is None or self._future.done():
            return

        if (
            monotonic() - self._started
            < self.service_request_timeout
        ):
            return

        future = self._future
        self._future = None
        self._resource_safe = False

        self._client.remove_pending_request(future)
        future.cancel()

        self.get_logger().error(
            "Speaking request timed out. "
            "Remote resource release is unconfirmed."
        )

        self._finish("ERROR_SERVICE_TIMEOUT")

    def destroy_node(self):
        """Release local resources during shutdown."""
        self._shutting_down = True

        if self._future is not None:
            future = self._future
            self._future = None

            self._client.remove_pending_request(future)
            future.cancel()

        if rclpy.ok():
            self._publish_readiness()

        return super().destroy_node()


def main(args=None):
    """Run the speaking client node."""
    stop_requested = False
    node = None

    def request_shutdown(signum, frame):
        nonlocal stop_requested
        stop_requested = True

    rclpy.init(
        args=args,
        signal_handler_options=SignalHandlerOptions.NO,
    )

    previous_sigint = signal.signal(
        signal.SIGINT,
        request_shutdown,
    )

    previous_sigterm = signal.signal(
        signal.SIGTERM,
        request_shutdown,
    )

    try:
        node = SpeakClient()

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
