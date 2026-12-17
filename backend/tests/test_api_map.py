"""GET /api/map and song positions (Task 10)."""

import threading
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import get_session_factory
from app.core.config import Settings
from app.db.models import Artist, Track, TrackMap
from app.main import create_app
from app.similarity.map_store import recompute_map
from app.similarity.stats import recompute_stats
from tests.api_helpers import store_song
from tests.conftest import TEST_DATABASE_URL, make_api

URL = "/api/map"
FAMOUS = 886834


def lay_out(sessions, count: int, start: int = 1, **cols) -> list[int]:
    ids = [
        store_song(sessions, n, f"Song {n}", artist=f"Artist {n}", **cols)
        for n in range(start, start + count)
    ]
    recompute_stats(sessions)
    recompute_map(sessions)
    return ids


def test_map_empty_before_first_layout(api, db_session_factory):
    for n in (1, 2, 3):
        store_song(db_session_factory, n, f"Song {n}", artist=f"Artist {n}")
    body = api.get(URL).json()
    assert body["total"] == 3 and body["songs"]["id"] == [] and body["computed_at"] is None


def test_map_columns_line_up(api, db_session_factory):
    ids = lay_out(db_session_factory, 12)
    songs = api.get(URL).json()["songs"]
    assert sorted(songs["id"]) == sorted(ids)
    columns = ("x", "y", "nearest", "title", "artist", "artwork_url", "itunes_genre", "tour")
    assert all(len(songs[c]) == 12 for c in columns)
    i = songs["id"].index(ids[0])
    assert songs["title"][i] == "Song 1" and songs["itunes_genre"][i] == "Pop"
    assert all(0 <= v <= 1 for v in songs["x"] + songs["y"])


def test_map_sample_puts_protected_songs_first_and_caps(db_session_factory, itunes, analyzer):
    yesterday = datetime.now(UTC) - timedelta(days=1)
    charted = lay_out(db_session_factory, 5, start=1, last_charted_at=yesterday)
    lay_out(db_session_factory, 145, start=6)
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, map_sample_size=100
    )
    with make_api(db_session_factory, itunes, analyzer, settings) as api:
        body = api.get(URL).json()
    assert body["total"] == 150
    assert len(body["songs"]["id"]) == 100 and set(charted) <= set(body["songs"]["id"])


def test_map_sample_keeps_tour_songs_and_a_mix_when_new_releases_flood_it(
    db_session_factory, itunes, analyzer
):
    """Review finding: >sample_size protected songs (new releases) pushed the tour out."""
    now = datetime.now(UTC)
    recent = (now - timedelta(days=5)).date()
    tour = [
        store_song(db_session_factory, n, f"Hit {n}", last_charted_at=now - timedelta(days=1))
        for n in range(1, 21)
    ]
    for n in range(21, 201):  # 180 new releases: protected, not on the tour
        store_song(db_session_factory, n, f"New {n}", release_date=recent)
    older = [store_song(db_session_factory, n, f"Old {n}") for n in range(201, 261)]
    recompute_stats(db_session_factory)
    recompute_map(db_session_factory)
    settings = Settings(
        _env_file=None, environment="test", database_url=TEST_DATABASE_URL, map_sample_size=100
    )
    with make_api(db_session_factory, itunes, analyzer, settings) as api:
        ids = set(api.get(URL).json()["songs"]["id"])
    assert len(ids) == 100
    assert set(tour) <= ids  # every tour song
    assert len(ids & set(older)) >= 30  # protected songs fill at most half: the rest is a mix


def test_map_marks_tour_songs(api, db_session_factory):
    now = datetime.now(UTC)
    with db_session_factory.begin() as s:
        s.add(Artist(itunes_artist_id=FAMOUS, name="Famous", famous=True))
    top3 = store_song(
        db_session_factory, 1, "Hit", artist="Famous", ranked_for_artist_id=FAMOUS, artist_rank=3
    )
    rank11 = store_song(
        db_session_factory,
        2,
        "Deep cut",
        artist="Famous",
        ranked_for_artist_id=FAMOUS,
        artist_rank=11,
    )
    fresh = store_song(db_session_factory, 3, "Charting", last_charted_at=now - timedelta(days=3))
    old = store_song(
        db_session_factory, 4, "Was charting", last_charted_at=now - timedelta(days=20)
    )
    lay_out(db_session_factory, 8, start=5)
    songs = api.get(URL).json()["songs"]
    tour = dict(zip(songs["id"], songs["tour"], strict=True))
    assert (tour[top3], tour[rank11], tour[fresh], tour[old]) == (True, False, True, False)


def test_map_has_no_dangling_nearest(api, db_session_factory):
    ids = lay_out(db_session_factory, 12)
    with db_session_factory() as s:
        target = s.scalars(select(TrackMap.nearest_track_id).limit(1)).one()
        s.delete(s.get(Track, target))
        s.commit()
    songs = api.get(URL).json()["songs"]
    alive = set(ids) - {target}
    assert set(songs["id"]) == alive
    assert all(n is None or n in alive for n in songs["nearest"])
    assert None in songs["nearest"]  # the songs whose match was deleted, until the next layout


def test_map_works_while_services_load(db_session_factory):
    lay_out(db_session_factory, 10)
    release = threading.Event()

    def still_loading(settings, engine):
        release.wait(10)
        raise RuntimeError("never loads in this test")

    settings = Settings(_env_file=None, environment="test", database_url=TEST_DATABASE_URL)
    app = create_app(settings, services_factory=still_loading)
    app.dependency_overrides[get_session_factory] = lambda: db_session_factory
    try:
        with TestClient(app) as client:
            assert client.get(URL).status_code == 200
            busy = client.get("/api/recommendations", params={"track_id": 1})
            assert busy.status_code == 503 and busy.json()["error"] == "starting"
    finally:
        release.set()


def test_map_cache_refreshes_after_recompute(api, db_session_factory):
    lay_out(db_session_factory, 10)
    assert len(api.get(URL).json()["songs"]["id"]) == 10
    lay_out(db_session_factory, 3, start=11)
    assert len(api.get(URL).json()["songs"]["id"]) == 13


def test_map_sends_cache_control(api, db_session_factory):
    lay_out(db_session_factory, 10)
    assert api.get(URL).headers["cache-control"] == "public, max-age=300"


def test_songs_carry_map_positions(api, db_session_factory):
    ids = lay_out(db_session_factory, 10)
    late = store_song(db_session_factory, 50, "Late song", artist="Late artist")  # after the layout
    api.app.state.services.index.load()

    results = api.get("/api/recommendations", params={"track_id": ids[0], "k": 20}).json()[
        "results"
    ]
    by_id = {r["song"]["track_id"]: r["song"]["map"] for r in results}
    assert by_id[late] is None
    assert all(0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for t, p in by_id.items() if t != late)

    found = api.get("/api/search", params={"q": "Song 2"}).json()["catalog"]
    assert found and found[0]["map"] is not None
