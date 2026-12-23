"""Choosing weights for the six parts (Task 12): picked on half the artists, judged on the rest."""

import json

import numpy as np
import pytest

from app.audio.analyze import GROUP_DIMS
from app.db.models import FEATURE_GROUPS
from app.similarity.catalog import CatalogVectors
from app.similarity.evaluate import EvalSongs, top_rows
from app.similarity.index import PART_WEIGHTS, SimilarityIndex
from app.similarity.stats import GroupStats
from app.similarity.weights import (
    CANDIDATES,
    EQUAL,
    choose_weights,
    halves,
    paired_gain,
    weights_markdown,
)

GENRES = ("Rock", "Jazz", "Metal", "Blues")


def catalog(signal: dict[str, float], n_artists: int = 80, each: int = 4):
    """Artists with a genre and a voice of their own; `signal` says how clearly each part
    carries them (0 = that part is pure noise)."""
    rng = np.random.default_rng(5)
    n = n_artists * each
    artist = np.repeat(np.arange(n_artists), each)
    genre = artist % len(GENRES)
    groups = {}
    for g, d in GROUP_DIMS.items():
        sound = rng.normal(size=(len(GENRES), d))[genre] + rng.normal(size=(n_artists, d))[artist]
        groups[g] = (signal.get(g, 0.0) * sound + rng.normal(size=(n, d))).astype(np.float32)
    keys = [f"a{a}|s{i}" for i, a in enumerate(artist)]
    index = SimilarityIndex(
        CatalogVectors(np.arange(1, n + 1, dtype=np.int64), keys, groups),
        {g: GroupStats.identity(d) for g, d in GROUP_DIMS.items()},
    )
    return index, EvalSongs(keys, [GENRES[g] for g in genre], [f"id:{a}" for a in artist])


def test_a_weighted_score_is_the_weighted_average_of_the_parts():
    index, songs = catalog({"clap": 0.3, "rhythm": 0.5}, n_artists=10)
    weights = {"timbre": 2, "rhythm": 1, "harmony": 1, "dynamics": 1, "genre": 1, "clap": 4}
    rows = top_rows(index, songs, {"w": weights}, k=5)["w"]
    expected = sum(w * (index.matrix(g) @ index.matrix(g).T) for g, w in weights.items()) / 10
    np.fill_diagonal(expected, -np.inf)
    np.testing.assert_array_equal(rows, np.argsort(-expected, axis=1, kind="stable")[:, :5])


def test_parts_without_weights_get_the_live_ones():
    index, songs = catalog({"clap": 0.3}, n_artists=15)
    got = top_rows(index, songs, {"named": FEATURE_GROUPS, "live": PART_WEIGHTS})
    np.testing.assert_array_equal(got["named"], got["live"])


def test_only_the_songs_asked_about_are_ranked():
    index, songs = catalog({"clap": 0.3}, n_artists=10)
    some = np.array([3, 17, 30])
    every = top_rows(index, songs, {"x": FEATURE_GROUPS})["x"]
    part = top_rows(index, songs, {"x": FEATURE_GROUPS}, queries=some, batch=2)["x"]
    np.testing.assert_array_equal(part[some], every[some])
    assert (np.delete(part, some, axis=0) == -1).all()


def test_an_artist_is_in_one_half_only_and_stays_there():
    artists = [f"id:{i // 3}" for i in range(3000)]
    pick, test = halves(artists)
    assert len(pick) + len(test) == 3000
    assert not {artists[i] for i in pick} & {artists[i] for i in test}
    assert 0.45 < len(pick) / 3000 < 0.55
    # new songs in the catalog don't move anyone to the other half
    again, _ = halves(artists + ["id:9999"] * 5)
    assert set(pick) <= set(again)


def test_every_candidate_keeps_every_part():
    for w in CANDIDATES:
        assert set(w) == set(FEATURE_GROUPS) and min(w.values()) == 1
        assert w["rhythm"] == w["harmony"] == w["dynamics"] == 1
    assert EQUAL in CANDIDATES


def test_paired_gain_compares_song_by_song():
    artists = np.repeat(np.arange(30), 2)
    before = np.random.default_rng(0).random(60)  # songs differ a lot from each other ...
    gain = paired_gain(before, before + 0.02, artists)  # ... but every one gains the same
    assert [gain["gain"], gain["low"], gain["high"]] == pytest.approx([0.02] * 3)
    assert paired_gain(before, before, artists) == {"gain": 0.0, "low": 0.0, "high": 0.0}


def test_the_part_that_carries_the_music_gets_more_weight_and_passes():
    index, songs = catalog({"clap": 0.35})
    report = choose_weights(index, songs, today=EQUAL)
    assert report["weights"]["clap"] > 1
    assert report["weights"]["genre"] < report["weights"]["clap"]
    assert report["passes"] is True
    assert report["gains"]["other_artists"]["low"] > 0 and report["gains"]["recovery"]["low"] > 0
    assert report["picked_on"] + report["tested_on"] == index.size


def test_nothing_to_gain_keeps_equal_weights():
    # every part is so clear that today's average is already perfect
    index, songs = catalog(dict.fromkeys(FEATURE_GROUPS, 6.0), n_artists=40)
    report = choose_weights(index, songs, today=EQUAL)
    assert report["weights"] == EQUAL and report["passes"] is False


def test_noise_does_not_pass():
    index, songs = catalog({})
    assert choose_weights(index, songs, today=EQUAL)["passes"] is False


def test_the_report_is_json_and_says_the_verdict():
    index, songs = catalog({"clap": 0.35})
    report = json.loads(json.dumps(choose_weights(index, songs, today=EQUAL)))
    text = weights_markdown(report)
    assert "overall sound" in text and "Pass" in text and "never used to choose" in text
    failed = weights_markdown(report | {"passes": False})
    assert "Keep today's weights" in failed


def test_new_weights_are_judged_against_the_ones_in_use():
    index, songs = catalog({"clap": 0.35})
    first = choose_weights(index, songs, today=EQUAL)
    again = choose_weights(index, songs, today=first["weights"])
    assert again["weights"] == first["weights"]
    assert again["gains"]["recovery"]["gain"] == 0 and again["passes"] is False
