
"""Audio file validation and shared audio utilities."""

import math
import wave

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from hearing.errors import HearingError


@dataclass(frozen=True)
class WavInfo:
    """Validated WAV file metadata."""

    file_path: Path
    sample_rate: int
    channels: int
    sample_width: int
    frame_count: int
    duration: float


def validate_wav(
    file_path: Path,
    expected_sample_rate: int = 16000,
    expected_channels: int = 1,
    expected_duration: Optional[float] = None,
    duration_tolerance: float = 0.1,
) -> WavInfo:
    """Validate a PCM16 WAV file and return its metadata."""

    stage = "audio_validation"

    # Validate the expected audio configuration.
    if (
        type(expected_sample_rate) is not int
        or expected_sample_rate <= 0
        or type(expected_channels) is not int
        or expected_channels <= 0
        or not math.isfinite(duration_tolerance)
        or duration_tolerance < 0
        or (
            expected_duration is not None
            and (
                not math.isfinite(expected_duration)
                or expected_duration <= 0
            )
        )
    ):
        raise HearingError(
            "INVALID_PARAMETER",
            "Invalid WAV validation parameters.",
            stage,
        )

    path = Path(file_path).expanduser().resolve()

    # Ensure that the input is an existing regular file.
    if not path.exists():
        raise HearingError(
            "FILE_NOT_FOUND",
            f"Audio file does not exist: {path}",
            stage,
        )

    if not path.is_file():
        raise HearingError(
            "INVALID_WAV",
            f"Audio path is not a regular file: {path}",
            stage,
        )

    try:
        with wave.open(str(path), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            frame_count = wav_file.getnframes()
            compression = wav_file.getcomptype()

            # Validate the WAV format.
            if sample_rate != expected_sample_rate:
                raise HearingError(
                    "INVALID_WAV",
                    f"Expected {expected_sample_rate} Hz, "
                    f"received {sample_rate} Hz.",
                    stage,
                )

            if channels != expected_channels:
                raise HearingError(
                    "INVALID_WAV",
                    f"Expected {expected_channels} channel(s), "
                    f"received {channels}.",
                    stage,
                )

            if sample_width != 2:
                raise HearingError(
                    "INVALID_WAV",
                    "Expected 16-bit PCM audio.",
                    stage,
                )

            if compression != "NONE":
                raise HearingError(
                    "INVALID_WAV",
                    "Compressed WAV audio is not supported.",
                    stage,
                )

            if frame_count <= 0:
                raise HearingError(
                    "INVALID_WAV",
                    "WAV file contains no audio frames.",
                    stage,
                )

            duration = frame_count / sample_rate

            # Validate recording duration when requested.
            if expected_duration is not None:
                difference = abs(duration - expected_duration)

                if (
                    difference > duration_tolerance
                    and not math.isclose(
                        difference,
                        duration_tolerance,
                        rel_tol=0.0,
                        abs_tol=1e-9,
                    )
                ):
                    raise HearingError(
                        "INVALID_WAV",
                        f"Expected duration "
                        f"{expected_duration:.3f}s, "
                        f"received {duration:.3f}s.",
                        stage,
                    )

            # Verify PCM data integrity in bounded chunks.
            remaining_frames = frame_count
            bytes_per_frame = channels * sample_width

            while remaining_frames > 0:
                frames_to_read = min(4096, remaining_frames)
                pcm_data = wav_file.readframes(frames_to_read)

                expected_bytes = (
                    frames_to_read * bytes_per_frame
                )

                if len(pcm_data) != expected_bytes:
                    raise HearingError(
                        "INVALID_WAV",
                        "PCM data is incomplete or truncated.",
                        stage,
                    )

                remaining_frames -= frames_to_read

    except (wave.Error, EOFError, OSError) as error:
        raise HearingError(
            "INVALID_WAV",
            f"Unable to read WAV file: {error}",
            stage,
        ) from error

    return WavInfo(
        file_path=path,
        sample_rate=sample_rate,
        channels=channels,
        sample_width=sample_width,
        frame_count=frame_count,
        duration=duration,
    )
