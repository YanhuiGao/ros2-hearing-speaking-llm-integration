
"""Unit tests for WAV validation."""

import wave

import pytest

from hearing.audio_utils import validate_wav
from hearing.errors import HearingError


def create_wav(
    path,
    sample_rate=16000,
    channels=1,
    sample_width=2,
    duration=8.0,
):
    """Create a synthetic PCM WAV file for testing."""

    frame_count = int(sample_rate * duration)

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(sample_rate)

        wav_file.writeframes(
            b"\x00" * frame_count * channels * sample_width
        )

    return path


def test_valid_wav(tmp_path):
    """Accept a valid eight-second PCM16 WAV file."""

    path = create_wav(tmp_path / "valid.wav")

    info = validate_wav(path, expected_duration=8.0)

    assert info.file_path == path.resolve()
    assert info.sample_rate == 16000
    assert info.channels == 1
    assert info.sample_width == 2
    assert info.frame_count == 128000
    assert info.duration == pytest.approx(8.0)


def test_missing_file(tmp_path):
    """Reject a missing audio file."""

    with pytest.raises(HearingError) as error:
        validate_wav(tmp_path / "missing.wav")

    assert error.value.code == "FILE_NOT_FOUND"


def test_invalid_header(tmp_path):
    """Reject a file with an invalid WAV header."""

    path = tmp_path / "invalid.wav"
    path.write_bytes(b"Invalid WAV content")

    with pytest.raises(HearingError) as error:
        validate_wav(path)

    assert error.value.code == "INVALID_WAV"


@pytest.mark.parametrize(
    "settings",
    [
        {"sample_rate": 44100},
        {"channels": 2},
        {"sample_width": 1},
        {"duration": 0},
    ],
)
def test_invalid_format(tmp_path, settings):
    """Reject unsupported audio formats and empty audio."""

    path = create_wav(tmp_path / "invalid.wav", **settings)

    with pytest.raises(HearingError) as error:
        validate_wav(path)

    assert error.value.code == "INVALID_WAV"


def test_invalid_duration(tmp_path):
    """Reject a recording outside the duration tolerance."""

    path = create_wav(
        tmp_path / "short.wav",
        duration=7.0,
    )

    with pytest.raises(HearingError) as error:
        validate_wav(path, expected_duration=8.0)

    assert error.value.code == "INVALID_WAV"


def test_optional_duration(tmp_path):
    """Accept variable duration when no duration is required."""

    path = create_wav(
        tmp_path / "variable.wav",
        duration=3.0,
    )

    info = validate_wav(path)

    assert info.duration == pytest.approx(3.0)


@pytest.mark.parametrize("duration", [7.9, 8.1])
def test_duration_tolerance(tmp_path, duration):
    """Accept recordings at the duration tolerance boundaries."""

    path = create_wav(
        tmp_path / "boundary.wav",
        duration=duration,
    )

    info = validate_wav(
        path,
        expected_duration=8.0,
        duration_tolerance=0.1,
    )

    assert info.duration == pytest.approx(duration)


def test_truncated_pcm(tmp_path):
    """Reject a WAV file containing incomplete PCM data."""

    path = create_wav(tmp_path / "truncated.wav")

    content = path.read_bytes()
    path.write_bytes(content[:-100])

    with pytest.raises(HearingError) as error:
        validate_wav(path)

    assert error.value.code == "INVALID_WAV"


def test_directory_path(tmp_path):
    """Reject a directory instead of an audio file."""

    with pytest.raises(HearingError) as error:
        validate_wav(tmp_path)

    assert error.value.code == "INVALID_WAV"


@pytest.mark.parametrize(
    "settings",
    [
        {"expected_sample_rate": 0},
        {"expected_channels": 0},
        {"expected_duration": -1.0},
        {"duration_tolerance": -0.1},
        {"duration_tolerance": float("nan")},
    ],
)
def test_invalid_parameters(tmp_path, settings):
    """Reject invalid validation configuration."""

    path = create_wav(tmp_path / "valid.wav")

    with pytest.raises(HearingError) as error:
        validate_wav(path, **settings)

    assert error.value.code == "INVALID_PARAMETER"
