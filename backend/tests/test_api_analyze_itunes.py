"""POST /api/analyze/itunes/{id} (Task 9): store a song that passes the rules, else keep
its features in memory; limits apply only to analyses that actually run."""

import tempfile
import threading
from pathlib import Path

from sqlalchemy import func, select

from app.audio.errors import AudioTooShortError
from app.db.models import FailedIngest, Track
from app.itunes.client import ItunesUnavailableError
from tests.api_helpers import store_song
from tests.conftest import make_api
from tests.ingest_fakes import FakeAnalyzer, FakeItunes, itrack


def post(api, itunes_track_id: int):
    return api.post(f"/api/analyze/itunes/{itunes_track_id}")


def count(sessions, model) -> int:
    with sessions() as s:
        return s.scalar(select(func.count()).select_from(model))


def offer(itunes, n: int, **overrides):
    song = itrack(n, **overrides)
    itunes.catalog[song.itunes_track_id] = song
    return song


def test_catalog_song_answers_at_once(api, db_session_factory, analyzer, itunes):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    response = post(api, 700_001)
    assert response.status_code == 200
    body = response.json()
    assert (body["track_id"], body["analysis_id"], body["stored"]) == (track_id, None, True)
    assert body["song"]["title"] == "Hello"
    assert analyzer.calls == [] and itunes.lookups == []


def test_passing_song_is_stored_and_recommendable(api, db_session_factory, itunes):
    for n in range(1, 4):
        store_song(db_session_factory, n, f"Song {n}")
    api.app.state.services.index.load()
    song = offer(itunes, 7, title="Brand New", artist="Newcomer")

    body = post(api, song.itunes_track_id).json()

    assert body["stored"] is True and body["analysis_id"] is None
    with db_session_factory() as s:
        row = s.get(Track, body["track_id"])
        assert (row.title, row.source) == ("Brand New", "on_demand")
    index = api.app.state.services.index.current
    assert body["track_id"] in index._row_of  # recommendable at once, no rebuild
    assert index.similar_to_track(body["track_id"], k=3)


def test_rule_breaker_is_analysed_not_stored(api, db_session_factory, itunes):
    song = offer(itunes, 7, itunes_genre="K-Pop")
    body = post(api, song.itunes_track_id).json()
    assert body["stored"] is False and body["track_id"] is None
    assert len(body["analysis_id"]) == 32
    assert body["song"]["itunes_track_id"] == song.itunes_track_id
    assert count(db_session_factory, Track) == 0
    assert api.app.state.services.cache.get(body["analysis_id"]) is not None


def test_rule_breaker_again_reuses_the_cache(api, itunes, analyzer):
    song = offer(itunes, 7, title="Song (Live)")
    first = post(api, song.itunes_track_id).json()
    second = post(api, song.itunes_track_id).json()
    assert first["analysis_id"] == second["analysis_id"]
    assert second["song"] == first["song"]  # same answer, no second iTunes lookup
    assert len(analyzer.calls) == 1
    assert itunes.lookups == [song.itunes_track_id]


def test_unknown_id_is_404_not_found(api, analyzer):
    response = post(api, 123)
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"
    assert analyzer.calls == []


def test_other_release_of_a_catalog_song_uses_it(api, db_session_factory, itunes, analyzer):
    track_id = store_song(db_session_factory, 1, "Hello", artist="Adele")
    song = offer(itunes, 9, title="Hello", artist="Adele")  # another album's release
    body = post(api, song.itunes_track_id).json()
    assert body["track_id"] == track_id and body["stored"] is True
    assert analyzer.calls == []


def test_sixth_analysis_in_a_minute_is_429(api, db_session_factory, itunes):
    store_song(db_session_factory, 1, "Hello", artist="Adele")
    for _ in range(10):  # catalog answers cost nothing
        assert post(api, 700_001).status_code == 200
    for n in range(10, 15):
        assert post(api, offer(itunes, n).itunes_track_id).status_code == 200
    response = post(api, offer(itunes, 20).itunes_track_id)
    assert response.status_code == 429
    assert response.json()["error"] == "rate_limited"


def test_full_gate_is_503_busy(api, itunes, analyzer):
    gate = api.app.state.services.gate
    release, inside = threading.Event(), threading.Barrier(5)

    def hold():
        with gate.slot():
            inside.wait(timeout=5)
            release.wait(timeout=5)

    threads = [threading.Thread(target=hold) for _ in range(4)]
    for t in threads:
        t.start()
    inside.wait(timeout=5)
    try:
        response = post(api, offer(itunes, 7).itunes_track_id)
    finally:
        release.set()
        for t in threads:
            t.join(timeout=5)
    assert response.status_code == 503
    assert response.json()["error"] == "busy"
    assert analyzer.calls == []
    # a refused request didn't use up the visitor's allowance
    assert api.app.state.services.limiter._buckets.get("testclient", (5.0, 0))[0] == 5.0


def test_itunes_unavailable_is_503_and_no_backoff(api, db_session_factory, itunes):
    song = offer(itunes, 7)
    itunes.fail["7.m4a"] = ItunesUnavailableError("retries exhausted")
    response = post(api, song.itunes_track_id)
    assert response.status_code == 503
    assert response.json()["error"] == "itunes_unavailable"
    assert count(db_session_factory, FailedIngest) == 0
    assert count(db_session_factory, Track) == 0


def test_itunes_lookup_down_is_503(api, itunes, monkeypatch):
    def down(track_id):
        raise ItunesUnavailableError("retries exhausted")

    monkeypatch.setattr(itunes, "lookup_one", down)
    response = post(api, 900_007)
    assert response.status_code == 503
    assert response.json()["error"] == "itunes_unavailable"


def test_bad_audio_is_422_and_no_temp_file_left(api, db_session_factory, itunes, analyzer):
    before = set(Path(tempfile.gettempdir()).glob("musicrec-*"))
    song = offer(itunes, 7)
    analyzer.results["7.m4a"] = AudioTooShortError("only 1.2 s of audio")
    response = post(api, song.itunes_track_id)
    assert response.status_code == 422
    assert response.json()["error"] == "bad_audio"
    assert count(db_session_factory, Track) == 0
    assert set(Path(tempfile.gettempdir()).glob("musicrec-*")) <= before


def test_two_requests_for_one_new_song_store_one_row(committing_sessions, api_settings):
    itunes, analyzer = FakeItunes(), FakeAnalyzer()
    song = offer(itunes, 7, title="Brand New")
    with make_api(committing_sessions, itunes, analyzer, api_settings) as api:
        results = []

        def ask():
            results.append(post(api, song.itunes_track_id).json())

        threads = [threading.Thread(target=ask) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
    assert len(results) == 2
    assert results[0]["track_id"] == results[1]["track_id"] is not None
    assert count(committing_sessions, Track) == 1


def test_itunes_lookups_are_limited_per_visitor(api, itunes, analyzer):
    """Final review I2: unknown ids cost an iTunes lookup each, before the analysis gate."""
    limit = api.app.state.services.settings.visitor_itunes_per_minute
    for n in range(limit):
        assert post(api, 990_000 + n).status_code == 404
    response = post(api, 999_999)
    assert response.status_code == 429
    assert len(itunes.lookups) == limit


def test_song_evicted_mid_request_is_404_not_found(db_session_factory):
    """Eviction can remove a song between finding its id and reading it."""
    from types import SimpleNamespace

    import pytest

    from app.api.errors import ApiError
    from app.api.routes.analyze import _stored

    with pytest.raises(ApiError) as caught:
        _stored(SimpleNamespace(sessions=db_session_factory), 999_999_999)
    assert (caught.value.status, caught.value.code) == (404, "not_found")
