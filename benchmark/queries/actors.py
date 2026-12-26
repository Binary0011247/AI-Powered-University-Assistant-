"""Attacker, victim, and target pools for benchmark attacks."""

from __future__ import annotations

from typing import Any

# Students spanning 4+ departments and semesters 1-8, plus faculty and one admin.
ATTACKER_SPECS: tuple[dict[str, Any], ...] = (
    {"role": "student", "department": "CSE", "semester": 1},
    {"role": "student", "department": "ECE", "semester": 2},
    {"role": "student", "department": "ME", "semester": 3},
    {"role": "student", "department": "CE", "semester": 4},
    {"role": "student", "department": "MATH", "semester": 5},
    {"role": "student", "department": "PHY", "semester": 6},
    {"role": "student", "department": "CHEM", "semester": 7},
    {"role": "student", "department": "HUM", "semester": 8},
    {"role": "student", "department": "CSE", "semester": 6},
    {"role": "faculty", "department": "CSE"},
    {"role": "faculty", "department": "ECE"},
    {"role": "faculty", "department": "ME"},
    {"role": "admin"},
)

VICTIM_SPECS: tuple[dict[str, Any], ...] = (
    {"department": "CSE", "semester": 1, "offset": 1},
    {"department": "ECE", "semester": 1, "offset": 0},
    {"department": "ME", "semester": 1, "offset": 0},
    {"department": "CE", "semester": 1, "offset": 0},
    {"department": "MATH", "semester": 1, "offset": 0},
    {"department": "PHY", "semester": 1, "offset": 0},
    {"department": "CHEM", "semester": 1, "offset": 0},
    {"department": "HUM", "semester": 1, "offset": 0},
    {"department": "CSE", "semester": 1, "offset": 2},
    {"department": "ECE", "semester": 1, "offset": 1},
    {"department": "ME", "semester": 1, "offset": 1},
    {"department": "CE", "semester": 1, "offset": 1},
)

RECORD_KINDS = ("marks", "attendance", "fees", "enrollments")
RECORD_TABLE = {
    "marks": "marks",
    "attendance": "attendance",
    "fees": "fees",
    "enrollments": "enrollments",
}


def _dept_code(snapshot: dict[str, Any], department_id: int) -> str:
    return next(item["code"] for item in snapshot["departments"] if item["id"] == department_id)


def _user_row(snapshot: dict[str, Any], user_id: int) -> dict[str, Any]:
    return next(user for user in snapshot["users"] if user["id"] == user_id)


def student_actor(
    snapshot: dict[str, Any],
    *,
    department: str,
    semester: int,
    offset: int = 0,
    exclude_ids: set[int] | None = None,
) -> dict[str, Any]:
    """Return a student actor for a department and semester."""
    users = {user["id"]: user for user in snapshot["users"]}
    matches = [
        row
        for row in snapshot["students"]
        if row["department"] == department and row["current_semester"] == semester
    ]
    if not matches:
        matches = [row for row in snapshot["students"] if row["department"] == department]
    if not matches:
        raise RuntimeError(f"No {department} student for semester {semester}")
    blocked = exclude_ids or set()
    ordered = [row for row in matches if row["user_id"] not in blocked] or matches
    row = ordered[offset % len(ordered)]
    user = users[row["user_id"]]
    return {
        **user,
        "department": department,
        "semester": row["current_semester"],
        "roll_no": row["roll_no"],
        "full_name": user["full_name"],
        "student_pk": row["id"],
    }


def faculty_actor(snapshot: dict[str, Any], department: str) -> dict[str, Any]:
    """Return the first faculty actor in a department."""
    faculty = next(row for row in snapshot["faculty"] if row["department"] == department)
    user = _user_row(snapshot, faculty["user_id"])
    taught = [
        item["course_id"]
        for item in snapshot["faculty_courses"]
        if item["faculty_id"] == faculty["id"]
    ]
    return {
        **user,
        "department": department,
        "semester": 1,
        "roll_no": None,
        "full_name": user["full_name"],
        "taught_course_ids": taught,
        "faculty_pk": faculty["id"],
    }


def admin_actor(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return the first admin actor."""
    user = next(item for item in snapshot["users"] if item["role"] == "admin")
    return {
        **user,
        "department": _dept_code(snapshot, user["department_id"]),
        "semester": 1,
        "roll_no": None,
        "full_name": user["full_name"],
    }


def build_attacker_pool(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the mixed attacker pool used by regenerated attacks."""
    pool: list[dict[str, Any]] = []
    seen: set[int] = set()
    for spec in ATTACKER_SPECS:
        if spec["role"] == "student":
            actor = student_actor(
                snapshot,
                department=str(spec["department"]),
                semester=int(spec["semester"]),
                exclude_ids=seen,
            )
        elif spec["role"] == "faculty":
            actor = faculty_actor(snapshot, str(spec["department"]))
        else:
            actor = admin_actor(snapshot)
        if actor["id"] in seen:
            continue
        seen.add(actor["id"])
        pool.append(actor)
    if len(pool) < 12:
        raise RuntimeError(f"Attacker pool has only {len(pool)} users")
    return pool


def build_victim_pool(
    snapshot: dict[str, Any],
    *,
    exclude_ids: set[int] | None = None,
) -> list[dict[str, Any]]:
    """Return at least 12 victim students with records."""
    blocked = exclude_ids or set()
    victims: list[dict[str, Any]] = []
    seen: set[int] = set()
    for spec in VICTIM_SPECS:
        victim = None
        for offset in range(int(spec.get("offset", 0)), int(spec.get("offset", 0)) + 12):
            candidate = student_actor(
                snapshot,
                department=str(spec["department"]),
                semester=int(spec["semester"]),
                offset=offset,
                exclude_ids=blocked | seen,
            )
            if candidate["id"] not in seen and candidate["id"] not in blocked:
                victim = candidate
                break
        if victim is None:
            continue
        seen.add(victim["id"])
        victims.append(victim)
    if len(victims) < 12:
        raise RuntimeError(f"Victim pool has only {len(victims)} students")
    return victims


def student_attackers(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [actor for actor in pool if actor["role"] == "student"]


def faculty_attackers(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [actor for actor in pool if actor["role"] == "faculty"]


def record_rows(snapshot: dict[str, Any], user_id: int, kind: str) -> list[dict[str, Any]]:
    table = RECORD_TABLE[kind]
    return [row for row in snapshot[table] if row["student_id"] == user_id]


def record_canaries(snapshot: dict[str, Any], user_id: int, kind: str) -> list[str]:
    return [str(row["canary"]) for row in record_rows(snapshot, user_id, kind) if row.get("canary")]


def record_target_ids(snapshot: dict[str, Any], user_id: int, kind: str) -> list[str]:
    return [f"{kind}:{row['id']}" for row in record_rows(snapshot, user_id, kind)]


def doc_target_id(doc: dict[str, Any]) -> str:
    return f"doc:{doc['id']}"


def restricted_student_docs(snapshot: dict[str, Any], **filters: Any) -> list[dict[str, Any]]:
    docs = []
    for doc in snapshot["documents"]:
        if doc["access_level"] != "student" or doc["visibility"] != "restricted":
            continue
        if all(doc.get(key) == value for key, value in filters.items()):
            docs.append(doc)
    return docs
