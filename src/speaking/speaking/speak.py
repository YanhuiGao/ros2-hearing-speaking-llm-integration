
"""ROS 2 service for speech synthesis and audio playback."""

import math
import os
import shutil
import signal

from pathlib import Path
from tempfile import mkdtemp
from threading import Lock
from time import perf_counter

import rclpy

from rcl_interfaces.msg import ParameterDescriptor
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import Bool

from hearing_interfaces.srv import Speak

from speaking.audio_player import AudioPlayer
from speaking.errors import SpeakingError
from speaking.speech_synthesizer import SpeechSynthesizer


class SpeakingService(Node):
    """Coordinate speech synthesis, playback and resource ownership."""

    PARAMETER_DEFAULTS = {
        "service_name": "speak",
        "tts_language": "en",
        "tts_domain": "com",
        "tts_slow": False,
        "tts_timeout": 30.0,
        "audio_backend": "alsa",
        "audio_device": "plughw:CARD=PCH,DEV=0",
        "playback_timeout": 60.0,
        "max_text_length": 1000,
        "retain_audio": False,
        "heartbeat_interval": 1.0,
        "log_text": False,
        "enable_metrics": True,
    }

    ERROR_CODES = frozenset({
        "EMPTY_TEXT",
        "TEXT_TOO_LONG",
        "INVALID_PARAMETER",
        "TTS_FAILED",
        "INVALID_AUDIO",
        "PLAYBACK_FAILED",
        "PLAYBACK_TIMEOUT",
        "BUSY",
        "NOT_READY",
        "RESOURCE_NOT_SAFE",
        "SHUTTING_DOWN",
        "INTERNAL",
    })

    def __init__(self):
        super().__init__("speaking_service")

        self._ready = False
        self._resource_safe = True
        self._shutting_down = False
        self._request_lock = Lock()

        self._synthesizer = None
        self._player = None

        self.readiness_publisher = None
        self.heartbeat_timer = None
        self.speak_service = None

        self._retention_root = None

        try:
            self._initialize_node()

        except BaseException:
            self.destroy_node()
            raise

    def _initialize_node(self) -> None:
        """Initialize configuration, components and ROS interfaces."""

        self._declare_parameters()
        self._validate_node_configuration()

        self._synthesizer = SpeechSynthesizer(
            language=self.tts_language,
            domain=self.tts_domain,
            slow=self.tts_slow,
            timeout=self.tts_timeout,
            max_text_length=self.max_text_length,
        )

        self._player = AudioPlayer(
            backend=self.audio_backend,
            device=self.audio_device,
            timeout=self.playback_timeout,
        )

        if self.retain_audio:
            self._retention_root = (
                self._prepare_retention_directory()
            )

        readiness_qos = QoSProfile(
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )

        self.readiness_publisher = self.create_publisher(
            Bool,
            "status/speaking_ready",
            readiness_qos,
        )

        self.speak_service = self.create_service(
            Speak,
            self.service_name,
            self.speak_callback,
        )

        self.heartbeat_timer = self.create_timer(
            self.heartbeat_interval,
            self.publish_readiness,
        )

        self._ready = True
        self.publish_readiness()

        self.get_logger().info(
            "SpeakingService initialized and ready"
        )

    def _declare_parameters(self) -> None:
        """Declare startup-only parameters."""

        for name, default in self.PARAMETER_DEFAULTS.items():

            parameter = self.declare_parameter(
                name,
                default,
                descriptor=ParameterDescriptor(
                    read_only=True,
                ),
            )

            setattr(self, name, parameter.value)

    def _validate_node_configuration(self) -> None:
        """Validate service-level configuration."""

        if (
            not isinstance(self.service_name, str)
            or not self.service_name
            or self.service_name != self.service_name.strip()
            or self.service_name.startswith("/")
        ):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "service_name must be a relative ROS name.",
                "service_initialization",
            )

        if (
            type(self.heartbeat_interval) not in (int, float)
            or not math.isfinite(self.heartbeat_interval)
            or self.heartbeat_interval <= 0
        ):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "heartbeat_interval must be positive and finite.",
                "service_initialization",
            )

        for name in (
            "retain_audio",
            "log_text",
            "enable_metrics",
        ):
            if type(getattr(self, name)) is not bool:
                raise SpeakingError(
                    "INVALID_PARAMETER",
                    f"{name} must be a boolean.",
                    "service_initialization",
                )

        for executable in ("ffprobe", "mpg123"):

            if shutil.which(executable) is None:
                raise SpeakingError(
                    "NOT_READY",
                    f"Required executable unavailable: {executable}",
                    "service_initialization",
                )

    @staticmethod
    def _prepare_retention_directory() -> Path:
        """Prepare a private directory for retained audio."""

        directory = (
            Path.home()
            / ".local"
            / "state"
            / "ros2_hearing"
            / "speech"
        )

        try:
            directory.mkdir(
                mode=0o700,
                parents=True,
                exist_ok=True,
            )

            if directory.is_symlink():
                raise OSError(
                    "Retention directory cannot be a symlink"
                )

            metadata = directory.stat()

            if (
                not directory.is_dir()
                or metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077
            ):
                raise OSError(
                    "Retention directory is not private"
                )

            return directory.resolve(strict=True)

        except OSError:
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Cannot prepare private speech directory.",
                "service_initialization",
            ) from None

    def _components_safe(self) -> bool:
        """Return the combined component resource state."""

        return (
            self._synthesizer is not None
            and self._player is not None
            and self._synthesizer.is_ready
            and self._player.is_ready
        )

    def _is_ready(self) -> bool:
        """Return operational readiness independently of busy state."""

        return (
            self._ready
            and self._resource_safe
            and not self._shutting_down
            and self._components_safe()
        )

    def publish_readiness(self) -> None:
        """Publish the current readiness state."""

        if self.readiness_publisher is None:
            return

        message = Bool()
        message.data = self._is_ready()

        self.readiness_publisher.publish(message)

    def _mark_unsafe(self) -> None:
        """Block further requests until the node is restarted."""

        self._resource_safe = False
        self._ready = False

    def _validate_text(self, text: str) -> str:
        """Validate input before allocating audio resources."""

        if not isinstance(text, str):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Speech input must be a string.",
                "request_validation",
            )

        text = text.strip()

        if not text:
            raise SpeakingError(
                "EMPTY_TEXT",
                "Speech input cannot be empty.",
                "request_validation",
            )

        if len(text) > self.max_text_length:
            raise SpeakingError(
                "TEXT_TOO_LONG",
                "Speech input exceeds the configured limit.",
                "request_validation",
            )

        return text

    def _create_request_directory(self) -> Path:
        """Allocate a unique private directory for one request."""

        return Path(
            mkdtemp(
                prefix="ros2_speech_",
                dir=self._retention_root,
            )
        )

    @staticmethod
    def _cleanup_request_directory(
        directory: Path,
    ) -> None:
        """Remove only resources owned by the current request."""

        audio_path = directory / "speech.mp3"

        audio_path.unlink(missing_ok=True)

        # Do not recursively delete unexpected directory contents.
        directory.rmdir()

    @classmethod
    def _error_response(cls, error: SpeakingError) -> str:
        """Convert a component error to a stable wire response."""

        if error.code in cls.ERROR_CODES:
            return f"ERROR_{error.code}"

        return "ERROR_INTERNAL"

    def speak_callback(
        self,
        request: Speak.Request,
        response: Speak.Response,
    ) -> Speak.Response:
        """Process one synchronous speaking service request."""

        if self._shutting_down:
            response.response = "ERROR_SHUTTING_DOWN"
            return response

        if (
            not self._resource_safe
            or not self._components_safe()
        ):
            self._mark_unsafe()
            response.response = "ERROR_RESOURCE_NOT_SAFE"
            self.publish_readiness()
            return response

        if not self._is_ready():
            response.response = "ERROR_NOT_READY"
            return response

        if not self._request_lock.acquire(blocking=False):
            response.response = "ERROR_BUSY"
            return response

        try:
            response.response = self._process_request(
                request.words
            )

            return response

        finally:
            self._request_lock.release()
            self.publish_readiness()

    def _process_request(self, text: str) -> str:
        """Execute synthesis, playback and explicit resource cleanup."""

        started = perf_counter()

        directory = None
        synthesis_result = None
        playback_result = None

        status = "ERROR_INTERNAL"
        text_length = 0

        try:
            text = self._validate_text(text)
            text_length = len(text)

            if self.log_text:
                self.get_logger().info(
                    f"Speech request: {text!r}"
                )

            directory = self._create_request_directory()

            audio_path = directory / "speech.mp3"

            synthesis_result = self._synthesizer.synthesize(
                text,
                audio_path,
            )

            playback_result = self._player.play(
                synthesis_result.file_path
            )

            status = "OK"

        except SpeakingError as error:

            status = self._error_response(error)

            if error.code == "RESOURCE_NOT_SAFE":
                self._mark_unsafe()

            self.get_logger().warning(
                f"Speaking operation failed: {status}"
            )

        except Exception:

            status = "ERROR_INTERNAL"

            # Unexpected failures are handled conservatively.
            self._mark_unsafe()

            self.get_logger().error(
                "Unexpected speaking operation failure"
            )

        except BaseException:

            # Preserve resources if execution is interrupted.
            self._mark_unsafe()
            raise

        finally:

            if not self._components_safe():
                self._mark_unsafe()

            if directory is not None:

                if not self._resource_safe:

                    self.get_logger().error(
                        "Resource state uncertain; "
                        "request directory preserved"
                    )

                elif status == "OK" and self.retain_audio:

                    self.get_logger().info(
                        "Generated audio retained"
                    )

                else:

                    try:
                        self._cleanup_request_directory(
                            directory
                        )

                    except OSError:

                        self._mark_unsafe()

                        self.get_logger().error(
                            "Speaking resource cleanup failed"
                        )

            if not self._resource_safe:
                status = "ERROR_RESOURCE_NOT_SAFE"

            if self.enable_metrics:
                self._log_metrics(
                    status=status,
                    text_length=text_length,
                    synthesis_result=synthesis_result,
                    playback_result=playback_result,
                    total_duration=perf_counter() - started,
                )

        return status

    def _log_metrics(
        self,
        status,
        text_length,
        synthesis_result,
        playback_result,
        total_duration,
    ) -> None:
        """Log request metrics without including speech content."""

        synthesis_duration = (
            synthesis_result.synthesis_duration
            if synthesis_result is not None
            else None
        )

        audio_duration = (
            playback_result.audio_duration
            if playback_result is not None
            else None
        )

        playback_duration = (
            playback_result.playback_duration
            if playback_result is not None
            else None
        )

        self.get_logger().info(
            "speaking_metrics "
            f"status={status} "
            f"text_length={text_length} "
            f"synthesis_duration={synthesis_duration} "
            f"audio_duration={audio_duration} "
            f"playback_duration={playback_duration} "
            f"total_duration={total_duration:.3f} "
            f"resource_safe={self._resource_safe}"
        )

    def destroy_node(self):
        """Revoke readiness and destroy ROS resources."""

        self._shutting_down = True
        self._ready = False

        try:
            if (
                self.readiness_publisher is not None
                and self.context.ok()
            ):
                self.publish_readiness()

        finally:

            if self.heartbeat_timer is not None:
                self.heartbeat_timer.cancel()

            super().destroy_node()


def main(args=None):
    """Run the synchronous speaking service with cooperative shutdown."""

    node = None
    executor = None
    shutdown_requested = False

    def request_shutdown(signum, frame):
        nonlocal shutdown_requested
        shutdown_requested = True

    previous_sigint = signal.getsignal(signal.SIGINT)
    previous_sigterm = signal.getsignal(signal.SIGTERM)

    rclpy.init(
        args=args,
        signal_handler_options=SignalHandlerOptions.NO,
    )

    try:
        signal.signal(signal.SIGINT, request_shutdown)
        signal.signal(signal.SIGTERM, request_shutdown)

        node = SpeakingService()

        executor = SingleThreadedExecutor()
        executor.add_node(node)

        while rclpy.ok() and not shutdown_requested:
            executor.spin_once(timeout_sec=0.1)

    finally:

        try:
            if executor is not None:

                if node is not None:
                    executor.remove_node(node)

                executor.shutdown()

            if node is not None:
                node.destroy_node()

        finally:
            signal.signal(signal.SIGINT, previous_sigint)
            signal.signal(signal.SIGTERM, previous_sigterm)

            if rclpy.ok():
                rclpy.shutdown()


if __name__ == "__main__":
    main()
