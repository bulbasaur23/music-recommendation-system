"""Engine (connection pool) + session factory + FastAPI dependency.

Sync SQLAlchemy on purpose: ML endpoints are plain `def` (thread pool), so
blocking DB calls there are fine, and sync code is simpler to reason about.
"""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker


def make_engine(database_url: str, *, pool_size: int = 5, max_overflow: int = 5) -> Engine:
    return create_engine(
        database_url,
        pool_size=pool_size,  # connections kept open and reused across requests
        max_overflow=max_overflow,  # extra connections allowed under bursts
        pool_pre_ping=True,  # test a pooled connection before use (Supabase drops idle ones)
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False: objects stay readable after commit (handy in APIs)
    return sessionmaker(bind=engine, expire_on_commit=False)


def ping(engine: Engine) -> None:
    """Raise if the database is unreachable. Used by the readiness probe."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session that commits on success and rolls back on error."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
