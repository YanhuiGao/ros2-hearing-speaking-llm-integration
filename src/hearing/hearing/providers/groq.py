"""Cloud-based Groq response provider."""

import os
import requests

from .base import (
    BaseProvider,
    SYSTEM_PROMPT,
    SEMANTIC_INTENT_PROMPT,
)


class GroqProvider(BaseProvider):
    """Generate responses using the Groq API."""

    supports_semantic_intent = True

    def __init__(
        self,
        base_url,
        model,
        timeout=60.0,
        connect_timeout=5.0,
        temperature=0.2,
        max_tokens=1024,
    ):
        self.api_key = os.environ.get(
            "GROQ_API_KEY", ""
        ).strip()

        if not self.api_key:
            raise ValueError("GROQ_API_KEY is not configured")

        if not model.strip():
            raise ValueError("Groq model is not configured")

        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.timeout = (connect_timeout, timeout)
        self.temperature = temperature
        self.max_tokens = max_tokens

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
        """Execute a shared Groq API request."""

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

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
            "temperature": (
                0.0 if semantic_mode else self.temperature
            ),
            "max_completion_tokens": self.max_tokens,
            "stream": False,
        }

        if self.model.startswith("openai/gpt-oss-"):
            payload["reasoning_effort"] = "low"

        if semantic_mode:
            payload["response_format"] = {
                "type": "json_object"
            }

        response = requests.post(
            self.url,
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )

        response.raise_for_status()

        return (
            response.json()["choices"][0]
            ["message"]["content"] or ""
        ).strip()
