"""Six measured traits and their catalog percentiles (Task 10 stage 4). No database."""

import numpy as np
import pytest

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_NAMES
from app.similarity.catalog import CatalogVectors
from app.similarity.index import TrackNotIndexedError
from app.similarity.profile import TRAITS, percentiles, trait_values
from tests.test_similarity_index import index_of, make_catalog, row


def test_the_six_traits_in_order():
    assert [t.name for t in TRAITS] == [
        "tempo",
        "brightness",
        "loudness",
        "loudness_range",
        "beat_strength",
        "key_clarity",
    ]
    assert [t.unit for t in TRAITS] == ["BPM", "Hz", "dB", "dB", "", ""]


def test_trait_values_pick_the_named_features():
    groups = {g: np.arange(d, dtype=np.float32) for g, d in GROUP_DIMS.items()}
    got = trait_values(groups)
    assert got.tolist() == [
        FEATURE_NAMES["rhythm"].index("tempo_bpm"),
        FEATURE_NAMES["timbre"].index("centroid_mean"),
        FEATURE_NAMES["dynamics"].index("rms_db_mean"),
        FEATURE_NAMES["dynamics"].index("dynamic_range_db"),
        FEATURE_NAMES["rhythm"].index("onset_strength_mean"),
        FEATURE_NAMES["harmony"].index("key_clarity"),
    ]
    catalog = make_catalog(4)
    assert trait_values(catalog.groups).shape == (4, 6)
    assert trait_values(catalog.groups)[2].tolist() == trait_values(row(catalog, 2)).tolist()


def test_percentile_midrank_ties():
    col = np.sort(np.array([[100.0] * 6, [120.0] * 6, [120.0] * 6, [140.0] * 6]), axis=0)
    assert percentiles(col, np.full(6, 120.0)) == [50] * 6  # 1 below + 2 equal / 2 → 2 of 4
    assert percentiles(col, np.full(6, 150.0)) == [100] * 6
    assert percentiles(col, np.full(6, 90.0)) == [0] * 6
    assert percentiles(col[:1], col[0]) == [50] * 6  # one song: itself is the middle
    assert percentiles(col[:0], col[0]) == [None] * 6


def test_index_keeps_traits_through_with_catalog():
    catalog = make_catalog(3)
    index = index_of(catalog)
    assert index.traits_of(2).tolist() == trait_values(row(catalog, 1)).tolist()
    with pytest.raises(TrackNotIndexedError):
        index.traits_of(99)
    extra_groups = {g: np.full((1, d), 1000.0, dtype=np.float32) for g, d in GROUP_DIMS.items()}
    bigger = index.with_catalog(
        CatalogVectors(np.array([4], dtype=np.int64), ["a|b"], extra_groups)
    )
    assert bigger.traits_of(4).tolist() == [1000.0] * 6
    assert bigger.trait_percentiles(np.full(6, 1000.0)) == [88] * 6  # 3 below + ½ of itself, of 4
    assert index.trait_percentiles(np.full(6, 1000.0)) == [100] * 6  # the old index is unchanged
