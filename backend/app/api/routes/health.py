"""Health probes.

- Liveness  ``/api/health``: is the process up and answering HTTP?
- Readiness ``/api/ready``:  can it serve real traffic (database reachable)?
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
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


@router.get("/health", response_model=HealthResponse)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    return HealthResponse(status="ok", version=__version__, environment=settings.environment)


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse, "description": "Database unreachable"}},
)
def ready(engine: Annotated[Engine, Depends(get_engine)]):
    try:
        ping(engine)
    except SQLAlchemyError as exc:
        logger.warning("readiness_failed", extra={"error": type(exc).__name__})
        return JSONResponse(
            status_code=503, content={"status": "not_ready", "database": "unreachable"}
        )
    return ReadyResponse(status="ready", database="ok")
