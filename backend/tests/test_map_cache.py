"""MapCache (Task 10, review minor 4): fresh enough, and never makes requests queue."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.api.map_cache import REFRESH_EVERY, MapCache
from app.db.models import Track, TrackMap
from app.worker.evict import EvictSettings
from tests.test_api_map import lay_out

CFG = EvictSettings()
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def _title_of(out, track_id: int) -> str:
    return out.songs.title[out.songs.id.index(track_id)]


def _rename(sessions, track_id: int, title: str) -> None:
    with sessions() as s:
        s.execute(update(Track).where(Track.id == track_id).values(title=title))
        s.commit()


def test_song_edits_show_up_after_the_refresh_interval_not_a_day(db_session_factory):
    ids = lay_out(db_session_factory, 10)
    cache = MapCache()
    with db_session_factory() as s:
        assert _title_of(cache.get(s, 100, NOW, CFG), ids[0]) == "Song 1"
    _rename(db_session_factory, ids[0], "Renamed")

    with db_session_factory() as s:
        soon = cache.get(s, 100, NOW + timedelta(minutes=1), CFG)
        later = cache.get(s, 100, NOW + REFRESH_EVERY + timedelta(seconds=1), CFG)
    assert _title_of(soon, ids[0]) == "Song 1"  # still cached: cheap page loads
    assert _title_of(later, ids[0]) == "Renamed"
    assert timedelta(minutes=15) >= REFRESH_EVERY


def test_a_request_during_a_rebuild_gets_the_previous_map_without_waiting(db_session_factory):
    ids = lay_out(db_session_factory, 10)
    cache = MapCache()
    with db_session_factory() as s:
        before = cache.get(s, 100, NOW, CFG)
    _rename(db_session_factory, ids[0], "Renamed")

    # another request is rebuilding right now
    with cache._lock, db_session_factory() as s:
        during = cache.get(s, 100, NOW + REFRESH_EVERY * 2, CFG)
    assert during is before  # served at once, holding no lock and running no query


def test_a_layout_committed_mid_request_gives_one_consistent_answer(
    db_session_factory, monkeypatch
):
    """Review item 9: computed_at and the points come from the same layout."""
    import app.api.map_cache as map_cache

    lay_out(db_session_factory, 10)
    later = NOW + timedelta(hours=1)
    real_build = map_cache._build

    def build_after_a_new_layout(session, *args, **kwargs):
        # what a crawl's recompute_map committing right now looks like to this request
        session.execute(update(TrackMap).values(computed_at=later, x=0.5))
        return real_build(session, *args, **kwargs)

    monkeypatch.setattr(map_cache, "_build", build_after_a_new_layout)
    with db_session_factory() as s:
        out = MapCache().get(s, 100, NOW, CFG)
    assert set(out.songs.x) == {0.5}
    assert out.computed_at == later
