
"""Shared hearing application errors."""


class HearingError(Exception):
    """Base exception for hearing application failures."""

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
