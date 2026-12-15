"""Artist bookkeeping (Task 8b): curated famous list, artist registry, backfill."""

from collections import Counter
from datetime import UTC, date, datetime

from sqlalchemy import select

from app.db.models import Artist, Track
from app.itunes.famous_artists import FAMOUS_ARTISTS, FamousArtist
from app.itunes.genres import CHART_GENRES, SEED_GENRES
from app.similarity.catalog import song_key
from app.worker.artists import (
    backfill_track_artists,
    mark_charted,
    register_artists,
    sync_famous,
)
from tests.ingest_fakes import FakeItunes, itrack

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


def stored_track(n: int, **overrides) -> Track:
    fields = {
        "itunes_track_id": 900_000 + n,
        "title": f"Song {n}",
        "artist": "Artist",
        "preview_url": f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a",
        "source": "worker",
    }
    return Track(**(fields | overrides))


# ------------------------------------------------------------ curated list


def test_famous_list_covers_every_seed_genre():
    per_genre = Counter(a.genre for a in FAMOUS_ARTISTS)
    assert set(per_genre) == set(CHART_GENRES.values())  # English-language genres only
    assert all(8 <= n <= 12 for n in per_genre.values()), per_genre
    assert 130 <= len(FAMOUS_ARTISTS) <= 200
    ids = [a.itunes_artist_id for a in FAMOUS_ARTISTS]
    assert len(ids) == len(set(ids)), "an artist is listed twice"
    assert all(i > 0 and a.name.strip() for i, a in zip(ids, FAMOUS_ARTISTS, strict=True))


def test_sync_famous_sets_and_clears_the_flag(db_session_factory):
    with db_session_factory.begin() as s:
        s.add(Artist(itunes_artist_id=3, name="Was famous", famous=True))
        s.add(Artist(itunes_artist_id=4, name="Never famous"))
    listed = [FamousArtist(1, "Queen", "Rock"), FamousArtist(3, "Was famous", "Pop")]

    with db_session_factory.begin() as s:
        assert sync_famous(s, listed[:1]) == 1
    with db_session_factory() as s:
        rows = {a.itunes_artist_id: a for a in s.scalars(select(Artist))}
    assert (rows[1].famous, rows[1].name, rows[1].genre) == (True, "Queen", "Rock")
    assert rows[1].next_check_at is not None  # a newly listed artist is due at once
    assert rows[3].famous is False  # dropped from the list
    assert rows[4].famous is False

    with db_session_factory.begin() as s:
        assert sync_famous(s, listed) == 2
    with db_session_factory() as s:
        assert s.get(Artist, 3).famous is True


def test_register_artists_adds_only_new_ones(db_session_factory):
    with db_session_factory.begin() as s:
        s.add(Artist(itunes_artist_id=7, name="Known", genre="Rock", famous=True))
    tracks = [
        itrack(1, artist="Known", artist_id=7),
        itrack(2, artist="New", artist_id=8, itunes_genre="Jazz"),
        itrack(3, artist="New", artist_id=8),
        itrack(4, artist="No id"),  # Apple left the artist id out
    ]
    with db_session_factory.begin() as s:
        assert register_artists(s, tracks) == 1
    with db_session_factory() as s:
        known, new = s.get(Artist, 7), s.get(Artist, 8)
        assert (known.name, known.famous) == ("Known", True)  # untouched
        assert (new.name, new.genre, new.famous) == ("New", "Jazz", False)


def test_backfill_fills_artist_id_and_release_date_for_old_tracks(db_session_factory):
    with db_session_factory.begin() as s:
        s.add_all([stored_track(1), stored_track(2), stored_track(3, itunes_artist_id=5)])
    itunes = FakeItunes(
        catalog={
            900_001: itrack(1, artist="Ozzy", artist_id=886834, release_date=date(1980, 9, 20)),
            900_002: itrack(2, artist="Adele", artist_id=262836961),
        }
    )

    assert backfill_track_artists(db_session_factory, itunes) == 2

    with db_session_factory() as s:
        got = {
            t.itunes_track_id: (t.itunes_artist_id, t.release_date)
            for t in s.scalars(select(Track))
        }
        assert got == {
            900_001: (886834, date(1980, 9, 20)),
            900_002: (262836961, None),
            900_003: (5, None),  # already had one: not looked up
        }
        assert {a.name for a in s.scalars(select(Artist))} == {"Ozzy", "Adele"}
    assert itunes.api_calls == 1  # one batched lookup


def test_backfill_ignores_tracks_apple_no_longer_returns(db_session_factory):
    with db_session_factory.begin() as s:
        s.add_all([stored_track(1), stored_track(2)])
    itunes = FakeItunes(catalog={900_002: itrack(2, artist_id=9)})

    assert backfill_track_artists(db_session_factory, itunes) == 1

    with db_session_factory() as s:
        assert (
            s.scalar(select(Track.itunes_artist_id).where(Track.itunes_track_id == 900_001)) is None
        )


def test_backfill_with_nothing_to_do_makes_no_request(db_session_factory):
    itunes = FakeItunes()
    assert backfill_track_artists(db_session_factory, itunes) == 0
    assert itunes.api_calls == 0


def test_mark_charted_sets_last_charted_at(db_session_factory):
    with db_session_factory.begin() as s:
        s.add_all([stored_track(1), stored_track(2)])
    with db_session_factory.begin() as s:
        assert mark_charted(s, [900_001, 123], NOW) == 1
    with db_session_factory() as s:
        got = dict(s.execute(select(Track.itunes_track_id, Track.last_charted_at)).all())
    assert got == {900_001: NOW, 900_002: None}


def test_mark_charted_also_marks_the_same_song_stored_under_another_release(db_session_factory):
    with db_session_factory.begin() as s:  # the album copy is stored; the single charts
        s.add_all(
            [
                stored_track(1, title="Hello", artist="Adele"),
                stored_track(2, title="Hello (feat. Nobody)", artist="Adele"),  # same song_key
                stored_track(3, title="Hello", artist="Lionel Richie"),  # another song
            ]
        )
    with db_session_factory.begin() as s:
        assert mark_charted(s, [900_099], NOW, keys={song_key("Adele", "Hello")}) == 2
    with db_session_factory() as s:
        got = dict(s.execute(select(Track.itunes_track_id, Track.last_charted_at)).all())
    assert got == {900_001: NOW, 900_002: NOW, 900_003: None}


def test_chart_genres_are_the_english_language_seed_genres():
    assert set(CHART_GENRES.items()) < set(SEED_GENRES.items())
    assert set(SEED_GENRES.values()) - set(CHART_GENRES.values()) == {"Latin", "K-Pop", "World"}


def test_artists_registered_by_a_crawl_are_due_at_the_crawls_own_time(db_session_factory):
    then = datetime(2020, 1, 1, tzinfo=UTC)  # the database clock may run ahead of ours
    with db_session_factory.begin() as s:
        register_artists(s, [itrack(1, artist_id=55)], now=then)
        sync_famous(s, [FamousArtist(66, "Famous", "Pop")], now=then)
    with db_session_factory() as s:
        assert {a.itunes_artist_id: a.next_check_at for a in s.scalars(select(Artist))} == {
            55: then,
            66: then,
        }
