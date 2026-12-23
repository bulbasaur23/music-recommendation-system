"""Similarity engine maths, on synthetic vectors (no database).

The catalog here is random raw features at the real group sizes (GROUP_DIMS), so the
same code paths run as on real songs; the tests plant known relationships in it.
"""

from pathlib import Path

import numpy as np
import pytest

from app.audio.analyze import GROUP_DIMS
from app.db.models import FEATURE_GROUPS
from app.similarity.catalog import CatalogVectors, song_key
from app.similarity.index import PART_WEIGHTS, SimilarityIndex, TrackNotIndexedError
from app.similarity.stats import GroupStats, compute_stats


def make_catalog(n: int, seed: int = 0, keys: list[str] | None = None) -> CatalogVectors:
    rng = np.random.default_rng(seed)
    return CatalogVectors(
        track_ids=np.arange(1, n + 1, dtype=np.int64),
        song_keys=keys or [f"artist {i}|song {i}" for i in range(1, n + 1)],
        groups={
            # raw features live on very different scales, like tempo vs MFCCs
            g: (rng.standard_normal((n, d)) * 30 + 100).astype(np.float32)
            for g, d in GROUP_DIMS.items()
        },
    )


def index_of(catalog: CatalogVectors) -> SimilarityIndex:
    return SimilarityIndex(catalog, compute_stats(catalog.groups))


def row(catalog: CatalogVectors, i: int) -> dict[str, np.ndarray]:
    return {g: m[i].copy() for g, m in catalog.groups.items()}


# ------------------------------------------------------------- statistics


def test_stats_are_the_catalog_mean_and_population_std():
    catalog = make_catalog(50)

    stats = compute_stats(catalog.groups)

    assert set(stats) == set(FEATURE_GROUPS)
    timbre = catalog.groups["timbre"].astype(np.float64)
    np.testing.assert_allclose(stats["timbre"].mean, timbre.mean(axis=0), rtol=1e-6)
    np.testing.assert_allclose(stats["timbre"].std, timbre.std(axis=0), rtol=1e-6)
    assert stats["timbre"].n_tracks == 50


def test_stats_need_at_least_two_tracks():
    with pytest.raises(ValueError, match="at least 2"):
        compute_stats(make_catalog(1).groups)


# ----------------------------------------------------------- normalisation


def test_normalise_z_scores_each_feature_then_scales_each_group_to_unit_length():
    catalog = make_catalog(10)
    stats = {
        g: GroupStats(mean=np.arange(d, dtype=np.float64), std=np.full(d, 2.0), n_tracks=10)
        for g, d in GROUP_DIMS.items()
    }
    index = SimilarityIndex(catalog, stats)
    z = {g: np.random.default_rng(1).standard_normal(d) for g, d in GROUP_DIMS.items()}
    raw = {g: stats[g].mean + stats[g].std * z[g] for g in GROUP_DIMS}  # z-score = z

    query = index.normalise(raw)

    for g in GROUP_DIMS:
        np.testing.assert_allclose(query[g], z[g] / np.linalg.norm(z[g]), atol=1e-6)
        assert np.linalg.norm(query[g]) == pytest.approx(1.0, abs=1e-6)


def test_a_constant_feature_and_an_average_song_produce_no_nan():
    catalog = make_catalog(10)
    catalog.groups["dynamics"][:, 0] = 5.0  # a feature that never varies: std = 0
    index = index_of(catalog)
    average = {g: index.stats[g].mean.copy() for g in GROUP_DIMS}  # z = 0 everywhere

    query = index.normalise(average)
    hits = index.similar_to_features(average, k=3)

    assert all(np.isfinite(v).all() for v in query.values())
    # the constant feature contributes 0; the other 7 dynamics features still count
    dynamics = index.normalise(row(catalog, 0))["dynamics"]
    assert dynamics[0] == 0.0 and np.linalg.norm(dynamics) == pytest.approx(1.0, abs=1e-6)
    assert all(np.isfinite(h.score) for h in hits)
    assert hits[0].score == pytest.approx(0.0, abs=1e-6)  # no direction = no similarity


def test_a_query_with_the_wrong_size_is_rejected():
    index = index_of(make_catalog(5))
    raw = row(make_catalog(5), 0)
    raw["rhythm"] = raw["rhythm"][:-1]

    with pytest.raises(ValueError, match="rhythm"):
        index.normalise(raw)


# ------------------------------------------------------------------ search


def test_a_songs_own_features_rank_it_first_with_a_perfect_score():
    catalog = make_catalog(40)
    index = index_of(catalog)

    hits = index.similar_to_features(row(catalog, 6), k=5)  # e.g. the same song uploaded

    assert hits[0].track_id == 7
    assert hits[0].score == pytest.approx(1.0, abs=1e-5)
    assert all(v == pytest.approx(1.0, abs=1e-5) for v in hits[0].breakdown.values())
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_recommendations_for_a_track_never_include_the_track_itself():
    index = index_of(make_catalog(40))

    hits = index.similar_to_track(7, k=39)

    assert 7 not in [h.track_id for h in hits]
    assert len(hits) == 39


def test_the_toggles_change_which_song_is_nearest():
    catalog = make_catalog(30)
    q, same_rhythm, same_timbre = 0, 1, 2  # plant two partial look-alikes of track 1
    catalog.groups["rhythm"][same_rhythm] = catalog.groups["rhythm"][q]
    catalog.groups["timbre"][same_timbre] = catalog.groups["timbre"][q]
    index = index_of(catalog)

    by_rhythm = index.similar_to_track(1, groups=["rhythm"], k=1)
    by_timbre = index.similar_to_track(1, groups=["timbre"], k=1)

    assert by_rhythm[0].track_id == 2 and by_rhythm[0].score == pytest.approx(1.0, abs=1e-5)
    assert by_timbre[0].track_id == 3 and by_timbre[0].score == pytest.approx(1.0, abs=1e-5)


def test_the_score_is_the_weighted_mean_of_the_enabled_groups_and_the_breakdown_shows_all_six():
    index = index_of(make_catalog(30))

    hits = index.similar_to_track(1, groups=["timbre", "clap"], k=5)

    for h in hits:
        assert set(h.breakdown) == set(FEATURE_GROUPS)
        # chosen on half the artists, confirmed on the other half (Task 12, 2026-12-23)
        expected = (2 * h.breakdown["timbre"] + 8 * h.breakdown["clap"]) / 10
        assert h.score == pytest.approx(expected, abs=1e-5)


def test_the_weights_and_what_the_site_says_about_them():
    assert PART_WEIGHTS == {
        "timbre": 2, "rhythm": 1, "harmony": 1, "dynamics": 1, "genre": 1, "clap": 8,
    }  # fmt: skip
    glossary = Path(__file__).parents[2] / "frontend/src/routes/glossary/entries.ts"
    said = "overall sound counts 8, timbre 2 and the other four 1 each"
    assert said in glossary.read_text(encoding="utf-8")


def test_other_releases_of_the_same_song_are_skipped_and_collapsed():
    keys = ["ozzy|crazy train", "ozzy|crazy train", "cupid|flex", "cupid|flex", "x|other"]
    catalog = make_catalog(5, keys=keys)
    for g in GROUP_DIMS:  # same recording released twice = identical features
        catalog.groups[g][1] = catalog.groups[g][0]
        catalog.groups[g][3] = catalog.groups[g][2]
    index = index_of(catalog)

    hits = index.similar_to_track(1, k=10)

    # never "Crazy Train" (2) again for "Crazy Train"; "Flex" only once (3: tie -> lower id)
    assert sorted(h.track_id for h in hits) == [3, 5]


def test_equal_scores_are_ordered_by_track_id_not_by_row():
    random = make_catalog(6)
    # rows in reverse id order, so "keep row order" and "order by id" disagree
    catalog = CatalogVectors(np.arange(6, 0, -1, dtype=np.int64), random.song_keys, random.groups)
    for i in (2, 3, 4):  # rows 1-4 (ids 5, 4, 3, 2): different songs that sound identical
        for g in GROUP_DIMS:
            catalog.groups[g][i] = catalog.groups[g][1]
    index = index_of(catalog)

    hits = index.similar_to_features(row(catalog, 1), k=4)

    assert [h.track_id for h in hits] == [2, 3, 4, 5]


def test_an_empty_catalog_recommends_nothing():
    empty = CatalogVectors(
        track_ids=np.zeros(0, dtype=np.int64),
        song_keys=[],
        groups={g: np.zeros((0, d), dtype=np.float32) for g, d in GROUP_DIMS.items()},
    )
    stats = {g: GroupStats.identity(d) for g, d in GROUP_DIMS.items()}

    assert SimilarityIndex(empty, stats).similar_to_features(row(make_catalog(2), 0)) == []


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"groups": []}, "at least one"),
        ({"groups": ["timbre", "vibes"]}, "unknown"),
        ({"k": 0}, "k must be"),
    ],
)
def test_bad_search_requests_are_rejected(kwargs, error):
    index = index_of(make_catalog(5))

    with pytest.raises(ValueError, match=error):
        index.similar_to_track(1, **kwargs)


def test_an_unknown_track_is_reported_as_not_indexed():
    with pytest.raises(TrackNotIndexedError):
        index_of(make_catalog(5)).similar_to_track(999)


def test_the_index_cannot_be_changed_after_it_is_built():
    index = index_of(make_catalog(5))

    with pytest.raises(ValueError, match="read-only"):
        index.matrix("clap")[0, 0] = 1.0


# ---------------------------------------------------------------- song key


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (
            ("Imael Angel & Cali Bee", "BAD TIMES"),
            ("Imael Angel & Cali Bee", "BAD TIMES (Long Version)"),
        ),
        (("Ozzy Osbourne", "Crazy Train"), ("OZZY OSBOURNE", "crazy train")),
        (("Queen", "Bohemian Rhapsody"), ("Queen", "Bohemian Rhapsody - Remastered 2011")),
        (("Cupid", "Flex"), ("Cupid", "Flex [Live]")),
        (("Drake", "One Dance"), ("Drake", "One Dance (feat. Wizkid & Kyla)")),
        (("Drake", "One Dance"), ("Drake", "One Dance feat. Wizkid")),
        (("Iron Maiden", "The Trooper"), ("Iron Maiden", "The Trooper (2015 Remaster)")),
        (("Queen", "Bohemian Rhapsody"), ("Queen", "Bohemian Rhapsody (Remastered 2011)")),
        (("Queen", "Somebody to Love"), ("Queen", "Somebody to Love - Live at Wembley")),
        (("Cupid", "Flex"), ("Cupid", "Flex (Radio Edit)")),
        (("The Beatles", "Let It Be"), ("The Beatles", "Let It Be - Single Version")),
        (("Queen", "Bohemian Rhapsody"), ("Queen", "Bohemian Rhapsody \u2013 Remastered 2011")),
        (("Queen", "Somebody to Love"), ("Queen", "Somebody to Love \u2014 Live at Wembley")),
    ],
)
def test_song_key_matches_other_releases_of_the_same_song(a, b):
    assert song_key(*a) == song_key(*b)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (("Queen", "Bohemian Rhapsody"), ("Queen", "Radio Ga Ga")),
        (("Queen", "Hello"), ("Adele", "Hello")),  # same title, different artist
        # brackets and " - " suffixes that name a *different song*, not another release
        (("Artist", "Run (Part I)"), ("Artist", "Run (Part II)")),
        (("Artist", "Intro (Reprise)"), ("Artist", "Intro")),
        (("Artist", "Hello - Live Forever"), ("Artist", "Hello")),
        (("Artist", "Hello \u2013 Live Forever"), ("Artist", "Hello")),
        (("Artist", "Song (Remix)"), ("Artist", "Song")),
        (("Artist", "Song - X Remix"), ("Artist", "Song - Y Remix")),
        # names made only of symbols must not collapse to an empty key
        (("!!!", "Intro"), ("\u2020\u2020\u2020", "Intro")),
        (("Artist", "?"), ("Artist", "...")),
    ],
)
def test_song_key_keeps_different_songs_apart(a, b):
    assert song_key(*a) != song_key(*b)
