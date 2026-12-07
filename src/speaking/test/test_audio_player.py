
"""Unit tests for the independent audio playback component."""

import json
import subprocess

from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import pytest

from speaking.audio_player import AudioPlayer, PlaybackResult
from speaking.errors import SpeakingError


# ============================================================
# Fixtures and helpers
# ============================================================


@pytest.fixture
def player():
    """Create a default audio player."""

    return AudioPlayer()


@pytest.fixture
def audio_path(tmp_path):
    """Create a caller-owned mock MP3 file."""

    path = tmp_path / "speech.mp3"
    path.write_bytes(b"Mock MP3 audio content")

    return path


def probe_result(codec="mp3", duration="2.5"):
    """Create a successful mock ffprobe response."""

    return subprocess.CompletedProcess(
        args=["ffprobe"],
        returncode=0,
        stdout=json.dumps({
            "streams": [
                {"codec_name": codec}
            ],
            "format": {
                "duration": duration
            },
        }),
        stderr="",
    )


def playback_result():
    """Create a successful mock mpg123 response."""

    return subprocess.CompletedProcess(
        args=["mpg123"],
        returncode=0,
        stdout=b"",
        stderr=b"",
    )


@pytest.fixture
def mock_backend():
    """Mock audio inspection and playback subprocesses."""

    with patch(
        "speaking.audio_player.subprocess.run"
    ) as mock_run:

        def dispatch(command, **kwargs):

            if command[0] == "ffprobe":
                return probe_result()

            if command[0] == "mpg123":
                return playback_result()

            raise AssertionError(
                f"Unexpected executable: {command[0]}"
            )

        mock_run.side_effect = dispatch

        yield mock_run


def assert_lock_released(player):
    """Verify that the playback lock remains available."""

    assert player._playback_lock.acquire(
        blocking=False
    )

    player._playback_lock.release()


# ============================================================
# Configuration validation
# ============================================================


def test_default_configuration(player):

    assert player.backend == "alsa"
    assert player.device == "plughw:CARD=PCH,DEV=0"
    assert player.timeout == 60.0
    assert player.is_ready


def test_custom_configuration():

    player = AudioPlayer(
        backend="alsa",
        device="default:CARD=PCH",
        timeout=15.0,
    )

    assert player.backend == "alsa"
    assert player.device == "default:CARD=PCH"
    assert player.timeout == 15.0
    assert player.is_ready


@pytest.mark.parametrize(
    "parameters",
    [
        {"backend": None},
        {"backend": ""},
        {"backend": "pulse"},
        {"backend": "invalid"},
        {"device": None},
        {"device": 123},
        {"device": ""},
        {"device": "   "},
        {"device": " default"},
        {"device": "default "},
        {"device": "-invalid"},
        {"device": "default\n"},
        {"device": "default\t"},
        {"device": "default\x00"},
        {"device": "default\x7f"},
        {"timeout": None},
        {"timeout": "60"},
        {"timeout": True},
        {"timeout": 0},
        {"timeout": -1},
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"timeout": float("-inf")},
        {"timeout": 86401},
        {"timeout": 10 ** 1000},
    ],
)
def test_invalid_configuration(parameters):

    with pytest.raises(SpeakingError) as captured:
        AudioPlayer(**parameters)

    assert captured.value.code == "INVALID_PARAMETER"
    assert captured.value.stage == "playback_initialization"


@pytest.mark.parametrize(
    "timeout",
    [0.001, 1, 60.0, 86400],
)
def test_valid_timeout_boundaries(timeout):

    player = AudioPlayer(timeout=timeout)

    assert player.timeout == timeout
    assert player.is_ready


# ============================================================
# Input file validation
# ============================================================


@pytest.mark.parametrize(
    "file_path",
    [None, 123, b"speech.mp3", ""],
)
def test_invalid_input_path_type(
    player,
    file_path,
    mock_backend,
):

    with pytest.raises(SpeakingError) as captured:
        player.play(file_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert player.is_ready

    mock_backend.assert_not_called()

    assert_lock_released(player)


def test_missing_input_file(
    player,
    tmp_path,
    mock_backend,
):

    with pytest.raises(SpeakingError) as captured:
        player.play(tmp_path / "missing.mp3")

    assert captured.value.code == "INVALID_AUDIO"

    mock_backend.assert_not_called()

    assert player.is_ready
    assert_lock_released(player)


def test_empty_input_file(
    player,
    tmp_path,
    mock_backend,
):

    path = tmp_path / "empty.mp3"
    path.touch()

    with pytest.raises(SpeakingError) as captured:
        player.play(path)

    assert captured.value.code == "INVALID_AUDIO"
    assert path.exists()
    assert path.stat().st_size == 0

    mock_backend.assert_not_called()


@pytest.mark.parametrize(
    "filename",
    ["speech.wav", "speech.txt", "speech"],
)
def test_unsupported_extension(
    player,
    tmp_path,
    filename,
    mock_backend,
):

    path = tmp_path / filename
    path.write_bytes(b"Protected audio")

    with pytest.raises(SpeakingError) as captured:
        player.play(path)

    assert captured.value.code == "INVALID_AUDIO"
    assert path.read_bytes() == b"Protected audio"

    mock_backend.assert_not_called()


def test_directory_is_not_audio(
    player,
    tmp_path,
    mock_backend,
):

    path = tmp_path / "directory.mp3"
    path.mkdir()

    with pytest.raises(SpeakingError) as captured:
        player.play(path)

    assert captured.value.code == "INVALID_AUDIO"
    assert path.is_dir()

    mock_backend.assert_not_called()


def test_dangling_symbolic_link(
    player,
    tmp_path,
    mock_backend,
):

    link = tmp_path / "missing_link.mp3"
    link.symlink_to(tmp_path / "missing.mp3")

    with pytest.raises(SpeakingError) as captured:
        player.play(link)

    assert captured.value.code == "INVALID_AUDIO"
    assert link.is_symlink()

    mock_backend.assert_not_called()


def test_valid_symbolic_link(
    player,
    audio_path,
    tmp_path,
    mock_backend,
):

    link = tmp_path / "speech_link.mp3"
    link.symlink_to(audio_path)

    result = player.play(link)

    assert result.file_path == audio_path.resolve()
    assert link.is_symlink()
    assert audio_path.is_file()


def test_uppercase_mp3_extension(
    player,
    tmp_path,
    mock_backend,
):

    path = tmp_path / "speech.MP3"
    path.write_bytes(b"Mock MP3")

    result = player.play(path)

    assert result.file_path == path.resolve()


# ============================================================
# Successful playback and result contract
# ============================================================


def test_successful_playback(
    player,
    audio_path,
    mock_backend,
):

    original_content = audio_path.read_bytes()

    result = player.play(audio_path)

    assert isinstance(result, PlaybackResult)
    assert isinstance(result.file_path, Path)
    assert result.file_path == audio_path.resolve()
    assert result.audio_duration == 2.5
    assert result.playback_duration >= 0
    assert result.file_size == len(original_content)

    assert audio_path.read_bytes() == original_content
    assert player.is_ready
    assert mock_backend.call_count == 2

    assert_lock_released(player)


def test_result_is_immutable(
    player,
    audio_path,
    mock_backend,
):

    result = player.play(audio_path)

    with pytest.raises(FrozenInstanceError):
        result.audio_duration = 10.0


def test_string_input_path(
    player,
    audio_path,
    mock_backend,
):

    result = player.play(str(audio_path))

    assert result.file_path == audio_path.resolve()


def test_ffprobe_command(
    player,
    audio_path,
    mock_backend,
):

    player.play(audio_path)

    call = mock_backend.call_args_list[0]

    assert call.args[0] == [
        "ffprobe",
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries",
        "stream=codec_name:format=duration",
        "-of", "json",
        str(audio_path.resolve()),
    ]

    assert call.kwargs["check"] is True
    assert call.kwargs["capture_output"] is True
    assert call.kwargs["text"] is True
    assert call.kwargs["timeout"] == 5.0
    assert not call.kwargs.get("shell", False)


def test_mpg123_command(
    player,
    audio_path,
    mock_backend,
):

    player.play(audio_path)

    call = mock_backend.call_args_list[1]

    assert call.args[0] == [
        "mpg123",
        "-q",
        "-o", "alsa",
        "-a", "plughw:CARD=PCH,DEV=0",
        str(audio_path.resolve()),
    ]

    assert call.kwargs["check"] is True
    assert call.kwargs["capture_output"] is True
    assert call.kwargs["timeout"] == 60.0
    assert not call.kwargs.get("shell", False)


def test_custom_playback_command(
    audio_path,
    mock_backend,
):

    player = AudioPlayer(
        device="default:CARD=PCH",
        timeout=12.5,
    )

    player.play(audio_path)

    call = mock_backend.call_args_list[1]

    assert call.args[0] == [
        "mpg123",
        "-q",
        "-o", "alsa",
        "-a", "default:CARD=PCH",
        str(audio_path.resolve()),
    ]

    assert call.kwargs["timeout"] == 12.5


def test_repeated_playback(
    player,
    audio_path,
    mock_backend,
):

    for _ in range(3):

        result = player.play(audio_path)

        assert result.audio_duration == 2.5
        assert player.is_ready

    assert mock_backend.call_count == 6

    assert_lock_released(player)


# ============================================================
# Audio metadata validation
# ============================================================


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        [],
        None,
        {"streams": []},
        {"streams": None},
        {"streams": [None]},
        {"streams": [{}]},
        {
            "streams": [{"codec_name": "aac"}],
            "format": {"duration": "2.5"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": None,
        },
    ],
)
def test_invalid_audio_metadata(
    player,
    audio_path,
    mock_backend,
    metadata,
):

    mock_backend.side_effect = None

    mock_backend.return_value = (
        subprocess.CompletedProcess(
            args=["ffprobe"],
            returncode=0,
            stdout=json.dumps(metadata),
            stderr="",
        )
    )

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert player.is_ready
    assert audio_path.exists()

    # Playback must not start after validation failure.
    assert mock_backend.call_count == 1

    assert_lock_released(player)


@pytest.mark.parametrize(
    "duration",
    [
        "0",
        "-1",
        "nan",
        "inf",
        "-inf",
        "invalid",
        "",
        None,
        True,
        False,
        [],
        {},
    ],
)
def test_invalid_audio_duration(
    player,
    audio_path,
    mock_backend,
    duration,
):

    mock_backend.side_effect = None
    mock_backend.return_value = probe_result(
        duration=duration
    )

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert mock_backend.call_count == 1
    assert player.is_ready


def test_malformed_json(
    player,
    audio_path,
    mock_backend,
):

    mock_backend.side_effect = None

    mock_backend.return_value = (
        subprocess.CompletedProcess(
            args=["ffprobe"],
            returncode=0,
            stdout="Invalid JSON",
            stderr="",
        )
    )

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert mock_backend.call_count == 1
    assert player.is_ready


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError("ffprobe unavailable"),
        PermissionError("ffprobe denied"),
        subprocess.TimeoutExpired(
            cmd=["ffprobe"],
            timeout=5.0,
        ),
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["ffprobe"],
        ),
    ],
)
def test_audio_inspection_failure(
    player,
    audio_path,
    mock_backend,
    failure,
):

    original_content = audio_path.read_bytes()

    mock_backend.side_effect = failure

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert captured.value.stage == "playback"
    assert audio_path.read_bytes() == original_content
    assert player.is_ready

    assert_lock_released(player)


# ============================================================
# Playback failures and timeout
# ============================================================


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError("mpg123 unavailable"),
        PermissionError("mpg123 denied"),
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["mpg123"],
            stderr=b"Audio device unavailable",
        ),
    ],
)
def test_playback_failure(
    player,
    audio_path,
    mock_backend,
    failure,
):

    original_content = audio_path.read_bytes()

    mock_backend.side_effect = [
        probe_result(),
        failure,
    ]

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "PLAYBACK_FAILED"
    assert captured.value.stage == "playback"
    assert audio_path.read_bytes() == original_content
    assert player.is_ready

    assert_lock_released(player)


def test_playback_timeout(
    player,
    audio_path,
    mock_backend,
):

    original_content = audio_path.read_bytes()

    mock_backend.side_effect = [
        probe_result(),
        subprocess.TimeoutExpired(
            cmd=["mpg123"],
            timeout=60.0,
        ),
    ]

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "PLAYBACK_TIMEOUT"
    assert captured.value.stage == "playback"
    assert audio_path.read_bytes() == original_content
    assert player.is_ready

    assert_lock_released(player)


def test_playback_error_does_not_expose_stderr(
    player,
    audio_path,
    mock_backend,
):

    sensitive_content = "PRIVATE_AUDIO_DIAGNOSTIC"

    mock_backend.side_effect = [
        probe_result(),
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["mpg123"],
            stderr=sensitive_content.encode(),
        ),
    ]

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert sensitive_content not in str(captured.value)
    assert captured.value.__suppress_context__


# ============================================================
# Concurrency protection
# ============================================================


def test_busy_playback(
    player,
    audio_path,
    mock_backend,
):

    assert player._playback_lock.acquire(
        blocking=False
    )

    try:

        with pytest.raises(SpeakingError) as captured:
            player.play(audio_path)

        assert captured.value.code == "BUSY"
        assert captured.value.stage == "playback"
        assert player.is_ready

        mock_backend.assert_not_called()

    finally:
        player._playback_lock.release()

    assert_lock_released(player)


def test_lock_release_after_success(
    player,
    audio_path,
    mock_backend,
):

    player.play(audio_path)

    assert_lock_released(player)


def test_lock_release_after_invalid_input(
    player,
    tmp_path,
    mock_backend,
):

    with pytest.raises(SpeakingError):
        player.play(tmp_path / "missing.mp3")

    assert_lock_released(player)


# ============================================================
# Recovery and resource safety
# ============================================================


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["mpg123"],
        ),
        subprocess.TimeoutExpired(
            cmd=["mpg123"],
            timeout=60.0,
        ),
        FileNotFoundError("mpg123 unavailable"),
    ],
)
def test_recovery_after_playback_failure(
    player,
    audio_path,
    mock_backend,
    failure,
):

    mock_backend.side_effect = [
        probe_result(),
        failure,
        probe_result(),
        playback_result(),
    ]

    with pytest.raises(SpeakingError):
        player.play(audio_path)

    assert player.is_ready

    result = player.play(audio_path)

    assert isinstance(result, PlaybackResult)
    assert result.audio_duration == 2.5
    assert player.is_ready
    assert mock_backend.call_count == 4

    assert_lock_released(player)


def test_recovery_after_inspection_failure(
    player,
    audio_path,
    mock_backend,
):

    mock_backend.side_effect = [
        subprocess.CalledProcessError(
            returncode=1,
            cmd=["ffprobe"],
        ),
        probe_result(),
        playback_result(),
    ]

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert player.is_ready

    result = player.play(audio_path)

    assert result.audio_duration == 2.5
    assert player.is_ready

    assert_lock_released(player)


def test_unexpected_failure_is_fail_closed(
    player,
    audio_path,
    mock_backend,
):

    original_content = audio_path.read_bytes()

    mock_backend.side_effect = [
        probe_result(),
        RuntimeError("Unexpected execution failure"),
    ]

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "RESOURCE_NOT_SAFE"
    assert captured.value.stage == "playback_cleanup"
    assert not player.is_ready

    assert audio_path.read_bytes() == original_content

    assert_lock_released(player)

    mock_backend.reset_mock()

    with pytest.raises(SpeakingError) as captured:
        player.play(audio_path)

    assert captured.value.code == "RESOURCE_NOT_SAFE"

    mock_backend.assert_not_called()

    assert_lock_released(player)


def test_keyboard_interrupt_preserves_resource_state(
    player,
    audio_path,
    mock_backend,
):

    original_content = audio_path.read_bytes()

    mock_backend.side_effect = [
        probe_result(),
        KeyboardInterrupt(),
    ]

    with pytest.raises(KeyboardInterrupt):
        player.play(audio_path)

    assert not player.is_ready
    assert audio_path.read_bytes() == original_content

    assert_lock_released(player)


def test_unrelated_file_preservation(
    player,
    audio_path,
    tmp_path,
    mock_backend,
):

    protected_path = tmp_path / "protected.mp3"
    protected_path.write_bytes(b"Protected content")

    original_content = audio_path.read_bytes()

    player.play(audio_path)

    assert audio_path.read_bytes() == original_content
    assert protected_path.read_bytes() == b"Protected content"

    assert set(tmp_path.iterdir()) == {
        audio_path,
        protected_path,
    }
