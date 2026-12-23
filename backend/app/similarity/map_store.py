"""The song map in Postgres (Task 10): lay the catalog out, store it, keep it fresh.

The worker owns this: every crawl and every eviction ends with `safe_refresh_map`, and
`python -m app.worker map` recomputes by hand. A layout is CPU work (t-SNE: seconds at
5k songs, a few minutes at 50k), so it never runs on a request; the API only reads
`track_map`. A failed refresh is logged and the old map stays: a stale map is better
than a failed crawl.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

import numpy as np
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, sessionmaker

from app.audio.features import FEATURE_VERSION
from app.db.models import FeatureStats, TrackFeatures, TrackMap
from app.similarity.index import SCORING, build_index
from app.similarity.layout import MIN_LAYOUT_SONGS, align_to, fit_unit_box, tsne_layout

logger = logging.getLogger(__name__)

MIN_SHARED_FOR_ALIGNMENT = 3  # fewer songs in both runs: nothing to align on


def _now() -> datetime:
    return datetime.now(UTC)


def map_is_stale(session: Session, feature_version: int = FEATURE_VERSION) -> bool:
    """True if the stored map no longer describes the catalog: no rows, a different
    number of songs, rows from other feature maths, a song stored (or re-ingested) after
    the layout, a song whose closest match was deleted since (its nearest_track_id went
    NULL), other part weights, or z-score stats newer than the layout (new weights or stats
    move every song, so the old positions and closest matches would disagree with the
    recommendations)."""
    songs, newest = session.execute(
        select(func.count(), func.max(TrackFeatures.created_at)).where(
            TrackFeatures.feature_version == feature_version
        )
    ).one()
    rows, computed, other_version, other_scoring, no_match = session.execute(
        select(
            func.count(),
            func.min(TrackMap.computed_at),
            func.count().filter(TrackMap.feature_version != feature_version),
            func.count().filter(TrackMap.scoring.is_distinct_from(SCORING)),
            func.count().filter(TrackMap.nearest_track_id.is_(None)),
        )
    ).one()
    if rows == 0 or rows != songs or other_version or other_scoring or no_match:
        return True
    stats_at = session.scalar(
        select(func.max(FeatureStats.computed_at)).where(
            FeatureStats.feature_version == feature_version
        )
    )
    return any(t is not None and t > computed for t in (newest, stats_at))


def recompute_map(
    sessions: sessionmaker[Session],
    feature_version: int = FEATURE_VERSION,
    *,
    clock: Callable[[], datetime] = _now,
) -> int:
    """Lay out every current song, align to the previous layout, replace `track_map`
    in one transaction. Returns the songs laid out (0, and no rows, below 10 songs)."""
    with sessions() as session:
        songs = session.scalar(
            select(func.count()).where(TrackFeatures.feature_version == feature_version)
        )
    if songs < MIN_LAYOUT_SONGS:
        with sessions.begin() as session:
            session.execute(delete(TrackMap))
        return 0

    index = build_index(sessions, feature_version)
    ids = index.track_ids
    pos = tsne_layout(index.combined_matrix())
    nearest = index.top_match_ids()

    with sessions() as session:
        old = {
            t: (x, y)
            for t, x, y in session.execute(
                select(TrackMap.track_id, TrackMap.x, TrackMap.y).where(
                    TrackMap.feature_version == feature_version
                )
            )
        }
    shared = [i for i, t in enumerate(ids) if int(t) in old]
    if len(shared) >= MIN_SHARED_FOR_ALIGNMENT:
        old_xy = np.array([old[int(ids[i])] for i in shared])
        pos = align_to(pos, old_xy, rows=np.array(shared))
    pos = fit_unit_box(pos)

    computed_at = clock()
    rows = [
        {
            "track_id": int(t),
            "feature_version": feature_version,
            "x": float(x),
            "y": float(y),
            "nearest_track_id": int(n) if n >= 0 else None,
            "computed_at": computed_at,
            "scoring": SCORING,
        }
        for t, (x, y), n in zip(ids, pos, nearest, strict=True)
    ]
    with sessions.begin() as session:
        session.execute(delete(TrackMap))
        session.execute(insert(TrackMap), rows)
    logger.info("song_map_computed", extra={"songs": len(rows), "aligned_on": len(shared)})
    return len(rows)


def refresh_map_if_stale(
    sessions: sessionmaker[Session],
    feature_version: int = FEATURE_VERSION,
    *,
    clock: Callable[[], datetime] = _now,
) -> int:
    """Recompute only if the map no longer describes the catalog. Returns the songs
    laid out, or 0 if it was already up to date (or the catalog is too small)."""
    with sessions() as session:
        stale = map_is_stale(session, feature_version)
    return recompute_map(sessions, feature_version, clock=clock) if stale else 0


def safe_refresh_map(
    sessions: sessionmaker[Session], feature_version: int = FEATURE_VERSION
) -> int:
    """`refresh_map_if_stale` for the end of a crawl or eviction: any failure (out of
    memory, a numerical error, the database) is logged and the old map stays."""
    try:
        return refresh_map_if_stale(sessions, feature_version)
    except Exception:
        logger.exception("map_refresh_failed")
        return 0
