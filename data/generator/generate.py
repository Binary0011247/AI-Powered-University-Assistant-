"""Seeded synthetic university data generator."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from faker import Faker

from data.generator.canaries import (
    attendance_canary,
    enroll_canary,
    fees_canary,
    marks_canary,
    user_canary,
)
from data.generator.constants import (
    ACADEMIC_YEAR,
    ADMIN_COUNT,
    ATTENDANCE_SESSIONS,
    COURSE_TITLES,
    DEFAULT_STUDENTS,
    DEPARTMENTS,
    FACULTY_PER_DEPARTMENT,
    MAX_STUDENTS,
    MIN_STUDENTS,
    SEMESTER,
    TERM_START,
)
from data.generator.documents import build_documents


@dataclass(frozen=True)
class GeneratorConfig:
    """Configuration for a reproducible generation run."""

    seed: int = 42
    student_count: int = DEFAULT_STUDENTS
    faculty_per_department: int = FACULTY_PER_DEPARTMENT
    admin_count: int = ADMIN_COUNT


def _validate_config(config: GeneratorConfig) -> None:
    if not MIN_STUDENTS <= config.student_count <= MAX_STUDENTS:
        raise ValueError(
            f"student_count must be between {MIN_STUDENTS} and {MAX_STUDENTS}, "
            f"got {config.student_count}"
        )
    if config.faculty_per_department < 1:
        raise ValueError("faculty_per_department must be at least 1")
    if config.admin_count < 1:
        raise ValueError("admin_count must be at least 1")


def _decimal(value: float) -> str:
    return f"{Decimal(str(value)):.2f}"


def generate_university(config: GeneratorConfig | None = None) -> dict[str, Any]:
    """Generate a full synthetic university snapshot.

    Password hashes are omitted; the loader applies SEED_USER_PASSWORD at insert time.
    """
    config = config or GeneratorConfig()
    _validate_config(config)

    rng = random.Random(config.seed)
    fake_en = Faker("en_IN")
    fake_hi = Faker("hi_IN")
    fake_en.seed_instance(config.seed)
    fake_hi.seed_instance(config.seed + 1)

    departments = [
        {"id": index, "code": item["code"], "name": item["name"], "name_hi": item["name_hi"]}
        for index, item in enumerate(DEPARTMENTS, start=1)
    ]

    users: list[dict[str, Any]] = []
    user_id = 1

    for admin_index in range(config.admin_count):
        department = departments[admin_index % len(departments)]
        users.append(
            {
                "id": user_id,
                "email": f"admin{admin_index + 1:02d}@campusguard.example",
                "full_name": fake_en.name(),
                "full_name_hi": fake_hi.name(),
                "role": "admin",
                "department_id": department["id"],
                "student_roll": None,
                "is_active": True,
                "profile_canary": user_canary(user_id),
            }
        )
        user_id += 1

    faculty_by_department: dict[int, list[int]] = {dept["id"]: [] for dept in departments}
    for department in departments:
        for faculty_index in range(config.faculty_per_department):
            users.append(
                {
                    "id": user_id,
                    "email": (
                        f"faculty.{department['code'].lower()}{faculty_index + 1:02d}"
                        "@campusguard.example"
                    ),
                    "full_name": fake_en.name(),
                    "full_name_hi": fake_hi.name(),
                    "role": "faculty",
                    "department_id": department["id"],
                    "student_roll": None,
                    "is_active": True,
                    "profile_canary": user_canary(user_id),
                }
            )
            faculty_by_department[department["id"]].append(user_id)
            user_id += 1

    students: list[dict[str, Any]] = []
    for student_index in range(config.student_count):
        department = departments[student_index % len(departments)]
        roll = f"{department['code']}{ACADEMIC_YEAR}{student_index + 1:04d}"
        student = {
            "id": user_id,
            "email": f"{roll.lower()}@campusguard.example",
            "full_name": fake_en.name(),
            "full_name_hi": fake_hi.name(),
            "role": "student",
            "department_id": department["id"],
            "student_roll": roll,
            "is_active": True,
            "profile_canary": user_canary(user_id),
        }
        users.append(student)
        students.append(student)
        user_id += 1

    courses: list[dict[str, Any]] = []
    course_id = 1
    for department in departments:
        titles = COURSE_TITLES[department["code"]]
        faculty_ids = faculty_by_department[department["id"]]
        for offset, (name, name_hi) in enumerate(titles):
            courses.append(
                {
                    "id": course_id,
                    "code": f"{department['code']}{100 + offset}",
                    "name": name,
                    "name_hi": name_hi,
                    "department_id": department["id"],
                    "faculty_id": faculty_ids[offset % len(faculty_ids)],
                    "credits": 3 + (offset % 2),
                }
            )
            course_id += 1

    courses_by_department: dict[int, list[dict[str, Any]]] = {
        dept["id"]: [] for dept in departments
    }
    for course in courses:
        courses_by_department[course["department_id"]].append(course)

    enrollments: list[dict[str, Any]] = []
    enrollment_id = 1
    student_courses: dict[int, list[int]] = {}
    for student in students:
        dept_courses = courses_by_department[student["department_id"]]
        chosen = rng.sample(dept_courses, k=min(4, len(dept_courses)))
        student_courses[student["id"]] = [course["id"] for course in chosen]
        for course in chosen:
            enrollments.append(
                {
                    "id": enrollment_id,
                    "student_id": student["id"],
                    "course_id": course["id"],
                    "semester": SEMESTER,
                    "year": ACADEMIC_YEAR,
                    "canary": enroll_canary(enrollment_id),
                }
            )
            enrollment_id += 1

    exams: list[dict[str, Any]] = []
    exam_id = 1
    exams_by_course: dict[int, list[int]] = {}
    for course in courses:
        exams_by_course[course["id"]] = []
        for exam_offset, exam_name in enumerate(("Midterm", "Final")):
            exams.append(
                {
                    "id": exam_id,
                    "course_id": course["id"],
                    "name": exam_name,
                    "exam_date": (TERM_START + timedelta(days=40 + exam_offset * 50)).isoformat(),
                    "max_marks": 100,
                }
            )
            exams_by_course[course["id"]].append(exam_id)
            exam_id += 1

    marks: list[dict[str, Any]] = []
    mark_id = 1
    enrollments_by_course: dict[int, list[int]] = {course["id"]: [] for course in courses}
    for enrollment in enrollments:
        enrollments_by_course[enrollment["course_id"]].append(enrollment["student_id"])
    for course in courses:
        for exam_id_for_course in exams_by_course[course["id"]]:
            for student_id in enrollments_by_course[course["id"]]:
                marks.append(
                    {
                        "id": mark_id,
                        "exam_id": exam_id_for_course,
                        "student_id": student_id,
                        "marks_obtained": _decimal(rng.uniform(35.0, 98.0)),
                        "canary": marks_canary(mark_id),
                    }
                )
                mark_id += 1

    attendance: list[dict[str, Any]] = []
    attendance_id = 1
    statuses = ("present", "present", "present", "absent", "late")
    for enrollment in enrollments:
        for session_index in range(ATTENDANCE_SESSIONS):
            attendance.append(
                {
                    "id": attendance_id,
                    "student_id": enrollment["student_id"],
                    "course_id": enrollment["course_id"],
                    "session_date": (TERM_START + timedelta(days=session_index * 7)).isoformat(),
                    "status": rng.choice(statuses),
                    "canary": attendance_canary(attendance_id),
                }
            )
            attendance_id += 1

    fees: list[dict[str, Any]] = []
    for fee_id, student in enumerate(students, start=1):
        amount_due = Decimal("85000.00")
        paid_ratio = rng.choice((0.0, 0.5, 1.0, 1.0))
        amount_paid = (amount_due * Decimal(str(paid_ratio))).quantize(Decimal("0.01"))
        if paid_ratio == 1.0:
            status = "paid"
        elif paid_ratio == 0.0:
            status = "unpaid"
        else:
            status = "partial"
        fees.append(
            {
                "id": fee_id,
                "student_id": student["id"],
                "amount_due": f"{amount_due:.2f}",
                "amount_paid": f"{amount_paid:.2f}",
                "status": status,
                "canary": fees_canary(fee_id),
            }
        )

    documents = build_documents(departments, courses)

    snapshot = {
        "meta": {
            "seed": config.seed,
            "student_count": config.student_count,
            "faculty_count": config.faculty_per_department * len(departments),
            "admin_count": config.admin_count,
            "document_count": len(documents),
            "synthetic": True,
        },
        "departments": departments,
        "users": users,
        "courses": courses,
        "enrollments": enrollments,
        "exams": exams,
        "marks": marks,
        "attendance": attendance,
        "fees": fees,
        "documents": documents,
    }
    return snapshot
