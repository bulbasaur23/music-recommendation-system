"""GET /api/map: the song map for the hero (Task 10).

It needs only the database, never the services (CLAP, the index): the map is the
first thing a visitor sees, so it must draw while the server is still loading.
Plain `def`: the query runs in the thread pool.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_session_factory
from app.api.schemas import MapOut
from app.worker.evict import EvictSettings

router = APIRouter(tags=["map"])

CACHE_CONTROL = "public, max-age=300"  # browsers/CDNs may reuse it for 5 minutes


@router.get("/map", response_model=MapOut)
def song_map(
    request: Request,
    response: Response,
    sessions: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> MapOut:
    settings = request.app.state.settings
    with sessions() as session:
        out = request.app.state.map_cache.get(
            session,
            settings.map_sample_size,
            datetime.now(UTC),
            EvictSettings.from_settings(settings),
        )
    response.headers["Cache-Control"] = CACHE_CONTROL
    return out
