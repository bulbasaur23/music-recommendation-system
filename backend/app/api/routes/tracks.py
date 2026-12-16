"""POST /api/tracks/{track_id}/preview: repair a preview link that stopped playing (Task 9).

Called by the page only when the player fails. Apple's preview links can change; we
check the stored one with one small request to the audio server, and only if it's
broken spend an iTunes lookup for the current one. A song iTunes no longer has is
marked (`preview_missing_at`): still recommendable, shown without a player.
"""

import logging
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi import Path as PathParam

from app.api.deps import get_services, visitor_ip
from app.api.errors import ApiError, itunes_limited
from app.api.schemas import PreviewOut
from app.api.services import Services
from app.db.models import Track
from app.itunes.client import ItunesError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["songs"])


@router.post("/tracks/{track_id}/preview", response_model=PreviewOut)
def refresh_preview(
    track_id: Annotated[int, PathParam(gt=0)],
    services: Annotated[Services, Depends(get_services)],
    visitor: Annotated[str, Depends(visitor_ip)],
) -> PreviewOut:
    with services.sessions() as session:  # short read; closed before any network call
        track = session.get(Track, track_id)
        if track is None:
            raise ApiError(404, "not_found", "We couldn't find that song.")
        stored, missing, itunes_id = (
            track.preview_url,
            track.preview_missing_at,
            track.itunes_track_id,
        )

    now = services.clock()
    recheck = timedelta(hours=services.settings.preview_recheck_hours)
    if missing is not None and now - missing < recheck:
        return PreviewOut(preview_url=None)  # looked up recently: don't spend iTunes again

    try:
        if missing is None and services.itunes.preview_is_live(stored):
            return PreviewOut(preview_url=stored)
        if not services.itunes_limiter.allow(visitor):  # a lookup spends the shared budget
            raise itunes_limited()
        song = services.itunes.lookup_one(itunes_id)
        if song is not None and str(song.preview_url) == stored and missing is None:
            song = None  # iTunes still lists the link that just failed: treat it as gone
    except ItunesError as exc:
        logger.warning("preview_refresh_failed", extra={"track_id": track_id, "error": str(exc)})
        raise ApiError(
            503, "itunes_unavailable", "We couldn't reach iTunes. Try again in a minute."
        ) from None

    url = services.ingestor.save_preview(track_id, song, now)
    logger.info("preview_refreshed", extra={"track_id": track_id, "found": url is not None})
    return PreviewOut(preview_url=url)
