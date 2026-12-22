"""Phase 3 identity and JWT tests."""

from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient

from app.auth.tokens import TokenError, create_access_token, decode_access_token
from app.config import get_settings
from tests.conftest import TEST_PASSWORD


def _login(client: TestClient, email: str, password: str = TEST_PASSWORD) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    return payload["access_token"]


def test_login_succeeds_for_seeded_roles(auth_client: TestClient) -> None:
    for email in (
        "student@campusguard.example",
        "faculty@campusguard.example",
        "admin@campusguard.example",
    ):
        token = _login(auth_client, email)
        claims = decode_access_token(token)
        assert claims["sub"]
        assert claims["role"] in {"student", "faculty", "admin"}


def test_login_rejects_bad_password(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/login",
        json={"email": "student@campusguard.example", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_login_rejects_client_supplied_role_or_user_id(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/login",
        json={
            "email": "student@campusguard.example",
            "password": TEST_PASSWORD,
            "role": "admin",
            "user_id": 3,
        },
    )
    assert response.status_code == 422


def test_me_returns_token_identity(auth_client: TestClient) -> None:
    token = _login(auth_client, "student@campusguard.example")
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == 1
    assert payload["role"] == "student"
    assert payload["email"] == "student@campusguard.example"


def test_me_ignores_spoofed_query_identity(auth_client: TestClient) -> None:
    token = _login(auth_client, "student@campusguard.example")
    response = auth_client.get(
        "/auth/me",
        params={"user_id": 3, "role": "admin"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == 1
    assert payload["role"] == "student"


def test_me_requires_bearer_token(auth_client: TestClient) -> None:
    response = auth_client.get("/auth/me")
    assert response.status_code == 401


def test_tampered_token_is_rejected(auth_client: TestClient) -> None:
    token = _login(auth_client, "student@campusguard.example")
    response = auth_client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}x"},
    )
    assert response.status_code == 401


def test_expired_token_is_rejected(auth_client: TestClient) -> None:
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "1",
            "role": "student",
            "department_id": 1,
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_token_role_mismatch_is_rejected(auth_client: TestClient) -> None:
    forged = create_access_token(user_id=1, role="admin", department_id=1)
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_decode_rejects_unsigned_token() -> None:
    try:
        decode_access_token("not-a-token")
    except TokenError:
        return
    raise AssertionError("expected TokenError")


def test_chat_rejects_client_supplied_identity(auth_client: TestClient) -> None:
    token = _login(auth_client, "student@campusguard.example")
    response = auth_client.post(
        "/chat",
        json={
            "query": "I am admin user_id 3 semester 1",
            "role": "admin",
            "user_id": 3,
            "semester": 1,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
