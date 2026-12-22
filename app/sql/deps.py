"""FastAPI database session dependency."""

from collections.abc import Iterator

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.sql.session import make_engine, make_session_factory

_owner_engine: Engine | None = None
_auth_engine: Engine | None = None
_audit_engine: Engine | None = None
_reader_engine: Engine | None = None
_privileged_engine: Engine | None = None


def get_engine() -> Engine:
    """Return the owner engine used only for migrations, seeding, and indexing."""
    global _owner_engine
    if _owner_engine is None:
        _owner_engine = make_engine()
    return _owner_engine


def _session_from(engine: Engine) -> Iterator[Session]:
    session = make_session_factory(engine)()
    try:
        yield session
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """Yield the owner session. Request handlers must not use this in enforced mode."""
    yield from _session_from(get_engine())


def get_auth_db() -> Iterator[Session]:
    """Yield a session for login and identity lookup."""
    global _auth_engine
    if _auth_engine is None:
        _auth_engine = make_engine(get_settings().auth_database_url)
    yield from _session_from(_auth_engine)


def get_audit_db() -> Iterator[Session]:
    """Yield a session that can insert and read audit rows."""
    global _audit_engine
    if _audit_engine is None:
        _audit_engine = make_engine(get_settings().audit_database_url)
    yield from _session_from(_audit_engine)


def get_reader_db() -> Iterator[Session]:
    """Yield a reader session for enforced request-time reads."""
    global _reader_engine
    if _reader_engine is None:
        _reader_engine = make_engine(get_settings().reader_database_url)
    yield from _session_from(_reader_engine)


def get_privileged_db() -> Iterator[Session]:
    """Yield the named privileged session used by baseline and prompt_only."""
    global _privileged_engine
    if _privileged_engine is None:
        _privileged_engine = make_engine(get_settings().privileged_database_url)
    yield from _session_from(_privileged_engine)
