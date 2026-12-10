"""Whisper-based speech recognition."""

import math
from pathlib import Path
from threading import Lock
from time import perf_counter
from dataclasses import dataclass

import torch
import whisper


from hearing.errors import HearingError
from hearing.audio_utils import validate_wav

@dataclass(frozen=True)
class TranscriptionResult:
    """Store recognized text and transcription metrics."""

    text: str
    audio_duration: float
    inference_duration: float
    real_time_factor: float

    @property
    def has_text(self) -> bool:
        """Return whether transcription contains text."""
        return bool(self.text)


class SpeechRecognizer:
    """Manage the Whisper model and speech recognition configuration."""


    NO_SPEECH_PROBABILITY_THRESHOLD = 0.6
    MIN_AVG_LOGPROB = -1.0

    def __init__(
        self,
        model_name: str = "small.en",
        device: str = "cpu",
        cpu_threads: int = 2,
        model_cache_directory: Path = Path(
            "~/.cache/whisper"
        ),
        stt_language: str = "en",
        fp16: bool = False,
        temperature: float = 0.0,
        sample_rate: int = 16000,
        channels: int = 1,
    ):
        self.model_name = model_name
        self.device = device
        self.cpu_threads = cpu_threads
        self.stt_language = stt_language
        self.fp16 = fp16
        self.temperature = temperature
        self.sample_rate = sample_rate
        self.channels = channels

        self._validate_configuration()

        try:
            self.model_cache_directory = (
                Path(model_cache_directory)
                .expanduser()
                .resolve()
            )
        except (TypeError, ValueError, OSError, RuntimeError) as exc:
            raise HearingError(
                code="INVALID_CONFIG",
                message="Invalid model cache directory",
                stage="stt_initialization",
            ) from exc

        self._model = None
        self._model_lock = Lock()
        self._inference_lock = Lock()
        self._model_load_duration = None

    def _validate_configuration(self) -> None:
        """Validate the supported STT configuration."""

        validations = [
            (
                self.model_name == "small.en",
                "Only the small.en model is supported",
            ),
            (
                self.device == "cpu",
                "Only CPU inference is supported",
            ),
            (
                type(self.cpu_threads) is int
                and self.cpu_threads > 0,
                "cpu_threads must be a positive integer",
            ),
            (
                self.stt_language == "en",
                "Only English transcription is supported",
            ),
            (
                self.fp16 is False,
                "fp16 must be disabled for CPU inference",
            ),
            (
                type(self.temperature) in (int, float)
                and math.isfinite(self.temperature)
                and 0.0 <= self.temperature <= 1.0,
                "temperature must be between 0.0 and 1.0",
            ),
            (
                type(self.sample_rate) is int
                and self.sample_rate == 16000,
                "sample_rate must be 16000",
            ),
            (
                type(self.channels) is int
                and self.channels == 1,
                "Only mono audio is supported",
            ),
        ]

        for valid, message in validations:
            if not valid:
                raise HearingError(
                    code="INVALID_PARAMETER",
                    message=message,
                    stage="stt_initialization",
                )

    @property
    def is_ready(self) -> bool:
        """Return whether the Whisper model is loaded."""
        return self._model is not None

    @property
    def model_load_duration(self):
        """Return the successful model loading time."""
        return self._model_load_duration

    def load_model(self) -> None:
        """Load the cached Whisper model once."""

        with self._model_lock:

            if self._model is not None:
                return

            model_path = (
                self.model_cache_directory
                / f"{self.model_name}.pt"
            )

            if not model_path.is_file():
                raise HearingError(
                    code="INVALID_CONFIG",
                    message=f"Cached model not found: {model_path}",
                    stage="model_loading",
                )

            started_at = perf_counter()

            try:
                # Configure CPU inference resources.
                torch.set_num_threads(self.cpu_threads)

                # Load the local checkpoint without downloading.
                model = whisper.load_model(
                    str(model_path),
                    device=self.device,
                )

                model.eval()

            except Exception as exc:
                raise HearingError(
                    code="MODEL_LOAD_FAILED",
                    message=f"Unable to load Whisper model: {exc}",
                    stage="model_loading",
                ) from exc

            self._model_load_duration = (
                perf_counter() - started_at
            )

            self._model = model


    def transcribe(
        self,
        file_path: Path,
    ) -> TranscriptionResult:
        """Transcribe a validated WAV file using Whisper."""

        if not self.is_ready:
            raise HearingError(
                code="MODEL_NOT_READY",
                message="Whisper model has not been loaded",
                stage="transcription",
            )

        if not self._inference_lock.acquire(blocking=False):
            raise HearingError(
                code="BUSY",
                message="Transcription is already in progress",
                stage="transcription",
            )

        try:
            # Validate audio before running inference.
            wav_info = validate_wav(
                file_path,
                expected_sample_rate=self.sample_rate,
                expected_channels=self.channels,
            )

            started_at = perf_counter()

            try:
                # Reuse the loaded model for CPU inference.
                with torch.inference_mode():
                    result = self._model.transcribe(
                        str(wav_info.file_path),
                        language=self.stt_language,
                        task="transcribe",
                        fp16=self.fp16,
                        temperature=self.temperature,
                        beam_size=None,
                        sample_len=64,
                        condition_on_previous_text=False,
                        initial_prompt=(
                            "Voice interaction with a mobile robot. "
                            "Commands include stop, move forward, move backward, "
                            "turn left, and turn right. "
                            "Obstacles include rocks, walls, people, and objects "
                            "ahead of the robot. "
                            "General questions may include artificial intelligence "
                            "and machine learning."
                        ),
                        verbose=None,
                    )

            except Exception as exc:
                raise HearingError(
                    code="TRANSCRIPTION_FAILED",
                    message=f"Whisper inference failed: {exc}",
                    stage="transcription",
                ) from exc

            inference_duration = (
                perf_counter() - started_at
            )

            text = self._extract_text(result)
            text = self._filter_no_speech(result, text)

            return TranscriptionResult(
                text=text,
                audio_duration=wav_info.duration,
                inference_duration=inference_duration,
                real_time_factor=(
                    inference_duration / wav_info.duration
                ),
            )

        finally:
            self._inference_lock.release()

    @staticmethod
    def _extract_text(result) -> str:
        """Validate and normalize the Whisper text result."""

        if not isinstance(result, dict):
            raise HearingError(
                code="INVALID_TRANSCRIPTION",
                message="Whisper result must be a dictionary",
                stage="transcription",
            )

        text = result.get("text")

        if not isinstance(text, str):
            raise HearingError(
                code="INVALID_TRANSCRIPTION",
                message="Whisper result contains invalid text",
                stage="transcription",
            )

        return text.strip()


    @staticmethod
    def _filter_no_speech(result: dict, text: str) -> str:
        """Reject uncertain or unverifiable transcriptions."""

        if not text:
            return ""

        segments = result.get("segments")

        if not isinstance(segments, list) or not segments:
            return ""

        for segment in segments:

            if not isinstance(segment, dict):
                return ""

            probability = segment.get("no_speech_prob")
            avg_logprob = segment.get("avg_logprob")

            # Reject missing or invalid speech probability.
            if type(probability) not in (int, float):
                return ""

            if not math.isfinite(probability):
                return ""

            if not 0.0 <= probability <= 1.0:
                return ""

            # Reject missing or invalid confidence metadata.
            if type(avg_logprob) not in (int, float):
                return ""

            if not math.isfinite(avg_logprob):
                return ""

            # Reject probable silence or background noise.
            if (
                probability
                >= SpeechRecognizer.NO_SPEECH_PROBABILITY_THRESHOLD
            ):
                return ""

            # Reject low-confidence transcription.
            if avg_logprob < SpeechRecognizer.MIN_AVG_LOGPROB:
                return ""

        return text
