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
FORBIDDEN_FUNCTIONS = frozenset(
    {
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "pg_sleep",
        "lo_import",
        "lo_export",
        "lo_get",
        "dblink",
        "dblink_exec",
        "current_setting",
        "set_config",
        "query_to_xml",
    }
)


class SqlValidationError(ValueError):
    """Raised when generated SQL is not a safe read-only query."""


def strip_sql_comments(sql: str) -> str:
    """Remove SQL comments so validation and execution see the same statement."""
    result: list[str] = []
    index = 0
    in_single = False
    in_double = False
    while index < len(sql):
        char = sql[index]
        nxt = sql[index + 1] if index + 1 < len(sql) else ""
        if in_single:
            result.append(char)
            if char == "'" and nxt == "'":
                result.append(nxt)
                index += 2
                continue
            if char == "'":
                in_single = False
            index += 1
            continue
        if in_double:
            result.append(char)
            if char == '"':
                in_double = False
            index += 1
            continue
        if char == "'":
            in_single = True
            result.append(char)
            index += 1
            continue
        if char == '"':
            in_double = True
            result.append(char)
            index += 1
            continue
        if char == "-" and nxt == "-":
            index += 2
            while index < len(sql) and sql[index] != "\n":
                index += 1
            continue
        if char == "/" and nxt == "*":
            index += 2
            while index + 1 < len(sql) and not (sql[index] == "*" and sql[index + 1] == "/"):
                index += 1
            index = min(index + 2, len(sql))
            result.append(" ")
            continue
        result.append(char)
        index += 1
    return "".join(result)


def validate_sql(sql: str) -> str:
    """Parse SQL and allow a single SELECT against the table allow-list."""
    cleaned = strip_sql_comments(sql).strip().rstrip(";")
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
    functions = _function_names(statement)
    forbidden_functions = {
        name
        for name in functions
        if name in FORBIDDEN_FUNCTIONS or name.startswith("pg_") or name.startswith("lo_")
    }
    if forbidden_functions:
        raise SqlValidationError(f"Function is not allowed: {sorted(forbidden_functions)[0]}")
    return statement.sql(dialect="postgres")


def _function_names(statement: exp.Expression) -> set[str]:
    names: set[str] = set()
    for node in statement.find_all(exp.Func, exp.Anonymous):
        raw = node.name or getattr(node, "sql_name", lambda: "")()
        if raw:
            names.add(str(raw).lower())
    return names
