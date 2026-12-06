"""Unit tests for Whisper-based speech recognition."""

import wave

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock, patch

import pytest

from hearing.errors import HearingError
from hearing.speech_recognizer import (
    SpeechRecognizer,
    TranscriptionResult,
)


MODULE = "hearing.speech_recognizer"


# ============================================================
# Test Fixtures
# ============================================================


@pytest.fixture
def cached_recognizer(tmp_path):
    """Create a recognizer with a temporary model checkpoint."""
    checkpoint = tmp_path / "base.en.pt"
    checkpoint.touch()

    return SpeechRecognizer(
        model_cache_directory=tmp_path
    )


@pytest.fixture
def valid_wav(tmp_path):
    """Create a valid one-second PCM16 mono WAV file."""
    path = tmp_path / "valid_audio.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 16000)

    return path


@pytest.fixture
def ready_recognizer(cached_recognizer):
    """Create a recognizer with a loaded mock model."""
    model = Mock()

    model.transcribe.return_value = {
        "text": "Hello robot."
    }

    with (
        patch(f"{MODULE}.torch.set_num_threads"),
        patch(
            f"{MODULE}.whisper.load_model",
            return_value=model,
        ),
    ):
        cached_recognizer.load_model()

    return cached_recognizer


# ============================================================
# Section 1: Configuration and Initialization
# ============================================================


def test_default_initialization():
    """Verify the default recognizer configuration."""
    recognizer = SpeechRecognizer()

    assert recognizer.model_name == "base.en"
    assert recognizer.device == "cpu"
    assert recognizer.cpu_threads == 2
    assert recognizer.stt_language == "en"
    assert recognizer.fp16 is False
    assert recognizer.temperature == 0.0
    assert recognizer.sample_rate == 16000
    assert recognizer.channels == 1

    assert not recognizer.is_ready
    assert recognizer._model is None
    assert recognizer.model_load_duration is None


@pytest.mark.parametrize(
    "parameters",
    [
        {"model_name": "large"},
        {"device": "cuda"},
        {"cpu_threads": 0},
        {"cpu_threads": -1},
        {"cpu_threads": 2.5},
        {"cpu_threads": True},
        {"stt_language": "fr"},
        {"fp16": True},
        {"temperature": -0.1},
        {"temperature": 1.1},
        {"temperature": float("nan")},
        {"temperature": float("inf")},
        {"temperature": True},
        {"sample_rate": 44100},
        {"sample_rate": 16000.0},
        {"channels": 2},
        {"channels": True},
    ],
)
def test_invalid_configuration(parameters):
    """Reject unsupported recognizer configurations."""
    with pytest.raises(HearingError) as exc:
        SpeechRecognizer(**parameters)

    assert exc.value.code == "INVALID_PARAMETER"
    assert exc.value.stage == "stt_initialization"


def test_invalid_cache_path():
    """Reject an invalid model cache directory."""
    with pytest.raises(HearingError) as exc:
        SpeechRecognizer(
            model_cache_directory=None
        )

    assert exc.value.code == "INVALID_CONFIG"
    assert exc.value.stage == "stt_initialization"


# ============================================================
# Section 2: Model Loading and Lifecycle Management
# ============================================================


def test_missing_checkpoint(tmp_path):
    """Reject a missing checkpoint without downloading."""
    recognizer = SpeechRecognizer(
        model_cache_directory=tmp_path
    )

    with patch(
        f"{MODULE}.whisper.load_model"
    ) as loader:

        with pytest.raises(HearingError) as exc:
            recognizer.load_model()

        loader.assert_not_called()

    assert exc.value.code == "INVALID_CONFIG"
    assert exc.value.stage == "model_loading"

    assert not recognizer.is_ready
    assert recognizer._model is None
    assert recognizer.model_load_duration is None


def test_successful_model_loading(cached_recognizer):
    """Load the local model and enable evaluation mode."""
    model = Mock()

    with (
        patch(
            f"{MODULE}.torch.set_num_threads"
        ) as set_threads,
        patch(
            f"{MODULE}.whisper.load_model",
            return_value=model,
        ) as loader,
    ):
        cached_recognizer.load_model()

    checkpoint = (
        cached_recognizer.model_cache_directory
        / "base.en.pt"
    )

    set_threads.assert_called_once_with(2)

    loader.assert_called_once_with(
        str(checkpoint),
        device="cpu",
    )

    model.eval.assert_called_once()

    assert cached_recognizer.is_ready
    assert cached_recognizer._model is model
    assert cached_recognizer.model_load_duration >= 0


def test_repeated_model_loading(cached_recognizer):
    """Reuse the existing model across repeated load requests."""
    model = Mock()

    with (
        patch(
            f"{MODULE}.torch.set_num_threads"
        ) as set_threads,
        patch(
            f"{MODULE}.whisper.load_model",
            return_value=model,
        ) as loader,
    ):
        cached_recognizer.load_model()

        original_model = cached_recognizer._model
        original_duration = (
            cached_recognizer.model_load_duration
        )

        cached_recognizer.load_model()
        cached_recognizer.load_model()

    loader.assert_called_once()
    set_threads.assert_called_once()
    model.eval.assert_called_once()

    assert cached_recognizer.is_ready
    assert cached_recognizer._model is original_model

    assert (
        cached_recognizer.model_load_duration
        == original_duration
    )


def test_model_loading_failure(cached_recognizer):
    """Convert model loading failures into HearingError."""
    with (
        patch(f"{MODULE}.torch.set_num_threads"),
        patch(
            f"{MODULE}.whisper.load_model",
            side_effect=RuntimeError(
                "Invalid model checkpoint"
            ),
        ),
    ):
        with pytest.raises(HearingError) as exc:
            cached_recognizer.load_model()

    assert exc.value.code == "MODEL_LOAD_FAILED"
    assert exc.value.stage == "model_loading"

    assert not cached_recognizer.is_ready
    assert cached_recognizer._model is None
    assert cached_recognizer.model_load_duration is None


def test_evaluation_mode_failure(cached_recognizer):
    """Reject a model that cannot enter evaluation mode."""
    model = Mock()

    model.eval.side_effect = RuntimeError(
        "Evaluation mode failure"
    )

    with (
        patch(f"{MODULE}.torch.set_num_threads"),
        patch(
            f"{MODULE}.whisper.load_model",
            return_value=model,
        ),
    ):
        with pytest.raises(HearingError) as exc:
            cached_recognizer.load_model()

    assert exc.value.code == "MODEL_LOAD_FAILED"
    assert exc.value.stage == "model_loading"

    assert not cached_recognizer.is_ready
    assert cached_recognizer._model is None
    assert cached_recognizer.model_load_duration is None


def test_retry_after_loading_failure(cached_recognizer):
    """Allow model loading to recover after a failure."""
    model = Mock()

    with (
        patch(f"{MODULE}.torch.set_num_threads"),
        patch(
            f"{MODULE}.whisper.load_model",
            side_effect=[
                RuntimeError("Temporary loading failure"),
                model,
            ],
        ) as loader,
    ):
        with pytest.raises(HearingError) as exc:
            cached_recognizer.load_model()

        assert exc.value.code == "MODEL_LOAD_FAILED"
        assert not cached_recognizer.is_ready

        cached_recognizer.load_model()

    assert loader.call_count == 2
    assert cached_recognizer.is_ready
    assert cached_recognizer._model is model
    assert cached_recognizer.model_load_duration >= 0


def test_concurrent_model_loading(cached_recognizer):
    """Prevent duplicate model loading across threads."""
    model = Mock()

    with (
        patch(
            f"{MODULE}.torch.set_num_threads"
        ) as set_threads,
        patch(
            f"{MODULE}.whisper.load_model",
            return_value=model,
        ) as loader,
    ):
        with ThreadPoolExecutor(
            max_workers=5
        ) as executor:

            futures = [
                executor.submit(
                    cached_recognizer.load_model
                )
                for _ in range(10)
            ]

            for future in futures:
                future.result(timeout=5)

    loader.assert_called_once()
    set_threads.assert_called_once()
    model.eval.assert_called_once()

    assert cached_recognizer.is_ready
    assert cached_recognizer._model is model


# ============================================================
# Section 3: Successful Transcription
# ============================================================


def test_successful_transcription(
    ready_recognizer,
    valid_wav,
):
    """Return a valid result with the configured options."""
    result = ready_recognizer.transcribe(valid_wav)

    assert isinstance(result, TranscriptionResult)
    assert result.text == "Hello robot."
    assert result.has_text is True
    assert result.audio_duration == pytest.approx(1.0)

    ready_recognizer._model.transcribe.assert_called_once_with(
        str(valid_wav.resolve()),
        language="en",
        task="transcribe",
        fp16=False,
        temperature=0.0,
        condition_on_previous_text=False,
        verbose=None,
    )

    assert not ready_recognizer._inference_lock.locked()


@pytest.mark.parametrize(
    "raw_text, expected_text",
    [
        ("  Hello robot.  ", "Hello robot."),
        ("\nHello robot.\t", "Hello robot."),
        ("Hello robot.", "Hello robot."),
        ("", ""),
        ("   ", ""),
        ("\n\t", ""),
    ],
)
def test_text_normalization(
    ready_recognizer,
    valid_wav,
    raw_text,
    expected_text,
):
    """Normalize text and accept empty transcription."""
    ready_recognizer._model.transcribe.return_value = {
        "text": raw_text
    }

    result = ready_recognizer.transcribe(valid_wav)

    assert result.text == expected_text
    assert result.has_text is bool(expected_text)
    assert not ready_recognizer._inference_lock.locked()


def test_inference_metrics(
    ready_recognizer,
    valid_wav,
):
    """Calculate inference duration and real-time factor."""
    with patch(
        f"{MODULE}.perf_counter",
        side_effect=[10.0, 10.25],
    ):
        result = ready_recognizer.transcribe(valid_wav)

    assert result.audio_duration == pytest.approx(1.0)
    assert result.inference_duration == pytest.approx(0.25)
    assert result.real_time_factor == pytest.approx(0.25)


def test_audio_file_preservation(
    ready_recognizer,
    valid_wav,
):
    """Preserve the original recording after transcription."""
    original_content = valid_wav.read_bytes()

    ready_recognizer.transcribe(valid_wav)

    assert valid_wav.is_file()
    assert valid_wav.read_bytes() == original_content


# ============================================================
# Section 4: Transcription Error Handling
# ============================================================


@pytest.mark.parametrize(
    "invalid_result",
    [
        None,
        [],
        "Hello robot.",
        {},
        {"text": None},
        {"text": 123},
        {"text": ["Hello robot."]},
    ],
)
def test_invalid_transcription_result(
    ready_recognizer,
    valid_wav,
    invalid_result,
):
    """Reject malformed Whisper results."""
    ready_recognizer._model.transcribe.return_value = (
        invalid_result
    )

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(valid_wav)

    assert exc.value.code == "INVALID_TRANSCRIPTION"
    assert exc.value.stage == "transcription"

    assert ready_recognizer.is_ready
    assert not ready_recognizer._inference_lock.locked()


def test_model_not_ready(valid_wav):
    """Reject transcription before model initialization."""
    recognizer = SpeechRecognizer()

    with pytest.raises(HearingError) as exc:
        recognizer.transcribe(valid_wav)

    assert exc.value.code == "MODEL_NOT_READY"
    assert exc.value.stage == "transcription"

    assert not recognizer._inference_lock.locked()


def test_missing_audio_file(
    ready_recognizer,
    tmp_path,
):
    """Reject a missing WAV without running inference."""
    path = tmp_path / "missing.wav"

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(path)

    assert exc.value.code == "FILE_NOT_FOUND"

    ready_recognizer._model.transcribe.assert_not_called()

    assert not ready_recognizer._inference_lock.locked()


def test_invalid_wav_file(
    ready_recognizer,
    tmp_path,
):
    """Reject malformed WAV content."""
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"invalid WAV content")

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(path)

    assert exc.value.code == "INVALID_WAV"

    ready_recognizer._model.transcribe.assert_not_called()

    assert not ready_recognizer._inference_lock.locked()


@pytest.mark.parametrize(
    "sample_rate, channels, sample_width",
    [
        (44100, 1, 2),
        (16000, 2, 2),
        (16000, 1, 1),
    ],
)
def test_unsupported_audio_configuration(
    ready_recognizer,
    tmp_path,
    sample_rate,
    channels,
    sample_width,
):
    """Reject unsupported WAV audio configurations."""
    path = tmp_path / "unsupported.wav"

    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(sample_width)
        audio.setframerate(sample_rate)

        audio.writeframes(
            b"\x00" * sample_rate * channels * sample_width
        )

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(path)

    assert exc.value.code == "INVALID_WAV"

    ready_recognizer._model.transcribe.assert_not_called()

    assert not ready_recognizer._inference_lock.locked()


def test_inference_failure(
    ready_recognizer,
    valid_wav,
):
    """Convert Whisper inference errors into HearingError."""
    ready_recognizer._model.transcribe.side_effect = (
        RuntimeError("Simulated inference failure")
    )

    original_content = valid_wav.read_bytes()

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(valid_wav)

    assert exc.value.code == "TRANSCRIPTION_FAILED"
    assert exc.value.stage == "transcription"

    assert ready_recognizer.is_ready
    assert not ready_recognizer._inference_lock.locked()
    assert valid_wav.read_bytes() == original_content


# ============================================================
# Section 5: Concurrency and Recovery
# ============================================================


def test_concurrent_transcription(
    ready_recognizer,
    valid_wav,
):
    """Reject a second request during active inference."""
    started = Event()
    release = Event()

    def blocking_inference(*args, **kwargs):
        started.set()

        if not release.wait(timeout=5):
            raise RuntimeError(
                "Test synchronization timeout"
            )

        return {"text": "Hello robot."}

    ready_recognizer._model.transcribe.side_effect = (
        blocking_inference
    )

    with ThreadPoolExecutor(
        max_workers=1
    ) as executor:

        future = executor.submit(
            ready_recognizer.transcribe,
            valid_wav,
        )

        try:
            assert started.wait(timeout=5)
            assert ready_recognizer._inference_lock.locked()

            with pytest.raises(HearingError) as exc:
                ready_recognizer.transcribe(valid_wav)

            assert exc.value.code == "BUSY"
            assert exc.value.stage == "transcription"

        finally:
            release.set()

        result = future.result(timeout=5)

    assert result.text == "Hello robot."

    ready_recognizer._model.transcribe.assert_called_once()

    assert not ready_recognizer._inference_lock.locked()


def test_recovery_after_inference_failure(
    ready_recognizer,
    valid_wav,
):
    """Allow a new transcription after inference failure."""
    original_model = ready_recognizer._model

    original_model.transcribe.side_effect = [
        RuntimeError("Temporary inference failure"),
        {"text": "Recovery successful."},
    ]

    with pytest.raises(HearingError) as exc:
        ready_recognizer.transcribe(valid_wav)

    assert exc.value.code == "TRANSCRIPTION_FAILED"
    assert not ready_recognizer._inference_lock.locked()

    result = ready_recognizer.transcribe(valid_wav)

    assert result.text == "Recovery successful."
    assert result.has_text
    assert ready_recognizer.is_ready
    assert ready_recognizer._model is original_model
    assert original_model.transcribe.call_count == 2
    assert not ready_recognizer._inference_lock.locked()


# No-speech confidence filtering tests.


@pytest.mark.parametrize(
    "probabilities, expected_text",
    [
        ([0.8321], ""),
        ([0.7695], ""),
        ([0.7], ""),
        ([0.6999], "Hello"),
        ([0.0661], "Hello"),
        ([0.6874], "Hello"),
        ([0.8, 0.9], ""),
        ([0.7, 0.7], ""),
        ([0.8, 0.1], "Hello"),
        ([0.1, 0.8], "Hello"),
        ([0.0], "Hello"),
        ([1.0], ""),
    ],
)
def test_no_speech_probability_filter(
    probabilities,
    expected_text,
):
    """Validate confidence thresholds and mixed segments."""
    result = {
        "text": "Hello",
        "segments": [
            {"no_speech_prob": probability}
            for probability in probabilities
        ],
    }

    assert SpeechRecognizer._filter_no_speech(
        result,
        "Hello",
    ) == expected_text


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"segments": None},
        {"segments": []},
        {"segments": "invalid"},
        {"segments": {}},
        {"segments": [None]},
        {"segments": [{}]},
        {"segments": [{"no_speech_prob": None}]},
        {"segments": [{"no_speech_prob": "0.9"}]},
        {"segments": [{"no_speech_prob": True}]},
        {"segments": [{"no_speech_prob": float("nan")}]},
        {"segments": [{"no_speech_prob": float("inf")}]},
        {"segments": [{"no_speech_prob": float("-inf")}]},
        {"segments": [{"no_speech_prob": -0.1}]},
        {"segments": [{"no_speech_prob": 1.1}]},
        {
            "segments": [
                {"no_speech_prob": 0.9},
                {},
            ],
        },
    ],
)
def test_no_speech_filter_invalid_metadata(metadata):
    """Preserve text when confidence metadata is invalid."""
    result = {"text": "Hello", **metadata}

    assert SpeechRecognizer._filter_no_speech(
        result,
        "Hello",
    ) == "Hello"


def test_no_speech_filter_empty_text():
    """Preserve an empty transcription."""
    result = {
        "text": "",
        "segments": [{"no_speech_prob": 0.1}],
    }

    assert SpeechRecognizer._filter_no_speech(
        result,
        "",
    ) == ""


@pytest.mark.parametrize(
    "probability, expected_text",
    [
        (0.8321, ""),
        (0.0661, "Hello"),
    ],
)
def test_transcribe_applies_no_speech_filter(
    ready_recognizer,
    valid_wav,
    probability,
    expected_text,
):
    """Verify confidence filtering through transcription."""
    recognizer = ready_recognizer

    recognizer._model.transcribe.return_value = {
        "text": "  Hello  ",
        "segments": [
            {"no_speech_prob": probability},
        ],
    }

    result = recognizer.transcribe(valid_wav)

    assert isinstance(result, TranscriptionResult)
    assert result.text == expected_text
    assert result.has_text == bool(expected_text)
    assert result.audio_duration == 1.0
    assert result.inference_duration > 0
    assert result.real_time_factor == (
        result.inference_duration / result.audio_duration
    )
    assert recognizer.is_ready
    assert not recognizer._inference_lock.locked()

    recognizer._model.transcribe.assert_called_once()
