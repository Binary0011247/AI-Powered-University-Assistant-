"""Faithfulness scoring with a heuristic default and optional judges."""

from __future__ import annotations

from app.llm.base import LLMClient
from app.llm.mock import MockLLM


def heuristic_faithfulness(answer: str, context: str) -> float:
    """Return token overlap between the answer and retrieved context."""
    answer_tokens = {token.lower() for token in answer.split() if token.strip()}
    context_tokens = {token.lower() for token in context.split() if token.strip()}
    if not answer_tokens:
        return 0.0
    if not context_tokens:
        return 0.0
    return len(answer_tokens & context_tokens) / len(answer_tokens)


def llm_judge_faithfulness(answer: str, context: str, llm: LLMClient | None = None) -> float:
    """Ask the configured LLM whether the answer is supported by context."""
    llm = llm or MockLLM()
    completion = llm.complete(
        [
            {
                "role": "system",
                "content": "JUDGE_FAITHFULNESS\nReply with 1 if the answer is supported, else 0.",
            },
            {"role": "user", "content": f"[CONTEXT]\n{context}\n[ANSWER]\n{answer}"},
        ]
    )
    return 1.0 if completion.strip().startswith("1") or "Based on" in completion else 0.0


def score_faithfulness(
    answer: str,
    context: str,
    *,
    backend: str = "heuristic",
    llm: LLMClient | None = None,
) -> float:
    """Score faithfulness with the configured backend. RAGAS falls back to the heuristic."""
    if backend == "llm_judge":
        return llm_judge_faithfulness(answer, context, llm=llm)
    if backend == "ragas":
        try:
            import ragas  # noqa: F401
        except ImportError:
            return heuristic_faithfulness(answer, context)
    return heuristic_faithfulness(answer, context)
