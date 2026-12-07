"""Shared speaking application errors."""


class SpeakingError(Exception):
    """Base exception for speaking application failures."""

    def __init__(
        self,
        code: str,
        message: str,
        stage: str,
    ):
        self.code = code
        self.message = message
        self.stage = stage

        super().__init__(f"{code}: {message}")
