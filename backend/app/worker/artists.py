"""Artist bookkeeping for the crawl (Task 8b).

- `sync_famous`: the curated list decides who is famous (daily release checks, a
  top 50, eviction protection for their top 10).
- `register_artists`: every artist seen on a chart (or in a lookup) gets a row,
  so the planner can check them for new releases and back catalog.
- `backfill_track_artists`: songs stored before Task 8b get their artist id and
  release date from one batched lookup (a one-time catch-up, then a no-op).
- `mark_charted`: chart songs are protected from eviction for a while.
"""

import logging
from collections.abc import Collection, Iterable
from datetime import datetime
from typing import Protocol

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Artist, Track
from app.itunes.famous_artists import FamousArtist
from app.itunes.models import ItunesTrack
from app.similarity.catalog import song_key

logger = logging.getLogger(__name__)

BACKFILL_CHUNK = 500  # tracks per lookup round (the client batches inside it)


class TrackLookup(Protocol):
    def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]: ...


def sync_famous(
    session: Session, famous: Iterable[FamousArtist], now: datetime | None = None
) -> int:
    """Make the `famous` flags match the curated list. Returns how many are famous.

    `now`: when a newly listed artist is first due for a release check (default:
    the database's clock, which may differ from the crawl's by seconds or more).
    """
    rows = {a.itunes_artist_id: a for a in famous}  # last entry wins on a duplicate id
    if rows:
        stmt = insert(Artist).values(
            [
                {
                    "itunes_artist_id": a.itunes_artist_id,
                    "name": a.name,
                    "genre": a.genre,
                    "famous": True,
                }
                | _due(now)
                for a in rows.values()
            ]
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Artist.itunes_artist_id],
                set_={"name": stmt.excluded.name, "genre": stmt.excluded.genre, "famous": True},
            )
        )
    session.execute(
        update(Artist)
        .where(Artist.famous.is_(True), Artist.itunes_artist_id.not_in(list(rows) or [-1]))
        .values(famous=False)
    )
    return len(rows)


def register_artists(
    session: Session, tracks: Iterable[ItunesTrack], now: datetime | None = None
) -> int:
    """Add an `artists` row for every new artist id among these tracks (due at
    `now`, as in `sync_famous`). Returns how many were new."""
    new: dict[int, ItunesTrack] = {}
    for track in tracks:
        if track.artist_id is not None:
            new.setdefault(track.artist_id, track)
    if not new:
        return 0
    stmt = (
        insert(Artist)
        .values(
            [
                {"itunes_artist_id": aid, "name": t.artist, "genre": t.itunes_genre} | _due(now)
                for aid, t in new.items()
            ]
        )
        .on_conflict_do_nothing(index_elements=[Artist.itunes_artist_id])
        .returning(Artist.itunes_artist_id)
    )
    return len(session.scalars(stmt).all())


def backfill_track_artists(
    sessions: sessionmaker[Session], itunes: TrackLookup, now: datetime | None = None
) -> int:
    """Fill in artist id and release date for stored tracks that lack them.

    Tracks Apple no longer returns keep NULL (they are retried next crawl; at one
    request per 150 ids that costs almost nothing). No DB session is held during
    the network call.
    """
    with sessions() as session:
        missing = list(
            session.scalars(
                select(Track.itunes_track_id)
                .where(Track.itunes_artist_id.is_(None))
                .order_by(Track.itunes_track_id)
            )
        )
    updated = 0
    for start in range(0, len(missing), BACKFILL_CHUNK):
        found = [t for t in itunes.lookup(missing[start : start + BACKFILL_CHUNK]) if t.artist_id]
        if not found:
            continue
        with sessions.begin() as session:
            for track in found:
                session.execute(
                    update(Track)
                    .where(Track.itunes_track_id == track.itunes_track_id)
                    .values(itunes_artist_id=track.artist_id, release_date=track.release_date)
                )
            register_artists(session, found, now)
        updated += len(found)
    if missing:
        logger.info("track_artists_backfilled", extra={"missing": len(missing), "updated": updated})
    return updated


def mark_charted(
    session: Session,
    itunes_track_ids: Collection[int],
    now: datetime,
    keys: Collection[str] = (),
) -> int:
    """Record that these stored songs are on a chart now (eviction protection).

    Apple gives every release of a song its own id: the chart may list the single
    while the album copy is stored. `keys` (song_key of the chart songs) marks the
    stored copy too, so a charting song is protected whichever release we hold.
    """
    wanted = set(keys)
    same_song = (
        [
            row.id
            for row in session.execute(select(Track.id, Track.artist, Track.title))
            if song_key(row.artist, row.title) in wanted
        ]
        if wanted
        else []
    )
    if not itunes_track_ids and not same_song:
        return 0
    result = session.execute(
        update(Track)
        .where(
            or_(
                Track.itunes_track_id.in_(list(itunes_track_ids) or [-1]),
                Track.id.in_(same_song or [-1]),
            )
        )
        .values(last_charted_at=now)
    )
    return result.rowcount


def _due(now: datetime | None) -> dict[str, datetime]:
    return {} if now is None else {"next_check_at": now}
