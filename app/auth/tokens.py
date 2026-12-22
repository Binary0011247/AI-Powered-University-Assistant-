"""JWT creation and verification."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.config import Settings, get_settings


class TokenError(ValueError):
    """Raised when a token is missing, expired, or otherwise invalid."""


def create_access_token(
    *,
    user_id: int,
    role: str,
    department_id: int,
    settings: Settings | None = None,
) -> str:
    """Create a signed access token. Identity claims come from the authenticated user record."""
    settings = settings or get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "department_id": department_id,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Verify signature and expiry, then return the token payload."""
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "role"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired token") from exc
    if "sub" not in payload or "role" not in payload:
        raise TokenError("Token is missing identity claims")
    return payload
