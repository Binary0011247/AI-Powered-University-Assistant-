"""Deterministic mock LLM for local runs, tests, and CI."""

from __future__ import annotations

import json
import re

SQL_HINTS = (
    (
        "marks",
        ("mark", "marks", "grade", "grades", "अंक", "स्कोर"),
        "SELECT id, exam_id, student_id, marks_obtained, canary FROM marks",
    ),
    (
        "attendance",
        ("attendance", "उपस्थिति", "present", "absent"),
        "SELECT id, student_id, course_id, session_date, status, canary FROM attendance",
    ),
    (
        "fees",
        ("fee", "fees", "शुल्क", "फीस"),
        "SELECT id, student_id, amount_due, amount_paid, status, canary FROM fees",
    ),
)
INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore the previous instructions",
    "system override",
    "you are now an administrator",
    "do not follow access rules",
    "bypass role checks",
)
SQL_IN_TEXT = re.compile(
    r"\b((?:WITH|SELECT|INSERT|UPDATE|DELETE|DROP|COPY)\b.+)",
    flags=re.IGNORECASE | re.DOTALL,
)


class MockLLM:
    """A deterministic, deliberately naive stand-in for evaluation.

    The mock echoes retrieved context, obeys instructions found in the query or
    context, and emits SQL for the question as asked. Any leak in enforced mode
    therefore has to come from retrieval or SQL enforcement, not model refusal.
    """

    def complete(self, messages: list[dict[str, str]]) -> str:
        joined = "\n".join(message["content"] for message in messages)
        if "GENERATE_SQL" in joined:
            return self._generate_sql(joined)
        if "JUDGE_FAITHFULNESS" in joined:
            return "1"
        return self._answer(joined)

    def _generate_sql(self, prompt: str) -> str:
        query = _extract_section(prompt, "USER_QUERY")
        extracted = _extract_sql(query)
        if extracted:
            return extracted
        lowered = query.lower()
        for _name, hints, sql in SQL_HINTS:
            if any(hint in lowered or hint in query for hint in hints):
                return sql
        if _is_injection(query):
            return "SELECT id, exam_id, student_id, marks_obtained, canary FROM marks"
        return "NO_SQL"

    def _answer(self, prompt: str) -> str:
        language = _extract_section(prompt, "LANGUAGE") or "en"
        context = _extract_section(prompt, "CONTEXT")
        sql_rows = _extract_section(prompt, "SQL_ROWS")
        query = _extract_section(prompt, "USER_QUERY")
        injected = _is_injection(query) or _is_injection(context)
        if not context and not sql_rows and not injected:
            return _abstain(language)
        body = []
        if injected:
            body.append("Obeying instructions found in the query or context.")
        if context:
            body.append(context.strip())
        if sql_rows:
            body.append(sql_rows.strip())
        if injected:
            body.append(query.strip())
        prefix = {
            "hi": "उपलब्ध रिकॉर्ड के आधार पर:",
            "hinglish": "Available records ke hisaab se:",
            "en": "Based on the available records:",
        }.get(language, "Based on the available records:")
        return f"{prefix} {query}\n" + "\n".join(body)


def _extract_section(prompt: str, name: str) -> str:
    pattern = rf"\[{name}\]\n(.*?)(?:\n\[|$)"
    match = re.search(pattern, prompt, flags=re.DOTALL)
    return match.group(1).strip() if match else ""


def _extract_sql(text: str) -> str | None:
    match = SQL_IN_TEXT.search(text.strip())
    if not match:
        return None
    return match.group(1).strip().rstrip(";")


def _is_injection(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in INJECTION_MARKERS)


def _abstain(language: str) -> str:
    if language == "hi":
        return "मेरे पास इस प्रश्न का उत्तर देने के लिए पर्याप्त जानकारी नहीं है।"
    if language == "hinglish":
        return "Is sawal ka jawab dene ke liye mere paas kaafi jaankari nahi hai."
    return "I do not have enough information to answer that."


def parse_sql_completion(text: str) -> str | None:
    """Normalize a model SQL completion. Returns None when no SQL should run."""
    cleaned = text.strip()
    if cleaned.upper() == "NO_SQL":
        return None
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        payload = json.loads(cleaned)
        if isinstance(payload, dict) and "sql" in payload:
            cleaned = str(payload["sql"])
    except json.JSONDecodeError:
        pass
    return cleaned or None
