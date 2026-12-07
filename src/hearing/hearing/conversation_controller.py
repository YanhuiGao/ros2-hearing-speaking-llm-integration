"""Half-duplex conversation lifecycle controller."""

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
)
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger

from .conversation_state import ConversationState as State


class ConversationController(Node):
    """Coordinate recording, transcription, response, and playback."""

    DEFAULTS = {
        "conversation_mode": "manual",
        "enable_motion": False,
        "cooldown_duration": 0.5,
        "heartbeat_timeout": 3.0,
        "startup_timeout": 60.0,
        "recording_stage_timeout": 20.0,
        "stt_stage_timeout": 30.0,
        "response_stage_timeout": 150.0,
        "speaking_stage_timeout": 125.0,
        "moving_stage_timeout": 135.0,
        "turn_timeout": 330.0,
    }

    COMPONENTS = (
        "recording",
        "stt",
        "response",
        "speak_client",
        "speaking",
    )

    def __init__(self):
        super().__init__("conversation_controller")

        for name, default in self.DEFAULTS.items():
            self.declare_parameter(name, default)
            setattr(
                self,
                name,
                self.get_parameter(name).value,
            )

        if self.conversation_mode not in (
            "manual", "continuous"
        ):
            raise ValueError("Invalid conversation mode")

        if self.enable_motion:
            self.COMPONENTS = self.COMPONENTS + ("motion",)

        self.state = State.INITIALIZING
        self.state_started = monotonic()
        self.turn_started = None
        self.record_future = None
        self.readiness = {}
        self.turn_count = 0
        self.motion_done = False
        self.speech_done = False

        readiness_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        self.state_publisher = self.create_publisher(
            String,
            "status/conversation_state",
            readiness_qos,
        )

        self.controller_heartbeat_publisher = (
            self.create_publisher(
                String,
                "status/controller_heartbeat",
                1,
            )
        )

        self.record_client = self.create_client(
            Trigger,
            "record_once_internal",
        )

        self.trigger_service = self.create_service(
            Trigger,
            "record_once",
            self.trigger_callback,
        )

        self.readiness_subscriptions = []

        for component in self.COMPONENTS:
            subscription = self.create_subscription(
                Bool,
                f"status/{component}_ready",
                lambda msg, name=component:
                    self.update_readiness(name, msg),
                readiness_qos,
            )

            self.readiness_subscriptions.append(
                subscription
            )

        self.recording_subscription = (
            self.create_subscription(
                String,
                "recording",
                self.recording_callback,
                10,
            )
        )

        self.event_subscription = (
            self.create_subscription(
                String,
                "status/turn_result",
                self.event_callback,
                10,
            )
        )

        self.timer = self.create_timer(
            0.1,
            self.update,
        )

        self.publish_state()

        self.get_logger().info(
            "ConversationController initialized: "
            f"mode={self.conversation_mode}"
        )

    def publish_state(self):
        message = String()
        message.data = self.state.value
        self.state_publisher.publish(message)
        self.controller_heartbeat_publisher.publish(message)

    def transition(self, new_state):
        if self.state == new_state:
            return

        previous = self.state
        self.state = new_state
        self.state_started = monotonic()

        self.publish_state()

        self.get_logger().info(
            f"Conversation state: "
            f"{previous.value} -> {new_state.value}"
        )

    def update_readiness(self, component, message):
        self.readiness[component] = (
            message.data,
            monotonic(),
        )

    def components_ready(self):
        now = monotonic()

        for component in self.COMPONENTS:
            ready, timestamp = self.readiness.get(
                component,
                (False, 0.0),
            )

            if not ready:
                return False

            if now - timestamp > self.heartbeat_timeout:
                return False

        return self.record_client.service_is_ready()

    def trigger_callback(self, request, response):
        if self.state != State.IDLE:
            response.success = False
            response.message = (
                f"REJECTED: {self.state.value}"
            )
            return response

        if not self.components_ready():
            response.success = False
            response.message = "REJECTED: NOT_READY"
            return response

        response.success = self.start_turn()
        response.message = (
            "ACCEPTED"
            if response.success
            else "REJECTED: INTERNAL_ERROR"
        )

        return response

    def start_turn(self):
        if self.state != State.IDLE:
            return False

        if not self.components_ready():
            return False

        self.turn_count += 1
        self.turn_started = monotonic()
        self.motion_done = False
        self.speech_done = False

        # Reserve the entire conversation before recording.
        self.transition(State.LISTENING)

        try:
            self.record_future = (
                self.record_client.call_async(
                    Trigger.Request()
                )
            )

            self.record_future.add_done_callback(
                self.record_request_completed
            )

            self.get_logger().info(
                f"Conversation turn {self.turn_count} started"
            )

            return True

        except Exception:
            self.fail_turn("Recording request failed")
            return False

    def record_request_completed(self, future):
        self.record_future = None

        if self.state in (State.ERROR, State.SHUTDOWN):
            return

        try:
            result = future.result()

            if not result.success:
                self.fail_turn(
                    "Recording rejected: "
                    f"{result.message}"
                )

        except Exception:
            self.fail_turn("Recording service failed")

    def recording_callback(self, message):
        if (
            self.state == State.LISTENING
            and message.data.strip()
        ):
            self.transition(State.TRANSCRIBING)

    def event_callback(self, message):
        event = message.data

        if self.state in (
            State.INITIALIZING,
            State.IDLE,
            State.ERROR,
            State.SHUTDOWN,
            State.COOLDOWN,
        ):
            return

        # Stage events may arrive before another topic callback.
        if event == "stt_completed":
            if self.state in (
                State.LISTENING,
                State.TRANSCRIBING,
            ):
                self.transition(State.THINKING)

        elif event == "motion_requested":
            if self.enable_motion and self.state in (
                State.LISTENING,
                State.TRANSCRIBING,
                State.THINKING,
            ):
                self.transition(State.MOVING)

        elif event == "motion_completed":
            if self.state == State.MOVING:
                self.motion_done = True
                self.check_motion_completion()

        elif event == "motion_failed":
            self.fail_turn(event)

        elif event == "response_completed":
            if self.state in (
                State.LISTENING,
                State.TRANSCRIBING,
                State.THINKING,
            ):
                self.transition(State.SPEAKING)

        elif event == "speaking_completed":
            if self.state == State.MOVING:
                self.speech_done = True
                self.check_motion_completion()
            else:
                self.finish_turn("OK")

        elif event == "stt_no_text":
            self.finish_turn("NO_TEXT")

        elif event == "response_failed":
            if self.state == State.MOVING:
                self.fail_turn(event)
            else:
                self.finish_turn("RESPONSE_FAILED")

        elif event in (
            "recording_failed",
            "stt_failed",
            "speaking_failed",
        ):
            self.fail_turn(event)

    def check_motion_completion(self):
        """Finish only after motion and speech both complete."""
        if (
            self.state == State.MOVING
            and self.motion_done
            and self.speech_done
        ):
            self.finish_turn("OK")

    def finish_turn(self, status):
        if self.turn_started is not None:
            elapsed = monotonic() - self.turn_started

            self.get_logger().info(
                f"conversation_metrics "
                f"turn={self.turn_count} "
                f"status={status} "
                f"total_duration={elapsed:.3f}"
            )

        self.turn_started = None
        self.transition(State.COOLDOWN)

    def fail_turn(self, reason):
        self.get_logger().error(
            f"Conversation stopped: {reason}. "
            "Restart the application before recording again."
        )

        self.transition(State.ERROR)

    def update(self):
        if self.enable_motion:
            message = String()
            message.data = self.state.value
            self.controller_heartbeat_publisher.publish(
                message
            )

        now = monotonic()
        elapsed = now - self.state_started

        if self.state == State.INITIALIZING:
            if self.components_ready():
                self.transition(State.IDLE)

            elif elapsed > self.startup_timeout:
                self.fail_turn("Startup timeout")

            return

        if self.state in (State.ERROR, State.SHUTDOWN):
            return

        if self.state == State.IDLE:
            if not self.components_ready():
                self.transition(State.INITIALIZING)
                return

            if self.conversation_mode == "continuous":
                self.start_turn()

            return

        if self.state == State.COOLDOWN:
            if (
                elapsed >= self.cooldown_duration
                and self.record_future is None
                and self.components_ready()
            ):
                self.transition(State.IDLE)

            elif elapsed > self.startup_timeout:
                self.fail_turn("Readiness recovery timeout")

            return

        stage_timeouts = {
            State.LISTENING:
                self.recording_stage_timeout,
            State.TRANSCRIBING:
                self.stt_stage_timeout,
            State.THINKING:
                self.response_stage_timeout,
            State.SPEAKING:
                self.speaking_stage_timeout,
            State.MOVING:
                self.moving_stage_timeout,
        }

        if elapsed > stage_timeouts[self.state]:
            self.fail_turn(
                f"{self.state.value} timeout"
            )
            return

        if (
            self.turn_started is not None
            and now - self.turn_started > self.turn_timeout
        ):
            self.fail_turn("Conversation timeout")
            return

        # The synchronous speaking service pauses its heartbeat
        # during synthesis and playback. Its stage watchdog
        # remains active instead.
        for component in self.COMPONENTS:
            if component == "speaking":
                continue

            ready, timestamp = self.readiness.get(
                component,
                (False, 0.0),
            )

            if (
                not ready
                or now - timestamp > self.heartbeat_timeout
            ):
                self.fail_turn(
                    f"{component} readiness lost"
                )
                return

    def destroy_node(self):
        self.state = State.SHUTDOWN

        if rclpy.ok():
            self.publish_state()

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
        node = ConversationController()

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
