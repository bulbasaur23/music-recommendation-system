"""Crawl planner (Task 8b): new releases per artist. Test DB + FakeItunes, fixed clock."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.core.config import Settings
from app.db.models import Artist, Track
from app.itunes.client import ItunesError
from app.itunes.models import ItunesAlbum
from app.similarity.catalog import song_key
from app.worker.planner import (
    PlanSettings,
    RequestBudget,
    TopSong,
    apply_ranks,
    plan_catalog,
    plan_releases,
)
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


# ------------------------------------------------------- back catalog (part 2)


def stored(sessions, n: int, title: str, artist="Ozzy Osbourne", artist_id=OZZY, **kw) -> int:
    with sessions.begin() as s:
        t = Track(
            itunes_track_id=900_000 + n,
            title=title,
            artist=artist,
            itunes_artist_id=artist_id,
            preview_url=f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a",
            source="worker",
            **kw,
        )
        s.add(t)
        s.flush()
        return t.id


def top_songs(*titles: str, artist="Ozzy Osbourne", artist_id=OZZY, start=1):
    return [
        itrack(start + i, title=t, artist=artist, artist_id=artist_id) for i, t in enumerate(titles)
    ]


def plan_back(sessions, itunes, catalog_keys=(), excluded=(), max_requests=60, cfg=CFG):
    return plan_catalog(
        sessions,
        itunes,
        now=NOW,
        cfg=cfg,
        catalog_keys=set(catalog_keys),
        excluded_ids=set(excluded),
        budget=RequestBudget(itunes, max_requests),
    )


def ranks(sessions) -> dict[str, tuple[int | None, int | None]]:
    with sessions() as s:
        return {t.title: (t.artist_rank, t.ranked_for_artist_id) for t in s.scalars(select(Track))}


def test_back_catalog_plans_the_top_20_missing_originals_in_popularity_order(db_session_factory):
    add_artist(db_session_factory, ADELE, "Adele")
    titles = [f"Song {i}" for i in range(1, 25)]
    itunes = FakeItunes()
    itunes.top_by_artist[ADELE] = top_songs(
        "Song 1", "Song 1 (Live)", *titles[1:], artist="Adele", artist_id=ADELE
    )

    tracks, tops, rejected = plan_back(db_session_factory, itunes)

    assert [t.title for t in tracks] == titles[:20]
    assert [s.key for s in tops[ADELE]] == [song_key("Adele", t) for t in titles[:20]]
    assert rejected["marker"] == 1
    assert artist_row(db_session_factory, ADELE).backfill_checked_at == NOW


def test_famous_artists_get_their_top_50(db_session_factory):
    add_artist(db_session_factory, OZZY, famous=True)
    add_artist(db_session_factory, ADELE, "Adele")
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs(*[f"Ozzy {i}" for i in range(80)])
    itunes.top_by_artist[ADELE] = top_songs(
        *[f"Adele {i}" for i in range(80)], artist="Adele", artist_id=ADELE, start=500
    )
    asked = []
    real = itunes.artist_top_songs
    itunes.artist_top_songs = lambda ids, per_artist: (
        asked.append((list(ids), per_artist)) or real(ids, per_artist)
    )

    tracks, tops, _ = plan_back(db_session_factory, itunes)

    assert len(tops[OZZY]) == 50 and len(tops[ADELE]) == 20
    assert asked == [([OZZY], 150), ([ADELE], 60)]  # famous batched apart, 3x the target
    assert [t.title for t in tracks[:2]] == ["Ozzy 0", "Ozzy 1"]  # famous first


def test_songs_already_stored_under_another_release_get_their_rank_not_a_second_copy(
    db_session_factory,
):
    add_artist(db_session_factory)
    stored(db_session_factory, 77, "Crazy Train (2002 Remaster)")
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs("Crazy Train", "No More Tears")
    catalog = {song_key("Ozzy Osbourne", "Crazy Train (2002 Remaster)")}

    tracks, tops, _ = plan_back(db_session_factory, itunes, catalog_keys=catalog)
    assert [t.title for t in tracks] == ["No More Tears"]

    stored(db_session_factory, 2, "No More Tears")  # as if ingested
    with db_session_factory.begin() as s:
        assert apply_ranks(s, OZZY, tops[OZZY]) == 2
    assert ranks(db_session_factory) == {
        "Crazy Train (2002 Remaster)": (1, OZZY),
        "No More Tears": (2, OZZY),
    }


def test_songs_in_eviction_cooldown_or_backoff_are_not_planned(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs("Evicted", "Backing Off", "Fresh")

    tracks, tops, rejected = plan_back(db_session_factory, itunes, excluded={900_001, 900_002})

    assert [t.title for t in tracks] == ["Fresh"]
    assert len(tops[OZZY]) == 3  # still in the top list: ranks don't shift
    assert rejected["excluded"] == 2


def test_ranks_are_cleared_for_songs_that_left_the_top_list(db_session_factory):
    stored(db_session_factory, 1, "Was Top", artist_rank=1, ranked_for_artist_id=OZZY)
    stored(db_session_factory, 2, "Still Top", artist_rank=2, ranked_for_artist_id=OZZY)
    stored(db_session_factory, 3, "Kanye's pick", artist_rank=4, ranked_for_artist_id=KANYE)
    top = [TopSong(song_key("Ozzy Osbourne", "Still Top"), frozenset({900_002}))]

    with db_session_factory.begin() as s:
        apply_ranks(s, OZZY, top)

    assert ranks(db_session_factory) == {
        "Was Top": (None, None),
        "Still Top": (1, OZZY),
        "Kanye's pick": (4, KANYE),  # another artist's ranking is not touched
    }


def test_a_joint_song_filed_under_the_co_artist_is_ranked_for_this_artist(db_session_factory):
    credit = "Eslabon Armado & Peso Pluma"
    add_artist(db_session_factory, 1500139475, "Peso Pluma")
    itunes = FakeItunes()
    itunes.top_by_artist[1500139475] = top_songs(
        "Ella Baila Sola", artist=credit, artist_id=1482429034
    )

    tracks, tops, _ = plan_back(db_session_factory, itunes)
    assert [t.title for t in tracks] == ["Ella Baila Sola"]

    stored(db_session_factory, 1, "Ella Baila Sola", artist=credit, artist_id=1482429034)
    with db_session_factory.begin() as s:
        apply_ranks(s, 1500139475, tops[1500139475])
    assert ranks(db_session_factory) == {"Ella Baila Sola": (1, 1500139475)}


def test_an_artist_is_rechecked_only_after_30_days(db_session_factory):
    add_artist(db_session_factory, OZZY, backfill_checked_at=NOW - timedelta(days=29))
    add_artist(db_session_factory, ADELE, "Adele", backfill_checked_at=NOW - timedelta(days=31))
    itunes = FakeItunes()
    asked = []
    real = itunes.artist_top_songs
    itunes.artist_top_songs = lambda ids, per_artist: (
        asked.append(list(ids)) or real(ids, per_artist)
    )

    plan_back(db_session_factory, itunes)

    assert asked == [[ADELE]]
    assert artist_row(db_session_factory, OZZY).backfill_checked_at == NOW - timedelta(days=29)


def test_back_catalog_stops_at_the_budget_and_on_itunes_errors(db_session_factory):
    add_artist(db_session_factory, OZZY)
    add_artist(db_session_factory, ADELE, "Adele")
    one = replace(CFG, artist_batch_size=1)
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs("A")

    tracks, _, rejected = plan_back(db_session_factory, itunes, max_requests=1, cfg=one)
    assert [t.title for t in tracks] == ["A"]
    assert artist_row(db_session_factory, ADELE).backfill_checked_at is None

    itunes.artist_errors = ItunesError("HTTP 503")
    tracks, _, rejected = plan_back(db_session_factory, itunes, cfg=one)
    assert tracks == [] and rejected["itunes_error"] == 1
    assert artist_row(db_session_factory, ADELE).backfill_checked_at is None


# ------------------------------------------------- run limit and dry runs (Task 7)


def test_release_songs_cut_by_the_run_limit_leave_their_artist_due(db_session_factory):
    add_artist(db_session_factory, OZZY, famous=True)
    add_artist(db_session_factory, ADELE, "Adele")
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.albums_by_artist[ADELE] = [album(2, TODAY, artist_id=ADELE, artist="Adele")]
    itunes.tracks_by_album = {
        1: songs(1, "O1", "O2"),
        2: songs(2, "A1", "A2", artist_id=ADELE, artist="Adele"),
    }

    tracks, rejected = plan_releases(
        db_session_factory,
        itunes,
        now=NOW,
        cfg=CFG,
        known_keys=set(),
        budget=RequestBudget(itunes, 60),
        max_tracks=3,
    )

    assert [t.title for t in tracks] == ["O1", "O2", "A1"]
    assert rejected["over_limit"] == 1
    assert artist_row(db_session_factory, OZZY).next_check_at > NOW
    adele = artist_row(db_session_factory, ADELE)
    assert adele.next_check_at < NOW and adele.newest_release_date is None  # retried in full


def test_catalog_songs_cut_by_the_run_limit_leave_their_artist_due(db_session_factory):
    add_artist(db_session_factory, OZZY, famous=True)
    add_artist(db_session_factory, ADELE, "Adele")
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs("O1", "O2")
    itunes.top_by_artist[ADELE] = top_songs("A1", "A2", artist="Adele", artist_id=ADELE, start=50)

    tracks, tops, rejected = plan_catalog(
        db_session_factory,
        itunes,
        now=NOW,
        cfg=CFG,
        catalog_keys=set(),
        excluded_ids=set(),
        budget=RequestBudget(itunes, 60),
        max_tracks=3,
    )

    assert [t.title for t in tracks] == ["O1", "O2", "A1"]
    assert len(tops[ADELE]) == 2  # ranks still known for what is stored
    assert artist_row(db_session_factory, OZZY).backfill_checked_at == NOW
    assert artist_row(db_session_factory, ADELE).backfill_checked_at is None


def test_a_dry_run_plans_but_moves_no_schedule(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.tracks_by_album = {1: songs(1, "New")}
    itunes.top_by_artist[OZZY] = top_songs("Hit")
    budget = RequestBudget(itunes, 60)

    releases, _ = plan_releases(
        db_session_factory, itunes, now=NOW, cfg=CFG, known_keys=set(), budget=budget, dry_run=True
    )
    catalog, _, _ = plan_catalog(
        db_session_factory,
        itunes,
        now=NOW,
        cfg=CFG,
        catalog_keys=set(),
        excluded_ids=set(),
        budget=budget,
        dry_run=True,
    )

    assert [t.title for t in releases + catalog] == ["New", "Hit"]
    row = artist_row(db_session_factory)
    assert row.next_check_at < NOW and row.newest_release_date is None
    assert row.backfill_checked_at is None


def test_old_songs_inside_a_new_release_are_not_new(db_session_factory):
    add_artist(db_session_factory)  # seen live: a 2026 EP carrying a 2003 song
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY - timedelta(days=10))]
    itunes.tracks_by_album = {
        1: [
            itrack(
                10,
                title="Brand New",
                artist="Ozzy Osbourne",
                artist_id=OZZY,
                collection_id=1,
                release_date=TODAY - timedelta(days=10),
            ),
            itrack(
                11,
                title="Old Favourite",
                artist="Ozzy Osbourne",
                artist_id=OZZY,
                collection_id=1,
                release_date=date(2003, 11, 18),
            ),
            itrack(12, title="Undated", artist="Ozzy Osbourne", artist_id=OZZY, collection_id=1),
        ]
    }

    tracks, rejected = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["Brand New", "Undated"]
    assert rejected["not_new"] == 1


# --------------------------------------------- final review fixes (2026-12-15)


def test_future_pre_order_albums_are_ignored(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [
        album(1, TODAY + timedelta(days=20)),
        album(2, TODAY - timedelta(days=3)),
    ]
    itunes.tracks_by_album = {1: songs(1, "Not Out Yet"), 2: songs(2, "Out Now")}

    tracks, _ = plan(db_session_factory, itunes)

    assert [t.title for t in tracks] == ["Out Now"]
    assert artist_row(db_session_factory).newest_release_date == TODAY - timedelta(days=3)


def test_schedule_writes_can_be_deferred_until_the_songs_are_ingested(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.albums_by_artist[OZZY] = [album(1, TODAY)]
    itunes.tracks_by_album = {1: songs(1, "New")}
    itunes.top_by_artist[OZZY] = top_songs("Hit")
    budget = RequestBudget(itunes, 60)
    deferred = []

    plan_releases(
        db_session_factory,
        itunes,
        now=NOW,
        cfg=CFG,
        known_keys=set(),
        budget=budget,
        deferred=deferred,
    )
    plan_catalog(
        db_session_factory,
        itunes,
        now=NOW,
        cfg=CFG,
        catalog_keys=set(),
        excluded_ids=set(),
        budget=budget,
        deferred=deferred,
    )
    row = artist_row(db_session_factory)
    assert row.next_check_at < NOW and row.backfill_checked_at is None  # nothing written yet

    for write in deferred:
        write()
    row = artist_row(db_session_factory)
    assert row.next_check_at > NOW and row.backfill_checked_at == NOW


def test_an_artist_missing_from_apples_answer_keeps_its_ranks_and_stays_due(db_session_factory):
    add_artist(db_session_factory, OZZY, famous=True)
    add_artist(db_session_factory, KANYE, "Kanye West", famous=True)
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = top_songs("Crazy Train")  # Kanye: absent from the answer

    tracks, tops, rejected = plan_back(db_session_factory, itunes)

    assert KANYE not in tops  # no empty list: apply_ranks would wipe his ranks
    assert rejected["unanswered"] == 1
    assert artist_row(db_session_factory, KANYE).backfill_checked_at is None
    assert artist_row(db_session_factory, OZZY).backfill_checked_at == NOW


def test_famous_batches_stay_within_the_measured_response_size(db_session_factory):
    from app.itunes.client import MAX_LOOKUP_ROWS

    for i in range(20):
        add_artist(db_session_factory, 1000 + i, f"Famous {i}", famous=True)
    itunes = FakeItunes()
    asked = []
    real = itunes.artist_top_songs
    itunes.artist_top_songs = lambda ids, per_artist: (
        asked.append((len(list(ids)), per_artist)) or real(ids, per_artist)
    )

    plan_back(db_session_factory, itunes)

    assert all(n * per <= MAX_LOOKUP_ROWS for n, per in asked)
    assert sum(n for n, _ in asked) == 20


def test_a_famous_artists_rank_is_not_taken_over_by_a_non_famous_co_artist(db_session_factory):
    queen, bowie = 3296287, 250066
    add_artist(db_session_factory, queen, "Queen", famous=True)
    add_artist(db_session_factory, bowie, "David Bowie")  # registered from a chart
    stored(db_session_factory, 1, "Under Pressure", artist="Queen & David Bowie", artist_id=queen)
    key = song_key("Queen & David Bowie", "Under Pressure")
    entry = TopSong(key, frozenset({900_001}))

    with db_session_factory.begin() as s:
        apply_ranks(s, queen, [TopSong("x", frozenset())] * 2 + [entry])  # Queen: rank 3
        apply_ranks(s, bowie, [entry])  # Bowie: rank 1, but not famous
    assert ranks(db_session_factory) == {"Under Pressure": (3, queen)}

    with db_session_factory.begin() as s:  # two famous artists: the better rank wins
        s.get(Artist, bowie).famous = True
    with db_session_factory.begin() as s:
        apply_ranks(s, bowie, [entry])
    assert ranks(db_session_factory) == {"Under Pressure": (1, bowie)}


def test_a_song_in_cooldown_is_not_planned_under_another_release_id(db_session_factory):
    add_artist(db_session_factory)
    itunes = FakeItunes()
    itunes.top_by_artist[OZZY] = [  # the original album copy (earlier) wins over the evicted id
        itrack(
            11,
            title="Evicted",
            artist="Ozzy Osbourne",
            artist_id=OZZY,
            release_date=date(1980, 9, 20),
        ),
        itrack(1, title="Evicted", artist="Ozzy Osbourne", artist_id=OZZY),
        itrack(2, title="Fresh", artist="Ozzy Osbourne", artist_id=OZZY),
    ]

    tracks, _, rejected = plan_back(db_session_factory, itunes, excluded={900_001})

    assert [t.title for t in tracks] == ["Fresh"]
    assert rejected["excluded"] == 1
