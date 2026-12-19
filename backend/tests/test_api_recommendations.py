"""GET /api/recommendations (Task 9): switches re-rank instantly; last used is recorded."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.analysis_cache import AnalysisCache
from app.db.models import FEATURE_GROUPS, Track
from tests.api_helpers import RAW_SAMPLE, store_song
from tests.ingest_fakes import fake_features, itrack

URL = "/api/recommendations"


class Tick:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def catalog(api, db_session_factory) -> list[int]:
    ids = [
        store_song(db_session_factory, n, f"Song {n}", artist=f"Artist {n}") for n in range(1, 9)
    ]
    api.app.state.services.index.load()
    return ids


def ids_of(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [r["song"]["track_id"] for r in response.json()["results"]]


def test_recommendations_for_a_catalog_song(api, catalog):
    response = api.get(URL, params={"track_id": catalog[0], "k": 3})
    results = ids_of(response)
    assert len(results) == 3
    assert catalog[0] not in results
    body = response.json()
    assert body["groups"] == list(FEATURE_GROUPS)
    first = body["results"][0]
    assert first["song"]["title"].startswith("Song ")
    assert -1.0 <= first["score"] <= 1.0


def test_switches_change_the_ranking(api, catalog):
    timbre = ids_of(api.get(URL, params={"track_id": catalog[0], "groups": "timbre"}))
    rhythm = ids_of(api.get(URL, params={"track_id": catalog[0], "groups": "rhythm"}))
    both = api.get(URL, params={"track_id": catalog[0], "groups": "timbre, rhythm"})
    assert timbre != rhythm
    assert both.json()["groups"] == ["timbre", "rhythm"]


def test_breakdown_lists_all_six_groups(api, catalog):
    body = api.get(URL, params={"track_id": catalog[0], "groups": "clap"}).json()
    for result in body["results"]:
        assert set(result["breakdown"]) == set(FEATURE_GROUPS)
        assert result["score"] == pytest.approx(result["breakdown"]["clap"], abs=1e-6)


def test_toggling_after_an_analysis_needs_no_new_analysis(api, catalog, itunes, analyzer):
    song = itrack(50, itunes_genre="K-Pop")  # breaks the rules: analysed, kept in memory
    itunes.catalog[song.itunes_track_id] = song
    analysis_id = api.post(f"/api/analyze/itunes/{song.itunes_track_id}").json()["analysis_id"]
    calls = len(analyzer.calls)
    for groups in ("timbre", "rhythm,harmony", "clap"):
        results = ids_of(api.get(URL, params={"analysis_id": analysis_id, "groups": groups}))
        assert len(results) == 8  # every catalog song is a candidate (k=10 > 8)
    assert len(analyzer.calls) == calls


def test_expired_analysis_is_404_expired(api, catalog):
    services = api.app.state.services
    tick = Tick()
    services.cache = AnalysisCache(60 * 60, 500, clock=tick)
    analysis_id = services.cache.put(fake_features(seed=1).groups)
    assert api.get(URL, params={"analysis_id": analysis_id}).status_code == 200
    tick.now += 61 * 60
    response = api.get(URL, params={"analysis_id": analysis_id})
    assert response.status_code == 404
    assert response.json()["error"] == "expired"


def test_unknown_track_is_404_not_found(api, catalog):
    response = api.get(URL, params={"track_id": 999_999})
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"track_id": 1, "analysis_id": "abc"},
        {"track_id": 1, "groups": ""},
        {"track_id": 1, "groups": "timbre,melody"},
        {"track_id": 1, "k": 0},
        {"track_id": 1, "k": 51},
    ],
)
def test_bad_parameters_are_422(api, catalog, params):
    response = api.get(URL, params=params)
    assert response.status_code == 422
    assert response.json()["error"] == "invalid"


def test_last_used_is_set_for_query_and_results(api, catalog, db_session_factory):
    services = api.app.state.services
    services.clock.now += timedelta(days=3)
    returned = ids_of(api.get(URL, params={"track_id": catalog[0], "k": 3}))
    with db_session_factory() as s:
        used = dict(s.execute(select(Track.id, Track.last_used_at)).all())
    touched = {i for i, at in used.items() if at == services.clock.now}
    assert touched == {catalog[0], *returned}


def test_song_stored_since_the_last_refresh_is_recommendable(api, catalog, db_session_factory):
    """Final review I1: search reads the DB, so it can offer a crawl song the index
    hasn't picked up yet; asking for it must not 404."""
    new = store_song(db_session_factory, 50, "Fresh", artist="Crawled")  # no reload
    results = ids_of(api.get(URL, params={"track_id": new, "k": 3}))
    assert len(results) == 3 and new not in results


def test_touch_false_leaves_last_used_alone(api, catalog, db_session_factory):
    """Task 10: the hero tour asks for recommendations by itself; that isn't 'use'."""
    services = api.app.state.services
    services.clock.now += timedelta(days=3)
    ids_of(api.get(URL, params={"track_id": catalog[0], "k": 3, "touch": "false"}))
    with db_session_factory() as s:
        used = s.scalars(select(Track.last_used_at)).all()
    assert services.clock.now not in used


def test_answer_names_the_song_asked_about(api, catalog, db_session_factory):
    """Task 10 stage 3: a shared /search?song=<id> link shows "Matches for <title>"."""
    with db_session_factory() as session:
        title = session.get(Track, catalog[0]).title
    body = api.get("/api/recommendations", params={"track_id": catalog[0]}).json()
    assert body["query"]["track_id"] == catalog[0]
    assert body["query"]["title"] == title


def test_answer_for_an_analysis_has_no_query_song(api, catalog, itunes, analyzer):
    """The page already has the analysed song from /api/analyze; nothing is stored to name."""
    song = itrack(51, itunes_genre="K-Pop")  # breaks the catalog rules: analysed, not stored
    itunes.catalog[song.itunes_track_id] = song
    analysis = api.post(f"/api/analyze/itunes/{song.itunes_track_id}").json()["analysis_id"]
    body = api.get("/api/recommendations", params={"analysis_id": analysis}).json()
    assert body["query"] is None


TRAIT_NAMES = ["tempo", "brightness", "loudness", "loudness_range", "beat_strength", "key_clarity"]


def test_each_match_and_the_asked_song_carry_a_profile(api, catalog):
    body = api.get(URL, params={"track_id": catalog[0], "k": 3}).json()
    for profile in [r["profile"] for r in body["results"]] + [body["query_profile"]]:
        assert [t["name"] for t in profile["traits"]] == TRAIT_NAMES
        assert [t["unit"] for t in profile["traits"]] == ["BPM", "Hz", "dB", "dB", "", ""]
        assert all(0 <= t["percentile"] <= 100 for t in profile["traits"])
        assert profile["chroma"] == RAW_SAMPLE["chroma_mean"]
        assert profile["key"] == "G major"
        assert profile["genres"] == [
            {"name": "Pop", "score": 0.61},
            {"name": "Rock", "score": 0.22},
            {"name": "Dance", "score": 0.07},
        ]
        assert profile["seconds_analysed"] == 30.0


def test_an_analysis_gets_its_profile_from_the_cache(api, catalog):
    services = api.app.state.services
    features = fake_features(seed=3)
    raw = {**RAW_SAMPLE, "key": "D minor"}
    analysis_id = services.cache.put(features.groups, raw=raw)
    body = api.get(URL, params={"analysis_id": analysis_id, "k": 2}).json()
    profile = body["query_profile"]
    assert profile["key"] == "D minor"
    assert [t["name"] for t in profile["traits"]] == TRAIT_NAMES
    assert all(isinstance(t["percentile"], int) for t in profile["traits"])  # against the catalog
    assert body["query"] is None  # an analysis has no catalog song
    assert all(r["profile"]["key"] == "G major" for r in body["results"])


def test_profile_tolerates_missing_raw_keys(api, db_session_factory):
    old = store_song(db_session_factory, 50, "Old Song", raw={"tempo_bpm": 99.0})
    store_song(db_session_factory, 51, "Other Song")
    api.app.state.services.index.load()
    profile = api.get(URL, params={"track_id": old}).json()["query_profile"]
    assert profile["chroma"] == [] and profile["key"] is None and profile["genres"] == []
    assert profile["seconds_analysed"] is None
    assert len(profile["traits"]) == 6


def test_the_answer_names_the_map_layout_its_points_come_from(api, db_session_factory):
    """Review item 8: the page fetches the map again when its copy is older than this."""
    from tests.test_api_map import lay_out

    ids = lay_out(db_session_factory, 10)
    api.app.state.services.index.load()
    body = api.get(URL, params={"track_id": ids[0], "k": 3}).json()
    map_body = api.get("/api/map").json()
    assert body["map_computed_at"] is not None
    assert body["map_computed_at"] == map_body["computed_at"]


def test_no_layout_yet_means_no_map_time(api, catalog):
    body = api.get(URL, params={"track_id": catalog[0], "k": 2}).json()
    assert body["map_computed_at"] is None


def test_an_analysis_reads_its_groups_and_profile_in_one_go(api, catalog):
    """Review item 10: expiring between two reads must not drop the profile."""
    services = api.app.state.services
    times = iter([0.0, 3599.0])  # put; then the first read, a second before expiry
    services.cache = AnalysisCache(3600, 500, clock=lambda: next(times, 3601.0))
    analysis_id = services.cache.put(
        fake_features(seed=3).groups, raw={**RAW_SAMPLE, "key": "D minor"}
    )
    body = api.get(URL, params={"analysis_id": analysis_id, "k": 2}).json()
    assert body["query_profile"]["key"] == "D minor"
