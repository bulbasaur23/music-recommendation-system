"""Catalog queries and response mapping shared by the song endpoints (Task 9)."""

from collections.abc import Iterable, Mapping
from datetime import datetime

import numpy as np
from sqlalchemy import func, literal, select, update
from sqlalchemy.orm import Session

from app.api.schemas import GenreScore, MapPoint, ProfileOut, SongOut, TraitOut
from app.audio.features import FEATURE_VERSION
from app.db.models import Track, TrackFeatures, TrackMap
from app.itunes.models import ItunesTrack
from app.similarity.catalog import song_key
from app.similarity.profile import TRAITS

# The same expression as the GIN trigram index `ix_tracks_search_trgm` (migration 0001),
# so Postgres can use the index for `<%`.
SEARCH_TEXT = func.lower(Track.title + " " + Track.artist)


def _current(stmt):
    """Only songs with features at the current FEATURE_VERSION (the ones in the index)."""
    return stmt.join(TrackFeatures).where(TrackFeatures.feature_version == FEATURE_VERSION)


def search_catalog(session: Session, q: str, limit: int = 20) -> list[Track]:
    """Fuzzy match on "title artist", best first.

    `word_similarity(q, text)` compares the query with the best-matching run of words in
    the text, so a short query ("hello") matches a long title, and a typo ("helo adel")
    still scores ~0.67. `q <% text` keeps rows above pg_trgm's word-similarity threshold
    (0.6 by default) and can use the trigram index.
    """
    q = q.strip().lower()
    score = func.word_similarity(q, SEARCH_TEXT)
    stmt = (
        _current(select(Track))
        .where(literal(q).op("<%")(SEARCH_TEXT))
        .order_by(score.desc(), func.similarity(q, SEARCH_TEXT).desc(), Track.id)
        .limit(limit)
    )
    return list(session.scalars(stmt))


def catalog_by_key(session: Session, songs: Iterable[ItunesTrack]) -> dict[str, Track]:
    """Catalog songs that are the same song as any of `songs` (same iTunes id, or another
    release: same `song_key`), keyed by song_key."""
    songs = list(songs)
    if not songs:
        return {}
    artists = {s.artist.casefold() for s in songs}
    ids = [s.itunes_track_id for s in songs]
    rows = session.scalars(
        _current(select(Track)).where(
            func.lower(Track.artist).in_(artists) | Track.itunes_track_id.in_(ids)
        )
    )
    found: dict[str, Track] = {}
    for track in rows:
        found.setdefault(song_key(track.artist, track.title), track)
    by_id = {t.itunes_track_id: t for t in found.values()}
    for s in songs:  # same iTunes id but a retitled entry: still that stored song
        if s.itunes_track_id in by_id:
            found.setdefault(song_key(s.artist, s.title), by_id[s.itunes_track_id])
    return found


def song_out(song: Track | ItunesTrack, point: MapPoint | None = None) -> SongOut:
    if isinstance(song, Track):
        return SongOut(
            map=point,
            track_id=song.id,
            itunes_track_id=song.itunes_track_id,
            title=song.title,
            artist=song.artist,
            album=song.album,
            itunes_genre=song.itunes_genre,
            artwork_url=song.artwork_url,
            preview_url=None if song.preview_missing_at else song.preview_url,
            track_view_url=song.track_view_url,
        )
    return SongOut(
        track_id=None,
        itunes_track_id=song.itunes_track_id,
        title=song.title,
        artist=song.artist,
        album=song.album,
        itunes_genre=song.itunes_genre,
        artwork_url=str(song.artwork_url) if song.artwork_url else None,
        preview_url=str(song.preview_url),
        track_view_url=str(song.track_view_url) if song.track_view_url else None,
    )


def map_points(session: Session, track_ids: Iterable[int]) -> dict[int, MapPoint]:
    """Map positions of these songs (current feature maths only); missing = not laid out."""
    ids = list(set(track_ids))
    if not ids:
        return {}
    rows = session.execute(
        select(TrackMap.track_id, TrackMap.x, TrackMap.y)
        .where(TrackMap.track_id.in_(ids))
        .where(TrackMap.feature_version == FEATURE_VERSION)
    )
    return {t: MapPoint(x=x, y=y) for t, x, y in rows}


def map_computed_at(session: Session) -> datetime | None:
    """When the current layout was made (the time /api/map reports); None: no layout yet."""
    return session.scalar(
        select(func.max(TrackMap.computed_at)).where(TrackMap.feature_version == FEATURE_VERSION)
    )


def songs_by_id(session: Session, track_ids: Iterable[int]) -> dict[int, Track]:
    ids = list(track_ids)
    if not ids:
        return {}
    return {t.id: t for t in session.scalars(select(Track).where(Track.id.in_(ids)))}


def touch_last_used(session: Session, track_ids: Iterable[int], now: datetime) -> None:
    """One UPDATE for the whole set: eviction removes least recently used songs first."""
    ids = sorted(set(track_ids))
    if ids:
        session.execute(update(Track).where(Track.id.in_(ids)).values(last_used_at=now))


def feature_raw(session: Session, track_ids: Iterable[int]) -> dict[int, dict]:
    """Each song's stored `raw` analysis (key, pitch profile, genres…), current version only."""
    ids = list(dict.fromkeys(track_ids))
    if not ids:
        return {}
    rows = session.execute(
        select(TrackFeatures.track_id, TrackFeatures.raw).where(
            TrackFeatures.track_id.in_(ids), TrackFeatures.feature_version == FEATURE_VERSION
        )
    )
    return {track_id: raw or {} for track_id, raw in rows}


def profile_out(
    values: np.ndarray, percentiles: list[int | None], raw: Mapping | None
) -> ProfileOut:
    """The comparison sheet's view of one song: six traits with percentiles, plus what the
    analysis stored. Older rows may lack some keys; those come back empty."""
    raw = raw or {}
    chroma = raw.get("chroma_mean") or []
    genres = [GenreScore(name=str(n), score=float(s)) for n, s in (raw.get("genre_top3") or [])]
    seconds = raw.get("seconds_analysed")
    return ProfileOut(
        traits=[
            TraitOut(
                name=t.name,
                label=t.label,
                unit=t.unit,
                value=round(float(v), t.decimals),
                percentile=pct,
            )
            for t, v, pct in zip(TRAITS, values, percentiles, strict=True)
        ],
        chroma=[float(c) for c in chroma] if len(chroma) == 12 else [],
        key=raw.get("key") or None,
        genres=genres,
        seconds_analysed=float(seconds) if seconds is not None else None,
    )
