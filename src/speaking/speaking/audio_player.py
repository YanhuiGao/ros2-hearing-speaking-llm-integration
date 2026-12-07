
"""ALSA-based audio playback using mpg123."""

import json
import math
import subprocess

from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import perf_counter

from speaking.errors import SpeakingError


@dataclass(frozen=True)
class PlaybackResult:
    """Result of a completed audio playback operation."""

    file_path: Path
    audio_duration: float
    playback_duration: float
    file_size: int


class AudioPlayer:
    """Play validated MP3 audio through an ALSA device."""

    AUDIO_VALIDATION_TIMEOUT = 5.0

    def __init__(
        self,
        backend: str = "alsa",
        device: str = "plughw:CARD=PCH,DEV=0",
        timeout: float = 60.0,
    ):
        """Initialize the playback component."""

        self.backend = backend
        self.device = device
        self.timeout = timeout

        self._playback_lock = Lock()
        self._resource_safe = True

        self._validate_configuration()

    @property
    def is_ready(self) -> bool:
        """Return whether the component remains resource-safe."""

        return self._resource_safe

    def _validate_configuration(self) -> None:
        """Validate playback configuration."""

        if self.backend != "alsa":
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Unsupported audio playback backend.",
                "playback_initialization",
            )

        if (
            not isinstance(self.device, str)
            or not self.device.strip()
            or self.device != self.device.strip()
            or self.device.startswith("-")
            or any(ord(char) < 32 for char in self.device)
            or "\x7f" in self.device
        ):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Invalid audio playback device.",
                "playback_initialization",
            )

        if (
            type(self.timeout) not in (int, float)
            or not 0 < self.timeout <= 86400
            or not math.isfinite(self.timeout)
        ):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Playback timeout must be a positive finite "
                "number no greater than 86400 seconds.",
                "playback_initialization",
            )

    @staticmethod
    def _validate_input_path(file_path) -> Path:
        """Validate and resolve an existing MP3 file."""

        try:
            path = Path(file_path).expanduser()

            if path.suffix.lower() != ".mp3":
                raise ValueError("Unsupported audio extension")

            path = path.resolve(strict=True)

            if not path.is_file():
                raise ValueError("Input is not a regular file")

            if path.stat().st_size <= 0:
                raise ValueError("Audio file is empty")

        except (
            TypeError,
            ValueError,
            OSError,
            RuntimeError,
        ):
            raise SpeakingError(
                "INVALID_AUDIO",
                "Input must be an existing non-empty MP3 file.",
                "playback",
            ) from None

        return path

    def _inspect_audio(self, file_path: Path):
        """Inspect MP3 metadata before playback."""

        try:
            file_size = file_path.stat().st_size

            if file_size <= 0:
                raise ValueError("Audio file is empty")

            completed = subprocess.run(
                [
                    "ffprobe",
                    "-v", "error",
                    "-select_streams", "a:0",
                    "-show_entries",
                    "stream=codec_name:format=duration",
                    "-of", "json",
                    str(file_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=self.AUDIO_VALIDATION_TIMEOUT,
            )

            metadata = json.loads(completed.stdout)

            streams = metadata.get("streams", [])
            duration_value = metadata.get(
                "format", {}
            ).get("duration", 0)

            if isinstance(duration_value, bool):
                raise ValueError("Invalid audio duration")

            audio_duration = float(duration_value)

            if (
                not streams
                or streams[0].get("codec_name") != "mp3"
                or not math.isfinite(audio_duration)
                or audio_duration <= 0
            ):
                raise ValueError("Invalid MP3 metadata")

            return audio_duration, file_size

        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            AttributeError,
            OverflowError,
            subprocess.SubprocessError,
        ):
            raise SpeakingError(
                "INVALID_AUDIO",
                "MP3 audio validation failed.",
                "playback",
            ) from None

    def _execute_playback(self, file_path: Path) -> float:
        """Execute playback and wait for the process to finish."""

        command = [
            "mpg123",
            "-q",
            "-o", self.backend,
            "-a", self.device,
            str(file_path),
        ]

        started = perf_counter()

        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                timeout=self.timeout,
            )

        except subprocess.TimeoutExpired:
            raise SpeakingError(
                "PLAYBACK_TIMEOUT",
                "Audio playback exceeded its configured timeout.",
                "playback",
            ) from None

        except (
            subprocess.CalledProcessError,
            FileNotFoundError,
            PermissionError,
        ):
            raise SpeakingError(
                "PLAYBACK_FAILED",
                "Audio playback could not be completed.",
                "playback",
            ) from None

        except BaseException as error:
            # Unexpected execution failures may leave the
            # playback resource state uncertain.
            self._resource_safe = False

            if not isinstance(error, Exception):
                raise

            raise SpeakingError(
                "RESOURCE_NOT_SAFE",
                "Playback resource release could not be confirmed.",
                "playback_cleanup",
            ) from None

        return perf_counter() - started

    def play(self, file_path) -> PlaybackResult:
        """Validate and play an MP3 file.

        The caller retains ownership of the input audio file.
        This component never deletes or modifies that file.
        """

        if not self._playback_lock.acquire(blocking=False):
            raise SpeakingError(
                "BUSY",
                "Another audio playback operation is active.",
                "playback",
            )

        try:
            if not self._resource_safe:
                raise SpeakingError(
                    "RESOURCE_NOT_SAFE",
                    "Audio playback resources are not safe.",
                    "playback",
                )

            path = self._validate_input_path(file_path)

            audio_duration, file_size = self._inspect_audio(
                path
            )

            playback_duration = self._execute_playback(
                path
            )

            return PlaybackResult(
                file_path=path,
                audio_duration=audio_duration,
                playback_duration=playback_duration,
                file_size=file_size,
            )

        finally:
            self._playback_lock.release()
