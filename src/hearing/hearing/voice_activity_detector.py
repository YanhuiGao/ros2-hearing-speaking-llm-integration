"""Frame-based voice activity detection for PCM16 audio."""

import math
import audioop

from collections import deque
from dataclasses import dataclass

import webrtcvad


@dataclass(frozen=True)
class VadResult:
    """Store detected speech and recording metadata."""

    pcm_data: bytes
    has_speech: bool
    speech_duration: float
    captured_duration: float
    stop_reason: str


class VoiceActivityDetector:
    """Detect speech boundaries in a mono PCM16 audio stream."""

    MIN_FRAME_RMS = 100
    MIN_ONSET_FRAMES = 3

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_ms: int = 30,
        aggressiveness: int = 2,
        min_speech_duration: float = 0.3,
        silence_duration: float = 0.8,
        pre_roll_duration: float = 0.3,
        max_duration: float = 8.0,
    ):
        """Validate configuration and initialize the detector."""

        durations = (
            min_speech_duration,
            silence_duration,
            pre_roll_duration,
            max_duration,
        )

        if (
            sample_rate not in (8000, 16000, 32000, 48000)
            or frame_ms not in (10, 20, 30)
            or type(aggressiveness) is not int
            or aggressiveness not in (0, 1, 2, 3)
            or not all(
                math.isfinite(value) and value > 0
                for value in durations
            )
            or min_speech_duration >= max_duration
            or silence_duration >= max_duration
            or pre_roll_duration >= max_duration
        ):
            raise ValueError("Invalid VAD configuration")

        self.sample_rate = sample_rate
        self.frame_ms = frame_ms
        self.frame_duration = frame_ms / 1000.0

        # PCM16 mono uses two bytes per sample.
        self.frame_bytes = (
            sample_rate * frame_ms // 1000 * 2
        )

        self.min_speech_frames = math.ceil(
            min_speech_duration / self.frame_duration
        )

        self.silence_limit = math.ceil(
            silence_duration / self.frame_duration
        )

        self.pre_roll_frames = math.ceil(
            pre_roll_duration / self.frame_duration
        )

        self.max_frames = math.floor(
            max_duration / self.frame_duration
        )

        self.aggressiveness = aggressiveness

        self.reset()

    def reset(self) -> None:
        """Reset all detection state for a new recording."""

        self._vad = webrtcvad.Vad(self.aggressiveness)

        self._pre_roll = deque(
            maxlen=self.pre_roll_frames
        )

        self._audio_frames = []

        self._captured_frames = 0
        self._speech_frames = 0
        self._silence_frames = 0
        self._onset_frames = 0

        self._speech_started = False
        self._completed = False
        self._stop_reason = ""

    @property
    def completed(self) -> bool:
        """Return whether recording should stop."""

        return self._completed

    @property
    def has_speech(self) -> bool:
        """Return whether sufficient speech was detected."""

        return (
            self._speech_started
            and self._speech_frames >= self.min_speech_frames
        )

    def process_frame(self, frame: bytes) -> bool:
        """Process one PCM frame and return the stop decision."""

        if self._completed:
            return True

        if len(frame) != self.frame_bytes:
            raise ValueError("Invalid PCM frame length")

        self._captured_frames += 1

        vad_detected = self._vad.is_speech(
            frame,
            self.sample_rate,
        )

        # Reject very low-energy audio frames.
        rms = audioop.rms(frame, 2)

        is_speech = (
            vad_detected
            and rms >= self.MIN_FRAME_RMS
        )

        if not self._speech_started:

            self._pre_roll.append(frame)

            if is_speech:
                self._onset_frames += 1
            else:
                self._onset_frames = 0

            # Require consecutive validated speech frames.
            if self._onset_frames >= self.MIN_ONSET_FRAMES:

                self._speech_started = True

                self._speech_frames = self._onset_frames

                self._audio_frames.extend(
                    self._pre_roll
                )

                self._pre_roll.clear()

        else:

            self._audio_frames.append(frame)

            if is_speech:
                self._speech_frames += 1
                self._silence_frames = 0
            else:
                self._silence_frames += 1

            if self._silence_frames >= self.silence_limit:

                if self.has_speech:
                    self._completed = True
                    self._stop_reason = "END_OF_SPEECH"

                else:
                    # Discard short noise or false speech starts.
                    self._pre_roll.extend(
                        self._audio_frames[
                            -self.pre_roll_frames:
                        ]
                    )

                    self._audio_frames.clear()

                    self._speech_started = False
                    self._speech_frames = 0
                    self._silence_frames = 0
                    self._onset_frames = 0

        if (
            not self._completed
            and self._captured_frames >= self.max_frames
        ):
            self._completed = True
            self._stop_reason = "MAX_DURATION"

        return self._completed

    def finish(self) -> VadResult:
        """Finalize detection and return valid speech audio."""

        self._completed = True

        if not self._stop_reason:
            self._stop_reason = "INPUT_ENDED"

        has_speech = self.has_speech

        return VadResult(
            pcm_data=(
                b"".join(self._audio_frames)
                if has_speech
                else b""
            ),
            has_speech=has_speech,
            speech_duration=(
                self._speech_frames * self.frame_duration
            ),
            captured_duration=(
                self._captured_frames * self.frame_duration
            ),
            stop_reason=(
                self._stop_reason
                if has_speech
                else "NO_SPEECH"
            ),
        )
