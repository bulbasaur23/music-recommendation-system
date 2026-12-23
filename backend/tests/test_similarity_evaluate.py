"""Match quality (Task 12) on planted catalogs, where every number can be worked out by hand."""

import json

import numpy as np
import pytest

from app.audio.analyze import GROUP_DIMS
from app.audio.genre_prompts import GENRE_LABELS
from app.db.models import FEATURE_GROUPS
from app.similarity.catalog import CatalogVectors
from app.similarity.evaluate import (
    EvalSongs,
    artist_recovery,
    evaluate,
    genre_agreement,
    genre_guess,
    reach,
    to_markdown,
    top_rows,
)
from app.similarity.index import SimilarityIndex
from app.similarity.stats import GroupStats


def planted(directions: list[int], *, noise: float = 0.01, keys: list[str] | None = None):
    """Songs pointing along one axis each: same number = sounds alike, else unrelated."""
    rng = np.random.default_rng(0)
    n = len(directions)
    groups = {}
    for g, d in GROUP_DIMS.items():
        m = rng.standard_normal((n, d)) * noise
        m[np.arange(n), directions] += 1.0
        groups[g] = m.astype(np.float32)
    catalog = CatalogVectors(
        track_ids=np.arange(1, n + 1, dtype=np.int64),
        song_keys=keys or [f"a{i}|s{i}" for i in range(n)],
        groups=groups,
    )
    return SimilarityIndex(catalog, {g: GroupStats.identity(d) for g, d in GROUP_DIMS.items()})


def songs(index: SimilarityIndex, genres: list[str | None], artists: list[str]) -> EvalSongs:
    return EvalSongs(keys=list(index.song_keys), genres=genres, artists=artists)


def random_index(n: int = 60) -> SimilarityIndex:
    rng = np.random.default_rng(3)
    catalog = CatalogVectors(
        track_ids=np.arange(1, n + 1, dtype=np.int64),
        # every 5th song is another release of the one before it
        song_keys=[f"a|s{i - (i % 5 == 4)}" for i in range(n)],
        groups={g: rng.standard_normal((n, d)).astype(np.float32) for g, d in GROUP_DIMS.items()},
    )
    return SimilarityIndex(catalog, {g: GroupStats.identity(d) for g, d in GROUP_DIMS.items()})


@pytest.mark.parametrize("groups", [FEATURE_GROUPS, ("rhythm",), ("genre", "clap")])
def test_ranks_exactly_as_the_product_does(groups):
    index = random_index()
    s = songs(index, [None] * 60, ["a"] * 60)
    rows = top_rows(index, s, {"x": groups}, k=10, batch=7)["x"]
    for i, track_id in enumerate(index.track_ids):
        served = [h.track_id for h in index.similar_to_track(int(track_id), groups, k=10)]
        assert [int(index.track_ids[r]) for r in rows[i]] == served


def test_genre_agreement_and_its_chance_level():
    # two sounds, two genres, matching perfectly: 4 rock, 4 jazz
    index = planted([0] * 4 + [1] * 4)
    s = songs(index, ["Rock"] * 4 + ["Jazz"] * 4, list("abcdefgh"))
    rows = top_rows(index, s, {"all": FEATURE_GROUPS}, k=3)["all"]
    result = genre_agreement(s, rows)
    assert result.score == 1.0
    assert result.chance == pytest.approx(3 / 7)  # 3 of the 7 other songs share the genre
    assert result.songs == 8


def test_a_song_without_a_genre_asks_nothing_but_counts_as_a_miss_when_recommended():
    index = planted([0, 0, 0])
    s = songs(index, ["Rock", "Rock", None], list("abc"))
    result = genre_agreement(s, top_rows(index, s, {"all": FEATURE_GROUPS}, k=2)["all"])
    assert (result.songs, result.score, result.chance) == (2, 0.5, 0.5)


def test_leaving_out_the_artists_own_songs_removes_their_easy_wins():
    # each artist has its own sound, so within an artist everything matches
    index = planted([0, 0, 1, 1, 2, 2])
    s = songs(index, ["Rock", "Rock", "Jazz", "Jazz", "Rock", "Rock"], list("aabbcc"))
    wins = genre_agreement(s, top_rows(index, s, {"all": FEATURE_GROUPS}, k=1)["all"])
    assert wins.score == 1.0
    others = top_rows(index, s, {"all": FEATURE_GROUPS}, k=4, skip_artist=True)["all"]
    artists = np.array(list("aabbcc"))
    assert all(artists[r] != artists[i] for i in range(6) for r in others[i] if r >= 0)
    result = genre_agreement(s, others, skip_artist=True)
    # rock songs: 2 of the 4 others are rock; jazz songs: none
    assert result.score == pytest.approx((4 * 0.5 + 2 * 0) / 6)
    assert result.chance == pytest.approx(result.score)  # all 4 candidates listed = chance


def test_fewer_candidates_than_k_are_padded_and_not_counted():
    index = planted([0, 0, 0])
    s = songs(index, ["Rock"] * 3, list("abc"))
    rows = top_rows(index, s, {"all": FEATURE_GROUPS}, k=5)["all"]
    assert (rows[:, 2:] == -1).all()
    assert genre_agreement(s, rows).score == 1.0


def test_artist_recovery_and_its_chance_level():
    # artist a: songs 0-1 sound alike; artists b and c have one song each
    index = planted([0, 0, 1, 2])
    s = songs(index, [None] * 4, list("aabc"))
    rows = top_rows(index, s, {"all": FEATURE_GROUPS}, k=1)["all"]
    result = artist_recovery(s, rows, k=1)
    assert (result.songs, result.score) == (2, 1.0)  # only songs whose artist has another one
    assert result.chance == pytest.approx(1 / 3)


def test_the_range_treats_an_artists_songs_as_one_vote():
    """40 songs by 2 artists are 2 opinions, not 40: the range must be wide."""
    index = planted([0] * 20 + [1] * 10 + [2] * 10)
    genres = ["Rock"] * 20 + ["Jazz", "Pop"] * 10
    s = songs(index, genres, ["a"] * 20 + ["b"] * 20)
    result = genre_agreement(s, top_rows(index, s, {"all": FEATURE_GROUPS}, k=5)["all"])
    assert result.low < 0.6 and result.high == 1.0


def test_reach_counts_songs_that_are_ever_recommended():
    rows = np.array([[1, 2], [2, -1], [1, 0], [2, 1]])
    assert reach(rows, n=5) == {"ever_recommended": 3 / 5, "most_often": 3}


def test_genre_guess():
    order = list(GENRE_LABELS)
    scores = np.zeros((3, len(order)), dtype=np.float32)
    scores[0, order.index("Jazz")] = 0.9
    scores[1, order.index("Rock")] = 0.5
    scores[1, order.index("Metal")] = 0.6  # second guess is right
    scores[2, order.index("Pop")] = 0.9
    got = genre_guess(scores, ["Jazz", "Rock", "Holiday"])
    # "Holiday" isn't one of the 18 names the model chooses from
    assert got == {"songs": 2, "first_guess": 0.5, "in_first_three": 1.0, "always_commonest": 0.5}


def test_the_whole_report_is_json_and_readable():
    index = planted([0, 0, 0, 1, 1, 1])
    s = songs(index, ["Rock"] * 3 + ["Jazz"] * 3, list("abcdef"))
    report = evaluate(index, s, index.matrix("genre"), k=2, min_genre_songs=2)
    again = json.loads(json.dumps(report))
    assert again["songs"] == 6 and again["k"] == 2
    assert set(again["genre_agreement"]) >= {"all six", "only timbre", "without genre"}
    assert {g["genre"] for g in again["by_genre"]} == {"Rock", "Jazz"}
    text = to_markdown(report)
    assert "100%" in text and "by chance" in text and "only timbre" in text


def test_an_empty_or_tiny_catalog_says_so():
    index = planted([0])
    with pytest.raises(ValueError, match="too few"):
        evaluate(index, songs(index, ["Rock"], ["a"]), index.matrix("genre"))
