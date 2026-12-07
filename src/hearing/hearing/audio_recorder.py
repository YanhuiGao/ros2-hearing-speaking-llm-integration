
"""ALSA-based audio recording."""

import math
import shutil
import subprocess
import tempfile
import os
import selectors
import wave

from time import monotonic

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from hearing.audio_utils import WavInfo, validate_wav
from hearing.errors import HearingError


class AudioRecorder:
    """Record and validate PCM16 audio using ALSA."""

    def __init__(
        self,
        audio_device: str,
        recording_directory: Path,
        sample_rate: int = 16000,
        channels: int = 1,
        recording_duration: float = 8.0,
        timeout_margin: float = 5.0,
        duration_tolerance: float = 0.1,
        recording_mode: str = "fixed",
        vad_aggressiveness: int = 2,
        vad_frame_ms: int = 30,
        vad_min_speech_duration: float = 0.3,
        vad_silence_duration: float = 0.8,
        vad_pre_roll_duration: float = 0.3,
    ):
        """Initialize and validate the recording configuration."""

        self._validate_configuration(
            audio_device,
            sample_rate,
            channels,
            recording_duration,
            timeout_margin,
            duration_tolerance,
        )

        self.audio_device = audio_device.strip()
        self.sample_rate = sample_rate
        self.channels = channels
        self.recording_duration = int(recording_duration)
        self.timeout_margin = timeout_margin
        self.duration_tolerance = duration_tolerance

        if recording_mode not in ("fixed", "vad"):
            raise HearingError(
                "INVALID_PARAMETER",
                "Unsupported recording mode.",
                "recording_initialization",
            )

        self.recording_mode = recording_mode
        self._vad_detector = None

        if self.recording_mode == "vad":
            try:
                from hearing.voice_activity_detector import (
                    VoiceActivityDetector,
                )

                self._vad_detector = VoiceActivityDetector(
                    sample_rate=self.sample_rate,
                    frame_ms=vad_frame_ms,
                    aggressiveness=vad_aggressiveness,
                    min_speech_duration=vad_min_speech_duration,
                    silence_duration=vad_silence_duration,
                    pre_roll_duration=vad_pre_roll_duration,
                    max_duration=self.recording_duration,
                )

            except (ImportError, ValueError, TypeError) as error:
                raise HearingError(
                    "INVALID_CONFIG",
                    f"Unable to initialize VAD: {error}",
                    "recording_initialization",
                ) from error

        self.recording_timeout = (
            self.recording_duration + self.timeout_margin
        )

        self._recording_lock = Lock()
        self._reserved_paths = set()

        # Locate the ALSA recording executable.
        self.arecord_path = shutil.which("arecord")

        if self.arecord_path is None:
            raise HearingError(
                "INVALID_CONFIG",
                "The arecord executable is unavailable.",
                "recording_initialization",
            )

        # Create the recording directory outside the repository.
        try:
            self.recording_directory = (
                Path(recording_directory)
                .expanduser()
                .resolve()
            )

            self.recording_directory.mkdir(
                mode=0o700,
                parents=True,
                exist_ok=True,
            )

            # Verify that files can be created in the directory.
            with tempfile.NamedTemporaryFile(
                dir=self.recording_directory,
                prefix=".write_test_",
            ):
                pass

        except (OSError, ValueError, TypeError) as error:
            raise HearingError(
                "INVALID_CONFIG",
                f"Invalid recording directory: {error}",
                "recording_initialization",
            ) from error

    @staticmethod
    def _validate_configuration(
        audio_device,
        sample_rate,
        channels,
        recording_duration,
        timeout_margin,
        duration_tolerance,
    ):
        """Reject unsupported or invalid recording parameters."""

        def is_finite_number(value):
            return (
                type(value) in (int, float)
                and math.isfinite(value)
            )

        if (
            not isinstance(audio_device, str)
            or not audio_device.strip()
            or type(sample_rate) is not int
            or sample_rate != 16000
            or type(channels) is not int
            or channels != 1
            or not is_finite_number(recording_duration)
            or not 1 <= recording_duration <= 30
            or not float(recording_duration).is_integer()
            or not is_finite_number(timeout_margin)
            or timeout_margin <= 0
            or not is_finite_number(duration_tolerance)
            or not 0 <= duration_tolerance <= 0.5
        ):
            raise HearingError(
                "INVALID_PARAMETER",
                "Invalid audio recording configuration.",
                "recording_initialization",
            )

    def generate_recording_path(self) -> Path:
        """Reserve a unique recording file with private permissions."""

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%S_%fZ"
        )

        try:
            with tempfile.NamedTemporaryFile(
                dir=self.recording_directory,
                prefix=f"recording_{timestamp}_",
                suffix=".wav",
                delete=False,
            ) as temporary_file:
                path = Path(temporary_file.name)

            self._reserved_paths.add(path)

            return path

        except OSError as error:
            raise HearingError(
                "RECORDING_FAILED",
                f"Unable to reserve recording file: {error}",
                "recording",
            ) from error

    def _build_command(self, output_path: Path) -> list:
        """Build the ALSA command without invoking a shell."""

        return [
            self.arecord_path,
            "-D", self.audio_device,
            "-f", "S16_LE",
            "-r", str(self.sample_rate),
            "-c", str(self.channels),
            "-d", str(self.recording_duration),
            "-t", "wav",
            "--fatal-errors",
            str(output_path),
        ]

    def _record_with_vad(self, output_path: Path) -> None:
        """Capture raw PCM and stop at the detected speech endpoint."""

        detector = self._vad_detector
        detector.reset()

        command = [
            self.arecord_path,
            "-D", self.audio_device,
            "-f", "S16_LE",
            "-r", str(self.sample_rate),
            "-c", str(self.channels),
            "-d", str(self.recording_duration),
            "-t", "raw",
            "--fatal-errors",
            "-q",
            "-",
        ]

        deadline = monotonic() + self.recording_timeout
        pending = bytearray()

        with tempfile.TemporaryFile() as error_log:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=error_log,
                bufsize=0,
                umask=0o077,
            )

            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(
                        process.stdout,
                        selectors.EVENT_READ,
                    )

                    while not detector.completed:
                        remaining = deadline - monotonic()

                        if remaining <= 0:
                            raise HearingError(
                                "RECORDING_TIMEOUT",
                                "VAD recording exceeded its timeout.",
                                "recording",
                            )

                        events = selector.select(
                            timeout=min(remaining, 0.2)
                        )

                        if not events:
                            continue

                        chunk = os.read(
                            process.stdout.fileno(),
                            4096,
                        )

                        if not chunk:
                            return_code = process.wait(
                                timeout=max(
                                    0.1,
                                    deadline - monotonic(),
                                )
                            )

                            error_log.seek(0)
                            details = error_log.read().decode(
                                errors="replace"
                            ).strip()

                            raise HearingError(
                                "RECORDING_FAILED",
                                details or (
                                    "PCM stream ended before "
                                    f"VAD completion ({return_code})."
                                ),
                                "recording",
                            )

                        pending.extend(chunk)

                        while (
                            len(pending) >= detector.frame_bytes
                            and not detector.completed
                        ):
                            frame = bytes(
                                pending[:detector.frame_bytes]
                            )

                            del pending[:detector.frame_bytes]

                            detector.process_frame(frame)

                result = detector.finish()

            finally:
                # Always release the ALSA capture process.
                try:
                    if process.poll() is None:
                        process.terminate()

                        try:
                            process.wait(timeout=1.0)

                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=1.0)

                except (OSError, subprocess.TimeoutExpired) as error:
                    raise HearingError(
                        "RESOURCE_NOT_SAFE",
                        f"Unable to release ALSA capture: {error}",
                        "recording_cleanup",
                    ) from error

                finally:
                    if process.stdout is not None:
                        process.stdout.close()

        if not result.has_speech:
            raise HearingError(
                "NO_SPEECH",
                "No valid speech detected.",
                "recording",
            )

        with wave.open(str(output_path), "wb") as wav_file:
            wav_file.setnchannels(self.channels)
            wav_file.setsampwidth(2)
            wav_file.setframerate(self.sample_rate)
            wav_file.writeframes(result.pcm_data)

    def record_audio(self, output_path: Path) -> WavInfo:
        """Record audio and return validated WAV metadata."""

        # Prevent overlapping recording operations.
        if not self._recording_lock.acquire(blocking=False):
            raise HearingError(
                "BUSY",
                "Another recording is already active.",
                "recording",
            )

        try:
            path = Path(output_path).expanduser().absolute()

            # Only record into files reserved by this instance.
            if (
                path not in self._reserved_paths
                or path.is_symlink()
                or not path.is_file()
                or path.stat().st_size != 0
            ):
                raise HearingError(
                    "INVALID_PARAMETER",
                    "Recording path is not a valid reserved file.",
                    "recording",
                )

            command = self._build_command(path)

            try:
                # Restrict permissions of files created by arecord.
                # The subprocess umask does not affect the parent process.
                if self.recording_mode == "vad":
                    self._record_with_vad(path)
                else:
                    subprocess.run(
                        command,
                        check=True,
                        capture_output=True,
                        text=True,
                        errors="replace",
                        timeout=self.recording_timeout,
                        umask=0o077,
                    )

                # Enforce private permissions before exposing the recording.
                path.chmod(0o600)

                # Validate the completed recording.
                info = validate_wav(
                    path,
                    expected_sample_rate=self.sample_rate,
                    expected_channels=self.channels,
                    expected_duration=(
                        None
                        if self.recording_mode == "vad"
                        else self.recording_duration
                    ),
                    duration_tolerance=self.duration_tolerance,
                )

            except subprocess.TimeoutExpired as error:
                self.cleanup_failed_recording(path)

                raise HearingError(
                    "RECORDING_TIMEOUT",
                    "ALSA recording exceeded its timeout.",
                    "recording",
                ) from error

            except subprocess.CalledProcessError as error:
                self.cleanup_failed_recording(path)

                details = (error.stderr or "").strip()

                raise HearingError(
                    "RECORDING_FAILED",
                    details or "ALSA recording failed.",
                    "recording",
                ) from error

            except OSError as error:
                self.cleanup_failed_recording(path)

                raise HearingError(
                    "RECORDING_FAILED",
                    f"Unable to complete recording: {error}",
                    "recording",
                ) from error

            except HearingError:
                self.cleanup_failed_recording(path)
                raise

            # Successful files are retained for downstream processing.
            self._reserved_paths.discard(path)

            return info

        finally:
            self._recording_lock.release()

    def cleanup_failed_recording(self, file_path: Path) -> None:
        """Remove an incomplete file owned by this recorder."""

        path = Path(file_path).expanduser().absolute()

        # Never remove files that are not owned by this recorder.
        if path not in self._reserved_paths:
            return

        try:
            path.unlink(missing_ok=True)
            self._reserved_paths.discard(path)

        except OSError as error:
            raise HearingError(
                "RESOURCE_NOT_SAFE",
                f"Unable to clean up recording file: {error}",
                "recording_cleanup",
            ) from error
