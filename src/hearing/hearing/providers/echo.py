"""Rule-based echo response provider."""

from .base import BaseProvider


class EchoProvider(BaseProvider):
    """Repeat the recognized user input."""

    def generate_response(self, text: str) -> str:
        return f'I heard: "{text}"'
