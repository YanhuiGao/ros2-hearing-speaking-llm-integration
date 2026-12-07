
"""Unit tests for the speech synthesis component."""

import json
import stat
import subprocess

from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import pytest

from speaking.errors import SpeakingError
from speaking.speech_synthesizer import (
    SpeechSynthesizer,
    SynthesisResult,
)


MODULE = "speaking.speech_synthesizer"

MOCK_AUDIO = b"mock MP3 audio"

VALID_METADATA = {
    "streams": [{"codec_name": "mp3"}],
    "format": {"duration": "2.5"},
}


@pytest.fixture
def synthesizer():
    """Create a synthesizer with default configuration."""

    return SpeechSynthesizer()


@pytest.fixture
def output_path(tmp_path):
    """Provide an isolated output destination."""

    return tmp_path / "speech.mp3"


@pytest.fixture
def mock_backend():
    """Mock network synthesis and audio metadata validation."""

    with patch(f"{MODULE}.gTTS") as tts:
        with patch(f"{MODULE}.subprocess.run") as probe:

            tts.return_value.write_to_fp.side_effect = (
                lambda file: file.write(MOCK_AUDIO)
            )

            probe.return_value = subprocess.CompletedProcess(
                args=["ffprobe"],
                returncode=0,
                stdout=json.dumps(VALID_METADATA),
                stderr="",
            )

            yield tts, probe


# Exception and configuration tests.


def test_speaking_error():
    error = SpeakingError(
        "TTS_FAILED",
        "Speech synthesis failed.",
        "synthesis",
    )

    assert error.code == "TTS_FAILED"
    assert error.message == "Speech synthesis failed."
    assert error.stage == "synthesis"
    assert str(error) == "TTS_FAILED: Speech synthesis failed."


def test_default_configuration(synthesizer):
    assert synthesizer.language == "en"
    assert synthesizer.domain == "com"
    assert synthesizer.slow is False
    assert synthesizer.timeout == 30.0
    assert synthesizer.max_text_length == 1000
    assert synthesizer.is_ready


def test_custom_configuration():
    instance = SpeechSynthesizer(
        language="fr",
        domain="co.uk",
        slow=True,
        timeout=10.0,
        max_text_length=500,
    )

    assert instance.language == "fr"
    assert instance.domain == "co.uk"
    assert instance.slow is True
    assert instance.timeout == 10.0
    assert instance.max_text_length == 500
    assert instance.is_ready


@pytest.mark.parametrize(
    "parameters",
    [
        {"language": None},
        {"language": ""},
        {"language": "invalid_language"},
        {"domain": None},
        {"domain": ""},
        {"domain": "https://example.com"},
        {"domain": "com/path"},
        {"slow": 1},
        {"slow": "false"},
        {"timeout": 0},
        {"timeout": -1},
        {"timeout": True},
        {"timeout": "30"},
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"max_text_length": 0},
        {"max_text_length": -1},
        {"max_text_length": True},
        {"max_text_length": 100.5},
    ],
)
def test_invalid_configuration(parameters):
    with pytest.raises(SpeakingError) as captured:
        SpeechSynthesizer(**parameters)

    assert captured.value.code == "INVALID_PARAMETER"
    assert captured.value.stage == "tts_initialization"


# Input validation tests.


@pytest.mark.parametrize(
    "text,expected_code",
    [
        (None, "INVALID_PARAMETER"),
        (123, "INVALID_PARAMETER"),
        (b"Hello", "INVALID_PARAMETER"),
        ("", "EMPTY_TEXT"),
        ("   ", "EMPTY_TEXT"),
        ("\n\t", "EMPTY_TEXT"),
        ("a" * 1001, "TEXT_TOO_LONG"),
    ],
)
def test_invalid_text(
    synthesizer,
    output_path,
    mock_backend,
    text,
    expected_code,
):
    tts, probe = mock_backend

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize(text, output_path)

    assert captured.value.code == expected_code
    assert not output_path.exists()
    assert synthesizer.is_ready

    tts.assert_not_called()
    probe.assert_not_called()


@pytest.mark.parametrize(
    "filename",
    [
        "speech.wav",
        "speech",
        "missing/speech.mp3",
    ],
)
def test_invalid_output_path(
    synthesizer,
    tmp_path,
    mock_backend,
    filename,
):
    tts, probe = mock_backend

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", tmp_path / filename)

    assert captured.value.code == "INVALID_OUTPUT_PATH"
    assert synthesizer.is_ready

    tts.assert_not_called()
    probe.assert_not_called()


def test_invalid_path_type(synthesizer, mock_backend):
    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", None)

    assert captured.value.code == "INVALID_OUTPUT_PATH"


def test_existing_file_protection(
    synthesizer,
    output_path,
    mock_backend,
):
    original = b"existing audio"
    output_path.write_bytes(original)

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "OUTPUT_EXISTS"
    assert output_path.read_bytes() == original
    assert synthesizer.is_ready

    mock_backend[0].assert_not_called()


def test_existing_directory_protection(
    synthesizer,
    output_path,
    mock_backend,
):
    output_path.mkdir()

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "OUTPUT_EXISTS"
    assert output_path.is_dir()


@pytest.mark.parametrize("target_exists", [True, False])
def test_symlink_protection(
    synthesizer,
    tmp_path,
    output_path,
    mock_backend,
    target_exists,
):
    target = tmp_path / "target.mp3"

    if target_exists:
        target.write_bytes(b"protected audio")

    output_path.symlink_to(target)

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "OUTPUT_EXISTS"
    assert output_path.is_symlink()

    if target_exists:
        assert target.read_bytes() == b"protected audio"
    else:
        assert not target.exists()

    mock_backend[0].assert_not_called()


# Successful synthesis tests.


def test_successful_synthesis(
    synthesizer,
    output_path,
    mock_backend,
):
    tts, probe = mock_backend

    result = synthesizer.synthesize(
        "Hello robot.",
        output_path,
    )

    assert isinstance(result, SynthesisResult)
    assert result.file_path == output_path.resolve()
    assert result.text_length == len("Hello robot.")
    assert result.synthesis_duration >= 0
    assert result.file_size == len(MOCK_AUDIO)
    assert output_path.read_bytes() == MOCK_AUDIO
    assert synthesizer.is_ready

    tts.assert_called_once_with(
        text="Hello robot.",
        lang="en",
        tld="com",
        slow=False,
        timeout=30.0,
    )

    tts.return_value.write_to_fp.assert_called_once()
    probe.assert_called_once()


def test_text_normalization(
    synthesizer,
    output_path,
    mock_backend,
):
    result = synthesizer.synthesize(
        "  Hello robot. \n",
        output_path,
    )

    assert result.text_length == len("Hello robot.")
    assert mock_backend[0].call_args.kwargs["text"] == (
        "Hello robot."
    )


def test_maximum_text_length(
    synthesizer,
    output_path,
    mock_backend,
):
    result = synthesizer.synthesize(
        "a" * 1000,
        output_path,
    )

    assert result.text_length == 1000


def test_result_is_immutable(
    synthesizer,
    output_path,
    mock_backend,
):
    result = synthesizer.synthesize("Hello", output_path)

    with pytest.raises(FrozenInstanceError):
        result.text_length = 0


def test_private_file_permissions(
    synthesizer,
    output_path,
    mock_backend,
):
    synthesizer.synthesize("Hello", output_path)

    permissions = stat.S_IMODE(output_path.stat().st_mode)

    assert permissions == 0o600


def test_ffprobe_invocation(
    synthesizer,
    output_path,
    mock_backend,
):
    synthesizer.synthesize("Hello", output_path)

    probe = mock_backend[1]
    arguments = probe.call_args.args[0]
    options = probe.call_args.kwargs

    assert arguments[0] == "ffprobe"
    assert arguments[-1] == str(output_path.resolve())
    assert options["check"] is True
    assert options["capture_output"] is True
    assert options["text"] is True
    assert options["timeout"] == 5.0


def test_repeated_synthesis(
    synthesizer,
    tmp_path,
    mock_backend,
):
    first = tmp_path / "first.mp3"
    second = tmp_path / "second.mp3"

    synthesizer.synthesize("First message.", first)
    synthesizer.synthesize("Second message.", second)

    assert first.read_bytes() == MOCK_AUDIO
    assert second.read_bytes() == MOCK_AUDIO
    assert mock_backend[0].call_count == 2
    assert synthesizer.is_ready


# Audio validation tests.


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"streams": []},
        {
            "streams": [{"codec_name": "aac"}],
            "format": {"duration": "2.5"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {"duration": "0"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {"duration": "-1"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {"duration": "nan"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {"duration": "inf"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {"duration": "invalid"},
        },
        {
            "streams": [{"codec_name": "mp3"}],
            "format": {},
        },
    ],
)
def test_invalid_audio_metadata(
    synthesizer,
    output_path,
    mock_backend,
    metadata,
):
    mock_backend[1].return_value.stdout = json.dumps(metadata)

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert not output_path.exists()
    assert synthesizer.is_ready


def test_invalid_probe_json(
    synthesizer,
    output_path,
    mock_backend,
):
    mock_backend[1].return_value.stdout = "invalid JSON"

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert not output_path.exists()


def test_empty_audio(
    synthesizer,
    output_path,
    mock_backend,
):
    mock_backend[0].return_value.write_to_fp.side_effect = (
        lambda file: None
    )

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert not output_path.exists()

    mock_backend[1].assert_not_called()


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError("ffprobe unavailable"),
        subprocess.TimeoutExpired("ffprobe", 5.0),
        subprocess.CalledProcessError(1, "ffprobe"),
    ],
)
def test_probe_failure(
    synthesizer,
    output_path,
    mock_backend,
    failure,
):
    mock_backend[1].side_effect = failure

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "INVALID_AUDIO"
    assert not output_path.exists()
    assert synthesizer.is_ready


# Error handling and resource safety tests.


def test_tts_constructor_failure(
    synthesizer,
    output_path,
    mock_backend,
):
    mock_backend[0].side_effect = RuntimeError(
        "Simulated network failure"
    )

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "TTS_FAILED"
    assert not output_path.exists()
    assert synthesizer.is_ready


def test_partial_audio_cleanup(
    synthesizer,
    output_path,
    mock_backend,
):
    def fail_after_write(file):
        file.write(b"partial audio")
        raise RuntimeError("Simulated synthesis failure")

    mock_backend[0].return_value.write_to_fp.side_effect = (
        fail_after_write
    )

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "TTS_FAILED"
    assert not output_path.exists()
    assert synthesizer.is_ready


def test_sensitive_text_not_exposed(
    synthesizer,
    output_path,
    mock_backend,
):
    text = "Private test message"

    mock_backend[0].side_effect = RuntimeError(text)

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize(text, output_path)

    assert captured.value.code == "TTS_FAILED"
    assert text not in str(captured.value)
    assert captured.value.__suppress_context__


def test_recovery_after_tts_failure(
    synthesizer,
    output_path,
    mock_backend,
):
    tts, _ = mock_backend

    tts.side_effect = RuntimeError("Temporary failure")

    with pytest.raises(SpeakingError):
        synthesizer.synthesize("Hello", output_path)

    assert not output_path.exists()
    assert synthesizer.is_ready

    tts.side_effect = None

    result = synthesizer.synthesize("Hello", output_path)

    assert result.file_size == len(MOCK_AUDIO)
    assert synthesizer.is_ready


def test_recovery_after_audio_validation_failure(
    synthesizer,
    output_path,
    mock_backend,
):
    probe = mock_backend[1]
    probe.return_value.stdout = "{}"

    with pytest.raises(SpeakingError):
        synthesizer.synthesize("Hello", output_path)

    assert not output_path.exists()

    probe.return_value.stdout = json.dumps(VALID_METADATA)

    result = synthesizer.synthesize("Hello", output_path)

    assert result.file_size == len(MOCK_AUDIO)
    assert synthesizer.is_ready


def test_output_creation_failure(
    synthesizer,
    output_path,
    mock_backend,
):
    with patch(
        f"{MODULE}.os.open",
        side_effect=PermissionError("Access denied"),
    ):
        with pytest.raises(SpeakingError) as captured:
            synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "INVALID_OUTPUT_PATH"
    assert not output_path.exists()
    assert synthesizer.is_ready


def test_atomic_creation_collision(
    synthesizer,
    output_path,
    mock_backend,
):
    with patch(
        f"{MODULE}.os.open",
        side_effect=FileExistsError("Destination exists"),
    ):
        with pytest.raises(SpeakingError) as captured:
            synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "OUTPUT_EXISTS"
    assert synthesizer.is_ready


def test_unowned_file_preservation(
    synthesizer,
    tmp_path,
    output_path,
    mock_backend,
):
    unrelated = tmp_path / "unrelated.mp3"
    unrelated.write_bytes(b"protected audio")

    mock_backend[0].side_effect = RuntimeError(
        "Simulated failure"
    )

    with pytest.raises(SpeakingError):
        synthesizer.synthesize("Hello", output_path)

    assert unrelated.read_bytes() == b"protected audio"
    assert not output_path.exists()


def test_cleanup_failure_disables_component(
    synthesizer,
    tmp_path,
    output_path,
    mock_backend,
):
    mock_backend[0].side_effect = RuntimeError(
        "Simulated synthesis failure"
    )

    with patch.object(
        Path,
        "unlink",
        side_effect=PermissionError("Cleanup denied"),
    ):
        with pytest.raises(SpeakingError) as captured:
            synthesizer.synthesize("Hello", output_path)

    assert captured.value.code == "RESOURCE_NOT_SAFE"
    assert captured.value.stage == "synthesis_cleanup"
    assert not synthesizer.is_ready
    assert output_path.exists()

    next_path = tmp_path / "next.mp3"

    with pytest.raises(SpeakingError) as captured:
        synthesizer.synthesize("Hello again", next_path)

    assert captured.value.code == "RESOURCE_NOT_SAFE"
    assert not next_path.exists()

    # Remove the test-owned file after restoring unlink.
    output_path.unlink()


# Concurrency and lock lifecycle tests.


def test_busy_rejection(
    synthesizer,
    output_path,
    mock_backend,
):
    assert synthesizer._synthesis_lock.acquire(
        blocking=False
    )

    try:
        with pytest.raises(SpeakingError) as captured:
            synthesizer.synthesize("Hello", output_path)

        assert captured.value.code == "BUSY"
        assert not output_path.exists()

        mock_backend[0].assert_not_called()

    finally:
        synthesizer._synthesis_lock.release()

    result = synthesizer.synthesize("Hello", output_path)

    assert result.file_size == len(MOCK_AUDIO)


def test_lock_released_after_invalid_input(
    synthesizer,
    output_path,
    mock_backend,
):
    with pytest.raises(SpeakingError):
        synthesizer.synthesize("", output_path)

    result = synthesizer.synthesize("Hello", output_path)

    assert result.file_size == len(MOCK_AUDIO)


def test_lock_released_after_success(
    synthesizer,
    output_path,
    mock_backend,
):
    synthesizer.synthesize("Hello", output_path)

    acquired = synthesizer._synthesis_lock.acquire(
        blocking=False
    )

    assert acquired

    synthesizer._synthesis_lock.release()


def test_lock_released_after_failure(
    synthesizer,
    output_path,
    mock_backend,
):
    mock_backend[0].side_effect = RuntimeError(
        "Simulated failure"
    )

    with pytest.raises(SpeakingError):
        synthesizer.synthesize("Hello", output_path)

    acquired = synthesizer._synthesis_lock.acquire(
        blocking=False
    )

    assert acquired

    synthesizer._synthesis_lock.release()
