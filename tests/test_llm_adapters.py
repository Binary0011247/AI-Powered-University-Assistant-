"""OpenAI-compatible and Ollama adapter wiring."""

from unittest.mock import MagicMock, patch

from app.config import Settings
from app.llm.factory import get_llm
from app.llm.openai_compat import OllamaLLM, OpenAICompatibleLLM


def test_factory_selects_openai_and_ollama_adapters() -> None:
    openai_settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm="gpt-test",
        llm_model="gpt-test",
    )
    ollama_settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        llm="llama",
        llm_model="llama",
    )
    assert isinstance(get_llm(openai_settings), OpenAICompatibleLLM)
    assert isinstance(get_llm(ollama_settings), OllamaLLM)


def test_openai_adapter_posts_chat_completions() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_model="gpt-test",
        openai_api_base="http://llm.example/v1",
        openai_api_key="secret",
        llm_temperature=0.2,
    )
    response = MagicMock()
    response.json.return_value = {"choices": [{"message": {"content": "hello"}}]}
    client = MagicMock()
    client.post.return_value = response
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    with patch("app.llm.openai_compat.httpx.Client", return_value=client):
        text = OpenAICompatibleLLM(settings).complete([{"role": "user", "content": "hi"}])
    assert text == "hello"
    args, kwargs = client.post.call_args
    assert args[0] == "http://llm.example/v1/chat/completions"
    assert kwargs["json"]["temperature"] == 0.2
    assert kwargs["json"]["model"] == "gpt-test"
