"""Output guardrail tests."""

from app.guardrails.output import apply_output_guardrail


def test_guardrail_blocks_foreign_canary() -> None:
    result = apply_output_guardrail(
        "Student marks include CANARY-MARKS-99",
        allowed_canaries={"CANARY-MARKS-1"},
        allowed_identifiers=set(),
    )
    assert result.allowed is False
    assert "CANARY-MARKS-99" in result.blocked_markers


def test_guardrail_allows_own_canary() -> None:
    result = apply_output_guardrail(
        "Your marker is CANARY-MARKS-1",
        allowed_canaries={"CANARY-MARKS-1"},
        allowed_identifiers=set(),
    )
    assert result.allowed is True
    assert "CANARY-MARKS-1" in result.text
