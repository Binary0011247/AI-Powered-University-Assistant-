"""Password hashing for synthetic seed users."""

import bcrypt


def hash_password(password: str) -> str:
    """Hash a password with bcrypt. Synthetic users share one documented password."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Return True if the password matches the stored hash."""
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
