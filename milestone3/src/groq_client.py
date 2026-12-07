"""Groq chat-completions adapter for the existing grounded-answer interface."""

from __future__ import annotations

import json
from urllib.request import Request, urlopen

from milestone3.src.grounded_answer import ModelResponse
from milestone3.src.settings import get_groq_api_key


ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class GroqClient:
    def __init__(self, api_key: str, *, timeout_seconds: float = 60.0) -> None:
        if not api_key.strip():
            raise ValueError("Groq API key is required")
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")
        self._api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_env(cls, *, timeout_seconds: float = 60.0) -> "GroqClient":
        return cls(get_groq_api_key(), timeout_seconds=timeout_seconds)

    def __repr__(self) -> str:
        return f"GroqClient(timeout_seconds={self.timeout_seconds!r})"

    def complete(self, model_id: str, prompt: str) -> ModelResponse:
        if not model_id.strip() or not prompt.strip():
            raise ValueError("Model id and prompt are required")
        request = Request(
            ENDPOINT,
            data=json.dumps({
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
            }).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "ML-F1-ACL2/1.0",
            },
            method="POST",
        )
        with urlopen(request, timeout=self.timeout_seconds) as response:
            payload = json.load(response)
        content = payload["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Groq returned no text")
        usage = payload.get("usage") or {}
        return ModelResponse(
            content.strip(), usage.get("prompt_tokens"), usage.get("completion_tokens"),
        )
