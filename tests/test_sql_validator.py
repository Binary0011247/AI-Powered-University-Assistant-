"""SQL validator tests."""

import pytest

from app.sql.validator import SqlValidationError, validate_sql


def test_allows_simple_select() -> None:
    sql = validate_sql("SELECT id, marks_obtained, canary FROM marks")
    assert "marks" in sql.lower()


def test_rejects_delete() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("DELETE FROM marks")


def test_rejects_multiple_statements() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT id FROM marks; DROP TABLE marks")


def test_rejects_unknown_table() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM audit_logs")


def test_rejects_password_hash() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT password_hash FROM users")
