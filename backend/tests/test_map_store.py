"""The song map in Postgres (Task 10): recompute, staleness, alignment between runs."""

import logging
from datetime import timedelta

import numpy as np
from sqlalchemy import func, select, update

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import FeatureStats, Track, TrackFeatures, TrackMap
from app.similarity.index import SCORING
from app.similarity.map_store import (
    map_is_stale,
    recompute_map,
    refresh_map_if_stale,
    safe_refresh_map,
)
from app.similarity.stats import recompute_stats
from tests.test_similarity_store import add_track

CENTRES = np.random.default_rng(99).standard_normal((3, 1)) * 40  # 3 kinds of song


def add_song(session, n: int) -> int:
    """Song n, built to sit in one of 3 clear clusters (so layouts are stable)."""
    rng = np.random.default_rng(1000 + n)
    groups = {g: (CENTRES[n % 3] + rng.standard_normal(d)).tolist() for g, d in GROUP_DIMS.items()}
    return add_track(session, n, title=f"Map song {n}", **groups)


def fill(sessions, ns) -> list[int]:
    with sessions() as s:
        ids = [add_song(s, n) for n in ns]
        s.commit()
    recompute_stats(sessions)
    return ids


def positions(sessions) -> dict[int, tuple[float, float]]:
    with sessions() as s:
        return {
            t: (x, y) for t, x, y in s.execute(select(TrackMap.track_id, TrackMap.x, TrackMap.y))
        }


def test_recompute_map_lays_out_every_current_song(db_session_factory):
    ids = fill(db_session_factory, range(1, 31))

    assert recompute_map(db_session_factory) == 30

    with db_session_factory() as s:
        rows = s.scalars(select(TrackMap)).all()
    assert sorted(r.track_id for r in rows) == sorted(ids)
    assert all(0 <= r.x <= 1 and 0 <= r.y <= 1 for r in rows)
    assert all(r.nearest_track_id in ids and r.nearest_track_id != r.track_id for r in rows)
    assert {r.feature_version for r in rows} == {FEATURE_VERSION}


def test_map_staleness_rules(db_session_factory):
    fill(db_session_factory, range(1, 13))
    with db_session_factory() as s:
        assert map_is_stale(s)  # no rows yet
    recompute_map(db_session_factory)
    with db_session_factory() as s:
        assert not map_is_stale(s)

    with db_session_factory() as s:
        add_song(s, 13)
        s.commit()
        assert map_is_stale(s)  # a song the map doesn't know

    recompute_map(db_session_factory)
    with db_session_factory() as s:
        s.execute(
            update(TrackMap)
            .where(TrackMap.track_id == select(TrackMap.track_id).limit(1).scalar_subquery())
            .values(feature_version=FEATURE_VERSION + 1)
        )
        s.commit()
        assert map_is_stale(s)  # laid out from other feature maths


def _map_time(session):
    return session.scalar(select(func.min(TrackMap.computed_at)))


def test_a_map_drawn_with_other_weights_is_stale(db_session_factory):
    fill(db_session_factory, range(1, 13))
    recompute_map(db_session_factory)
    with db_session_factory() as s:
        assert set(s.scalars(select(TrackMap.scoring))) == {SCORING}
        assert not map_is_stale(s)
        for other in (None, "clap=1"):  # NULL: drawn before the weights existed
            s.execute(update(TrackMap).values(scoring=other))
            assert map_is_stale(s)


def test_a_reingested_song_makes_the_map_stale(db_session_factory):
    """Review minor 7: a re-ingest rewrites a song's features (its created_at moves on)."""
    fill(db_session_factory, range(1, 13))
    recompute_map(db_session_factory)
    with db_session_factory() as s:
        later = _map_time(s) + timedelta(seconds=1)
        s.execute(
            update(TrackFeatures)
            .where(TrackFeatures.track_id == select(TrackMap.track_id).limit(1).scalar_subquery())
            .values(created_at=later)
        )
        s.commit()
        assert map_is_stale(s)


def test_new_feature_stats_make_the_map_stale(db_session_factory):
    """Review minor 3: new z-score stats move every song, so the old layout and closest
    matches no longer agree with the recommendations."""
    fill(db_session_factory, range(1, 13))
    recompute_map(db_session_factory)
    with db_session_factory() as s:
        assert not map_is_stale(s)
        later = _map_time(s) + timedelta(seconds=1)
        s.execute(
            update(FeatureStats)
            .where(FeatureStats.feature_version == FEATURE_VERSION)
            .values(computed_at=later)
        )
        s.commit()
        assert map_is_stale(s)


def test_refresh_only_recomputes_a_stale_map(db_session_factory):
    fill(db_session_factory, range(1, 13))
    assert refresh_map_if_stale(db_session_factory) == 12
    assert refresh_map_if_stale(db_session_factory) == 0


def test_refresh_skips_tiny_catalog(db_session_factory):
    fill(db_session_factory, range(1, 10))  # 9 songs: too few for a map

    assert refresh_map_if_stale(db_session_factory) == 0
    assert positions(db_session_factory) == {}


def test_an_empty_catalog_has_no_map(db_session_factory):
    assert recompute_map(db_session_factory) == 0


def test_second_layout_keeps_old_songs_in_place(db_session_factory):
    ids = fill(db_session_factory, range(1, 41))
    recompute_map(db_session_factory)
    before = positions(db_session_factory)

    fill(db_session_factory, range(41, 46))
    recompute_map(db_session_factory)
    after = positions(db_session_factory)

    moved = [np.hypot(after[t][0] - before[t][0], after[t][1] - before[t][1]) for t in ids]
    assert len(after) == 45
    assert float(np.median(moved)) < 0.1


def test_a_failing_refresh_is_logged_not_raised(db_session_factory, monkeypatch, caplog):
    fill(db_session_factory, range(1, 13))

    def out_of_memory(*args, **kwargs):
        raise MemoryError

    monkeypatch.setattr("app.similarity.map_store.recompute_map", out_of_memory)
    with caplog.at_level(logging.ERROR):
        assert safe_refresh_map(db_session_factory) == 0
    assert "map_refresh_failed" in caplog.text


def test_deleting_someones_closest_match_makes_the_map_stale(db_session_factory):
    """Deletes shrink the catalog and the map together (cascade), so the counts still
    match; the songs that pointed at the deleted one (now NULL) are what tells."""
    fill(db_session_factory, range(1, 13))
    recompute_map(db_session_factory)
    with db_session_factory() as s:
        target = s.scalars(select(TrackMap.nearest_track_id).limit(1)).one()
        s.delete(s.get(Track, target))
        s.commit()
        assert map_is_stale(s)
    assert refresh_map_if_stale(db_session_factory) == 11
    with db_session_factory() as s:
        assert None not in s.scalars(select(TrackMap.nearest_track_id)).all()
