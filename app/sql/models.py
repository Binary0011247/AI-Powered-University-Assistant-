"""SQLAlchemy models. Full university schema is added in Phase 2."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""
