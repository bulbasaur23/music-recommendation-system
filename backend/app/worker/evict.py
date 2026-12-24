"""Eviction (Task 8b): keep the catalog under its cap, least recently used first.

The catalog lives on a 500 MB free database, so it has a fixed size (`catalog_cap`
songs). Above 95% of the cap, the crawl deletes songs down to 90%: the ones whose
last use (search hit, query or recommendation; Task 9 records it) or, never used,
whose addition is oldest. The 5% gap between the two thresholds stops eviction from
running on every crawl (hysteresis).

Never evicted: songs on a chart in the last 14 days, released in the last 90 days,
added by a user in the last 30 days, and each famous artist's top 10 (on a quiet
site nothing is "used", so least-recently-used would otherwise mean "oldest added",
and the famous artists' classics are added first).

Evicted ids go to `evicted_tracks`: the back catalog skips them for 180 days so a
song is not deleted and re-added in a loop. Deleting a track deletes its features
(ON DELETE CASCADE).
"""

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, not_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.audio.features import FEATURE_VERSION
from app.core.config import Settings
from app.db.models import Artist, EvictedTrack, Track, TrackFeatures

logger = logging.getLogger(__name__)

DELETE_BATCH = 1_000  # tracks per transaction: short locks, bounded WAL per commit
SAMPLE_SIZE = 10


@dataclass(frozen=True)
class EvictSettings:
    catalog_cap: int = 80_000
    evict_start_fraction: float = 0.95
    evict_target_fraction: float = 0.90
    protect_charted_days: int = 14
    protect_recent_release_days: int = 90
    protect_user_add_days: int = 30
    protect_famous_top_songs: int = 10
    db_size_budget_mb: int = 500  # Supabase free tier; the crawl warns above 90%

    @classmethod
    def from_settings(cls, settings: Settings) -> "EvictSettings":
        return cls(**{name: getattr(settings, name) for name in cls.__dataclass_fields__})


@dataclass
class EvictionReport:
    catalog_before: int = 0  # songs at the current feature version
    evicted: int = 0  # deleted (or, on a dry run, that would be)
    target: int = 0  # songs to keep: floor(target_fraction x cap)
    short_by: int = 0  # songs that should have gone but were all protected
    sample: list[str] = field(default_factory=list)  # first "artist - title"s evicted


def evict(
    sessions: sessionmaker[Session],
    *,
    now: datetime,
    cfg: EvictSettings,
    feature_version: int = FEATURE_VERSION,
    dry_run: bool = False,
) -> EvictionReport:
    """Trim the catalog to `target` songs if it is over the start threshold."""
    with sessions() as session:
        n = session.scalar(
            select(func.count())
            .select_from(TrackFeatures)
            .where(TrackFeatures.feature_version == feature_version)
        )
    report = EvictionReport(
        catalog_before=n, target=math.floor(cfg.evict_target_fraction * cfg.catalog_cap)
    )
    if n <= cfg.evict_start_fraction * cfg.catalog_cap:
        return report

    need = n - report.target
    with sessions() as session:
        victims = session.execute(
            select(Track.id, Track.itunes_track_id, Track.artist, Track.title)
            .join(TrackFeatures)
            .outerjoin(Artist, Artist.itunes_artist_id == Track.ranked_for_artist_id)
            .where(TrackFeatures.feature_version == feature_version)
            .where(not_(protected_condition(now, cfg)))
            .order_by(func.coalesce(Track.last_used_at, Track.created_at), Track.id)
            .limit(need)
        ).all()

    report.evicted = len(victims)
    report.short_by = need - len(victims)
    report.sample = [f"{v.artist} - {v.title}" for v in victims[:SAMPLE_SIZE]]
    if report.short_by:
        logger.warning(
            "eviction_short",
            extra={"needed": need, "evictable": len(victims), "catalog": n},
        )
    if not dry_run:
        for start in range(0, len(victims), DELETE_BATCH):
            delete_tracks(sessions, victims[start : start + DELETE_BATCH], now)
    logger.info(
        "eviction",
        extra={"catalog": n, "evicted": report.evicted, "dry_run": dry_run},
    )
    return report


def protected_condition(now: datetime, cfg: EvictSettings):
    """SQL condition for songs that are never evicted.

    Every branch is false (never NULL) for missing values: NOT over a NULL is NULL,
    which would silently make an unprotected song unevictable.
    """
    return or_(
        and_(
            Track.last_charted_at.is_not(None),
            Track.last_charted_at >= now - timedelta(days=cfg.protect_charted_days),
        ),
        and_(
            Track.release_date.is_not(None),
            Track.release_date >= (now - timedelta(days=cfg.protect_recent_release_days)).date(),
        ),
        and_(
            Track.source == "on_demand",
            Track.created_at >= now - timedelta(days=cfg.protect_user_add_days),
        ),
        and_(
            Track.artist_rank.is_not(None),
            Track.artist_rank <= cfg.protect_famous_top_songs,
            Artist.famous.is_(True),  # IS TRUE: false (not NULL) when no artist joined
        ),
    )


def delete_tracks(sessions: sessionmaker[Session], victims, now: datetime) -> None:
    """One transaction: record the ids, then delete the tracks (features cascade)."""
    with sessions.begin() as session:
        stmt = insert(EvictedTrack).values(
            [{"itunes_track_id": v.itunes_track_id, "evicted_at": now} for v in victims]
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=[EvictedTrack.itunes_track_id],
                set_={"evicted_at": stmt.excluded.evicted_at},
            )
        )
        session.execute(delete(Track).where(Track.id.in_([v.id for v in victims])))
