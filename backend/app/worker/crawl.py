"""The catalog crawl: genre charts -> new candidates -> parallel ingest.

    advisory lock (one crawl at a time) ─► close stale runs ─► read 18 genre charts
      ─► drop ids already stored at FEATURE_VERSION or still in failure backoff
      ─► round-robin across genres up to `limit` ─► batched lookup (150 ids/call)
      ─► Ingestor.ingest_many(workers=N) ─► refresh feature_stats if stale (also after a failed run)

Every step is safe to repeat: a crawl that dies half-way is simply run again, and the
next run continues where it stopped (finished songs are excluded up front).
"""

import logging
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import FailedIngest, Track, TrackFeatures
from app.ingest.pipeline import Ingestor, RunSummary
from app.itunes.client import ItunesError, sweep_orphaned_previews
from app.itunes.genres import CHART_GENRES
from app.itunes.models import ItunesTrack
from app.similarity.stats import refresh_stats_if_stale

logger = logging.getLogger(__name__)

# Any fixed 64-bit number works as an advisory-lock key; this one spells "musicrec"
# (shifted right by one bit so it fits Postgres's signed bigint).
CRAWL_LOCK_KEY = int.from_bytes(b"musicrec", "big") >> 1


class ChartSource(Protocol):
    """What the crawl needs from iTunes (``ItunesClient`` fits; tests use fakes)."""

    def top_song_ids(
        self, genre_id: int, limit: int = 100, country: str | None = None
    ) -> list[int]: ...

    def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]: ...


@dataclass
class CrawlReport:
    locked_out: bool = False  # another crawl was running: we did nothing
    stale_runs_closed: int = 0
    orphaned_previews_deleted: int = 0  # temp audio left by a killed crawl
    charts_read: int = 0
    candidates: list[int] = field(default_factory=list)
    no_preview: int = 0  # candidates whose lookup had no playable preview
    summary: RunSummary | None = None  # None for a dry run or a locked-out run
    stats_tracks: int = 0  # songs the feature_stats were recomputed from (0 = already up to date)


@contextmanager
def advisory_lock(engine: Engine, key: int = CRAWL_LOCK_KEY) -> Iterator[bool]:
    """Try to take a Postgres advisory lock; yields whether we got it.

    The lock belongs to one dedicated connection in AUTOCOMMIT mode: it is held for
    the whole crawl WITHOUT an open transaction (an "idle in transaction" connection
    would pin old row versions and block VACUUM). Released explicitly, and by
    Postgres anyway if the connection dies. Needs a session-mode connection: a
    transaction-mode pooler (Supabase port 6543) would hand the lock to strangers.
    """
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        acquired = bool(conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}))
        try:
            yield acquired
        finally:
            if acquired:
                conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})


def close_stale_runs(sessions: sessionmaker[Session], older_than: timedelta) -> int:
    """Mark `running` runs older than `older_than` as failed (their process died)."""
    with sessions.begin() as session:
        closed = session.scalars(
            text(
                """
                UPDATE ingest_runs
                   SET status = 'failed', finished_at = now(),
                       error = 'stale: still running after ' || :age || ' (process died?)'
                 WHERE status = 'running' AND started_at < now() - :age
             RETURNING id
                """
            ),
            {"age": older_than},
        ).all()
    if closed:
        logger.warning("stale_runs_closed", extra={"run_ids": list(closed)})
    return len(closed)


def round_robin(charts: Sequence[Sequence[int]], limit: int, exclude: set[int]) -> list[int]:
    """Rank 1 of every chart, then rank 2 ... until `limit`. Skips excluded/duplicate ids.

    Fair across genres: a plain top-N of a merged list would be mostly Pop and Hip-Hop.
    """
    chosen: list[int] = []
    seen = set(exclude)
    for rank in range(max((len(c) for c in charts), default=0)):
        for chart in charts:
            if rank < len(chart) and chart[rank] not in seen:
                seen.add(chart[rank])
                chosen.append(chart[rank])
                if len(chosen) >= limit:
                    return chosen
    return chosen


def excluded_ids(
    sessions: sessionmaker[Session], ids: Iterable[int], feature_version: int
) -> set[int]:
    """Ids already stored at this feature version, or still waiting out a failure."""
    ids = list(set(ids))
    if not ids:
        return set()
    with sessions() as session:
        stored = session.scalars(
            select(Track.itunes_track_id)
            .join(TrackFeatures)
            .where(Track.itunes_track_id.in_(ids), TrackFeatures.feature_version == feature_version)
        )
        backing_off = session.scalars(
            select(FailedIngest.itunes_track_id).where(
                FailedIngest.itunes_track_id.in_(ids), FailedIngest.next_retry_at > func.now()
            )
        )
        return set(stored) | set(backing_off)


def crawl(
    *,
    engine: Engine,
    sessions: sessionmaker[Session],
    itunes: ChartSource,
    ingestor: Ingestor,
    limit: int,
    workers: int = 1,
    chart_size: int = 100,
    genres: dict[int, str] = CHART_GENRES,
    countries: Sequence[str] = ("US",),
    trigger: str = "manual",
    stale_after: timedelta = timedelta(hours=2),
    dry_run: bool = False,
    temp_dir: Path | None = None,  # where previews are downloaded (None = system temp)
) -> CrawlReport:
    report = CrawlReport()
    with advisory_lock(engine) as acquired:
        if not acquired:
            logger.warning("crawl_locked_out", extra={"reason": "another crawl is running"})
            report.locked_out = True
            return report

        try:
            _crawl_locked(
                report,
                sessions=sessions,
                itunes=itunes,
                ingestor=ingestor,
                limit=limit,
                workers=workers,
                chart_size=chart_size,
                genres=genres,
                countries=countries,
                trigger=trigger,
                stale_after=stale_after,
                dry_run=dry_run,
                temp_dir=temp_dir,
            )
        except Exception:
            # Songs stored before the failure still change the catalog's mean/std.
            if not dry_run:
                _refresh_stats_after_failure(sessions, ingestor.feature_version)
            raise
        if not dry_run:  # songs added now, or left by a crawl that died before refreshing
            report.stats_tracks = refresh_stats_if_stale(sessions, ingestor.feature_version)
    return report


def _refresh_stats_after_failure(sessions: sessionmaker[Session], feature_version: int) -> None:
    """Best effort while another error is propagating: never hide that error."""
    try:
        refresh_stats_if_stale(sessions, feature_version)
    except Exception:
        logger.exception("feature_stats_refresh_failed")


def _crawl_locked(
    report: CrawlReport,
    *,
    sessions: sessionmaker[Session],
    itunes: ChartSource,
    ingestor: Ingestor,
    limit: int,
    workers: int,
    chart_size: int,
    genres: dict[int, str],
    countries: Sequence[str],
    trigger: str,
    stale_after: timedelta,
    dry_run: bool,
    temp_dir: Path | None,
) -> None:
    """The crawl itself; the caller holds the advisory lock and refreshes the stats."""
    report.stale_runs_closed = close_stale_runs(sessions, stale_after)
    report.orphaned_previews_deleted = sweep_orphaned_previews(temp_dir)

    charts: list[list[int]] = []
    last_error: ItunesError | None = None
    for country in countries:  # the US and UK stores: English-language charts
        for genre_id, name in genres.items():
            try:
                charts.append(itunes.top_song_ids(genre_id, limit=chart_size, country=country))
            except ItunesError as exc:  # one broken chart shouldn't stop the crawl
                logger.warning(
                    "chart_failed", extra={"genre": name, "country": country, "error": str(exc)}
                )
                last_error = exc
    report.charts_read = len(charts)
    wanted = len(genres) * len(countries)
    if wanted and not charts:  # ...but none at all is an outage: fail loudly
        raise ItunesError(f"none of the {wanted} genre charts could be read (last: {last_error})")

    exclude = excluded_ids(sessions, (i for c in charts for i in c), ingestor.feature_version)
    report.candidates = round_robin(charts, limit, exclude)
    logger.info(
        "crawl_candidates",
        extra={
            "charts": report.charts_read,
            "excluded": len(exclude),
            "candidates": len(report.candidates),
        },
    )
    if dry_run or not report.candidates:
        return

    tracks = itunes.lookup(report.candidates)
    found = {t.itunes_track_id for t in tracks}
    for missing in (i for i in report.candidates if i not in found):
        # No playable preview (or gone from the store): back off like any failure,
        # otherwise it would take a candidate slot again on every run.
        ingestor.record_failure(missing, "lookup returned no playable preview")
    report.no_preview = len(report.candidates) - len(found)

    report.summary = ingestor.ingest_many(tracks, source="worker", trigger=trigger, workers=workers)
