"""Song map layout (Task 10): t-SNE positions, alignment between runs, top matches. No DB."""

import numpy as np
import pytest

from app.similarity.index import SimilarityIndex
from app.similarity.layout import MIN_LAYOUT_SONGS, align_to, fit_unit_box, tsne_layout
from tests.test_similarity_index import index_of, make_catalog


def three_clusters(n: int, dims: int, seed: int = 0) -> np.ndarray:
    """Unit rows scattered tightly around 3 random centres."""
    rng = np.random.default_rng(seed)
    centres = rng.standard_normal((3, dims))
    x = centres[np.arange(n) % 3] + 0.3 * rng.standard_normal((n, dims))
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def mean_neighbour_distance(x: np.ndarray, y: np.ndarray, k: int) -> float:
    """Mean map distance from each song to its k most similar songs (by cosine in x)."""
    sims = x @ x.T
    np.fill_diagonal(sims, -np.inf)
    nn = np.argsort(-sims, axis=1)[:, :k]
    return float(np.linalg.norm(y[:, None, :] - y[nn], axis=2).mean())


def mean_random_distance(y: np.ndarray) -> float:
    d = np.linalg.norm(y[:, None, :] - y[None, :, :], axis=2)
    return float(d[np.triu_indices(len(y), 1)].mean())


def test_align_recovers_rotation_reflection_scale_shift():
    rng = np.random.default_rng(0)
    old = rng.normal(size=(40, 2))
    rot = np.array([[0, -1], [1, 0]]) @ np.diag([1, -1])  # rotate 90°, then reflect
    new = old @ rot * 3.0 + [5, -2]
    assert np.allclose(align_to(new, old), old, atol=1e-6)


def test_align_fits_on_shared_songs_and_moves_new_ones_with_them():
    rng = np.random.default_rng(1)
    old = rng.normal(size=(30, 2))
    extra = rng.normal(size=(5, 2))
    rot = np.array([[0.6, -0.8], [0.8, 0.6]])  # a rotation
    new = np.vstack([old, extra]) @ rot * 0.5 + [1, 1]
    aligned = align_to(new, old, rows=np.arange(30))
    assert np.allclose(aligned[:30], old, atol=1e-6)
    assert np.allclose(aligned[30:], extra, atol=1e-6)  # same transform for the new songs


def test_fit_unit_box_keeps_aspect():
    pts = fit_unit_box(np.array([[0, 0], [4, 0], [4, 2], [0, 2]], float))
    assert pts.min() >= 0 and pts.max() <= 1
    w, h = np.ptp(pts, axis=0)
    assert w == pytest.approx(1) and h == pytest.approx(0.5)
    assert pts[:, 1].min() == pytest.approx(0.25)  # centred


def test_fit_unit_box_handles_a_single_point():
    assert np.allclose(fit_unit_box(np.array([[3.0, 7.0]])), [[0.5, 0.5]])


def test_tsne_puts_neighbours_closer_than_random():
    x = three_clusters(n=60, dims=652)
    y = fit_unit_box(tsne_layout(x))
    assert y.shape == (60, 2)
    assert mean_neighbour_distance(x, y, k=5) < 0.5 * mean_random_distance(y)


def test_tsne_is_reproducible():
    x = three_clusters(n=MIN_LAYOUT_SONGS, dims=20)
    assert np.allclose(tsne_layout(x), tsne_layout(x))


@pytest.fixture
def small_index() -> SimilarityIndex:
    return index_of(make_catalog(12, seed=3))


def test_combined_matrix_cosine_is_the_all_switches_score(small_index):
    comb = small_index.combined_matrix()
    assert comb.shape == (12, 652)
    assert np.allclose(np.linalg.norm(comb, axis=1), 1, atol=1e-5)
    hit = small_index.similar_to_track(int(small_index.track_ids[0]), k=1)[0]
    j = int(np.flatnonzero(small_index.track_ids == hit.track_id)[0])
    assert float(comb[0] @ comb[j]) == pytest.approx(hit.score, abs=1e-5)


def test_top_match_matches_similar_to_track(small_index):
    ids = small_index.top_match_ids(batch=5)  # odd batch size: exercises the batching
    for i, t in enumerate(small_index.track_ids):
        assert ids[i] == small_index.similar_to_track(int(t), k=1)[0].track_id


def test_top_match_skips_other_releases():
    keys = [f"artist {i}|song {i}" for i in range(1, 11)]
    keys[1] = keys[0]  # tracks 1 and 2: the same song (an original and its remaster)
    catalog = make_catalog(10, seed=4, keys=keys)
    for m in catalog.groups.values():
        m[1] = m[0] + 0.01  # near-identical audio: without the rule they'd match each other
    ids = index_of(catalog).top_match_ids()
    assert ids[0] != 2 and ids[1] != 1


def test_top_match_is_minus_one_when_only_releases_of_itself_exist():
    catalog = make_catalog(3, seed=5, keys=["a|x", "a|x", "a|x"])
    assert list(index_of(catalog).top_match_ids()) == [-1, -1, -1]
