"""The /api/map answer, built once per layout (Task 10).

Building it reads up to `map_sample_size` rows and joins tracks + artists: cheap, but
not something to redo on every page load. The cache key: the layout (count + time), the
catalog's size, the sample size, and a 10-minute time slot. The slot covers what the
counts can't see (a title, artwork or tour flag that changed, the tour's "charted in the
last 14 days" rule moving on) without a rebuild on every request.
"""

import threading
from datetime import datetime, timedelta

from sqlalchemy import Text, and_, case, cast, func, or_, select
from sqlalchemy.orm import Session

from app.api.schemas import MapOut, MapSongs
from app.audio.features import FEATURE_VERSION
from app.db.models import Artist, Track, TrackFeatures, TrackMap
from app.worker.evict import EvictSettings, protected_condition

DECIMALS = 4  # 0.0001 of the map's width: well under a pixel on any screen
REFRESH_EVERY = timedelta(
    minutes=10
)  # song edits (titles, artwork, tour flags) show up within this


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
        # One request at a time checks (and if needed rebuilds) the answer. A request that
        # arrives meanwhile gets the previous answer at once instead of queueing: queued
        # requests would each hold a pooled DB connection for the length of the rebuild.
        # Only the very first request (nothing to serve yet) has to wait.
        if not self._lock.acquire(blocking=self._value is None):
            return self._value
        try:
            # The key is read under the lock, so the answer stored is always built from
            # the same rows the key describes.
            total = session.scalar(
                select(func.count()).where(TrackFeatures.feature_version == FEATURE_VERSION)
            )
            laid_out, computed_at = session.execute(
                select(func.count(), func.max(TrackMap.computed_at)).where(
                    TrackMap.feature_version == FEATURE_VERSION
                )
            ).one()
            slot = int(now.timestamp() // REFRESH_EVERY.total_seconds())
            key = (total, laid_out, computed_at, sample_size, slot)
            if key != self._key:
                self._value, laid_out = _build(session, total, computed_at, sample_size, now, cfg)
                # A layout committed between the check above and the build: the build saw
                # the new one, so remember the key it describes, not the one checked.
                self._key = (self._value.total, laid_out, self._value.computed_at, *key[3:])
            return self._value
        finally:
            self._lock.release()


def _build(
    session: Session,
    total: int,
    computed_at: datetime | None,
    sample_size: int,
    now: datetime,
    cfg: EvictSettings,
) -> tuple[MapOut, int]:
    """The answer and how many songs are laid out. The layout's time and the catalog's
    size are read in the same statement as the points (one snapshot), so a layout that
    commits mid-request can't pair new points with the old time. `total` and
    `computed_at` are only used when nothing is laid out."""
    # Which songs make the sample, in priority order:
    # 1. every tour song (famous top 10, charting now): the hero's tour visits them;
    # 2. other protected songs (new releases, user-added), but at most half the sample,
    #    so a flood of new releases can't turn the map into a new-releases map;
    # 3. the rest of the catalog;
    # 4. protected songs over that cap, only if the catalog has nothing else left.
    # Inside each tier, md5 of the id gives a stable mix (the same every time, unlike
    # random()), so the map doesn't reshuffle between page loads.
    tour = func.coalesce(tour_condition(now, cfg), False)
    protected = func.coalesce(protected_condition(now, cfg), False)
    mix = func.md5(cast(Track.id, Text))
    ranked = (
        select(
            TrackMap.track_id,
            TrackMap.x,
            TrackMap.y,
            TrackMap.nearest_track_id,
            Track.title,
            Track.artist,
            Track.artwork_url,
            Track.itunes_genre,
            tour.label("tour"),
            protected.label("protected"),
            mix.label("mix"),
            func.row_number().over(partition_by=(tour, protected), order_by=mix).label("nth"),
            func.max(TrackMap.computed_at).over().label("layout_at"),
            func.count().over().label("laid_out"),
            select(func.count())
            .where(TrackFeatures.feature_version == FEATURE_VERSION)
            .scalar_subquery()
            .label("total"),
        )
        .join(Track, Track.id == TrackMap.track_id)
        .outerjoin(Artist, Artist.itunes_artist_id == Track.ranked_for_artist_id)
        .where(TrackMap.feature_version == FEATURE_VERSION)
        .subquery()
    )
    tier = case(
        (ranked.c.tour, 0),
        (and_(ranked.c.protected, ranked.c.nth <= sample_size // 2), 1),
        (ranked.c.protected, 3),
        else_=2,
    )
    rows = session.execute(
        select(*list(ranked.c)[:9], ranked.c.layout_at, ranked.c.laid_out, ranked.c.total)
        .order_by(tier, ranked.c.mix)
        .limit(sample_size)
    ).all()
    laid_out = 0
    if rows:
        computed_at, laid_out, total = rows[0][9:]
    columns = list(zip(*(r[:9] for r in rows), strict=True)) if rows else [()] * 9
    out = MapOut(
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
    return out, laid_out
