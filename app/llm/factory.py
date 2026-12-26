"""Build the configured LLM client."""

from app.config import Settings, get_settings
from app.llm.base import LLMClient
from app.llm.groq import GroqLLM
from app.llm.mock import MockLLM
from app.llm.openai_compat import GrokLLM, OllamaLLM, OpenAICompatibleLLM


def get_llm(settings: Settings | None = None) -> LLMClient:
    settings = settings or get_settings()
    provider = settings.llm_provider.lower()
    model = (settings.llm or settings.llm_model).lower()
    if provider == "mock" or model == "mock" or model.startswith("mock"):
        return MockLLM()
    if provider == "ollama":
        return OllamaLLM(settings)
    if provider in {"grok", "xai"}:
        return GrokLLM(settings)
    if provider == "groq":
        return GroqLLM(settings)
    return OpenAICompatibleLLM(settings)
