
"""Text-to-speech synthesis using gTTS."""

import json
import math
import os
import re
import subprocess

from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import perf_counter

from gtts import gTTS
from gtts.lang import tts_langs

from speaking.errors import SpeakingError


@dataclass(frozen=True)
class SynthesisResult:
    """Result of a successful speech synthesis operation."""

    file_path: Path
    text_length: int
    synthesis_duration: float
    file_size: int


class SpeechSynthesizer:
    """Convert text into validated MP3 audio using gTTS."""

    AUDIO_VALIDATION_TIMEOUT = 5.0

    def __init__(
        self,
        language: str = "en",
        domain: str = "com",
        slow: bool = False,
        timeout: float = 30.0,
        max_text_length: int = 1000,
    ):
        self.language = language
        self.domain = domain
        self.slow = slow
        self.timeout = timeout
        self.max_text_length = max_text_length

        self._synthesis_lock = Lock()
        self._resource_safe = True

        self._validate_configuration()

    @property
    def is_ready(self) -> bool:
        """Report whether the component is safe to use."""

        return self._resource_safe

    def _validate_configuration(self) -> None:
        """Validate synthesis configuration."""

        valid_language = (
            isinstance(self.language, str)
            and self.language in tts_langs()
        )

        valid_domain = (
            isinstance(self.domain, str)
            and re.fullmatch(
                r"[a-z]{2,3}(?:\.[a-z]{2,3})?",
                self.domain,
            ) is not None
        )

        valid_timeout = (
            type(self.timeout) in (int, float)
            and math.isfinite(self.timeout)
            and self.timeout > 0
        )

        valid_text_length = (
            type(self.max_text_length) is int
            and self.max_text_length > 0
        )

        if not all((
            valid_language,
            valid_domain,
            type(self.slow) is bool,
            valid_timeout,
            valid_text_length,
        )):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Invalid speech synthesis configuration.",
                "tts_initialization",
            )

    def _validate_text(self, text: str) -> str:
        """Validate and normalize input text."""

        if not isinstance(text, str):
            raise SpeakingError(
                "INVALID_PARAMETER",
                "Text must be a string.",
                "synthesis",
            )

        text = text.strip()

        if not text:
            raise SpeakingError(
                "EMPTY_TEXT",
                "Text must not be empty.",
                "synthesis",
            )

        if len(text) > self.max_text_length:
            raise SpeakingError(
                "TEXT_TOO_LONG",
                "Text exceeds the configured length limit.",
                "synthesis",
            )

        return text

    @staticmethod
    def _validate_output_path(output_path: Path) -> Path:
        """Validate the destination without creating a file."""

        try:
            path = Path(output_path).expanduser()

            if path.suffix.lower() != ".mp3":
                raise ValueError("Expected an MP3 destination.")

            # Resolve the parent without following the final filename.
            path = path.parent.resolve(strict=True) / path.name

            if not path.parent.is_dir():
                raise ValueError("Parent must be a directory.")

        except (TypeError, ValueError, OSError, RuntimeError):
            raise SpeakingError(
                "INVALID_OUTPUT_PATH",
                "Invalid MP3 output destination.",
                "synthesis",
            ) from None

        if path.exists() or path.is_symlink():
            raise SpeakingError(
                "OUTPUT_EXISTS",
                "The output destination already exists.",
                "synthesis",
            )

        return path

    def _validate_audio(self, file_path: Path) -> int:
        """Verify that the generated file contains MP3 audio."""

        try:
            file_size = file_path.stat().st_size

            if file_size <= 0:
                raise ValueError("Empty audio file.")

            result = subprocess.run(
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

            metadata = json.loads(result.stdout)

            streams = metadata.get("streams", [])
            duration = float(
                metadata.get("format", {}).get("duration", 0)
            )

            if (
                not streams
                or streams[0].get("codec_name") != "mp3"
                or not math.isfinite(duration)
                or duration <= 0
            ):
                raise ValueError("Invalid MP3 audio metadata.")

            return file_size

        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            subprocess.SubprocessError,
        ):
            raise SpeakingError(
                "INVALID_AUDIO",
                "Generated audio failed MP3 validation.",
                "synthesis",
            ) from None

    def _synthesize_to_file(self, text: str, audio_file) -> None:
        """Write synthesized speech to an owned file."""

        try:
            tts = gTTS(
                text=text,
                lang=self.language,
                tld=self.domain,
                slow=self.slow,
                timeout=self.timeout,
            )

            tts.write_to_fp(audio_file)

        except Exception:
            # Avoid exposing user text or network request details.
            raise SpeakingError(
                "TTS_FAILED",
                "Speech synthesis failed.",
                "synthesis",
            ) from None

    def synthesize(
        self,
        text: str,
        output_path: Path,
    ) -> SynthesisResult:
        """Generate a validated MP3 file without overwriting files."""

        if not self._synthesis_lock.acquire(blocking=False):
            raise SpeakingError(
                "BUSY",
                "Speech synthesis is already in progress.",
                "synthesis",
            )

        path = None
        owned = False
        completed = False

        try:
            if not self._resource_safe:
                raise SpeakingError(
                    "RESOURCE_NOT_SAFE",
                    "Speech synthesis resources are not safe.",
                    "synthesis",
                )

            text = self._validate_text(text)
            path = self._validate_output_path(output_path)

            started_at = perf_counter()

            # Reserve the destination atomically with private permissions.
            try:
                descriptor = os.open(
                    path,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
                owned = True

            except FileExistsError:
                raise SpeakingError(
                    "OUTPUT_EXISTS",
                    "The output destination already exists.",
                    "synthesis",
                ) from None

            except OSError:
                raise SpeakingError(
                    "INVALID_OUTPUT_PATH",
                    "Unable to create the MP3 output file.",
                    "synthesis",
                ) from None

            try:
                audio_file = os.fdopen(descriptor, "wb")

            except BaseException:
                os.close(descriptor)
                raise

            with audio_file:
                self._synthesize_to_file(text, audio_file)

            file_size = self._validate_audio(path)

            result = SynthesisResult(
                file_path=path,
                text_length=len(text),
                synthesis_duration=perf_counter() - started_at,
                file_size=file_size,
            )

            completed = True

            return result

        except SpeakingError:
            raise

        except Exception:
            raise SpeakingError(
                "TTS_FAILED",
                "Unexpected speech synthesis failure.",
                "synthesis",
            ) from None

        finally:
            try:
                # Remove only files created by this operation.
                if owned and not completed:
                    try:
                        path.unlink(missing_ok=True)

                    except OSError:
                        self._resource_safe = False

                        raise SpeakingError(
                            "RESOURCE_NOT_SAFE",
                            "Unable to clean up incomplete audio.",
                            "synthesis_cleanup",
                        ) from None

            finally:
                self._synthesis_lock.release()
