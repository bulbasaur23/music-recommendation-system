"""Similarity engine <-> Postgres: catalog loading, feature_stats, building the index."""

import logging
from datetime import timedelta

import numpy as np
import pytest
from sqlalchemy import select

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import FEATURE_GROUPS, FeatureStats, Track, TrackFeatures
from app.similarity.catalog import load_catalog, song_key
from app.similarity.index import build_index
from app.similarity.stats import (
    compute_stats,
    load_stats,
    recompute_stats,
    refresh_stats_if_stale,
    stats_are_stale,
)


def add_track(
    session, n: int, version: int = FEATURE_VERSION, title: str | None = None, **groups
) -> int:
    rng = np.random.default_rng(n)
    track = Track(
        itunes_track_id=800_000 + n,
        title=title or f"Song {n}",
        artist="Artist",
        preview_url=f"https://audio-ssl.itunes.apple.com/{n}.m4a",
        source="worker",
    )
    session.add(track)
    session.flush()
    vectors = {g: (rng.standard_normal(d) * 10 + 50).tolist() for g, d in GROUP_DIMS.items()}
    session.add(TrackFeatures(track_id=track.id, feature_version=version, **(vectors | groups)))
    session.flush()
    return track.id


def stored_stats(session) -> dict[str, FeatureStats]:
    rows = session.scalars(
        select(FeatureStats).where(FeatureStats.feature_version == FEATURE_VERSION)
    )
    return {r.group_name: r for r in rows}


# ------------------------------------------------------------------ catalog


def test_the_catalog_holds_only_the_current_feature_version(db_session_factory):
    with db_session_factory() as s:
        current = [add_track(s, n) for n in (1, 2, 3)]
        add_track(s, 4, version=FEATURE_VERSION + 1)  # extracted by different maths
        s.commit()
        catalog = load_catalog(s, FEATURE_VERSION)

    assert catalog.track_ids.tolist() == current
    assert catalog.song_keys == [song_key("Artist", f"Song {n}") for n in (1, 2, 3)]
    for g, d in GROUP_DIMS.items():
        assert catalog.groups[g].shape == (3, d) and catalog.groups[g].dtype == np.float32


def test_a_row_with_a_wrong_sized_vector_is_skipped_not_fatal(db_session_factory, caplog):
    with db_session_factory() as s:
        good = add_track(s, 1)
        add_track(s, 2, timbre=[1.0, 2.0])  # corrupt: 2 dims instead of 55
        s.commit()
        with caplog.at_level(logging.ERROR):
            catalog = load_catalog(s, FEATURE_VERSION)

    assert catalog.track_ids.tolist() == [good]
    assert "catalog_row_skipped" in caplog.text


# ------------------------------------------------------------ feature_stats


def test_recompute_stats_stores_every_group_and_overwrites_on_the_next_run(db_session_factory):
    with db_session_factory() as s:
        for n in (1, 2, 3):
            add_track(s, n)
        s.commit()

    assert recompute_stats(db_session_factory) == 3
    with db_session_factory() as s:
        first = stored_stats(s)
        catalog = load_catalog(s, FEATURE_VERSION)
        add_track(s, 4)
        s.commit()
    assert set(first) == set(FEATURE_GROUPS)
    expected = compute_stats(catalog.groups)
    for g in FEATURE_GROUPS:
        np.testing.assert_allclose(first[g].mean, expected[g].mean, rtol=1e-6)
        np.testing.assert_allclose(first[g].std, expected[g].std, rtol=1e-6)
        assert first[g].n_tracks == 3

    assert recompute_stats(db_session_factory) == 4  # upsert: same rows, new values
    with db_session_factory() as s:
        rows = s.scalars(select(FeatureStats)).all()
        assert len(rows) == 6 and {r.n_tracks for r in rows} == {4}


def test_stats_are_not_computed_from_fewer_than_two_songs(db_session_factory):
    with db_session_factory() as s:
        add_track(s, 1)
        s.commit()

    assert recompute_stats(db_session_factory) == 0
    with db_session_factory() as s:
        assert stored_stats(s) == {}


def test_stats_of_the_wrong_size_are_ignored(db_session_factory):
    with db_session_factory() as s:
        for g, d in GROUP_DIMS.items():
            size = 3 if g == "timbre" else d  # timbre stats from an older layout
            s.add(
                FeatureStats(
                    feature_version=FEATURE_VERSION,
                    group_name=g,
                    mean=[0.0] * size,
                    std=[1.0] * size,
                    n_tracks=9,
                )
            )
        s.commit()

        assert load_stats(s, FEATURE_VERSION) is None


# -------------------------------------------------------------- build_index


def test_the_index_normalises_with_the_stored_stats(db_session_factory):
    with db_session_factory() as s:
        for n in (1, 2, 3):
            add_track(s, n)
        s.commit()
    recompute_stats(db_session_factory)
    with db_session_factory() as s:
        add_track(s, 4)  # an on-demand ingest after the crawl: stats stay as stored
        s.commit()
        stored = load_stats(s, FEATURE_VERSION)

    index = build_index(db_session_factory)

    assert index.size == 4
    np.testing.assert_allclose(index.stats["clap"].mean, stored["clap"].mean)
    assert index.stats["clap"].n_tracks == 3


def test_without_stored_stats_the_index_computes_its_own_and_warns(db_session_factory, caplog):
    with db_session_factory() as s:
        ids = [add_track(s, n) for n in (1, 2, 3)]
        s.commit()

    with caplog.at_level(logging.WARNING):
        index = build_index(db_session_factory)

    assert "feature_stats_missing" in caplog.text
    assert index.stats["timbre"].n_tracks == 3
    assert index.similar_to_track(ids[0], k=1)[0].track_id in ids[1:]


def test_an_empty_catalog_builds_an_empty_index(db_session_factory):
    index = build_index(db_session_factory)

    assert index.size == 0
    with pytest.raises(LookupError):
        index.similar_to_track(1)


def test_stats_are_refreshed_only_when_they_no_longer_describe_the_catalog(db_session_factory):
    with db_session_factory() as s:
        for n in (1, 2, 3):
            add_track(s, n)
        s.commit()

    assert refresh_stats_if_stale(db_session_factory) == 3  # none stored yet
    assert refresh_stats_if_stale(db_session_factory) == 0  # up to date: nothing to do
    with db_session_factory() as s:
        add_track(s, 4)
        s.commit()
    assert refresh_stats_if_stale(db_session_factory) == 4  # the catalog grew
    with db_session_factory() as s:
        assert {r.n_tracks for r in stored_stats(s).values()} == {4}


def test_a_swap_at_the_same_count_makes_the_stats_stale(db_session_factory):
    with db_session_factory() as s:
        for n in (1, 2, 3):
            add_track(s, n)
        s.commit()
    refresh_stats_if_stale(db_session_factory)

    with db_session_factory() as s:  # eviction removes one song, a crawl adds another
        s.delete(s.scalar(select(Track).where(Track.itunes_track_id == 800_001)))
        new_id = add_track(s, 4)
        computed = min(r.computed_at for r in stored_stats(s).values())
        s.get(TrackFeatures, (new_id, FEATURE_VERSION)).created_at = computed + timedelta(seconds=1)
        s.commit()

    with db_session_factory() as s:
        assert stats_are_stale(s)
    assert refresh_stats_if_stale(db_session_factory) == 3


def test_songs_stored_before_the_stats_were_computed_do_not_make_them_stale(db_session_factory):
    with db_session_factory() as s:
        for n in (1, 2, 3):
            add_track(s, n)
        s.commit()
    refresh_stats_if_stale(db_session_factory)

    with db_session_factory() as s:
        assert not stats_are_stale(s)


def test_load_catalog_reads_half_precision_clap_as_float32(db_session_factory):
    """Task 8c: clap comes back from Postgres as pgvector's HalfVector, which numpy
    can't convert directly; the matrix must still be float32 (fast matmul)."""
    clap = np.full(GROUP_DIMS["clap"], 0.123456789, dtype=np.float64)
    with db_session_factory() as session:
        track_id = add_track(session, 1, clap=clap.tolist())
        session.commit()
        catalog = load_catalog(session, FEATURE_VERSION)
    row = list(catalog.track_ids).index(track_id)
    assert catalog.groups["clap"].dtype == np.float32
    # float16's value, not float32's: proves it went through halfvec storage
    assert catalog.groups["clap"][row, 0] == np.float32(np.float16(0.123456789))
    assert catalog.groups["timbre"].dtype == np.float32
