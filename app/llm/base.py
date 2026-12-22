"""LLM provider protocol."""

from typing import Protocol


class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, str]]) -> str:
        """Return a model completion for chat messages."""
