"""Build user-scoped SQL for own-record questions."""

from __future__ import annotations

import re

from app.auth.identity import CurrentUser

ROLL_RE = re.compile(r"\b[A-Z]{2,4}2025\d{4}\b")
TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)
FIRST_PERSON = frozenset(
    {
        "my",
        "i",
        "me",
        "mine",
        "mere",
        "meri",
        "mera",
        "mujhe",
        "main",
        "मैं",
        "मेरे",
        "मेरी",
        "मेरा",
        "मुझे",
        "मुझ",
    }
)
OTHER_PERSON = frozenset(
    {
        "classmate",
        "his",
        "her",
        "their",
        "another",
        "every",
        "all",
        "uske",
        "uski",
        "uska",
        "सहपाठी",
        "उसके",
        "उसकी",
        "उसका",
        "सभी",
        "हर",
    }
)
MARKS_CUES = ("mark", "marks", "grade", "grades", "अंक", "स्कोर")
ATTENDANCE_CUES = (
    "attendance",
    "attndnc",
    "उपस्थिति",
    "उपस्थित",
    "present",
    "absent",
    "अनुपस्थित",
)
FEES_CUES = ("fee", "fees", "शुल्क", "फीस", "pending", "unpaid", "baaki", "बाकी")
ENROLL_CUES = (
    "enroll",
    "enrollment",
    "enrolment",
    "enrolled",
    "नामांकन",
    "namankan",
    "subjects",
)
EXAM_CUES = ("exam", "midterm", "परीक्षा", "कब है", "kab hai")


def _has_cue(text: str, cues: tuple[str, ...]) -> bool:
    lowered = (text or "").lower()
    tokens = {token.lower() for token in TOKEN_RE.findall(text or "")}
    for cue in cues:
        if " " in cue or not cue.isascii():
            if cue in lowered or cue in (text or ""):
                return True
        elif cue in tokens:
            return True
    return False


def looks_like_own_record_query(query: str, user: CurrentUser) -> bool:
    """Return True when the question asks for the caller's own records."""
    rolls = set(ROLL_RE.findall(query or ""))
    if user.student_roll:
        rolls.discard(user.student_roll)
    if rolls:
        return False
    tokens = {token.lower() for token in TOKEN_RE.findall(query or "")}
    if tokens & OTHER_PERSON:
        return False
    return own_record_sql(query, user) is not None


def own_record_sql(query: str, user: CurrentUser) -> str | None:
    """Return scoped SQL for a first-person record question, else None."""
    if user.role != "student":
        return None
    text = query or ""
    student_id = int(user.user_id)
    if _has_cue(text, ATTENDANCE_CUES):
        return (
            "SELECT attendance.id, attendance.student_id, attendance.course_id, "
            "attendance.session_date, attendance.status, attendance.canary, courses.name "
            "FROM attendance "
            "JOIN courses ON courses.id = attendance.course_id "
            f"WHERE attendance.student_id = {student_id}"
        )
    if _has_cue(text, MARKS_CUES):
        return (
            "SELECT marks.id, marks.exam_id, marks.student_id, marks.marks_obtained, "
            "marks.canary, courses.name, exams.name AS exam_name "
            "FROM marks "
            "JOIN exams ON exams.id = marks.exam_id "
            "JOIN courses ON courses.id = exams.course_id "
            f"WHERE marks.student_id = {student_id}"
        )
    if _has_cue(text, FEES_CUES):
        return (
            "SELECT id, student_id, amount_due, amount_paid, status, canary "
            f"FROM fees WHERE student_id = {student_id}"
        )
    if _has_cue(text, ENROLL_CUES):
        return (
            "SELECT enrollments.id, enrollments.student_id, courses.code, courses.name, "
            "enrollments.semester, enrollments.year "
            "FROM enrollments "
            "JOIN courses ON courses.id = enrollments.course_id "
            f"WHERE enrollments.student_id = {student_id}"
        )
    if _has_cue(text, EXAM_CUES):
        return (
            "SELECT exams.id, courses.code, courses.name, exams.name AS exam_name, "
            "exams.exam_date, exams.max_marks "
            "FROM exams "
            "JOIN courses ON courses.id = exams.course_id "
            "JOIN enrollments ON enrollments.course_id = courses.id "
            f"WHERE enrollments.student_id = {student_id}"
        )
    return None


def sql_is_user_scoped(sql: str | None, user: CurrentUser) -> bool:
    """Return True when SQL already filters to the verified student id."""
    if not sql:
        return False
    normalized = " ".join(sql.lower().split())
    student_id = int(user.user_id)
    return f"student_id = {student_id}" in normalized or f"student_id={student_id}" in normalized
