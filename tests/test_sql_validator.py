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


def test_rejects_comment_hidden_statement() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT id FROM marks; -- hide\nDROP TABLE marks")
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT id FROM marks; /* hide */ DROP TABLE marks")


def test_rejects_unknown_table() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM audit_logs")


def test_rejects_password_hash() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT password_hash FROM users")


def test_rejects_pg_read_file() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT pg_read_file('/etc/passwd') FROM marks")
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM marks WHERE id IN (SELECT pg_read_file('x'))")


def test_rejects_other_dangerous_functions() -> None:
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT pg_sleep(1) FROM marks")
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT current_setting('app.current_role') FROM marks")
