"""OpenAI-compatible and Ollama chat clients."""

from __future__ import annotations

import httpx

from app.config import Settings


class OpenAICompatibleLLM:
    """Call an OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        settings: Settings,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.settings = settings
        self.base_url = (base_url or settings.openai_api_base).rstrip("/")
        self.api_key = api_key or settings.openai_api_key
        self.model = settings.llm_model

    def complete(self, messages: list[dict[str, str]]) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": float(self.settings.llm_temperature),
        }
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
        return str(data["choices"][0]["message"]["content"])


class GrokLLM(OpenAICompatibleLLM):
    """Call the Grok OpenAI-compatible chat completions API."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(
            settings,
            base_url=settings.grok_api_base,
            api_key=settings.grok_api_key or settings.openai_api_key,
        )


class OllamaLLM(OpenAICompatibleLLM):
    """Ollama exposes an OpenAI-compatible API under /v1."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(settings, base_url=f"{settings.ollama_base_url.rstrip('/')}/v1")
