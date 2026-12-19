"""Six measured traits of a song and where it sits in the catalog (Task 10 stage 4).

The comparison sheet's radar needs axes that share one scale even though tempo is in BPM,
brightness in Hz and loudness in dB. So each trait is shown as a catalog percentile: the share
of catalog songs below it, with ties counted half (mid-rank), so a song in a run of equal
values sits in the middle of the run.
"""

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

from app.audio.features import FEATURE_NAMES


@dataclass(frozen=True)
class Trait:
    name: str
    label: str
    unit: str  # "BPM", "Hz", "dB" or "" (unitless)
    group: str
    feature: str
    decimals: int


TRAITS: tuple[Trait, ...] = (
    Trait("tempo", "Tempo", "BPM", "rhythm", "tempo_bpm", 0),
    Trait("brightness", "Brightness", "Hz", "timbre", "centroid_mean", 0),
    Trait("loudness", "Loudness", "dB", "dynamics", "rms_db_mean", 1),
    Trait("loudness_range", "Loudness range", "dB", "dynamics", "dynamic_range_db", 1),
    Trait("beat_strength", "Beat strength", "", "rhythm", "onset_strength_mean", 2),
    Trait("key_clarity", "Key clarity", "", "harmony", "key_clarity", 2),
)
_COLUMNS = [(t.group, FEATURE_NAMES[t.group].index(t.feature)) for t in TRAITS]


def trait_values(groups: Mapping[str, np.ndarray]) -> np.ndarray:
    """The six traits from raw (not normalised) group vectors: shape (6,) for one song,
    (n, 6) for a catalog."""
    return np.stack([np.asarray(groups[g], dtype=np.float64)[..., i] for g, i in _COLUMNS], axis=-1)


def percentiles(sorted_columns: np.ndarray, values: np.ndarray) -> list[int | None]:
    """Mid-rank percentile of each value in its column: round(100 * (below + equal / 2) / n).
    `sorted_columns` is (n, 6), each column sorted. An empty catalog gives None."""
    n = sorted_columns.shape[0]
    if n == 0:
        return [None] * len(TRAITS)
    out: list[int | None] = []
    for j, v in enumerate(np.asarray(values, dtype=np.float64)):
        col = sorted_columns[:, j]
        below = int(np.searchsorted(col, v, side="left"))
        equal = int(np.searchsorted(col, v, side="right")) - below
        out.append(round(100 * (below + equal / 2) / n))
    return out
