"""Login against seeded user records."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import verify_password
from app.auth.tokens import create_access_token
from app.sql.models import User


def authenticate_user(session: Session, email: str, password: str) -> User | None:
    """Return the user when email and password match an active account."""
    user = session.scalar(select(User).where(User.email == email.lower()))
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def issue_token_for_user(user: User) -> str:
    """Issue a JWT whose identity claims are copied from the user row."""
    return create_access_token(
        user_id=user.id,
        role=user.role,
        department_id=user.department_id,
    )
