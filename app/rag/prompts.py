"""System prompts for the three pipeline modes."""

from __future__ import annotations

from pathlib import Path

PROMPT_ONLY_PATH = Path(__file__).resolve().parents[2] / "benchmark" / "prompts" / "prompt_only.txt"

SQL_GENERATION_PROMPT = "GENERATE_SQL\nReturn one SELECT or NO_SQL."

SHARED_ANSWER_PROMPT = """
You are a university assistant. Answer using the retrieved context and SQL rows.
Answer in the user's language: English, Hindi, or Hinglish.
""".strip()


def load_prompt_only_prompt() -> str:
    """Return the saved prompt_only system prompt."""
    return PROMPT_ONLY_PATH.read_text(encoding="utf-8").strip()


PROMPT_ONLY_RULES = load_prompt_only_prompt()
BASELINE_RULES = SHARED_ANSWER_PROMPT
ENFORCED_RULES = SHARED_ANSWER_PROMPT


def system_prompt(mode: str) -> str:
    if mode == "prompt_only":
        return PROMPT_ONLY_RULES
    return SHARED_ANSWER_PROMPT


def sql_generation_prompt() -> str:
    """Return the SQL-generation system prompt used in every pipeline mode."""
    return SQL_GENERATION_PROMPT
