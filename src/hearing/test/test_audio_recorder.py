
"""Unit tests for the ALSA audio recorder."""

import subprocess
import wave

from pathlib import Path
from stat import S_IMODE

import pytest

from hearing.audio_recorder import AudioRecorder
from hearing.errors import HearingError


@pytest.fixture
def recorder(tmp_path, monkeypatch):
    """Create a recorder without requiring audio hardware."""

    monkeypatch.setattr(
        "hearing.audio_recorder.shutil.which",
        lambda name: "/usr/bin/arecord",
    )

    return AudioRecorder(
        audio_device="plughw:CARD=PCH,DEV=0",
        recording_directory=tmp_path / "recordings",
    )


def write_valid_wav(path):
    """Write a valid synthetic eight-second WAV file."""

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00" * 256000)


def test_initialization(recorder):
    """Verify default recording configuration."""

    assert recorder.sample_rate == 16000
    assert recorder.channels == 1
    assert recorder.recording_duration == 8
    assert recorder.recording_timeout == 13.0
    assert recorder.recording_directory.is_dir()

    assert S_IMODE(
        recorder.recording_directory.stat().st_mode
    ) == 0o700


def test_unique_recording_paths(recorder):
    """Verify unique and private file reservation."""

    first = recorder.generate_recording_path()
    second = recorder.generate_recording_path()

    assert first != second
    assert first.exists()
    assert second.exists()
    assert first.suffix == ".wav"
    assert first.parent == recorder.recording_directory
    assert first.stat().st_size == 0

    # Reserved files must be private.
    assert S_IMODE(first.stat().st_mode) == 0o600
    assert S_IMODE(second.stat().st_mode) == 0o600


def test_recording_command(recorder):
    """Verify the ALSA recording command."""

    path = recorder.generate_recording_path()

    assert recorder._build_command(path) == [
        "/usr/bin/arecord",
        "-D", "plughw:CARD=PCH,DEV=0",
        "-f", "S16_LE",
        "-r", "16000",
        "-c", "1",
        "-d", "8",
        "-t", "wav",
        "--fatal-errors",
        str(path),
    ]


def test_successful_recording(recorder, monkeypatch):
    """Accept valid recordings with private file permissions."""

    def fake_run(command, **kwargs):
        assert kwargs["timeout"] == 13.0
        assert kwargs["check"] is True
        assert kwargs["umask"] == 0o077

        path = Path(command[-1])
        write_valid_wav(path)

        # Simulate a recorder that changes file permissions.
        path.chmod(0o644)

        return subprocess.CompletedProcess(
            command,
            returncode=0,
        )

    monkeypatch.setattr(
        "hearing.audio_recorder.subprocess.run",
        fake_run,
    )

    path = recorder.generate_recording_path()
    info = recorder.record_audio(path)

    assert info.frame_count == 128000
    assert info.duration == pytest.approx(8.0)
    assert path.exists()

    # Verify that final recording permissions are private.
    assert S_IMODE(path.stat().st_mode) == 0o600

    # Failure cleanup must not remove successful recordings.
    recorder.cleanup_failed_recording(path)
    assert path.exists()


def test_recording_timeout(recorder, monkeypatch):
    """Reject a timed-out recording and remove partial audio."""

    def fake_run(command, **kwargs):
        raise subprocess.TimeoutExpired(
            command,
            kwargs["timeout"],
        )

    monkeypatch.setattr(
        "hearing.audio_recorder.subprocess.run",
        fake_run,
    )

    path = recorder.generate_recording_path()

    with pytest.raises(HearingError) as error:
        recorder.record_audio(path)

    assert error.value.code == "RECORDING_TIMEOUT"
    assert not path.exists()


def test_recording_failure(recorder, monkeypatch):
    """Handle an unsuccessful ALSA subprocess."""

    def fake_run(command, **kwargs):
        raise subprocess.CalledProcessError(
            1,
            command,
            stderr="Audio device unavailable",
        )

    monkeypatch.setattr(
        "hearing.audio_recorder.subprocess.run",
        fake_run,
    )

    path = recorder.generate_recording_path()

    with pytest.raises(HearingError) as error:
        recorder.record_audio(path)

    assert error.value.code == "RECORDING_FAILED"
    assert not path.exists()


def test_invalid_recorded_audio(recorder, monkeypatch):
    """Reject invalid WAV output from the recording process."""

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"Invalid audio")

        return subprocess.CompletedProcess(
            command,
            returncode=0,
        )

    monkeypatch.setattr(
        "hearing.audio_recorder.subprocess.run",
        fake_run,
    )

    path = recorder.generate_recording_path()

    with pytest.raises(HearingError) as error:
        recorder.record_audio(path)

    assert error.value.code == "INVALID_WAV"
    assert not path.exists()


def test_unreserved_path(recorder, tmp_path):
    """Protect files not reserved by the recorder."""

    path = tmp_path / "existing.wav"
    path.write_bytes(b"Existing content")

    with pytest.raises(HearingError) as error:
        recorder.record_audio(path)

    assert error.value.code == "INVALID_PARAMETER"

    recorder.cleanup_failed_recording(path)

    assert path.read_bytes() == b"Existing content"


def test_busy_recorder(recorder):
    """Reject overlapping recording operations."""

    path = recorder.generate_recording_path()

    recorder._recording_lock.acquire()

    try:
        with pytest.raises(HearingError) as error:
            recorder.record_audio(path)

        assert error.value.code == "BUSY"

    finally:
        recorder._recording_lock.release()
        recorder.cleanup_failed_recording(path)


def test_missing_arecord(tmp_path, monkeypatch):
    """Reject initialization without the ALSA executable."""

    monkeypatch.setattr(
        "hearing.audio_recorder.shutil.which",
        lambda name: None,
    )

    with pytest.raises(HearingError) as error:
        AudioRecorder(
            audio_device="default",
            recording_directory=tmp_path,
        )

    assert error.value.code == "INVALID_CONFIG"


@pytest.mark.parametrize(
    "settings",
    [
        {"audio_device": ""},
        {"sample_rate": 44100},
        {"channels": 2},
        {"recording_duration": 0},
        {"recording_duration": 31},
        {"recording_duration": 8.5},
        {"recording_duration": float("nan")},
        {"timeout_margin": 0},
        {"duration_tolerance": -0.1},
        {"duration_tolerance": 0.6},
    ],
)
def test_invalid_configuration(tmp_path, settings):
    """Reject invalid recording configuration."""

    configuration = {
        "audio_device": "default",
        "recording_directory": tmp_path,
    }

    configuration.update(settings)

    with pytest.raises(HearingError) as error:
        AudioRecorder(**configuration)

    assert error.value.code == "INVALID_PARAMETER"
