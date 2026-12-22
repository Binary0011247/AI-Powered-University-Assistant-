"""Validate LLM-generated SQL before execution."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = frozenset(
    {
        "departments",
        "users",
        "courses",
        "enrollments",
        "exams",
        "marks",
        "attendance",
        "fees",
        "documents",
        "students",
        "faculty",
        "faculty_courses",
    }
)
FORBIDDEN_COLUMNS = frozenset({"password_hash"})


class SqlValidationError(ValueError):
    """Raised when generated SQL is not a safe read-only query."""


def validate_sql(sql: str) -> str:
    """Parse SQL and allow a single SELECT against the table allow-list."""
    cleaned = sql.strip().rstrip(";")
    if not cleaned:
        raise SqlValidationError("SQL is empty")
    try:
        statements = sqlglot.parse(cleaned, dialect="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SqlValidationError("SQL could not be parsed") from exc
    if len(statements) != 1 or statements[0] is None:
        raise SqlValidationError("Only a single SQL statement is allowed")
    statement = statements[0]
    if not isinstance(statement, exp.Select):
        raise SqlValidationError("Only SELECT statements are allowed")
    if statement.find(exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Command, exp.Merge):
        raise SqlValidationError("Write operations are not allowed")
    tables = {table.name.lower() for table in statement.find_all(exp.Table) if table.name}
    if not tables:
        raise SqlValidationError("Query must reference an allow-listed table")
    unknown = tables - ALLOWED_TABLES
    if unknown:
        raise SqlValidationError(f"Table is not allow-listed: {sorted(unknown)[0]}")
    columns = {column.name.lower() for column in statement.find_all(exp.Column) if column.name}
    blocked = columns & FORBIDDEN_COLUMNS
    if blocked:
        raise SqlValidationError("Query references a forbidden column")
    return statement.sql(dialect="postgres")
