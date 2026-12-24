"""`python -m app.worker clean`: remove stored songs the originals filter rejects today.

Deleting can't be undone, so the first run only lists the songs and gives a code; only a
run given that exact code deletes, and only that exact list.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import Artist, EvictedTrack, Track, TrackFeatures, TrackMap
from app.similarity.stats import recompute_stats, stats_are_stale
from app.worker import __main__ as cli
from app.worker.clean import RuleBreaker, clean, confirm_code
from tests.ingest_fakes import itrack

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
DEMO, TALK = 900_002, 900_004
FAMOUS = 886834


@pytest.fixture
def catalog(db_session_factory, ingestor):
    """Four songs; numbers 2 (a demo) and 4 (an interview) got in before the filter knew them."""
    for n in range(1, 5):
        ingestor.ingest_track(itrack(n), source="worker")
    rename(db_session_factory, DEMO, "Eye of the Beholder (January 1988 Demo)", "Metallica")
    rename(db_session_factory, TALK, "Interview with John Lennon (1980)", "John Lennon")
    return db_session_factory


def rename(sessions, itunes_id: int, title: str, artist: str) -> None:
    with sessions.begin() as s:
        track = s.scalar(select(Track).where(Track.itunes_track_id == itunes_id))
        track.title, track.artist = title, artist


def ids(sessions) -> set[int]:
    with sessions() as s:
        return set(s.scalars(select(Track.itunes_track_id)))


def test_without_a_code_it_lists_and_deletes_nothing(catalog):
    before = ids(catalog)

    report = clean(catalog, now=NOW, confirm=None)

    assert [f.label for f in report.found] == [
        "spoken: Interview with John Lennon (1980) | John Lennon",
        "marker: Eye of the Beholder (January 1988 Demo) | Metallica",
    ]
    assert report.code == confirm_code(report.found)
    assert report.removed == 0
    assert ids(catalog) == before


def test_the_code_from_the_list_deletes_exactly_that_list(catalog):
    code = clean(catalog, now=NOW, confirm=None).code

    report = clean(catalog, now=NOW, confirm=code)

    assert report.removed == 2
    assert ids(catalog) == {900_001, 900_003}
    with catalog() as s:
        assert s.scalar(select(func.count()).select_from(TrackFeatures)) == 2
        rows = s.execute(select(EvictedTrack.itunes_track_id, EvictedTrack.evicted_at)).all()
        evicted = {itunes_id: at for itunes_id, at in rows}
    assert evicted == {DEMO: NOW, TALK: NOW}  # recorded like any eviction


@pytest.mark.parametrize("code", ["", "2", "2-00000000", "yes"])
def test_a_wrong_code_deletes_nothing(catalog, code):
    before = ids(catalog)
    report = clean(catalog, now=NOW, confirm=code)
    assert (report.removed, report.refused) == (0, True)
    assert ids(catalog) == before


def test_a_list_that_changed_since_it_was_shown_deletes_nothing(catalog):
    """Same count, another song: the code must not fit."""
    code = clean(catalog, now=NOW, confirm=None).code
    rename(catalog, DEMO, "Eye of the Beholder", "Metallica")
    rename(catalog, 900_003, "One (Demo)", "Metallica")

    report = clean(catalog, now=NOW, confirm=code)

    assert (len(report.found), report.removed, report.refused) == (2, 0, True)
    assert len(ids(catalog)) == 4


def test_protected_songs_go_too(catalog):
    """Protection is about space; these don't belong here at all."""
    with catalog.begin() as s:
        s.add(Artist(itunes_artist_id=FAMOUS, name="Metallica", famous=True))
        track = s.scalar(select(Track).where(Track.itunes_track_id == DEMO))
        track.artist_rank, track.ranked_for_artist_id = 1, FAMOUS
        track.last_charted_at = NOW - timedelta(days=1)
    code = clean(catalog, now=NOW, confirm=None).code
    assert clean(catalog, now=NOW, confirm=code).removed == 2


def test_a_clean_catalog_has_nothing_to_confirm(db_session_factory, ingestor):
    ingestor.ingest_track(itrack(1), source="worker")
    report = clean(db_session_factory, now=NOW, confirm=None)
    assert (report.found, report.code, report.removed) == ([], None, 0)
    assert clean(db_session_factory, now=NOW, confirm="0-e3b0c442").refused


def test_the_code_names_the_count_and_ignores_order():
    a = RuleBreaker(1, 11, "One (Demo)", "Metallica", "marker")
    b = RuleBreaker(2, 22, "Two (Demo)", "Metallica", "marker")
    assert confirm_code([a, b]) == confirm_code([b, a])
    assert confirm_code([a, b]).startswith("2-")
    assert confirm_code([a]) != confirm_code([b])


def test_removal_refreshes_stats_and_map(catalog):
    recompute_stats(catalog)
    code = clean(catalog, now=NOW, confirm=None).code

    result = cli.clean_now(catalog, now=NOW, confirm=code)

    assert result["removed"] == 2
    assert result["stats_tracks"] == 2
    with catalog() as s:
        assert not stats_are_stale(s)
        mapped = set(s.scalars(select(TrackMap.track_id)))
        assert mapped <= set(s.scalars(select(Track.id)))


def test_listing_leaves_the_stats_alone(catalog):
    result = cli.clean_now(catalog, now=NOW, confirm=None)
    assert (result["removed"], result["stats_tracks"], result["map_tracks"]) == (0, 0, 0)


def test_cli_has_a_clean_command():
    parse = cli.build_parser().parse_args
    assert parse(["clean"]).confirm is None
    assert parse(["clean", "--confirm=63-0a1b2c3d"]).confirm == "63-0a1b2c3d"


def test_the_page_says_what_happened_and_what_to_do_next():
    found = [RuleBreaker(1, 11, "One (Demo)", "Metallica", "marker")]
    code = confirm_code(found)
    base = {"found": [f.label for f in found], "code": code, "stats_tracks": 0, "map_tracks": 0}

    listed = cli.clean_markdown(base | {"removed": 0, "refused": False})
    assert "marker: One (Demo) | Metallica" in listed
    assert "Nothing was deleted" in listed and code in listed

    refused = cli.clean_markdown(base | {"removed": 0, "refused": True})
    assert "doesn't match" in refused and "Nothing was deleted" in refused

    done = cli.clean_markdown(base | {"removed": 1, "refused": False})
    assert "Removed 1 song" in done and "Nothing was deleted" not in done

    empty = cli.clean_markdown(base | {"found": [], "code": None, "removed": 0, "refused": False})
    assert "Nothing to remove" in empty
