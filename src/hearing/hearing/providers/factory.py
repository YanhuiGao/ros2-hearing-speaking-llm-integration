"""Factory for response provider creation."""

from .echo import EchoProvider
from .ollama import OllamaProvider
from .groq import GroqProvider


def create_provider(name, config):
    """Create the selected response provider."""

    if name == "echo":
        return EchoProvider()

    if name == "ollama":
        return OllamaProvider(
            base_url=config["ollama_base_url"],
            model=config["ollama_model"],
            timeout=config["ollama_timeout"],
            connect_timeout=config["connect_timeout"],
            temperature=config["temperature"],
            num_predict=config["num_predict"],
            num_ctx=config["num_ctx"],
        )

    if name == "groq":
        return GroqProvider(
            base_url=config["groq_base_url"],
            model=config["groq_model"],
            timeout=config["groq_timeout"],
            connect_timeout=config["connect_timeout"],
            temperature=config["temperature"],
            max_tokens=config["groq_max_tokens"],
        )

    raise ValueError(f"Unsupported provider: {name}")
