"""GET /api/search: the catalog first, iTunes when it has fewer than 5 matches (Task 9).

Plain `def`: it runs in FastAPI's thread pool, so the blocking DB and iTunes calls
never stall the event loop.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_services, visitor_ip
from app.api.errors import ApiError, itunes_limited
from app.api.queries import catalog_by_key, map_points, search_catalog, song_out
from app.api.schemas import SearchOut
from app.api.services import Services
from app.itunes.client import ItunesError
from app.similarity.catalog import song_key

logger = logging.getLogger(__name__)
router = APIRouter(tags=["songs"])

ITUNES_RESULTS = 10


@router.get("/search", response_model=SearchOut)
def search(
    q: Annotated[str, Query(min_length=2, max_length=100)],
    services: Annotated[Services, Depends(get_services)],
    visitor: Annotated[str, Depends(visitor_ip)],
) -> SearchOut:
    q = q.strip()
    if len(q) < 2:
        raise ApiError(422, "invalid", "q: type at least 2 characters.")

    with services.sessions() as session:
        matches = search_catalog(session, q)
        points = map_points(session, (t.id for t in matches))
        catalog, seen = [], set()
        for track in matches:  # one row per song: drop other releases of a listed song
            key = song_key(track.artist, track.title)
            if key not in seen:
                seen.add(key)
                catalog.append(song_out(track, points.get(track.id)))

    # The session is closed here: a slow iTunes call never holds a pooled connection.
    itunes, itunes_failed, limited = [], False, False
    if len(catalog) < services.settings.search_min_catalog_matches:
        candidates = []
        if not services.itunes_limiter.allow(visitor):  # the 20/min budget is shared
            limited = True
        else:
            try:
                candidates = services.itunes.search(q, limit=ITUNES_RESULTS)
            except ItunesError as exc:
                logger.warning("search_itunes_failed", extra={"error": type(exc).__name__})
                itunes_failed = True
        if candidates:
            with services.sessions() as session:
                stored = catalog_by_key(session, candidates)
                points = map_points(session, (t.id for t in stored.values()))
                for song in candidates:
                    key = song_key(song.artist, song.title)
                    if key in seen:
                        continue
                    seen.add(key)
                    if key in stored:  # a release of a stored song: offer the catalog row
                        catalog.append(song_out(stored[key], points.get(stored[key].id)))
                    else:
                        itunes.append(song_out(song))

    if not catalog and not itunes:
        if limited:
            raise itunes_limited()
        if itunes_failed:
            raise ApiError(
                503, "itunes_unavailable", "We couldn't reach iTunes. Try again in a minute."
            )
        raise ApiError(404, "not_found", "We couldn't find that song.")
    return SearchOut(catalog=catalog, itunes=itunes)
