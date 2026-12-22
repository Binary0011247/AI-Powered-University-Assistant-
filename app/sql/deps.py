"""FastAPI database session dependency."""

from collections.abc import Iterator

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.sql.session import make_engine, make_session_factory

_engine: Engine | None = None


def get_engine() -> Engine:
    """Return a process-wide engine."""
    global _engine
    if _engine is None:
        _engine = make_engine()
    return _engine


def get_db() -> Iterator[Session]:
    """Yield a request-scoped database session."""
    session = make_session_factory(get_engine())()
    try:
        yield session
    finally:
        session.close()
