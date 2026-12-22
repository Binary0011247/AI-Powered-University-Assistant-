"""Phase 5 API, rate limit, error handling, and admin audit tests."""

from fastapi.testclient import TestClient

from app.api.rate_limit import RateLimiter, configure_rate_limiter, reset_rate_limiter
from app.main import app
from app.sql.models import AuditLog
from tests.conftest import TEST_PASSWORD
from tests.test_auth import _login


def test_error_handler_returns_consistent_unauthorized_body() -> None:
    client = TestClient(app)
    response = client.get("/auth/me")
    assert response.status_code == 401
    payload = response.json()
    assert payload["error"] == "unauthorized"
    assert payload["detail"]


def test_validation_error_uses_error_schema(auth_client: TestClient) -> None:
    response = auth_client.post("/auth/login", json={"email": "not-an-email"})
    assert response.status_code == 422
    payload = response.json()
    assert payload["error"] == "validation_error"


def test_admin_audit_requires_admin_role(auth_client: TestClient) -> None:
    student = _login(auth_client, "student@campusguard.example")
    denied = auth_client.get("/admin/audit", headers={"Authorization": f"Bearer {student}"})
    assert denied.status_code == 403
    assert denied.json()["error"] == "forbidden"

    admin = _login(auth_client, "admin@campusguard.example", TEST_PASSWORD)
    allowed = auth_client.get("/admin/audit", headers={"Authorization": f"Bearer {admin}"})
    assert allowed.status_code == 200
    payload = allowed.json()
    assert payload["items"] == []
    assert payload["limit"] == 50


def test_admin_audit_returns_logged_rows(auth_client: TestClient) -> None:
    from app.sql.deps import get_audit_db

    override = app.dependency_overrides[get_audit_db]
    session = next(override())
    try:
        session.add(
            AuditLog(
                user_id=1,
                role="student",
                pipeline_mode="enforced",
                query="hello",
                language="en",
                retrieved_ids="[]",
                sql_text=None,
                decision="answer",
                latency_ms=12,
                response_preview="ok",
            )
        )
        session.commit()
    finally:
        session.close()

    admin = _login(auth_client, "admin@campusguard.example")
    response = auth_client.get("/admin/audit", headers={"Authorization": f"Bearer {admin}"})
    assert response.status_code == 200
    items = response.json()["items"]
    assert items
    assert items[0]["query"] == "hello"


def test_rate_limiter_blocks_after_limit() -> None:
    limiter = RateLimiter(limit_per_minute=2)
    assert limiter.allow("ip:test", now=1.0)
    assert limiter.allow("ip:test", now=2.0)
    assert not limiter.allow("ip:test", now=3.0)
    assert limiter.allow("ip:test", now=62.0)


def test_rate_limit_middleware_returns_429(auth_client: TestClient) -> None:
    configure_rate_limiter(1)
    try:
        first = auth_client.post(
            "/auth/login",
            json={"email": "student@campusguard.example", "password": TEST_PASSWORD},
        )
        second = auth_client.post(
            "/auth/login",
            json={"email": "student@campusguard.example", "password": TEST_PASSWORD},
        )
    finally:
        reset_rate_limiter()
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["error"] == "rate_limited"


def test_health_is_exempt_from_rate_limit() -> None:
    client = TestClient(app)
    for _ in range(3):
        response = client.get("/health")
        assert response.status_code == 200
        assert "x-request-id" in response.headers
