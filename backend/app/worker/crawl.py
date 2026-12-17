"""The catalog crawl: plan from three sources under one budget -> parallel ingest.

    advisory lock (one crawl at a time) ─► close stale runs, sweep orphaned audio
      ─► sync the curated famous list ─► backfill artist ids of old tracks
      ─► read the genre charts (English-speaking stores) ─► look up the new chart songs once
         (register their artists, mark stored ones as charted)
      ─► plan, in priority order, up to `limit` songs:
           1. new releases of artists due for a check   (app/worker/planner.py)
           2. chart songs, round-robin across genres, originals only
           3. back catalog: artists' top songs the catalog lacks
      ─► Ingestor.ingest_many(workers=N) ─► mark chart songs charted ─► write artist ranks
      ─► evict least recently used songs above 95% of the cap (app/worker/evict.py)
      ─► refresh feature_stats if stale (also after a failed run)
      ─► report catalog size and database bytes (warn above 90% of the budget)

Every step is safe to repeat: a crawl that dies half-way is simply run again, and the
next run continues where it stopped (finished songs are excluded up front).
"""

import logging
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import EvictedTrack, FailedIngest, Track, TrackFeatures
from app.ingest.pipeline import Ingestor, RunSummary
from app.itunes.client import ItunesError, sweep_orphaned_previews
from app.itunes.famous_artists import FAMOUS_ARTISTS, FamousArtist
from app.itunes.genres import CHART_GENRES
from app.itunes.models import ItunesTrack
from app.similarity.catalog import song_key
from app.similarity.map_store import safe_refresh_map
from app.similarity.stats import refresh_stats_if_stale
from app.worker.artists import (
    backfill_track_artists,
    mark_charted,
    register_artists,
    sync_famous,
)
from app.worker.evict import EvictSettings, evict
from app.worker.originals import pick_originals, track_rejection
from app.worker.planner import (
    CatalogSource,
    PlanSettings,
    RequestBudget,
    TopSong,
    apply_ranks,
    plan_catalog,
    plan_releases,
)

logger = logging.getLogger(__name__)

# Any fixed 64-bit number works as an advisory-lock key; this one spells "musicrec"
# (shifted right by one bit so it fits Postgres's signed bigint).
CRAWL_LOCK_KEY = int.from_bytes(b"musicrec", "big") >> 1


@dataclass
class CrawlReport:
    locked_out: bool = False  # another crawl was running: we did nothing
    stale_runs_closed: int = 0
    orphaned_previews_deleted: int = 0  # temp audio left by a killed crawl
    charts_read: int = 0
    candidates: list[int] = field(default_factory=list)
    candidates_by_reason: dict[str, int] = field(default_factory=dict)  # release/chart/catalog
    rejected: dict[str, int] = field(default_factory=dict)  # why planned songs were dropped
    new_artists: int = 0  # artists first seen on this run's charts
    plan_api_calls: int = 0  # iTunes requests spent on release and back-catalog planning
    no_preview: int = 0  # chart songs whose lookup had no playable preview
    evicted: int = 0  # least recently used songs deleted to stay under the cap
    catalog_tracks: int = 0  # songs at the current feature version, after this run
    db_bytes: int = 0  # pg_database_size: what the free tier's 500 MB limit counts
    db_size_warning: bool = False  # db_bytes above 90% of db_size_budget_mb
    summary: RunSummary | None = None  # None for a dry run or a locked-out run
    stats_tracks: int = 0  # songs the feature_stats were recomputed from (0 = already up to date)
    map_tracks: int = 0  # songs the song map was laid out from (0 = up to date, too few, or failed)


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
    itunes: CatalogSource,
    ingestor: Ingestor,
    limit: int,
    cfg: PlanSettings | None = None,  # None: from the settings
    evict_cfg: EvictSettings | None = None,  # None: from the settings
    famous: Sequence[FamousArtist] = FAMOUS_ARTISTS,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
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
    settings = None if cfg and evict_cfg else get_settings()
    cfg = cfg or PlanSettings.from_settings(settings)
    evict_cfg = evict_cfg or EvictSettings.from_settings(settings)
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
                cfg=cfg,
                evict_cfg=evict_cfg,
                famous=famous,
                clock=clock,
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
            # After the stats: the map is laid out in the z-scored space they define.
            report.map_tracks = safe_refresh_map(sessions, ingestor.feature_version)
        _measure(report, sessions, ingestor.feature_version, evict_cfg.db_size_budget_mb)
    return report


def database_size_bytes(session: Session) -> int:
    """Bytes on disk of the whole database (tables, indexes, TOAST): what the
    Supabase free tier's 500 MB limit is measured against."""
    return int(session.scalar(text("SELECT pg_database_size(current_database())")))


def _measure(
    report: CrawlReport, sessions: sessionmaker[Session], feature_version: int, budget_mb: int
) -> None:
    with sessions() as session:
        report.catalog_tracks = session.scalar(
            select(func.count())
            .select_from(TrackFeatures)
            .where(TrackFeatures.feature_version == feature_version)
        )
        report.db_bytes = database_size_bytes(session)
    report.db_size_warning = report.db_bytes > 0.9 * budget_mb * 1024 * 1024
    if report.db_size_warning:
        logger.warning(
            "database_near_budget",
            extra={"db_mb": round(report.db_bytes / 1024**2, 1), "budget_mb": budget_mb},
        )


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
    itunes: CatalogSource,
    ingestor: Ingestor,
    limit: int,
    cfg: PlanSettings,
    evict_cfg: EvictSettings,
    famous: Sequence[FamousArtist],
    clock: Callable[[], datetime],
    workers: int,
    chart_size: int,
    genres: dict[int, str],
    countries: Sequence[str],
    trigger: str,
    stale_after: timedelta,
    dry_run: bool,
    temp_dir: Path | None,
) -> None:
    """The crawl itself; the caller holds the advisory lock and refreshes the stats.

    A dry run plans fully but changes nothing later crawls depend on: no ingest, no
    failure backoff, no artist rescheduling. It still records facts read from Apple
    (the famous flags, artist ids, new artists, chart dates).
    """
    now = clock()
    report.stale_runs_closed = close_stale_runs(sessions, stale_after)
    report.orphaned_previews_deleted = sweep_orphaned_previews(temp_dir)
    with sessions.begin() as session:
        sync_famous(session, famous, now)
    try:
        backfill_track_artists(sessions, itunes, now)
    except ItunesError as exc:  # old rows keep NULL and are retried next crawl
        logger.warning("backfill_failed", extra={"error": str(exc)})

    charts = _read_charts(report, itunes, genres, countries, chart_size)
    fv = ingestor.feature_version
    chart_tracks = _look_up_chart_songs(
        report, sessions, itunes, ingestor, charts, now, dry_run, cfg.min_track_seconds
    )
    chart_ids = {i for chart in charts for i in chart}

    budget = RequestBudget(itunes, cfg.plan_max_requests)  # charts are not counted
    api_calls_before = itunes.api_calls
    known = catalog_keys(sessions, fv)
    rejected: Counter[str] = Counter()
    # Schedule writes wait until ingest has finished: a run that dies half-way (job
    # timeout, circuit breaker, Ctrl-C) leaves its artists due, so the next crawl plans
    # the same new releases again instead of losing them behind a moved watermark.
    deferred: list[Callable[[], None]] = []

    # Chart songs are offered only while they chart, so a share of the run is kept for
    # them (a new release cut by the limit just waits: its artist stays due). A share
    # the charts can't fill goes back to new releases, then the back catalog.
    chart_pool, why = pick_originals(
        chart_tracks, artist_id=None, min_seconds=cfg.min_track_seconds, known_keys=known
    )
    rejected.update(why)
    reserve = min(int(limit * cfg.chart_share), len(chart_pool))

    releases, why = plan_releases(
        sessions,
        itunes,
        now=now,
        cfg=cfg,
        known_keys=known,
        budget=budget,
        max_tracks=limit - reserve,
        dry_run=dry_run,
        deferred=deferred,
    )
    rejected.update(why)
    release_keys = {song_key(t.artist, t.title) for t in releases}
    known |= release_keys

    chart_picks = [t for t in chart_pool if song_key(t.artist, t.title) not in release_keys]
    rejected["duplicate"] += len(chart_pool) - len(chart_picks)  # also a new release
    room = max(0, limit - len(releases))
    rejected["over_limit"] += max(0, len(chart_picks) - room)
    chart_picks = chart_picks[:room]
    known |= {song_key(t.artist, t.title) for t in chart_picks}

    catalog, tops, why = plan_catalog(
        sessions,
        itunes,
        now=now,
        cfg=cfg,
        catalog_keys=known,
        excluded_ids=blocked_ids(sessions, now, cfg.evicted_cooldown_days),
        budget=budget,
        max_tracks=limit - len(releases) - len(chart_picks),
        dry_run=dry_run,
        deferred=deferred,
    )
    rejected.update(why)
    report.plan_api_calls = itunes.api_calls - api_calls_before

    planned = _merge(
        sessions,
        fv,
        [("release", releases), ("chart", chart_picks), ("catalog", catalog)],
        report,
        rejected,
    )
    report.rejected = {k: v for k, v in rejected.items() if v}
    logger.info(
        "crawl_candidates",
        extra={
            "charts": report.charts_read,
            "candidates": report.candidates_by_reason,
            "rejected": report.rejected,
            "plan_api_calls": report.plan_api_calls,
        },
    )
    if not dry_run and planned:
        report.summary = ingestor.ingest_many(
            planned, source="worker", trigger=trigger, workers=workers
        )
    for write in deferred:  # empty on a dry run
        write()
    with sessions.begin() as session:  # after ingest: new chart songs are protected too
        mark_charted(
            session, chart_ids, now, keys={song_key(t.artist, t.title) for t in chart_tracks}
        )
    if dry_run:
        return
    _write_ranks(sessions, tops)
    report.evicted = evict(sessions, now=now, cfg=evict_cfg, feature_version=fv).evicted


def _read_charts(
    report: CrawlReport,
    itunes: CatalogSource,
    genres: dict[int, str],
    countries: Sequence[str],
    chart_size: int,
) -> list[list[int]]:
    charts: list[list[int]] = []
    last_error: ItunesError | None = None
    for country in countries:  # English-speaking stores (chart_countries)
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
    return charts


def _look_up_chart_songs(
    report: CrawlReport,
    sessions: sessionmaker[Session],
    itunes: CatalogSource,
    ingestor: Ingestor,
    charts: list[list[int]],
    now: datetime,
    dry_run: bool,
    min_seconds: int,
) -> list[ItunesTrack]:
    """Chart songs not yet stored, looked up once, in round-robin order (rank 1 of
    every chart first). Registers the artists of the songs that pass the originals
    filter (a remix or a non-English song would bring in an artist whose own songs
    the planner would filter out every cycle); ids without a playable preview back
    off."""
    all_ids = [i for chart in charts for i in chart]
    exclude = excluded_ids(sessions, all_ids, ingestor.feature_version)
    order = round_robin(charts, len(all_ids), exclude)
    tracks = itunes.lookup(order) if order else []
    by_id = {t.itunes_track_id: t for t in tracks}
    missing = [i for i in order if i not in by_id]
    report.no_preview = len(missing)
    with sessions.begin() as session:
        report.new_artists = register_artists(
            session,
            [t for t in tracks if track_rejection(t, None, min_seconds) is None],
            now,
        )
    if not dry_run:
        for track_id in missing:  # gone from the store, or not sold in the US store
            ingestor.record_failure(track_id, "lookup returned no playable preview")
    return [by_id[i] for i in order if i in by_id]


def _merge(
    sessions: sessionmaker[Session],
    feature_version: int,
    sources: Sequence[tuple[str, list[ItunesTrack]]],
    report: CrawlReport,
    rejected: Counter[str],
) -> list[ItunesTrack]:
    """Concatenate the sources in priority order, once per id and per song. Ids
    stored meanwhile or backing off after a failure are dropped."""
    blocked = excluded_ids(
        sessions, (t.itunes_track_id for _, ts in sources for t in ts), feature_version
    )
    merged: list[ItunesTrack] = []
    seen_ids: set[int] = set()
    seen_keys: set[str] = set()
    by_reason: dict[str, int] = {}
    for reason, tracks in sources:
        for track in tracks:
            key = song_key(track.artist, track.title)
            if track.itunes_track_id in blocked:
                rejected["excluded"] += 1
            elif track.itunes_track_id in seen_ids or key in seen_keys:
                rejected["duplicate"] += 1
            else:
                seen_ids.add(track.itunes_track_id)
                seen_keys.add(key)
                merged.append(track)
                by_reason[reason] = by_reason.get(reason, 0) + 1
    report.candidates = [t.itunes_track_id for t in merged]
    report.candidates_by_reason = by_reason
    return merged


def _write_ranks(sessions: sessionmaker[Session], tops: dict[int, list[TopSong]]) -> None:
    if not tops:
        return
    with sessions.begin() as session:
        for artist_id, top in tops.items():
            apply_ranks(session, artist_id, top)


def catalog_keys(sessions: sessionmaker[Session], feature_version: int) -> set[str]:
    """`song_key` of every song stored at this feature version."""
    with sessions() as session:
        rows = session.execute(
            select(Track.artist, Track.title)
            .join(TrackFeatures)
            .where(TrackFeatures.feature_version == feature_version)
        )
        return {song_key(artist, title) for artist, title in rows}


def blocked_ids(sessions: sessionmaker[Session], now: datetime, cooldown_days: int) -> set[int]:
    """Ids the back catalog must not plan: still backing off after a failure, or
    evicted within the cooldown (charts and new releases may still bring them back)."""
    with sessions() as session:
        backing_off = session.scalars(
            select(FailedIngest.itunes_track_id).where(FailedIngest.next_retry_at > now)
        )
        evicted = session.scalars(
            select(EvictedTrack.itunes_track_id).where(
                EvictedTrack.evicted_at > now - timedelta(days=cooldown_days)
            )
        )
        return set(backing_off) | set(evicted)
