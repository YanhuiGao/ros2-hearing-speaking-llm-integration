"""Local Ollama response provider."""

import requests

from .base import (
    BaseProvider,
    SYSTEM_PROMPT,
    SEMANTIC_INTENT_PROMPT,
)


class OllamaProvider(BaseProvider):
    """Generate responses using the local Ollama API."""

    supports_semantic_intent = True

    def __init__(
        self,
        base_url,
        model,
        timeout=120.0,
        connect_timeout=5.0,
        temperature=0.2,
        num_predict=128,
        num_ctx=2048,
    ):
        self.url = base_url.rstrip("/") + "/api/chat"
        self.model = model
        self.timeout = (connect_timeout, timeout)

        self.options = {
            "temperature": temperature,
            "num_predict": num_predict,
            "num_ctx": num_ctx,
        }

    def generate_response(self, text: str) -> str:
        """Generate an ordinary spoken response."""

        return self._chat(
            text=text,
            system_prompt=SYSTEM_PROMPT,
        )

    def generate_intent(self, text: str) -> str:
        """Generate a structured semantic intent."""

        return self._chat(
            text=text,
            system_prompt=SEMANTIC_INTENT_PROMPT,
            semantic_mode=True,
        )

    def _chat(
        self,
        text: str,
        system_prompt: str,
        semantic_mode: bool = False,
    ) -> str:
        """Execute a shared Ollama API request."""

        options = dict(self.options)

        if semantic_mode:
            options["temperature"] = 0.0
            options["num_predict"] = max(
                options["num_predict"], 256
            )

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": text,
                },
            ],
            "stream": False,
            "options": options,
        }

        if semantic_mode:
            payload["format"] = "json"

        response = requests.post(
            self.url,
            json=payload,
            timeout=self.timeout,
        )

        response.raise_for_status()

        return response.json()["message"]["content"].strip()
