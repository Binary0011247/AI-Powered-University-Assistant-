"""Admin-only authorization helpers."""

from fastapi import Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.auth.identity import CurrentUser


def require_admin(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Allow the request only when the verified token belongs to an admin."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return current_user
