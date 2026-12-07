"""ROS 2 node for asynchronous audio recording."""

import signal

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import rclpy

from rcl_interfaces.msg import ParameterDescriptor
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy,
    HistoryPolicy,
)
from rclpy.signals import SignalHandlerOptions

from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger

from hearing.audio_recorder import AudioRecorder
from hearing.audio_utils import WavInfo
from hearing.errors import HearingError


class RecordingPublisher(Node):
    """Record audio asynchronously and publish validated WAV paths."""

    def __init__(self):
        """Initialize parameters, interfaces and recording resources."""

        super().__init__("recording_publisher")

        self._ready = False
        self._busy = False
        self._shutting_down = False
        self._resource_safe = True

        self._recording_future = None
        self._recording_started_at = None
        self._worker = None

        # Declare startup-only configuration parameters.
        self._declare_parameters()

        # Read recording configuration.
        self.audio_backend = self._get_parameter("audio_backend")
        self.recording_mode = self._get_parameter("recording_mode")
        self.audio_device = self._get_parameter("audio_device")
        self.sample_rate = self._get_parameter("sample_rate")
        self.channels = self._get_parameter("channels")

        self.recording_duration = self._get_parameter(
            "recording_duration"
        )

        self.timeout_margin = self._get_parameter(
            "timeout_margin"
        )

        self.duration_tolerance = self._get_parameter(
            "duration_tolerance"
        )

        self.recording_directory = Path(
            self._get_parameter("recording_directory")
        ).expanduser()

        self.recording_topic = self._get_parameter(
            "recording_topic"
        )

        self.trigger_service = self._get_parameter(
            "trigger_service"
        )

        self.conversation_mode = self._get_parameter(
            "conversation_mode"
        )

        self.heartbeat_interval = self._get_parameter(
            "heartbeat_interval"
        )

        self.enable_metrics = self._get_parameter(
            "enable_metrics"
        )

        self._validate_node_configuration()

        # Initialize the independent audio recording module.
        self.recorder = AudioRecorder(
            audio_device=self.audio_device,
            recording_directory=self.recording_directory,
            sample_rate=self.sample_rate,
            channels=self.channels,
            recording_duration=self.recording_duration,
            timeout_margin=self.timeout_margin,
            duration_tolerance=self.duration_tolerance,
            recording_mode=self.recording_mode,
            vad_aggressiveness=self._get_parameter(
                "vad_aggressiveness"
            ),
            vad_frame_ms=self._get_parameter(
                "vad_frame_ms"
            ),
            vad_min_speech_duration=self._get_parameter(
                "vad_min_speech_duration"
            ),
            vad_silence_duration=self._get_parameter(
                "vad_silence_duration"
            ),
            vad_pre_roll_duration=self._get_parameter(
                "vad_pre_roll_duration"
            ),
        )

        # Configure reliable delivery for recording paths.
        data_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.VOLATILE,
        )

        # Retain the latest readiness message for new subscribers.
        readiness_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        # Create ROS 2 publishers.
        self.recording_publisher = self.create_publisher(
            String,
            self.recording_topic,
            data_qos,
        )

        self.readiness_publisher = self.create_publisher(
            Bool,
            "status/recording_ready",
            readiness_qos,
        )

        # Publish recording lifecycle events.
        self.turn_result_publisher = self.create_publisher(
            String,
            "status/turn_result",
            data_qos,
        )

        # Create the manual recording trigger service.
        self.record_service = self.create_service(
            Trigger,
            self.trigger_service,
            self.record_once_callback,
        )

        # Process completed worker results in the ROS executor.
        self.result_timer = self.create_timer(
            0.05,
            self.process_recording_result,
        )

        # Publish periodic readiness messages.
        self.heartbeat_timer = self.create_timer(
            self.heartbeat_interval,
            self.publish_readiness,
        )

        # Allow only one recording task at a time.
        self._worker = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="audio_recording",
        )

        self._ready = True

        self.publish_readiness()

        self.get_logger().info(
            "Recording publisher initialized."
        )

        self.get_logger().info(
            f"Audio device: {self.audio_device}"
        )

        self.get_logger().info(
            f"Recording mode: {self.recording_mode}, "
            f"maximum duration: {self.recording_duration}s"
        )

        self.get_logger().info(
            f"Recording directory: "
            f"{self.recorder.recording_directory}"
        )

        self.get_logger().info(
            f"Recording topic: "
            f"{self.recording_publisher.topic_name}"
        )

        self.get_logger().info(
            f"Trigger service: {self.record_service.srv_name}"
        )

        self.get_logger().info(
            "Ready for manual recording requests."
        )

    def _declare_parameters(self):
        """Declare read-only startup parameters."""

        defaults = {
            "audio_backend": "alsa",
            "audio_device": "plughw:CARD=PCH,DEV=0",
            "sample_rate": 16000,
            "channels": 1,
            "recording_duration": 8.0,
            "recording_mode": "fixed",
            "vad_aggressiveness": 2,
            "vad_frame_ms": 30,
            "vad_min_speech_duration": 0.3,
            "vad_silence_duration": 0.8,
            "vad_pre_roll_duration": 0.3,
            "timeout_margin": 5.0,
            "duration_tolerance": 0.1,
            "recording_directory": (
                "~/.local/state/ros2_hearing/recordings"
            ),
            "retain_audio": False,
            "recording_topic": "recording",
            "trigger_service": "record_once",
            "conversation_mode": "manual",
            "cooldown_duration": 0.5,
            "heartbeat_interval": 1.0,
            "heartbeat_timeout": 3.0,
            "startup_timeout": 60.0,
            "stt_stage_timeout": 30.0,
            "response_stage_timeout": 150.0,
            "speaking_stage_timeout": 120.0,
            "turn_timeout": 330.0,
            "enable_metrics": True,
            "log_transcription": False,
        }

        for name, value in defaults.items():
            self.declare_parameter(
                name,
                value,
                ParameterDescriptor(read_only=True),
            )

    def _get_parameter(self, name):
        """Return the configured parameter value."""

        return self.get_parameter(name).value

    def _validate_node_configuration(self):
        """Reject unsupported recording node configurations."""

        import math

        if self.audio_backend != "alsa":
            raise HearingError(
                "INVALID_PARAMETER",
                "Only the ALSA backend is supported.",
                "recording_initialization",
            )

        if self.conversation_mode != "manual":
            raise HearingError(
                "INVALID_PARAMETER",
                "Only manual recording is currently supported.",
                "recording_initialization",
            )

        if (
            not math.isfinite(self.heartbeat_interval)
            or self.heartbeat_interval <= 0
        ):
            raise HearingError(
                "INVALID_PARAMETER",
                "Heartbeat interval must be positive and finite.",
                "recording_initialization",
            )

        if (
            not self.recording_topic.strip()
            or not self.trigger_service.strip()
        ):
            raise HearingError(
                "INVALID_PARAMETER",
                "Topic and service names must not be empty.",
                "recording_initialization",
            )

    def publish_readiness(self):
        """Publish the local recording component readiness."""

        message = Bool()

        message.data = (
            self._ready
            and self._resource_safe
            and not self._shutting_down
        )

        self.readiness_publisher.publish(message)

    def record_once_callback(self, request, response):
        """Accept a manual recording request without blocking ROS."""

        if self._shutting_down:
            response.success = False
            response.message = "SHUTTING_DOWN"
            return response

        if not self._ready or not self._resource_safe:
            response.success = False
            response.message = "NOT_READY"
            return response

        if self._busy:
            response.success = False
            response.message = "BUSY"

            self.get_logger().warning(
                "Recording request rejected: BUSY"
            )

            return response

        # Reserve the recording slot before submitting work.
        self._busy = True
        self._recording_started_at = perf_counter()

        try:
            self._recording_future = self._worker.submit(
                self.start_recording
            )

        except Exception as error:
            self._busy = False
            self._recording_future = None
            self._recording_started_at = None

            self.get_logger().error(
                f"Unable to submit recording task: {error}"
            )

            response.success = False
            response.message = "INTERNAL_ERROR"

            return response

        self.get_logger().info(
            "Recording request accepted."
        )

        response.success = True
        response.message = "ACCEPTED"

        return response

    def start_recording(self) -> WavInfo:
        """Execute recording in the background worker."""

        output_path = self.recorder.generate_recording_path()

        return self.recorder.record_audio(output_path)

    def process_recording_result(self):
        """Process completed recordings in the ROS executor."""

        future = self._recording_future

        if future is None or not future.done():
            return

        try:
            info = future.result()

            if not self._shutting_down:
                self.publish_recording(info)

                if self.enable_metrics:
                    elapsed = (
                        perf_counter()
                        - self._recording_started_at
                    )

                    self.get_logger().info(
                        f"Recording completed: "
                        f"audio_duration={info.duration:.3f}s, "
                        f"processing_time={elapsed:.3f}s"
                    )

        except HearingError as error:
            if error.code == "NO_SPEECH":
                if not self._shutting_down:
                    self.get_logger().info(
                        "Recording completed without speech."
                    )

                    self.publish_turn_result("stt_no_text")

                return

            self.publish_turn_result("recording_failed")

            self.get_logger().error(
                f"Recording error [{error.code}]: "
                f"{error.message}"
            )

            if error.code == "RESOURCE_NOT_SAFE":
                self._resource_safe = False
                self._ready = False

                if not self._shutting_down:
                    self.publish_readiness()

        except Exception as error:
            self.publish_turn_result("recording_failed")

            # Unexpected failures may leave resource ownership uncertain.
            self._resource_safe = False
            self._ready = False

            self.get_logger().error(
                f"Unexpected recording failure: {error}"
            )

            if not self._shutting_down:
                self.publish_readiness()

        finally:
            self._recording_future = None
            self._recording_started_at = None
            self._busy = False

    def publish_turn_result(self, event: str):
        """Publish a recording lifecycle event."""

        if self._shutting_down:
            return

        message = String()
        message.data = event
        self.turn_result_publisher.publish(message)

    def publish_recording(self, info: WavInfo):
        """Publish the absolute path of a validated recording."""

        message = String()
        message.data = str(info.file_path)

        self.recording_publisher.publish(message)

        self.get_logger().info(
            f"Published recording: {info.file_path}"
        )

    def destroy_node(self):
        """Stop accepting work and release recording resources."""

        if self._shutting_down:
            return

        self._shutting_down = True
        self._ready = False

        shutdown_message = "Shutting down recording publisher."

        if rclpy.ok(context=self.context):
            self.get_logger().info(shutdown_message)
        else:
            print(shutdown_message, flush=True)

        # Stop ROS timers before waiting for background work.
        self.result_timer.cancel()
        self.heartbeat_timer.cancel()

        if rclpy.ok(context=self.context):
            self.publish_readiness()

        # Wait for the active worker before destroying ROS resources.
        if self._worker is not None:
            self._worker.shutdown(
                wait=True,
                cancel_futures=True,
            )

        # Consume the final result without publishing new audio.
        if self._recording_future is not None:
            if rclpy.ok(context=self.context):
                self.process_recording_result()
            else:
                try:
                    self._recording_future.result()
                except Exception as error:
                    print(
                        f"Recording shutdown result: {error}",
                        flush=True,
                    )
                finally:
                    self._recording_future = None
                    self._recording_started_at = None
                    self._busy = False

        completion_message = (
            "Recording publisher shutdown completed."
        )

        if rclpy.ok(context=self.context):
            self.get_logger().info(completion_message)
        else:
            print(completion_message, flush=True)

        return super().destroy_node()


def main(args=None):
    """Run the recording publisher with controlled shutdown."""

    shutdown_requested = False

    def request_shutdown(signum, frame):
        """Request shutdown without acquiring locks or releasing resources."""
        nonlocal shutdown_requested
        shutdown_requested = True

    previous_sigint = signal.getsignal(signal.SIGINT)
    previous_sigterm = signal.getsignal(signal.SIGTERM)

    node = None
    initialized = False

    try:
        signal.signal(signal.SIGINT, request_shutdown)
        signal.signal(signal.SIGTERM, request_shutdown)

        # Keep the ROS context valid until node cleanup is complete.
        rclpy.init(
            args=args,
            signal_handler_options=SignalHandlerOptions.NO,
        )
        initialized = True

        if not shutdown_requested:
            node = RecordingPublisher()

        # Process callbacks while checking for shutdown requests.
        while rclpy.ok() and not shutdown_requested:
            rclpy.spin_once(node, timeout_sec=0.1)

    except (KeyboardInterrupt, ExternalShutdownException):
        shutdown_requested = True

    except HearingError as error:
        print(
            f"Initialization error [{error.code}]: "
            f"{error.message}"
        )
        raise SystemExit(1) from error

    finally:
        try:
            if node is not None:
                node.destroy_node()
        finally:
            try:
                if initialized and rclpy.ok():
                    rclpy.shutdown()
            finally:
                # Restore the original process signal handlers.
                signal.signal(signal.SIGINT, previous_sigint)
                signal.signal(signal.SIGTERM, previous_sigterm)


if __name__ == "__main__":
    main()
