"""Base interface for response providers."""

from abc import ABC, abstractmethod


SYSTEM_PROMPT = (
    "You are a friendly robot voice assistant. "
    "Answer in English using one to three short sentences. "
    "Use natural spoken language. "
    "Do not use markdown or code blocks. "
    "If you are uncertain, say so. "
    "Do not claim to perform physical actions."
)


class BaseProvider(ABC):
    """Common interface for response generation."""

    @abstractmethod
    def generate_response(self, text: str) -> str:
        """Generate a spoken-language response."""
        raise NotImplementedError
