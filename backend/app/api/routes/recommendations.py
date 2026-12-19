"""GET /api/recommendations: the top k songs like a catalog song or an analysis (Task 9).

Milliseconds: one matrix-vector product per enabled group over the in-memory index.
The page calls it again whenever a switch changes; nothing is re-analysed.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_services
from app.api.errors import ApiError
from app.api.queries import (
    feature_raw,
    map_computed_at,
    map_points,
    profile_out,
    song_out,
    songs_by_id,
    touch_last_used,
)
from app.api.schemas import RecommendationOut, RecommendationsOut
from app.api.services import Services
from app.db.models import FEATURE_GROUPS
from app.similarity.index import TrackNotIndexedError, validate_groups
from app.similarity.profile import trait_values

logger = logging.getLogger(__name__)
router = APIRouter(tags=["songs"])


def _parse_groups(groups: str | None) -> tuple[str, ...]:
    if groups is None:
        return FEATURE_GROUPS
    names = [g.strip() for g in groups.split(",") if g.strip()]
    try:
        return validate_groups(names)
    except ValueError as exc:
        raise ApiError(422, "invalid", f"groups: {exc}") from None


@router.get("/recommendations", response_model=RecommendationsOut)
def recommendations(
    services: Annotated[Services, Depends(get_services)],
    track_id: Annotated[int | None, Query(gt=0)] = None,
    analysis_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    groups: Annotated[str | None, Query(description="comma-separated, default all six")] = None,
    k: Annotated[int, Query(ge=1, le=50)] = 10,
    touch: Annotated[
        bool, Query(description="false: don't count this as use (the hero's own tour)")
    ] = True,
) -> RecommendationsOut:
    if (track_id is None) == (analysis_id is None):
        raise ApiError(422, "invalid", "Give exactly one of track_id and analysis_id.")
    enabled = _parse_groups(groups)
    index = services.index.current  # one immutable snapshot for this request

    if track_id is not None:
        try:
            hits = index.similar_to_track(track_id, groups=enabled, k=k)
        except TrackNotIndexedError:
            # Search reads the database, so it can offer a song a crawl stored since the
            # last index check. Add it now (a no-op if it isn't in the catalog) and retry.
            services.index.add_tracks([track_id])
            index = services.index.current
            try:
                hits = index.similar_to_track(track_id, groups=enabled, k=k)
            except TrackNotIndexedError:
                raise ApiError(404, "not_found", "We couldn't find that song.") from None
    else:
        entry = services.cache.entry(analysis_id)  # one read: groups and raw together
        if entry is None:
            raise ApiError(404, "expired", "That analysis has expired. Analyse the song again.")
        hits = index.similar_to_features(entry.groups, groups=enabled, k=k)
        asked_values = trait_values(entry.groups)
        asked_raw = entry.raw

    with services.sessions() as session:
        asked = [track_id] if track_id is not None else []
        tracks = songs_by_id(session, [h.track_id for h in hits] + asked)
        points = map_points(session, tracks)
        layout_at = map_computed_at(session)
        raws = feature_raw(session, tracks)

        def profile_of(tid: int):
            values = index.traits_of(tid)
            return profile_out(values, index.trait_percentiles(values), raws.get(tid))

        query = (
            song_out(tracks[track_id], points.get(track_id))
            if track_id is not None and track_id in tracks
            else None
        )
        results = [
            RecommendationOut(
                song=song_out(tracks[h.track_id], points.get(h.track_id)),
                score=h.score,
                breakdown=h.breakdown,
                profile=profile_of(h.track_id),
            )
            for h in hits
            if h.track_id in tracks  # evicted since the index was built: skip it
        ]
        # Eviction keeps what visitors use: the song asked about and every song shown.
        if touch:
            used = [r.song.track_id for r in results] + ([track_id] if track_id else [])
            touch_last_used(session, used, services.clock())
            session.commit()
        if track_id is not None:
            query_profile = profile_of(track_id) if track_id in tracks else None
        else:
            query_profile = profile_out(
                asked_values, index.trait_percentiles(asked_values), asked_raw
            )
    return RecommendationsOut(
        results=results,
        groups=list(enabled),
        query=query,
        query_profile=query_profile,
        map_computed_at=layout_at,
    )
