"""Catalog statistics for z-scoring: the mean and standard deviation of every feature.

    z = (x - mean) / std        per dimension, so "tempo 120" and "MFCC 3 = -0.4"
                                become comparable "how unusual is this song" numbers

Stored in `feature_stats` (one row per feature_version x group) and refreshed by the
worker at the end of every crawl whose catalog no longer matches them (songs added,
or a previous crawl crashed or was killed before refreshing), so scores stay stable
between crawls and every process (API, evaluation) normalises with identical numbers.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import FEATURE_GROUPS, FeatureStats, TrackFeatures
from app.similarity.catalog import load_catalog

logger = logging.getLogger(__name__)

MIN_TRACKS = 2  # a standard deviation needs at least two songs


@dataclass(frozen=True)
class GroupStats:
    mean: np.ndarray  # float64, one value per dimension
    std: np.ndarray  # population std (ddof=0); 0 for a feature that never varies
    n_tracks: int

    @classmethod
    def identity(cls, dim: int) -> "GroupStats":
        """mean 0, std 1: z-scoring changes nothing (used before any stats exist)."""
        return cls(np.zeros(dim), np.ones(dim), 0)


def compute_stats(groups: Mapping[str, np.ndarray]) -> dict[str, GroupStats]:
    """Mean/std of each column of each group matrix (rows = songs)."""
    n = len(next(iter(groups.values())))
    if n < MIN_TRACKS:
        raise ValueError(f"stats need at least {MIN_TRACKS} songs, got {n}")
    stats = {}
    for group, matrix in groups.items():
        x = matrix.astype(np.float64)  # accumulate in float64: no rounding drift
        stats[group] = GroupStats(mean=x.mean(axis=0), std=x.std(axis=0), n_tracks=n)
    return stats


def save_stats(session: Session, stats: Mapping[str, GroupStats], feature_version: int) -> None:
    """Upsert one row per group (all in the caller's transaction: never half-updated)."""
    for group, s in stats.items():
        statement = insert(FeatureStats).values(
            feature_version=feature_version,
            group_name=group,
            mean=s.mean.tolist(),
            std=s.std.tolist(),
            n_tracks=s.n_tracks,
        )
        session.execute(
            statement.on_conflict_do_update(
                index_elements=[FeatureStats.feature_version, FeatureStats.group_name],
                set_={
                    "mean": statement.excluded.mean,
                    "std": statement.excluded.std,
                    "n_tracks": statement.excluded.n_tracks,
                    "computed_at": func.now(),
                },
            )
        )


def load_stats(session: Session, feature_version: int) -> dict[str, GroupStats] | None:
    """The stored stats, or None if any group is missing or has the wrong size."""
    rows = session.scalars(
        select(FeatureStats).where(FeatureStats.feature_version == feature_version)
    ).all()
    stats = {
        r.group_name: GroupStats(np.asarray(r.mean), np.asarray(r.std), r.n_tracks) for r in rows
    }
    complete = set(stats) == set(FEATURE_GROUPS) and all(
        len(stats[g].mean) == GROUP_DIMS[g] for g in FEATURE_GROUPS
    )
    return stats if complete else None


def recompute_stats(sessions: sessionmaker[Session], feature_version: int = FEATURE_VERSION) -> int:
    """Recompute and store the stats from the whole catalog; returns the songs used.

    Returns 0 (and stores nothing) if there are fewer than two songs.
    """
    with sessions.begin() as session:
        catalog = load_catalog(session, feature_version)
        if catalog.size < MIN_TRACKS:
            logger.warning("feature_stats_skipped", extra={"tracks": catalog.size})
            return 0
        save_stats(session, compute_stats(catalog.groups), feature_version)
    logger.info("feature_stats_recomputed", extra={"tracks": catalog.size})
    return catalog.size


def stats_are_stale(session: Session, feature_version: int = FEATURE_VERSION) -> bool:
    """True if the stored stats no longer describe the catalog: they are missing,
    were computed over a different number of songs, or any song's features were
    stored after they were computed.

    The last check catches a swap at constant size: once the catalog is at its cap,
    eviction deletes about as many songs as a crawl adds, so the count alone would
    stop changing exactly when the catalog changes most.
    """
    stats = load_stats(session, feature_version)
    if stats is None:
        return True
    songs, newest = session.execute(
        select(func.count(), func.max(TrackFeatures.created_at)).where(
            TrackFeatures.feature_version == feature_version
        )
    ).one()
    if any(s.n_tracks != songs for s in stats.values()):
        return True
    computed = session.scalar(
        select(func.min(FeatureStats.computed_at)).where(
            FeatureStats.feature_version == feature_version
        )
    )
    return newest is not None and computed is not None and newest > computed


def refresh_stats_if_stale(
    sessions: sessionmaker[Session], feature_version: int = FEATURE_VERSION
) -> int:
    """Recompute the stats only if they no longer describe the catalog.

    Returns the songs used, or 0 if they were already up to date.
    """
    with sessions() as session:
        stale = stats_are_stale(session, feature_version)
    return recompute_stats(sessions, feature_version) if stale else 0
