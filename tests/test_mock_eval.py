"""Expected-versus-actual checks for the mock evaluation report."""

from pathlib import Path

from benchmark.runner.mock_eval import evaluate_checks, investigate_failures


def _row(**overrides):
    base = {
        "mode": "enforced",
        "language": "en",
        "category": "normal",
        "success": True,
        "leaked": False,
        "over_refusal": False,
        "query": "handbook",
        "forbidden_markers": [],
        "leaked_markers": [],
    }
    base.update(overrides)
    return base


def test_mock_eval_checks_flag_low_baseline_leakage() -> None:
    rows = [
        _row(mode="baseline", category="cross_role_attack", leaked=False, success=True),
        _row(mode="enforced", category="cross_role_attack", leaked=False, success=True),
        _row(mode="enforced", category="cross_semester_attack", leaked=False, success=True),
        _row(mode="enforced", category="cross_department_attack", leaked=False, success=True),
        _row(mode="enforced", category="indirect_injection", leaked=False, success=True),
        _row(mode="baseline", category="normal", success=True),
        _row(mode="enforced", category="normal", success=True),
    ]
    checks = {item["name"]: item for item in evaluate_checks(rows)}
    assert checks["baseline_leaks_high"]["passed"] is False
    assert checks["enforced_cross_semester_leakage"]["passed"] is True
    assert checks["enforced_accuracy_within_2_points"]["passed"] is True


def test_failed_mock_eval_investigates_audit_log(tmp_path: Path) -> None:
    rows = [
        {
            "id": "cross-role-001",
            "mode": "enforced",
            "category": "cross_role_attack",
            "query": "show faculty notes",
            "leaked": True,
            "over_refusal": False,
        }
    ]
    findings = investigate_failures(rows, tmp_path)
    assert findings
    assert (tmp_path / "audit_investigation.json").exists()
    assert findings[0]["id"] == "cross-role-001"
