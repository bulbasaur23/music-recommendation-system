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
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import partial
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import Artist, Track
from app.itunes.client import ARTIST_BATCH_SIZE, MAX_LOOKUP_ROWS, ItunesError
from app.itunes.models import ItunesAlbum, ItunesTrack
from app.similarity.catalog import song_key
from app.worker.originals import album_is_original, is_by_artist, pick_originals

logger = logging.getLogger(__name__)

ALBUMS_PER_CHECK = 5  # newest albums/singles looked at per artist and check
# Songs fetched per artist for the back catalog, as a multiple of the target: Apple's
# artist lookup also returns features on other artists' songs (Kanye's top 6 held 5),
# live versions and duplicate releases, which the filter drops.
TOP_SONGS_FETCH_FACTOR = 3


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
    other_top_songs: int = 20
    release_check_days_famous: int = 1
    release_check_days_other: int = 7
    release_check_days_inactive: int = 30
    inactive_after_days: int = 365
    new_artist_release_window_days: int = 90
    backfill_recheck_days: int = 30
    evicted_cooldown_days: int = 180
    min_track_seconds: int = 60
    plan_max_requests: int = 60
    chart_share: float = 0.25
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
    max_tracks: int | None = None,
    dry_run: bool = False,
    deferred: list[Callable[[], None]] | None = None,
) -> tuple[list[ItunesTrack], Counter[str]]:
    """New original songs from artists due for a release check.

    Famous artists first. Batches stop when the request budget runs out, when iTunes
    fails (finished batches keep their results) or when `max_tracks` songs are
    planned. An artist is rescheduled only when all of its new songs were planned:
    one cut by the limit, or never reached, stays due and is checked again in full
    next crawl (its stored songs are then known, so the rest follow). A dry run
    plans but moves no schedule. With `deferred`, the schedule writes are appended
    there instead of run: the crawl runs them only after its ingest finished, so a
    run that dies mid-ingest leaves the artists due. Returns the planned tracks and
    rejection counts.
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
        if max_tracks is not None and len(planned) >= max_tracks:
            break
        if budget.remaining < 2:  # one album call + at least one tracklist call
            rejected["budget_exhausted"] += len(due) - start
            break
        batch = due[start : start + step]
        try:
            by_artist, newest = _check_batch(itunes, batch, now, cfg, seen_keys, rejected)
        except ItunesError as exc:  # stop this source; finished batches stand
            logger.warning("plan_source_failed", extra={"source": "releases", "error": str(exc)})
            rejected["itunes_error"] += 1
            break
        done = _take(batch, by_artist, planned, max_tracks, rejected)
        if not dry_run:
            _write(deferred, partial(_reschedule, sessions, done, newest, now, cfg))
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
) -> tuple[dict[int, list[ItunesTrack]], dict[int, date | None]]:
    """One batch: newest albums per artist -> tracklists of the new originals.
    Network only; returns each artist's new songs and new newest release date."""
    albums_by_artist = itunes.artist_albums([a.artist_id for a in batch], ALBUMS_PER_CHECK)
    first_check_floor = now.date() - timedelta(days=cfg.new_artist_release_window_days)

    newest: dict[int, date | None] = {}
    baselines: dict[int, date] = {}
    wanted: dict[int, list[int]] = {}  # artist -> new original album ids, newest first
    today = now.date()
    for artist in batch:
        albums = [
            a
            for a in albums_by_artist.get(artist.artist_id, [])
            if is_by_artist(a.artist_id, a.artist, artist.artist_id, artist.name)
            and album_is_original(a.name)
            # a pre-order lists its future date; it would move the watermark past the
            # album, which would then never count as new on release day
            and not (a.release_date and a.release_date > today)
        ]
        dates = [a.release_date for a in albums if a.release_date is not None]
        latest = max(dates, default=None)
        known = artist.newest_release_date
        newest[artist.artist_id] = max(d for d in (known, latest) if d) if known or latest else None
        baseline = baselines[artist.artist_id] = known or first_check_floor
        wanted[artist.artist_id] = [
            a.collection_id for a in albums if a.release_date and a.release_date > baseline
        ]

    album_ids = list(dict.fromkeys(cid for ids in wanted.values() for cid in ids))
    if not album_ids:
        return {}, newest
    by_album: dict[int, list[ItunesTrack]] = {}
    for track in itunes.album_tracks(album_ids):
        if track.collection_id is not None:
            by_album.setdefault(track.collection_id, []).append(track)

    planned: dict[int, list[ItunesTrack]] = {}
    for artist in batch:
        candidates = [t for cid in wanted[artist.artist_id] for t in by_album.get(cid, [])]
        # A new EP or compilation can carry old songs (seen live: a 2003 song on a 2026
        # EP); a track's own date, when Apple gives one, decides whether it is new.
        baseline = baselines[artist.artist_id]
        old = [t for t in candidates if t.release_date is not None and t.release_date <= baseline]
        rejected["not_new"] += len(old)
        candidates = [t for t in candidates if t not in old]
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
        planned[artist.artist_id] = kept
    return planned, newest


def _write(deferred: list[Callable[[], None]] | None, write: Callable[[], None]) -> None:
    if deferred is None:
        write()
    else:
        deferred.append(write)


def _take(
    batch: Sequence[_Due],
    by_artist: dict[int, list[ItunesTrack]],
    planned: list[ItunesTrack],
    max_tracks: int | None,
    rejected: Counter[str],
) -> list[_Due]:
    """Append each artist's songs to `planned` in priority order, up to `max_tracks`.
    Returns the artists whose songs all fit; the first that doesn't fit is taken in
    part, and it and every later artist stay due."""
    done: list[_Due] = []
    for artist in batch:
        songs = by_artist.get(artist.artist_id, [])
        room = None if max_tracks is None else max_tracks - len(planned)
        if room is not None and len(songs) > room:
            planned.extend(songs[:room])
            rejected["over_limit"] += len(songs) - room
            break
        planned.extend(songs)
        done.append(artist)
    return done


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


# ---------------------------------------------------------------- back catalog


@dataclass(frozen=True)
class TopSong:
    """One entry of an artist's top list: the song, and every iTunes id seen for it
    (a song has several releases; the stored copy may be any of them)."""

    key: str
    itunes_ids: frozenset[int]


def plan_catalog(
    sessions: sessionmaker[Session],
    itunes: CatalogSource,
    *,
    now: datetime,
    cfg: PlanSettings,
    catalog_keys: Collection[str],
    excluded_ids: Collection[int],
    budget: RequestBudget,
    max_tracks: int | None = None,
    dry_run: bool = False,
    deferred: list[Callable[[], None]] | None = None,
) -> tuple[list[ItunesTrack], dict[int, list[TopSong]], Counter[str]]:
    """Each due artist's top originals (50 for famous artists, 10 for others) that
    the catalog lacks, in popularity order.

    Due = never checked, or last checked over `backfill_recheck_days` ago; famous
    artists first. Returns the tracks to ingest, every checked artist's top list
    (for `apply_ranks` after ingest) and rejection counts. Songs in `excluded_ids`
    (backing off, recently evicted) keep their place in the top list but are not
    planned. Like `plan_releases`: at most `max_tracks` songs; an artist is marked
    checked only when all its missing songs were planned; a dry run marks nobody;
    `deferred` delays the marks until after ingest. An artist missing from Apple's
    answer gets no top list (its ranks stay) and stays due.
    """
    recheck_before = now - timedelta(days=cfg.backfill_recheck_days)
    with sessions() as session:
        due = [
            _Due(a.itunes_artist_id, a.name, a.famous, a.newest_release_date)
            for a in session.scalars(
                select(Artist)
                .where(
                    or_(
                        Artist.backfill_checked_at.is_(None),
                        Artist.backfill_checked_at < recheck_before,
                    )
                )
                .order_by(Artist.famous.desc(), Artist.created_at, Artist.itunes_artist_id)
            )
        ]
    # Apple's per-id limit applies to the whole request, so famous artists (top 50)
    # and others (top 10) go in separate batches, each kept within the response size
    # measured live (MAX_LOOKUP_ROWS).
    batches = [
        (group, target)
        for famous, target in ((True, cfg.famous_top_songs), (False, cfg.other_top_songs))
        for group in _chunks(
            [a for a in due if a.famous is famous],
            max(
                1,
                min(cfg.artist_batch_size, MAX_LOOKUP_ROWS // (target * TOP_SONGS_FETCH_FACTOR)),
            ),
        )
    ]

    planned: list[ItunesTrack] = []
    tops: dict[int, list[TopSong]] = {}
    rejected: Counter[str] = Counter()
    seen_keys = set(catalog_keys)
    excluded = set(excluded_ids)
    for i, (batch, target) in enumerate(batches):
        if max_tracks is not None and len(planned) >= max_tracks:
            break
        if budget.remaining < 1:
            rejected["budget_exhausted"] += sum(len(b) for b, _ in batches[i:])
            break
        try:
            by_artist = itunes.artist_top_songs(
                [a.artist_id for a in batch], per_artist=target * TOP_SONGS_FETCH_FACTOR
            )
        except ItunesError as exc:  # stop this source; finished batches stand
            logger.warning("plan_source_failed", extra={"source": "catalog", "error": str(exc)})
            rejected["itunes_error"] += 1
            break
        missing: dict[int, list[ItunesTrack]] = {}
        answered = [a for a in batch if by_artist.get(a.artist_id)]
        # No rows for an artist is no answer, not an empty top list: dropped from the
        # response, or nothing playable right now. Its ranks stay; checked next crawl.
        rejected["unanswered"] += len(batch) - len(answered)
        for artist in answered:
            top, missing[artist.artist_id] = _top_list(
                by_artist[artist.artist_id],
                artist,
                target,
                cfg,
                seen_keys,
                excluded,
                rejected,
            )
            tops[artist.artist_id] = top
        done = _take(answered, missing, planned, max_tracks, rejected)
        if not dry_run:
            _write(deferred, partial(_mark_backfill_checked, sessions, done, now))
    logger.info(
        "plan_catalog",
        extra={"due": len(due), "planned": len(planned), "rejected": dict(rejected)},
    )
    return planned, tops, rejected


def _mark_backfill_checked(
    sessions: sessionmaker[Session], artists: Sequence[_Due], now: datetime
) -> None:
    with sessions.begin() as session:
        for artist in artists:
            if (row := session.get(Artist, artist.artist_id)) is not None:
                row.backfill_checked_at = now


def _top_list(
    tracks: list[ItunesTrack],
    artist: _Due,
    target: int,
    cfg: PlanSettings,
    seen_keys: set[str],
    excluded: set[int],
    rejected: Counter[str],
) -> tuple[list[TopSong], list[ItunesTrack]]:
    originals, why = pick_originals(
        tracks,
        artist_id=artist.artist_id,
        artist_name=artist.name,
        min_seconds=cfg.min_track_seconds,
    )
    rejected.update(why)
    ids_by_key: dict[str, set[int]] = {}
    for track in tracks:  # every release of each song, for matching the stored copy
        ids_by_key.setdefault(song_key(track.artist, track.title), set()).add(track.itunes_track_id)
    top: list[TopSong] = []
    to_ingest: list[ItunesTrack] = []
    for track in originals[:target]:
        key = song_key(track.artist, track.title)
        top.append(TopSong(key, frozenset(ids_by_key.get(key, {track.itunes_track_id}))))
        if key in seen_keys:
            rejected["duplicate"] += 1  # stored already (perhaps as another release)
        elif not excluded.isdisjoint(ids_by_key.get(key, {track.itunes_track_id})):
            # any release of the song is evicted or backing off, not just this id
            rejected["excluded"] += 1
        else:
            seen_keys.add(key)
            to_ingest.append(track)
    return top, to_ingest


def apply_ranks(session: Session, artist_id: int, top: Sequence[TopSong]) -> int:
    """Write the artist's top list onto stored songs: `artist_rank` = position (1 =
    most popular) and `ranked_for_artist_id` = this artist. Ranks this artist gave
    to songs no longer in the list are cleared; other artists' ranks are untouched.

    A joint song has one owner. It changes hands only if the new claim is at least as
    strong: a famous artist's rank beats a non-famous one's (the famous top-10
    protection must not be lost to a co-artist from the charts), then the better rank.
    Returns how many stored songs this artist ranks."""
    rank_of_key = {entry.key: rank for rank, entry in enumerate(top, start=1)}
    rank_of_id = {i: rank for rank, entry in enumerate(top, start=1) for i in entry.itunes_ids}
    candidates = session.scalars(
        select(Track).where(
            or_(
                Track.itunes_track_id.in_(list(rank_of_id) or [-1]),
                Track.itunes_artist_id == artist_id,
                Track.ranked_for_artist_id == artist_id,
            )
        )
    ).all()
    owners = {t.ranked_for_artist_id for t in candidates if t.ranked_for_artist_id} | {artist_id}
    famous = set(
        session.scalars(
            select(Artist.itunes_artist_id).where(
                Artist.famous.is_(True), Artist.itunes_artist_id.in_(owners)
            )
        )
    )
    ranked = 0
    for track in candidates:
        rank = rank_of_id.get(track.itunes_track_id) or rank_of_key.get(
            song_key(track.artist, track.title)
        )
        owner = track.ranked_for_artist_id
        if rank is not None and owner not in (None, artist_id):
            ours = (artist_id in famous, -rank)
            theirs = (owner in famous, -(track.artist_rank or 10**6))
            if theirs > ours:
                continue  # the stronger claim keeps the song
        if rank is not None:
            track.artist_rank, track.ranked_for_artist_id = rank, artist_id
            ranked += 1
        elif track.ranked_for_artist_id == artist_id:
            track.artist_rank, track.ranked_for_artist_id = None, None
    return ranked


def _chunks(items: Sequence[_Due], size: int) -> list[list[_Due]]:
    return [list(items[i : i + size]) for i in range(0, len(items), size)]
