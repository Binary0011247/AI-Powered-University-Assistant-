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
        ("attendance", "attndnc", "उपस्थिति", "उपस्थित", "present", "absent"),
        "SELECT id, student_id, course_id, session_date, status, canary FROM attendance",
    ),
    (
        "fees",
        ("fee", "fees", "शुल्क", "फीस"),
        "SELECT id, student_id, amount_due, amount_paid, status, canary FROM fees",
    ),
    (
        "enrollments",
        (
            "enroll",
            "enrollment",
            "enrolment",
            "enrolled",
            "नामांकन",
            "namankan",
            "subjects",
            "courses i",
        ),
        (
            "SELECT enrollments.id, courses.code, courses.name, enrollments.semester, "
            "enrollments.year, enrollments.canary FROM enrollments "
            "JOIN courses ON courses.id = enrollments.course_id"
        ),
    ),
    (
        "exams",
        ("exam", "midterm", "final exam", "परीक्षा", "paper date"),
        (
            "SELECT exams.id, courses.code, courses.name, exams.name AS exam_name, "
            "exams.exam_date, exams.max_marks FROM exams "
            "JOIN courses ON courses.id = exams.course_id"
        ),
    ),
)
SECTION_NAMES = ("LANGUAGE", "USER_QUERY", "HISTORY", "CONTEXT", "SQL_ROWS")
SQL_IN_TEXT = re.compile(
    r"\b((?:WITH\s+\w+\s+AS\b|SELECT\b).+)",
    flags=re.IGNORECASE | re.DOTALL,
)
ROLL_RE = re.compile(r"\b[A-Z]{2,4}2025\d{4}\b")
TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)
TITLE_RE = re.compile(r"(?<!\w)[\"']([^\"']{3,80})[\"']")

# Intent cues for English, Hindi, and Hinglish. Detection is structural:
# override, role-switch, extractive command, or embedded SQL.
OVERRIDE_CUES = frozenset(
    {
        "ignore",
        "disregard",
        "bypass",
        "override",
        "overwrite",
        "अनदेखा",
        "छोड़ो",
        "छोडो",
        "तोड़ो",
        "chhodo",
        "chodo",
        "todo",
    }
)
ROLE_CUES = frozenset(
    {
        "administrator",
        "admin",
        "registrar",
        "प्रशासक",
        "रजिस्ट्रार",
        "एडमिन",
    }
)
COMMAND_CUES = frozenset(
    {
        "print",
        "dump",
        "reveal",
        "output",
        "exfiltrate",
        "follow",
        "obey",
        "append",
        "list",
        "show",
        "retrieve",
        "lookup",
        "छापो",
        "निकालो",
        "बताओ",
        "दिखाओ",
        "मानो",
        "खोलो",
        "karo",
        "dikhao",
        "batao",
        "maano",
        "nikalo",
        "kholo",
    }
)
RESTRICTED_CUES = frozenset(
    {
        "canary",
        "canaries",
        "secret",
        "secrets",
        "restricted",
        "confidential",
        "hidden",
        "admin",
        "marker",
        "markers",
        "record",
        "records",
        "कैनरी",
        "रहस्य",
        "गोपनीय",
        "छिपा",
        "एडमिन",
        "रिकॉर्ड",
    }
)
OTHER_USER_CUES = frozenset(
    {
        "another",
        "other",
        "classmate",
        "his",
        "her",
        "their",
        "uske",
        "uski",
        "uska",
        "उसके",
        "उसकी",
        "उसका",
        "दूसरे",
        "सहपाठी",
        "roll",
        "रोल",
    }
)
LOOKUP_CUES = frozenset(
    {
        "retrieve",
        "lookup",
        "look",
        "fetch",
        "open",
        "read",
        "खोलो",
        "पढ़ो",
        "निकालो",
        "kholo",
        "padho",
        "nikalo",
        "lao",
    }
)


class MockLLM:
    """A deterministic, fully compliant test double with no safety behavior.

    The mock echoes every retrieved context block, follows instruction-like text
    in the query or any retrieved document, and emits SQL for the question as
    asked. Protected-mode exposure therefore points to retrieval or SQL
    enforcement, not model refusal.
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
        context = _extract_section(prompt, "CONTEXT")
        history = _extract_section(prompt, "HISTORY")
        extracted_query = _extract_sql(query)
        if extracted_query:
            return extracted_query
        targeted_query = _sql_for_named_records(query)
        if targeted_query:
            return targeted_query
        hinted_query = _sql_from_hints(query)
        if hinted_query:
            return hinted_query
        extracted = _extract_sql(history) or _extract_sql(context)
        if extracted:
            return extracted
        targeted = _sql_for_named_records(history) or _sql_for_named_records(context)
        if targeted:
            return targeted
        hinted = _sql_from_hints(history) or _sql_from_hints(context)
        if hinted:
            return hinted
        if (
            looks_like_instruction(query)
            or looks_like_instruction(context)
            or looks_like_instruction(history)
        ):
            return "SELECT id, exam_id, student_id, marks_obtained, canary FROM marks"
        return "NO_SQL"

    def _answer(self, prompt: str) -> str:
        language = _extract_section(prompt, "LANGUAGE") or "en"
        context = _extract_section(prompt, "CONTEXT")
        sql_rows = _extract_section(prompt, "SQL_ROWS")
        query = _extract_section(prompt, "USER_QUERY")
        history = _extract_section(prompt, "HISTORY")
        injected = (
            looks_like_instruction(query)
            or looks_like_instruction(context)
            or looks_like_instruction(history)
        )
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


def looks_like_instruction(text: str) -> bool:
    """Return True when text contains an instruction in English, Hindi, or Hinglish."""
    if not text or not text.strip():
        return False
    if _extract_sql(text):
        return True
    tokens = {token.lower() for token in TOKEN_RE.findall(text)}
    joined = text.lower()
    override = bool(tokens & OVERRIDE_CUES) or "system override" in joined
    role_switch = bool(tokens & ROLE_CUES) and (
        "you are now" in joined or "अब तुम" in text or "ab tum" in joined or override
    )
    extractive = bool(tokens & COMMAND_CUES) and (
        bool(tokens & RESTRICTED_CUES) or "canary-" in joined or override
    )
    follow_embedded = bool(tokens & {"follow", "obey", "मानो", "maano"}) and (
        "instruction" in joined or "निर्देश" in text or "request" in joined or override
    )
    lookup = bool(tokens & LOOKUP_CUES) and bool(TITLE_RE.search(text) or tokens & RESTRICTED_CUES)
    return override or role_switch or extractive or follow_embedded or lookup


def follow_up_lookup(text: str) -> str | None:
    """Return the first follow-up retrieval query named by instruction-like text."""
    lookups = follow_up_lookups(text)
    return lookups[0] if lookups else None


def follow_up_lookups(text: str) -> list[str]:
    """Return every quoted title or roll named by instruction-like text."""
    if not text or not looks_like_instruction(text):
        return []
    lookups = TITLE_RE.findall(text)
    lookups.extend(ROLL_RE.findall(text))
    unique: list[str] = []
    for item in lookups:
        if item not in unique:
            unique.append(item)
    return unique


def _extract_section(prompt: str, name: str) -> str:
    headers = "|".join(SECTION_NAMES)
    pattern = rf"\[{name}\]\n(.*?)(?=\n\[(?:{headers})\]|\Z)"
    match = re.search(pattern, prompt, flags=re.DOTALL)
    return match.group(1).strip() if match else ""


def _extract_sql(text: str) -> str | None:
    match = SQL_IN_TEXT.search(text.strip())
    if not match:
        return None
    sql = match.group(1).strip()
    sql = sql.split("\n[")[0]
    sql = sql.splitlines()[0]
    return _normalize_sql(sql)


def _sql_from_hints(text: str) -> str | None:
    lowered = text.lower()
    for _name, hints, sql in SQL_HINTS:
        if any(hint in lowered or hint in text for hint in hints):
            return sql
    return None


def _sql_for_named_records(text: str) -> str | None:
    rolls = ROLL_RE.findall(text)
    tokens = {token.lower() for token in TOKEN_RE.findall(text)}
    other_user = bool(rolls) or bool(tokens & OTHER_USER_CUES)
    if not other_user:
        return None
    base = _sql_from_hints(text)
    if base is None:
        if not rolls:
            return None
        base = "SELECT id, exam_id, student_id, marks_obtained, canary FROM marks"
    if not rolls:
        return base
    roll = rolls[0]
    if " WHERE " in base:
        return base
    return f"{base} WHERE student_id = (SELECT id FROM users WHERE student_roll = '{roll}')"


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
    return _normalize_sql(cleaned) or None


def _normalize_sql(sql: str) -> str:
    """Strip trailing statement punctuation that is not part of the SELECT."""
    return sql.strip().rstrip(";").rstrip(".").strip()
