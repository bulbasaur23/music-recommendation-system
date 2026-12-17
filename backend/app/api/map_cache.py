"""The /api/map answer, built once per layout (Task 10).

Building it reads up to `map_sample_size` rows and joins tracks + artists: cheap, but
not something to redo on every page load. The answer only changes when the worker
writes a new layout, the catalog's size changes, or the day changes (the tour's
"charted in the last 14 days" rule), so that is the cache key.
"""

import threading
from datetime import datetime, timedelta

from sqlalchemy import Text, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.schemas import MapOut, MapSongs
from app.audio.features import FEATURE_VERSION
from app.db.models import Artist, Track, TrackFeatures, TrackMap
from app.worker.evict import EvictSettings, protected_condition

DECIMALS = 4  # 0.0001 of the map's width: well under a pixel on any screen


def tour_condition(now: datetime, cfg: EvictSettings):
    """Songs the hero's tour visits: famous artists' top 10, and songs charting now."""
    return or_(
        and_(
            Track.artist_rank.is_not(None),
            Track.artist_rank <= cfg.protect_famous_top_songs,
            Artist.famous.is_(True),
        ),
        and_(
            Track.last_charted_at.is_not(None),
            Track.last_charted_at >= now - timedelta(days=cfg.protect_charted_days),
        ),
    )


class MapCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._key: tuple | None = None
        self._value: MapOut | None = None

    def get(self, session: Session, sample_size: int, now: datetime, cfg: EvictSettings) -> MapOut:
        total = session.scalar(
            select(func.count()).where(TrackFeatures.feature_version == FEATURE_VERSION)
        )
        laid_out, computed_at = session.execute(
            select(func.count(), func.max(TrackMap.computed_at)).where(
                TrackMap.feature_version == FEATURE_VERSION
            )
        ).one()
        key = (total, laid_out, computed_at, sample_size, now.date())
        with self._lock:  # one rebuild at a time; everyone else gets the result
            if key != self._key:
                self._value = _build(session, total, computed_at, sample_size, now, cfg)
                self._key = key
            return self._value


def _build(
    session: Session,
    total: int,
    computed_at: datetime | None,
    sample_size: int,
    now: datetime,
    cfg: EvictSettings,
) -> MapOut:
    rows = session.execute(
        select(
            TrackMap.track_id,
            TrackMap.x,
            TrackMap.y,
            TrackMap.nearest_track_id,
            Track.title,
            Track.artist,
            Track.artwork_url,
            Track.itunes_genre,
            func.coalesce(tour_condition(now, cfg), False),
        )
        .join(Track, Track.id == TrackMap.track_id)
        .outerjoin(Artist, Artist.itunes_artist_id == Track.ranked_for_artist_id)
        .where(TrackMap.feature_version == FEATURE_VERSION)
        # Songs eviction protects first (charting, new, user-added, famous top 10), then a
        # stable mix: md5 of the id is the same order every time, unlike random().
        .order_by(
            func.coalesce(protected_condition(now, cfg), False).desc(),
            func.md5(cast(Track.id, Text)),
        )
        .limit(sample_size)
    ).all()
    columns = list(zip(*rows, strict=True)) if rows else [()] * 9
    return MapOut(
        total=total,
        computed_at=computed_at,
        songs=MapSongs(
            id=list(columns[0]),
            x=[round(v, DECIMALS) for v in columns[1]],
            y=[round(v, DECIMALS) for v in columns[2]],
            nearest=list(columns[3]),
            title=list(columns[4]),
            artist=list(columns[5]),
            artwork_url=list(columns[6]),
            itunes_genre=list(columns[7]),
            tour=[bool(v) for v in columns[8]],
        ),
    )
