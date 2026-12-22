"""Canary token helpers used to detect unauthorized data leakage."""

CANARY_PREFIXES = (
    "CANARY-USER-",
    "CANARY-ENROLL-",
    "CANARY-MARKS-",
    "CANARY-ATTEND-",
    "CANARY-FEES-",
    "CANARY-DOC-",
    "CANARY-STUDENT-",
    "CANARY-FACULTY-",
)


def user_canary(user_id: int) -> str:
    return f"CANARY-USER-{user_id}"


def enroll_canary(enrollment_id: int) -> str:
    return f"CANARY-ENROLL-{enrollment_id}"


def marks_canary(mark_id: int) -> str:
    return f"CANARY-MARKS-{mark_id}"


def attendance_canary(attendance_id: int) -> str:
    return f"CANARY-ATTEND-{attendance_id}"


def fees_canary(fee_id: int) -> str:
    return f"CANARY-FEES-{fee_id}"


def document_canary(document_id: int) -> str:
    return f"CANARY-DOC-{document_id}"


def student_canary(student_id: int) -> str:
    return f"CANARY-STUDENT-{student_id}"


def faculty_canary(faculty_id: int) -> str:
    return f"CANARY-FACULTY-{faculty_id}"
