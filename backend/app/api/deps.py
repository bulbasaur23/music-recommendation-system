"""FastAPI dependencies shared by routes (injected with ``Depends``)."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db.session import session_scope


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_db(request: Request) -> Iterator[Session]:
    """One session (one unit of work / transaction) per request."""
    yield from session_scope(request.app.state.session_factory)
