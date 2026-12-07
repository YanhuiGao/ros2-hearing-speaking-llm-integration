"""Local Ollama response provider."""

import requests

from .base import BaseProvider, SYSTEM_PROMPT


class OllamaProvider(BaseProvider):
    """Generate responses using the local Ollama API."""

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
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": text,
                },
            ],
            "stream": False,
            "options": self.options,
        }

        response = requests.post(
            self.url,
            json=payload,
            timeout=self.timeout,
        )

        response.raise_for_status()

        return response.json()["message"]["content"].strip()
