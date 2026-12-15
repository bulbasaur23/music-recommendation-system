"""Crawl planner (Task 8b): new releases per artist. Test DB + FakeItunes, fixed clock."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from app.core.config import Settings
from app.db.models import Artist
from app.itunes.client import ItunesError
from app.itunes.models import ItunesAlbum
from app.similarity.catalog import song_key
from app.worker.planner import PlanSettings, RequestBudget, plan_releases
from tests.ingest_fakes import FakeItunes, itrack

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
TODAY = NOW.date()
CFG = PlanSettings.from_settings(Settings(_env_file=None))
OZZY, KANYE, ADELE = 886834, 2715720, 262836961


def album(
    cid: int,
    released: date | None,
    artist_id: int = OZZY,
    name: str | None = None,
    artist: str = "Ozzy Osbourne",
) -> ItunesAlbum:
    return ItunesAlbum(
        collection_id=cid,
        name=name or f"Album {cid}",
        artist_id=artist_id,
        artist=artist,
        release_date=released,
        track_count=2,
    )


def songs(cid: int, *titles: str, artist_id: int = OZZY, artist: str = "Ozzy Osbourne"):
    return [
        itrack(cid * 10 + i, title=t, artist=artist, artist_id=artist_id, collection_id=cid)
        for i, t in enumerate(titles)
    ]


def add_artist(sessions, artist_id=OZZY, name="Ozzy Osbourne", **kw):
    with sessions.begin() as s:
        s.add(
            Artist(
                itunes_artist_id=artist_id, name=name, next_check_at=NOW - timedelta(hours=1), **kw
            )
        )


def plan(sessions, itunes, known=(), max_requests=60, cfg=CFG):
    return plan_releases(
        sessions,
        itunes,
        now=NOW,
        cfg=cfg,
        known_keys=set(known),
        budget=RequestBudget(itunes, max_requests),
    )


def artist_row(sessions, artist_id=OZZY) -> Artist:
    with sessions() as s:
        return s.get(Artist, artist_id)


def test_first_check_takes_only_albums_from_the_last_90_days(db_session_factory):
    add_artist(db_session_factory)  # never checked: newest_release_date is NULL
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [
        album(1, TODAY - timedelta(days=10)),
        album(2, TODAY - timedelta(days=200)),
    ]
    itunes.tracks_by_album = {1: songs(1, "New One", "New Two"), 2: songs(2, "Old")}

    tracks, rejected = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["New One", "New Two"]
    assert itunes.album_track_calls == [[1]]  # the old album's tracklist is never fetched
    assert artist_row(db_session_factory).newest_release_date == TODAY - timedelta(days=10)


def test_later_checks_take_only_albums_newer_than_the_last_seen(db_session_factory):
    seen = TODAY - timedelta(days=30)
    add_artist(db_session_factory, newest_release_date=seen)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, seen + timedelta(days=5)), album(2, seen)]
    itunes.tracks_by_album = {1: songs(1, "Newer"), 2: songs(2, "Already seen")}

    tracks, _ = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["Newer"]
    assert artist_row(db_session_factory).newest_release_date == seen + timedelta(days=5)


def test_live_albums_are_skipped_without_fetching_their_tracks(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [
        album(1, TODAY - timedelta(days=3), name="Back To The Beginning (Live)"),
        album(2, TODAY - timedelta(days=5), name="Greatest Hits"),
    ]
    itunes.tracks_by_album = {1: songs(1, "Crazy Train"), 2: songs(2, "Paranoid")}

    tracks, _ = plan(db_session_factory, itunes)

    assert tracks == []
    assert itunes.album_track_calls == []
    # a live album is not a new release: the baseline does not move past it
    assert artist_row(db_session_factory).newest_release_date is None


def test_next_check_is_daily_for_famous_weekly_for_others_monthly_for_inactive(db_session_factory):
    recent, stale = TODAY - timedelta(days=20), TODAY - timedelta(days=400)
    add_artist(db_session_factory, OZZY, famous=True, newest_release_date=recent)
    add_artist(db_session_factory, ADELE, "Adele", newest_release_date=recent)
    add_artist(db_session_factory, KANYE, "Kanye West", famous=True, newest_release_date=stale)
    add_artist(db_session_factory, 5, "Nobody")  # nothing known, nothing returned

    plan(db_session_factory, FakeItunes())

    due = {a: artist_row(db_session_factory, a).next_check_at for a in (OZZY, ADELE, KANYE, 5)}
    assert due == {
        OZZY: NOW + timedelta(days=1),
        ADELE: NOW + timedelta(days=7),
        KANYE: NOW + timedelta(days=30),
        5: NOW + timedelta(days=30),
    }


def test_famous_artists_are_checked_first_when_the_budget_is_short(db_session_factory):
    add_artist(db_session_factory, ADELE, "Adele")
    add_artist(db_session_factory, OZZY, famous=True)  # due later than Adele, but famous
    with db_session_factory.begin() as s:
        s.get(Artist, OZZY).next_check_at = NOW - timedelta(minutes=1)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.tracks_by_album = {1: songs(1, "Famous New")}

    one_by_one = replace(CFG, artist_batch_size=1)
    tracks, _ = plan(
        db_session_factory, itunes, max_requests=2, cfg=one_by_one
    )  # albums + tracklist

    assert [t.title for t in tracks] == ["Famous New"]
    assert artist_row(db_session_factory, OZZY).next_check_at > NOW
    assert artist_row(db_session_factory, ADELE).next_check_at < NOW  # still due next crawl


def test_an_artist_apple_returns_nothing_for_still_gets_rescheduled(db_session_factory):
    add_artist(db_session_factory)
    tracks, _ = plan(db_session_factory, FakeItunes())
    assert tracks == []
    assert artist_row(db_session_factory).next_check_at == NOW + timedelta(days=30)


def test_tracks_already_in_the_catalog_are_not_planned_again(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.tracks_by_album = {1: songs(1, "Known", "Unknown")}

    tracks, rejected = plan(db_session_factory, itunes, known=[song_key("Ozzy Osbourne", "Known")])

    assert [t.title for t in tracks] == ["Unknown"]
    assert rejected["duplicate"] == 1


def test_a_joint_album_counts_but_another_acts_album_does_not(db_session_factory):
    add_artist(db_session_factory, KANYE, "Kanye West")
    itunes = FakeItunes()
    joint, other = 1396520066, 1484936942
    itunes.albums_by_artist[KANYE] = [
        album(1, TODAY, artist_id=joint, artist="KIDS SEE GHOSTS, Kanye West & Kid Cudi"),
        album(2, TODAY, artist_id=other, artist="Sunday Service Choir"),
    ]
    itunes.tracks_by_album = {
        1: songs(1, "Reborn", artist_id=joint, artist="KIDS SEE GHOSTS, Kanye West & Kid Cudi"),
        2: songs(2, "Ultralight Beam", artist_id=other, artist="Sunday Service Choir"),
    }

    tracks, _ = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["Reborn"]
    assert itunes.album_track_calls == [[1]]


def test_a_joint_song_planned_for_two_artists_is_planned_once(db_session_factory):
    add_artist(db_session_factory, KANYE, "Kanye West")
    add_artist(db_session_factory, ADELE, "Kid Cudi")
    credit = "Kanye West & Kid Cudi"
    itunes = FakeItunes()
    itunes.albums_by_artist[KANYE] = [album(1, TODAY, artist_id=KANYE, artist=credit)]
    itunes.albums_by_artist[ADELE] = [album(1, TODAY, artist_id=KANYE, artist=credit)]
    itunes.tracks_by_album = {1: songs(1, "Together", artist_id=KANYE, artist=credit)}

    tracks, _ = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["Together"]


def test_an_itunes_failure_keeps_finished_batches_and_leaves_the_rest_due(db_session_factory):
    add_artist(db_session_factory, OZZY, famous=True)
    add_artist(db_session_factory, ADELE, "Adele")
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.tracks_by_album = {1: songs(1, "Made It")}
    real = itunes.artist_albums
    calls = []

    def flaky(ids, per_artist=5):
        calls.append(list(ids))
        if len(calls) == 2:
            raise ItunesError("HTTP 503 after 4 attempts")
        return real(ids, per_artist)

    itunes.artist_albums = flaky

    tracks, rejected = plan(db_session_factory, itunes, cfg=replace(CFG, artist_batch_size=1))

    assert [t.title for t in tracks] == ["Made It"]  # the finished batch is kept
    assert rejected["itunes_error"] == 1
    assert artist_row(db_session_factory, OZZY).next_check_at > NOW
    assert artist_row(db_session_factory, ADELE).next_check_at < NOW  # retried next crawl


def test_request_budget_counts_calls_since_it_started():
    itunes = FakeItunes()
    itunes.api_calls = 7
    budget = RequestBudget(itunes, 3)
    itunes.api_calls = 9
    assert budget.remaining == 1
