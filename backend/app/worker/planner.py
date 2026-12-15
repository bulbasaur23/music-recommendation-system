"""Crawl planner (Task 8b): which songs a crawl should ingest, under one budget.

Three sources, in priority order (merged by the crawl):
1. New releases: each artist is checked on a schedule (`next_check_at`); albums
   newer than the last one seen are fetched whole, originals only.
2. Charts (the crawl reads them itself).
3. Back catalog: each artist's top songs by popularity (part 2, `plan_catalog`).

Planning makes many small iTunes calls, so it never holds a DB connection while
waiting on the network: it reads in one short transaction and writes each batch's
results in another (same rule as the Ingestor). A budget caps the iTunes calls
spent on planning, so a crawl still fits the rate limit and the job time limit.
"""

import logging
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import Artist
from app.itunes.client import ARTIST_BATCH_SIZE, ItunesError
from app.itunes.models import ItunesAlbum, ItunesTrack
from app.similarity.catalog import song_key
from app.worker.originals import album_is_original, is_by_artist, pick_originals

logger = logging.getLogger(__name__)

ALBUMS_PER_CHECK = 5  # newest albums/singles looked at per artist and check


class CatalogSource(Protocol):
    """What the crawl needs from iTunes (``ItunesClient`` fits; tests use fakes)."""

    api_calls: int

    def top_song_ids(
        self, genre_id: int, limit: int = 100, country: str | None = None
    ) -> list[int]: ...

    def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]: ...

    def artist_albums(
        self, artist_ids: Iterable[int], per_artist: int = 5
    ) -> dict[int, list[ItunesAlbum]]: ...

    def album_tracks(self, collection_ids: Iterable[int]) -> list[ItunesTrack]: ...

    def artist_top_songs(
        self, artist_ids: Iterable[int], per_artist: int
    ) -> dict[int, list[ItunesTrack]]: ...


@dataclass(frozen=True)
class PlanSettings:
    famous_top_songs: int = 50
    other_top_songs: int = 10
    release_check_days_famous: int = 1
    release_check_days_other: int = 7
    release_check_days_inactive: int = 30
    inactive_after_days: int = 365
    new_artist_release_window_days: int = 90
    backfill_recheck_days: int = 30
    evicted_cooldown_days: int = 180
    min_track_seconds: int = 60
    plan_max_requests: int = 60
    artist_batch_size: int = ARTIST_BATCH_SIZE

    @classmethod
    def from_settings(cls, settings: Settings) -> "PlanSettings":
        names = cls.__dataclass_fields__.keys() - {"artist_batch_size"}
        return cls(**{name: getattr(settings, name) for name in names})


class RequestBudget:
    """iTunes calls planning may still spend, counted from the client's own counter."""

    def __init__(self, source: CatalogSource, max_requests: int) -> None:
        self._source = source
        self._start = source.api_calls
        self._max = max_requests

    @property
    def remaining(self) -> int:
        return self._max - (self._source.api_calls - self._start)


@dataclass(frozen=True)
class _Due:
    artist_id: int
    name: str
    famous: bool
    newest_release_date: date | None


def plan_releases(
    sessions: sessionmaker[Session],
    itunes: CatalogSource,
    *,
    now: datetime,
    cfg: PlanSettings,
    known_keys: Collection[str],
    budget: RequestBudget,
) -> tuple[list[ItunesTrack], Counter[str]]:
    """New original songs from artists due for a release check.

    Famous artists first. Batches stop when the budget runs out (an unchecked
    artist stays due, so the next crawl takes it) or when iTunes fails (the
    batches already finished keep their results). Returns the planned tracks and
    why others were rejected.
    """
    with sessions() as session:
        due = [
            _Due(a.itunes_artist_id, a.name, a.famous, a.newest_release_date)
            for a in session.scalars(
                select(Artist)
                .where(Artist.next_check_at <= now)
                .order_by(Artist.famous.desc(), Artist.next_check_at, Artist.itunes_artist_id)
            )
        ]

    planned: list[ItunesTrack] = []
    rejected: Counter[str] = Counter()
    seen_keys = set(known_keys)
    step = cfg.artist_batch_size
    for start in range(0, len(due), step):
        if budget.remaining < 2:  # one album call + at least one tracklist call
            rejected["budget_exhausted"] += len(due) - start
            break
        batch = due[start : start + step]
        try:
            tracks, newest = _check_batch(itunes, batch, now, cfg, seen_keys, rejected)
        except ItunesError as exc:  # stop this source; finished batches stand
            logger.warning("plan_source_failed", extra={"source": "releases", "error": str(exc)})
            rejected["itunes_error"] += 1
            break
        planned.extend(tracks)
        _reschedule(sessions, batch, newest, now, cfg)
    logger.info(
        "plan_releases",
        extra={"due": len(due), "planned": len(planned), "rejected": dict(rejected)},
    )
    return planned, rejected


def _check_batch(
    itunes: CatalogSource,
    batch: Sequence[_Due],
    now: datetime,
    cfg: PlanSettings,
    seen_keys: set[str],
    rejected: Counter[str],
) -> tuple[list[ItunesTrack], dict[int, date | None]]:
    """One batch: newest albums per artist -> tracklists of the new originals.
    Network only; returns planned tracks and each artist's new newest release date."""
    albums_by_artist = itunes.artist_albums([a.artist_id for a in batch], ALBUMS_PER_CHECK)
    first_check_floor = now.date() - timedelta(days=cfg.new_artist_release_window_days)

    newest: dict[int, date | None] = {}
    wanted: dict[int, list[int]] = {}  # artist -> new original album ids, newest first
    for artist in batch:
        albums = [
            a
            for a in albums_by_artist.get(artist.artist_id, [])
            if is_by_artist(a.artist_id, a.artist, artist.artist_id, artist.name)
            and album_is_original(a.name)
        ]
        dates = [a.release_date for a in albums if a.release_date is not None]
        latest = max(dates, default=None)
        known = artist.newest_release_date
        newest[artist.artist_id] = max(d for d in (known, latest) if d) if known or latest else None
        baseline = known or first_check_floor
        wanted[artist.artist_id] = [
            a.collection_id for a in albums if a.release_date and a.release_date > baseline
        ]

    album_ids = list(dict.fromkeys(cid for ids in wanted.values() for cid in ids))
    if not album_ids:
        return [], newest
    by_album: dict[int, list[ItunesTrack]] = {}
    for track in itunes.album_tracks(album_ids):
        if track.collection_id is not None:
            by_album.setdefault(track.collection_id, []).append(track)

    planned: list[ItunesTrack] = []
    for artist in batch:
        candidates = [t for cid in wanted[artist.artist_id] for t in by_album.get(cid, [])]
        kept, why = pick_originals(
            candidates,
            artist_id=artist.artist_id,
            artist_name=artist.name,
            min_seconds=cfg.min_track_seconds,
            known_keys=seen_keys,
        )
        rejected.update(why)
        for track in kept:
            seen_keys.add(song_key(track.artist, track.title))  # a joint song: once
        planned.extend(kept)
    return planned, newest


def _reschedule(
    sessions: sessionmaker[Session],
    batch: Sequence[_Due],
    newest: dict[int, date | None],
    now: datetime,
    cfg: PlanSettings,
) -> None:
    inactive_before = now.date() - timedelta(days=cfg.inactive_after_days)
    with sessions.begin() as session:
        for artist in batch:
            latest = newest.get(artist.artist_id)
            if latest is None or latest < inactive_before:
                days = cfg.release_check_days_inactive
            elif artist.famous:
                days = cfg.release_check_days_famous
            else:
                days = cfg.release_check_days_other
            row = session.get(Artist, artist.artist_id)
            if row is not None:
                row.newest_release_date = latest
                row.next_check_at = now + timedelta(days=days)
