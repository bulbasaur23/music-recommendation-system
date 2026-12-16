"""GET /api/search (Task 9): catalog first, iTunes fallback, "Error" when neither has it."""

from app.audio.features import FEATURE_VERSION
from app.itunes.client import ItunesUnavailableError
from tests.api_helpers import store_song
from tests.ingest_fakes import itrack


def test_catalog_matches_come_first_and_skip_itunes_when_enough(api, db_session_factory, itunes):
    for n in range(1, 6):
        store_song(db_session_factory, n, f"Hello {n}", artist="Lionel")
    response = api.get("/api/search", params={"q": "hello"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["catalog"]) == 5
    assert body["itunes"] == []
    assert itunes.searches == []  # 5 matches: no iTunes request spent
    first = body["catalog"][0]
    assert first["track_id"] is not None
    assert first["preview_url"].startswith("https://audio-ssl.itunes.apple.com/")


def test_typo_still_matches(api, db_session_factory):
    adele = store_song(db_session_factory, 1, "Hello", artist="Adele")
    store_song(db_session_factory, 2, "Bad Guy", artist="Billie Eilish")
    body = api.get("/api/search", params={"q": "helo adel"}).json()
    assert [s["track_id"] for s in body["catalog"]] == [adele]


def test_itunes_fills_in_under_five_matches_without_duplicates(api, db_session_factory, itunes):
    store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.search_results = [
        itrack(1, title="Hello (Live at the BBC)", artist="Adele"),  # stored song's other release
        itrack(2, title="Hello", artist="Adele"),  # another release, same key
        itrack(3, title="Hello", artist="Lionel Richie"),
    ]
    body = api.get("/api/search", params={"q": "hello"}).json()
    assert len(body["catalog"]) == 1
    assert [s["artist"] for s in body["itunes"]] == ["Lionel Richie"]
    assert body["itunes"][0]["track_id"] is None


def test_songs_from_other_feature_maths_are_not_offered(api, db_session_factory, itunes):
    store_song(db_session_factory, 1, "Hello", artist="Adele", version=FEATURE_VERSION + 1)
    itunes.search_results = [itrack(3, title="Hello", artist="Lionel Richie")]
    body = api.get("/api/search", params={"q": "hello"}).json()
    assert body["catalog"] == []


def test_nothing_anywhere_is_404_not_found(api, itunes):
    response = api.get("/api/search", params={"q": "zzqqxx"})
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"
    assert itunes.searches == ["zzqqxx"]


def test_itunes_down_still_returns_catalog_matches(api, db_session_factory, itunes):
    store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.search_error = ItunesUnavailableError("retries exhausted")
    response = api.get("/api/search", params={"q": "hello"})
    assert response.status_code == 200
    assert len(response.json()["catalog"]) == 1
    assert response.json()["itunes"] == []


def test_itunes_down_and_no_matches_is_503(api, itunes):
    itunes.search_error = ItunesUnavailableError("retries exhausted")
    response = api.get("/api/search", params={"q": "zzqqxx"})
    assert response.status_code == 503
    assert response.json()["error"] == "itunes_unavailable"


def test_query_length_is_validated(api):
    for q in ("x", "x" * 101, "   "):
        response = api.get("/api/search", params={"q": q})
        assert response.status_code == 422, q
        assert response.json()["error"] == "invalid"


def test_itunes_hit_for_a_stored_song_returns_the_stored_song(api, db_session_factory, itunes):
    """The fuzzy match missed it, iTunes found it: show the catalog row, not a copy."""
    stored = store_song(db_session_factory, 1, "Someone Like You", artist="Adele")
    itunes.search_results = [
        itrack(5, title="Someone Like You", artist="Adele"),  # another release of it
        itrack(6, title="Rolling in the Deep", artist="Adele"),
    ]
    body = api.get("/api/search", params={"q": "sly adele 2011"}).json()
    assert [s["track_id"] for s in body["catalog"]] == [stored]
    assert [s["title"] for s in body["itunes"]] == ["Rolling in the Deep"]


def test_no_db_connection_is_held_while_asking_itunes(api, itunes):
    """Final review I2: a slow iTunes call must not hold one of the pool's connections."""
    from contextlib import contextmanager

    services = api.app.state.services
    inner, open_sessions, seen = services.sessions, [0], []

    @contextmanager
    def tracking():
        open_sessions[0] += 1
        try:
            with inner() as session:
                yield session
        finally:
            open_sessions[0] -= 1

    services.sessions = tracking

    def search(term, limit=10):
        seen.append(open_sessions[0])
        return [itrack(1, title="Hello", artist="Adele")]

    itunes.search = search
    assert api.get("/api/search", params={"q": "hello adele"}).status_code == 200
    assert seen == [0]


def test_itunes_fallback_is_limited_per_visitor(api, itunes):
    """Final review I2: each fallback spends the shared 20/min iTunes budget."""
    itunes.search_results = [itrack(1, title="Hello", artist="Adele")]
    limit = api.app.state.services.settings.visitor_itunes_per_minute
    for _ in range(limit):
        assert api.get("/api/search", params={"q": "hello adele"}).status_code == 200
    response = api.get("/api/search", params={"q": "hello adele"})
    assert response.status_code == 429
    assert response.json()["error"] == "rate_limited"
    assert len(itunes.searches) == limit
