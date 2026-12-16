"""POST /api/tracks/{track_id}/preview (Task 9): check the stored link, look up only if
it's broken, mark the song when iTunes no longer has it."""

from datetime import timedelta

from app.db.models import Track
from app.itunes.client import ItunesUnavailableError
from tests.api_helpers import store_song
from tests.ingest_fakes import itrack

OLD = "https://audio-ssl.itunes.apple.com/previews/1.m4a"
NEW = "https://audio-ssl.itunes.apple.com/previews/fresh.m4a"


def refresh(api, track_id: int):
    return api.post(f"/api/tracks/{track_id}/preview")


def test_live_preview_is_returned_without_a_lookup(api, db_session_factory, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    response = refresh(api, track_id)
    assert response.status_code == 200
    assert response.json() == {"preview_url": OLD}
    assert itunes.preview_checks == [OLD]
    assert itunes.lookups == []


def test_broken_preview_is_replaced_and_saved(api, db_session_factory, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.dead_previews.add(OLD)
    itunes.catalog[700_001] = itrack(1, itunes_track_id=700_001, preview_url=NEW)

    assert refresh(api, track_id).json() == {"preview_url": NEW}

    with db_session_factory() as s:
        row = s.get(Track, track_id)
        assert (row.preview_url, row.preview_missing_at) == (NEW, None)


def test_song_gone_from_itunes_is_marked_without_preview(api, db_session_factory, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    api.app.state.services.index.load()
    itunes.dead_previews.add(OLD)  # and lookup finds nothing

    assert refresh(api, track_id).json() == {"preview_url": None}

    with db_session_factory() as s:
        assert s.get(Track, track_id).preview_missing_at == api.app.state.services.clock()
    # the song is still searchable and recommendable, just without a player
    found = api.get("/api/search", params={"q": "hello adele"}).json()["catalog"]
    assert found[0]["track_id"] == track_id and found[0]["preview_url"] is None


def test_a_marked_song_that_comes_back_is_restored(api, db_session_factory, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.dead_previews.add(OLD)
    refresh(api, track_id)  # marked missing
    itunes.catalog[700_001] = itrack(1, itunes_track_id=700_001, preview_url=NEW)
    api.app.state.services.clock.now += timedelta(hours=25)  # past the re-check cooldown
    assert refresh(api, track_id).json() == {"preview_url": NEW}
    with db_session_factory() as s:
        assert s.get(Track, track_id).preview_missing_at is None


def test_unknown_track_is_404(api):
    response = refresh(api, 999_999)
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_check_failing_is_503_and_changes_nothing(api, db_session_factory, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.preview_check_error = ItunesUnavailableError("audio server down")
    response = refresh(api, track_id)
    assert response.status_code == 503
    assert response.json()["error"] == "itunes_unavailable"
    with db_session_factory() as s:
        row = s.get(Track, track_id)
        assert (row.preview_url, row.preview_missing_at) == (OLD, None)


def test_a_recently_marked_song_is_not_looked_up_again(api, db_session_factory, itunes):
    """Final review I2: without a cooldown every click on a marked song spends a lookup."""
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    itunes.dead_previews.add(OLD)
    refresh(api, track_id)  # marked missing: one lookup
    for _ in range(5):
        assert refresh(api, track_id).json() == {"preview_url": None}
    assert len(itunes.lookups) == 1


def test_preview_lookups_are_limited_per_visitor(api, db_session_factory, itunes):
    limit = api.app.state.services.settings.visitor_itunes_per_minute
    ids = [store_song(db_session_factory, n, f"Song {n}", artist="A") for n in range(1, limit + 2)]
    for n in range(1, limit + 2):
        itunes.dead_previews.add(f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a")
    for track_id in ids[:limit]:
        assert refresh(api, track_id).status_code == 200
    response = refresh(api, ids[limit])
    assert response.status_code == 429
    assert len(itunes.lookups) == limit
