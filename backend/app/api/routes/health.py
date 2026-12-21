"""Health probes.

- Liveness  ``/api/health``: is the process up and answering HTTP?
- Readiness ``/api/ready``:  can it serve real traffic (database reachable, CLAP and
  the similarity index loaded)?
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.api.deps import get_engine
from app.core.config import Settings, get_settings
from app.db.session import ping

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    database: Literal["ok", "unreachable"]
    services: Literal["loaded", "loading", "failed"]  # CLAP + similarity index (Task 9)
    release: str  # the commit this process runs (MUSICREC_RELEASE), "" when unset


def _services_state(request: Request) -> str:
    if request.app.state.services is not None:
        return "loaded"
    return "failed" if request.app.state.services_error is not None else "loading"


@router.get("/health", response_model=HealthResponse)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    return HealthResponse(status="ok", version=__version__, environment=settings.environment)


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse, "description": "Not ready (yet)"}},
)
def ready(
    request: Request,
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    services = _services_state(request)
    try:
        ping(engine)
        database = "ok"
    except SQLAlchemyError as exc:
        logger.warning("readiness_failed", extra={"error": type(exc).__name__})
        database = "unreachable"
    body = {"database": database, "services": services, "release": settings.release}
    if database != "ok" or services != "loaded":
        return JSONResponse(status_code=503, content={"status": "not_ready", **body})
    return ReadyResponse(status="ready", **body)
