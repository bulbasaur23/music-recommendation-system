"""LiveIndex (Task 9): on-demand songs are recommendable at once; crawls trigger a rebuild."""

import numpy as np

from app.audio.features import FEATURE_VERSION
from app.similarity import live
from app.similarity.catalog import load_catalog
from app.similarity.index import build_index
from app.similarity.live import LiveIndex, catalog_version
from tests.test_similarity_store import add_track


def test_load_catalog_can_load_only_some_tracks(db_session_factory):
    with db_session_factory() as s:
        ids = [add_track(s, n) for n in (1, 2, 3)]
        s.commit()
        catalog = load_catalog(s, FEATURE_VERSION, track_ids=[ids[2], ids[0]])
    assert catalog.track_ids.tolist() == [ids[0], ids[2]]


def test_added_track_is_recommendable_at_once(db_session_factory):
    with db_session_factory() as s:
        ids = [add_track(s, n) for n in range(1, 6)]
        s.commit()
    index = LiveIndex(db_session_factory)
    index.load()
    with db_session_factory() as s:
        new = add_track(s, 6)
        s.commit()
    assert new not in index.current._row_of

    index.add_tracks([new])

    assert index.current.size == 6
    assert new in {n.track_id for n in index.current.similar_to_track(ids[0], k=10)}
    assert index.current.similar_to_track(new, k=1)  # and it can be the query


def test_refresh_rebuilds_only_when_the_catalog_changed(db_session_factory):
    with db_session_factory() as s:
        for n in range(1, 4):
            add_track(s, n)
        s.commit()
    index = LiveIndex(db_session_factory)
    index.load()
    first = index.current
    assert index.refresh_if_changed() is False
    assert index.refresh_if_changed() is False
    assert index.current is first

    with db_session_factory() as s:
        add_track(s, 4)  # a crawl stored a song
        s.commit()
    assert index.refresh_if_changed() is True
    assert index.current is not first
    assert index.current.size == 4


def test_failed_refresh_keeps_the_old_index(db_session_factory, monkeypatch, caplog):
    with db_session_factory() as s:
        add_track(s, 1)
        s.commit()
    index = LiveIndex(db_session_factory)
    index.load()
    old = index.current
    with db_session_factory() as s:
        add_track(s, 2)
        s.commit()

    def broken(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(live, "build_index", broken)
    assert index.refresh_if_changed() is False
    assert index.current is old
    assert "index_refresh_failed" in caplog.text


def test_with_catalog_replaces_an_existing_row(db_session_factory):
    with db_session_factory() as s:
        ids = [add_track(s, n) for n in (1, 2, 3)]
        s.commit()
        index = build_index(db_session_factory)
        again = load_catalog(s, FEATURE_VERSION, track_ids=[ids[1]])

    bigger = index.with_catalog(again)

    assert bigger.size == 3  # replaced, not duplicated
    assert bigger.stats == index.stats  # same normalisation
    for g in again.groups:
        np.testing.assert_array_equal(bigger.matrix(g), index.matrix(g))


def test_catalog_version_counts_feature_rows(db_session_factory):
    with db_session_factory() as s:
        assert catalog_version(s, FEATURE_VERSION)[0] == 0
        add_track(s, 1)
        add_track(s, 2, version=FEATURE_VERSION + 1)  # other maths: not this catalog
        s.commit()
        count, newest, _ = catalog_version(s, FEATURE_VERSION)
    assert count == 1
    assert newest is not None


def test_adding_a_visitor_song_does_not_hide_a_crawl_from_the_refresh(db_session_factory):
    """Final review C1: add_tracks must not mark the crawl's rows as already indexed."""
    with db_session_factory() as s:
        for n in range(1, 4):
            add_track(s, n)
        s.commit()
    index = LiveIndex(db_session_factory)
    index.load()
    with db_session_factory() as s:
        crawled = add_track(s, 4)  # stored by a crawl in another process
        visitor = add_track(s, 5)  # stored on demand by this API
        s.commit()

    index.add_tracks([visitor])

    assert index.refresh_if_changed() is True
    assert crawled in index.current._row_of


def test_new_stats_trigger_a_rebuild(db_session_factory):
    """A manual `worker stats` run changes how every song is scaled: the API must notice
    it at its next check, not only after the next crawl adds a song."""
    from app.similarity.stats import recompute_stats

    with db_session_factory() as s:
        for n in range(1, 4):
            add_track(s, n)
        s.commit()
    index = LiveIndex(db_session_factory)
    index.load()
    assert index.refresh_if_changed() is False

    recompute_stats(db_session_factory)

    assert index.refresh_if_changed() is True
