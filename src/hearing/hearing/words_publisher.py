
"""ROS 2 node for asynchronous speech transcription."""

import math
import signal
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.qos import (
    QoSProfile,
    ReliabilityPolicy,
    DurabilityPolicy,
    HistoryPolicy,
)
from rcl_interfaces.msg import ParameterDescriptor
from std_msgs.msg import Bool, String

from hearing.errors import HearingError
from hearing.speech_recognizer import (
    SpeechRecognizer,
    TranscriptionResult,
)


class WordsPublisher(Node):
    """Manage asynchronous speech recognition and publication."""

    def __init__(self):
        super().__init__("words_publisher")

        # Initialize lifecycle and resource state.
        self._ready = False
        self._busy = False
        self._shutting_down = False
        self._resource_safe = True

        self._transcription_future = None
        self._transcription_started_at = None
        self._worker = None

        self.heartbeat_timer = None
        self.result_timer = None
        self.readiness_publisher = None

        try:
            self._initialize_node()

        except Exception:
            self.destroy_node()
            raise

    def _initialize_node(self) -> None:
        """Initialize configuration, interfaces, and resources."""

        self._declare_parameters()
        self._validate_node_configuration()

        # Initialize the speech recognition engine.
        self._recognizer = SpeechRecognizer(
            model_name=self._get_parameter("model_name"),
            device=self._get_parameter("device"),
            cpu_threads=self._get_parameter("cpu_threads"),
            model_cache_directory=self._get_parameter(
                "model_cache_directory"
            ),
            stt_language=self._get_parameter("stt_language"),
            fp16=self._get_parameter("fp16"),
            temperature=self._get_parameter("temperature"),
            sample_rate=self._get_parameter("sample_rate"),
            channels=self._get_parameter("channels"),
        )

        # Configure data communication.
        data_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.VOLATILE,
        )

        # Retain readiness for late subscribers.
        readiness_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        self.words_publisher = self.create_publisher(
            String,
            self.words_topic,
            data_qos,
        )

        self.readiness_publisher = self.create_publisher(
            Bool,
            "status/stt_ready",
            readiness_qos,
        )

        self.turn_result_publisher = self.create_publisher(
            String,
            "status/turn_result",
            data_qos,
        )

        self.recording_subscription = self.create_subscription(
            String,
            self.recording_topic,
            self.recording_callback,
            data_qos,
        )

        # Prevent accidental subscription to published text.
        if (
            self.recording_subscription.topic_name
            == self.words_publisher.topic_name
        ):
            raise HearingError(
                code="INVALID_PARAMETER",
                message="Recording and words topics must differ",
                stage="stt_initialization",
            )

        self.publish_readiness()

        # Load the cached model once.
        self.get_logger().info(
            "Loading Whisper speech recognition model"
        )

        self._recognizer.load_model()

        self.get_logger().info(
            f"Whisper model loaded: "
            f"{self._recognizer.model_name}, "
            f"device={self._recognizer.device}, "
            f"duration={self._recognizer.model_load_duration:.3f}s"
        )

        # Execute inference outside the ROS executor.
        self._worker = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="speech_transcription",
        )

        # Process completed tasks in the ROS executor.
        self.result_timer = self.create_timer(
            0.05,
            self.process_transcription_result,
        )

        self.heartbeat_timer = self.create_timer(
            self.heartbeat_interval,
            self.publish_readiness,
        )

        # Enable readiness only after successful initialization.
        self._ready = True
        self.publish_readiness()

        self.get_logger().info(
            "WordsPublisher initialized and ready"
        )

    def _declare_parameters(self) -> None:
        """Declare read-only startup parameters."""

        parameters = {
            "model_name": "small.en",
            "device": "cpu",
            "cpu_threads": 2,
            "model_cache_directory": "~/.cache/whisper",
            "stt_language": "en",
            "fp16": False,
            "temperature": 0.0,
            "sample_rate": 16000,
            "channels": 1,
            "recording_topic": "recording",
            "words_topic": "words",
            "heartbeat_interval": 1.0,
            "log_transcription": False,
            "enable_metrics": True,
        }

        for name, default_value in parameters.items():
            self.declare_parameter(
                name,
                default_value,
                descriptor=ParameterDescriptor(
                    read_only=True,
                ),
            )

    def _get_parameter(self, name: str):
        """Return the configured parameter value."""
        return self.get_parameter(name).value

    def _validate_node_configuration(self) -> None:
        """Validate ROS-specific node configuration."""

        self.recording_topic = self._get_parameter(
            "recording_topic"
        )

        self.words_topic = self._get_parameter(
            "words_topic"
        )

        self.heartbeat_interval = self._get_parameter(
            "heartbeat_interval"
        )

        self.log_transcription = self._get_parameter(
            "log_transcription"
        )

        self.enable_metrics = self._get_parameter(
            "enable_metrics"
        )

        validations = [
            (
                isinstance(self.recording_topic, str)
                and bool(self.recording_topic.strip()),
                "recording_topic must not be empty",
            ),
            (
                isinstance(self.words_topic, str)
                and bool(self.words_topic.strip()),
                "words_topic must not be empty",
            ),
            (
                type(self.heartbeat_interval) in (int, float)
                and math.isfinite(self.heartbeat_interval)
                and self.heartbeat_interval > 0,
                "heartbeat_interval must be positive and finite",
            ),
            (
                type(self.log_transcription) is bool,
                "log_transcription must be a boolean",
            ),
            (
                type(self.enable_metrics) is bool,
                "enable_metrics must be a boolean",
            ),
        ]

        for valid, message in validations:
            if not valid:
                raise HearingError(
                    code="INVALID_PARAMETER",
                    message=message,
                    stage="stt_initialization",
                )

    def recording_callback(self, message: String) -> None:
        """Accept a recording path and schedule transcription."""

        if self._shutting_down:
            self.get_logger().warning(
                "Recording rejected: SHUTTING_DOWN"
            )
            return

        if (
            not self._ready
            or not self._resource_safe
            or not self._recognizer.is_ready
        ):
            self.get_logger().warning(
                "Recording rejected: NOT_READY"
            )
            return

        if self._busy:
            self.get_logger().warning(
                "Recording rejected: BUSY"
            )
            return

        # Reserve the single transcription slot.
        self._busy = True
        self._transcription_started_at = perf_counter()

        if not message.data.strip():
            self.get_logger().warning(
                "Transcription failed: INVALID_PARAMETER"
            )

            self._busy = False
            self._transcription_started_at = None

            self.publish_turn_result("stt_failed")
            return

        try:
            self._transcription_future = self._worker.submit(
                self.start_transcription,
                Path(message.data),
            )

        except Exception:
            self._transcription_future = None
            self._transcription_started_at = None
            self._busy = False

            self._resource_safe = False
            self._ready = False

            self.get_logger().error(
                "Unable to submit transcription: INTERNAL_ERROR"
            )

            self.publish_readiness()
            self.publish_turn_result("stt_failed")
            return

        self.get_logger().info(
            "Transcription accepted"
        )

    def start_transcription(
        self,
        file_path: Path,
    ) -> TranscriptionResult:
        """Run speech recognition in the background worker."""

        return self._recognizer.transcribe(file_path)

    def process_transcription_result(self) -> None:
        """Process a completed transcription task."""

        future = self._transcription_future

        if future is None or not future.done():
            return

        try:
            result = future.result()

            # Do not publish results during shutdown.
            if self._shutting_down:
                return

            if not isinstance(result, TranscriptionResult):
                raise RuntimeError(
                    "Unexpected transcription result type"
                )

            if result.has_text:
                self.publish_words(result.text)
                self.publish_turn_result("stt_completed")

                self.get_logger().info(
                    "Transcription completed"
                )

            else:
                self.publish_turn_result("stt_no_text")

                self.get_logger().info(
                    "Transcription completed without text"
                )

            if self.enable_metrics:
                elapsed = (
                    perf_counter()
                    - self._transcription_started_at
                )

                self.get_logger().info(
                    f"STT metrics: "
                    f"audio={result.audio_duration:.3f}s, "
                    f"inference={result.inference_duration:.3f}s, "
                    f"rtf={result.real_time_factor:.3f}, "
                    f"processing={elapsed:.3f}s"
                )

        except HearingError as exc:
            self.get_logger().error(
                f"Transcription failed: {exc.code}"
            )

            recoverable_errors = {
                "FILE_NOT_FOUND",
                "INVALID_WAV",
                "INVALID_PARAMETER",
                "TRANSCRIPTION_FAILED",
                "INVALID_TRANSCRIPTION",
            }

            if exc.code not in recoverable_errors:
                self._resource_safe = False
                self._ready = False

                if not self._shutting_down:
                    self.publish_readiness()

            if not self._shutting_down:
                self.publish_turn_result("stt_failed")

        except Exception:
            self._resource_safe = False
            self._ready = False

            self.get_logger().error(
                "Unexpected transcription failure: INTERNAL_ERROR"
            )

            if not self._shutting_down:
                self.publish_readiness()
                self.publish_turn_result("stt_failed")

        finally:
            # Release the task slot regardless of its outcome.
            self._transcription_future = None
            self._transcription_started_at = None
            self._busy = False

    def publish_words(self, text: str) -> None:
        """Publish non-empty recognized text."""

        if self._shutting_down or not text.strip():
            return

        message = String()
        message.data = text

        self.words_publisher.publish(message)

        if self.log_transcription:
            self.get_logger().info(
                f"Recognized text: {text}"
            )

    def publish_turn_result(self, event: str) -> None:
        """Publish a P0 speech recognition outcome event."""

        if self._shutting_down:
            return

        message = String()
        message.data = event

        self.turn_result_publisher.publish(message)

    def publish_readiness(self) -> None:
        """Publish component readiness independently of busy state."""

        if self.readiness_publisher is None:
            return

        message = Bool()

        message.data = (
            self._ready
            and self._recognizer.is_ready
            and self._resource_safe
            and not self._shutting_down
        )

        self.readiness_publisher.publish(message)

    def destroy_node(self):
        """Wait for inference and safely release node resources."""

        if self._shutting_down:
            return

        self._shutting_down = True
        self._ready = False

        if rclpy.ok():
            self.get_logger().info(
                "WordsPublisher shutdown started"
            )
        else:
            print(
                "WordsPublisher shutdown started",
                flush=True,
            )

        try:
            if self.result_timer is not None:
                self.result_timer.cancel()

            if self.heartbeat_timer is not None:
                self.heartbeat_timer.cancel()

            if rclpy.ok():
                self.publish_readiness()

        finally:
            try:
                # Running Whisper inference cannot be force-cancelled.
                if self._worker is not None:
                    self._worker.shutdown(
                        wait=True,
                        cancel_futures=True,
                    )

                # Consume the final result without publishing it.
                if self._transcription_future is not None:
                    try:
                        self._transcription_future.result()

                    except Exception:
                        print(
                            "Transcription ended with an error "
                            "during shutdown",
                            flush=True,
                        )

            finally:
                self._transcription_future = None
                self._transcription_started_at = None
                self._busy = False

                if rclpy.ok():
                    self.get_logger().info(
                        "WordsPublisher shutdown completed"
                    )
                else:
                    print(
                        "WordsPublisher shutdown completed",
                        flush=True,
                    )

                super().destroy_node()


def main(args=None):
    """Run the node with controlled signal handling."""

    shutdown_requested = False
    initialized = False
    node = None

    def request_shutdown(signum, frame):
        """Request shutdown without blocking the signal handler."""
        nonlocal shutdown_requested
        shutdown_requested = True

    previous_sigint = signal.getsignal(signal.SIGINT)
    previous_sigterm = signal.getsignal(signal.SIGTERM)

    try:
        signal.signal(
            signal.SIGINT,
            request_shutdown,
        )

        signal.signal(
            signal.SIGTERM,
            request_shutdown,
        )

        rclpy.init(
            args=args,
            signal_handler_options=SignalHandlerOptions.NO,
        )

        initialized = True

        if not shutdown_requested:
            node = WordsPublisher()

        while (
            node is not None
            and rclpy.ok()
            and not shutdown_requested
        ):
            rclpy.spin_once(
                node,
                timeout_sec=0.1,
            )

    except (KeyboardInterrupt, ExternalShutdownException):
        shutdown_requested = True

    except HearingError as exc:
        print(
            f"Initialization error: {exc.code}: {exc.message}",
            flush=True,
        )

        raise SystemExit(1) from exc

    finally:
        try:
            try:
                if node is not None:
                    node.destroy_node()

            finally:
                if initialized and rclpy.ok():
                    rclpy.shutdown()

        finally:
            signal.signal(
                signal.SIGINT,
                previous_sigint,
            )

            signal.signal(
                signal.SIGTERM,
                previous_sigterm,
            )


if __name__ == "__main__":
    main()
