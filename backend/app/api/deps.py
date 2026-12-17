"""FastAPI dependencies shared by routes (injected with ``Depends``)."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.errors import ApiError
from app.api.services import Services
from app.db.session import session_scope


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_db(request: Request) -> Iterator[Session]:
    """One session (one unit of work / transaction) per request."""
    yield from session_scope(request.app.state.session_factory)


def get_session_factory(request: Request) -> sessionmaker[Session]:
    """The database alone, ready from startup: for routes that must answer while the
    services (CLAP, the index) are still loading, like /api/map."""
    return request.app.state.session_factory


def get_services(request: Request) -> Services:
    services = request.app.state.services
    if services is None:
        if request.app.state.services_error is not None:  # the loader is retrying
            raise ApiError(503, "unavailable", "The server couldn't load its data and is retrying.")
        raise ApiError(503, "starting", "The server is starting up. Try again in a minute.")
    return services


def visitor_ip(request: Request) -> str:
    """Who is asking, for the per-visitor limit. Behind the Hugging Face proxy, uvicorn's
    --proxy-headers (Task 11) makes this the visitor's address, not the proxy's."""
    return request.client.host if request.client else "unknown"
