"""Toggle-aware exact kNN over the in-memory catalog.

For every group g the catalog is z-scored with the stored stats, then each row is
scaled to unit length, so a dot product IS the cosine:

    x̂_g = z_g / ‖z_g‖,   z_g = (x_g − μ_g) / σ_g
    score(q, x) = (1/|G|) · Σ_{g ∈ G} q̂_g · x̂_g          G = the groups switched on

Every group gets an equal say (late fusion), whatever its size: the 512-d CLAP vector
can't drown out the 8 dynamics numbers. Brute force (one matrix-vector product per
group) is exact, handles any of the 63 on/off combinations and costs ~0.5 ms at 10k
songs; see the note "Exact vs Approximate Nearest Neighbour Search".

The index is immutable: a refresh builds a new one and swaps the reference, so a
request never sees a half-updated matrix.
"""

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np
from sqlalchemy.orm import Session, sessionmaker

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import FEATURE_GROUPS
from app.similarity.catalog import CatalogVectors, load_catalog
from app.similarity.stats import MIN_TRACKS, GroupStats, compute_stats, load_stats

logger = logging.getLogger(__name__)

STD_FLOOR = 1e-8  # a feature that never varies is divided by 1, not by ~0
NORM_FLOOR = 1e-12  # an exactly average song has no direction: it stays the zero vector


class TrackNotIndexedError(LookupError):
    """The track has no features at the current version (or doesn't exist)."""


@dataclass(frozen=True)
class Neighbour:
    track_id: int
    score: float  # mean cosine over the enabled groups, in [-1, 1]
    breakdown: dict[str, float]  # cosine per group, for ALL six groups (explainability)


def validate_groups(groups: Iterable[str]) -> tuple[str, ...]:
    chosen = tuple(dict.fromkeys(groups))  # de-duplicated, order kept
    if not chosen:
        raise ValueError("enable at least one feature group")
    unknown = [g for g in chosen if g not in FEATURE_GROUPS]
    if unknown:
        raise ValueError(f"unknown feature group(s) {unknown}; choose from {list(FEATURE_GROUPS)}")
    return chosen


def _zscore_unit(x: np.ndarray, stats: GroupStats) -> np.ndarray:
    """z-score each dimension, then scale each row to length 1 (works for 1 or n rows)."""
    std = np.where(stats.std > STD_FLOOR, stats.std, 1.0)
    z = (np.asarray(x, dtype=np.float64) - stats.mean) / std
    norm = np.linalg.norm(z, axis=-1, keepdims=True)
    unit = np.divide(z, norm, out=np.zeros_like(z), where=norm > NORM_FLOOR)
    return unit.astype(np.float32)


class SimilarityIndex:
    def __init__(self, catalog: CatalogVectors, stats: Mapping[str, GroupStats]) -> None:
        for g in FEATURE_GROUPS:
            if len(stats[g].mean) != GROUP_DIMS[g] or catalog.groups[g].shape[1] != GROUP_DIMS[g]:
                raise ValueError(f"{g}: stats/catalog size doesn't match {GROUP_DIMS[g]} dims")
        self.stats = dict(stats)
        self._ids = catalog.track_ids.copy()
        self._ids.setflags(write=False)
        self._keys = list(catalog.song_keys)
        self._row_of = {int(t): i for i, t in enumerate(self._ids)}
        self._matrices: dict[str, np.ndarray] = {}
        for g in FEATURE_GROUPS:
            m = _zscore_unit(catalog.groups[g], self.stats[g])
            m.setflags(write=False)
            self._matrices[g] = m

    @property
    def size(self) -> int:
        return len(self._ids)

    def with_catalog(self, extra: CatalogVectors) -> "SimilarityIndex":
        """A new index with `extra`'s songs added (a song already here is replaced), under
        the same stats. This index is unchanged: readers holding it see no partial state."""
        keep = ~np.isin(self._ids, extra.track_ids)
        ids = np.concatenate([self._ids[keep], extra.track_ids.astype(np.int64)])
        order = np.argsort(ids, kind="stable")  # keep rows in track-id order
        new = object.__new__(SimilarityIndex)
        new.stats = self.stats
        new._ids = ids[order]
        new._ids.setflags(write=False)
        keys = [k for k, kept in zip(self._keys, keep, strict=True) if kept] + list(extra.song_keys)
        new._keys = [keys[i] for i in order]
        new._row_of = {int(t): i for i, t in enumerate(new._ids)}
        new._matrices = {}
        for g in FEATURE_GROUPS:
            added = _zscore_unit(extra.groups[g], self.stats[g])
            m = np.concatenate([self._matrices[g][keep], added])[order]
            m.setflags(write=False)
            new._matrices[g] = m
        return new

    def matrix(self, group: str) -> np.ndarray:
        """The normalised (read-only) matrix of one group."""
        return self._matrices[group]

    def normalise(self, raw: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
        """Raw features (e.g. of an upload) -> the same space as the catalog rows."""
        query = {}
        for g in FEATURE_GROUPS:
            x = np.asarray(raw[g])
            if x.shape != (GROUP_DIMS[g],):
                raise ValueError(f"{g}: expected {GROUP_DIMS[g]} dims, got {x.shape}")
            query[g] = _zscore_unit(x, self.stats[g])
        return query

    def similar_to_track(
        self, track_id: int, groups: Iterable[str] = FEATURE_GROUPS, k: int = 10
    ) -> list[Neighbour]:
        """Songs most like a catalog track; never the track itself or another release of it."""
        row = self._row_of.get(track_id)
        if row is None:
            raise TrackNotIndexedError(f"track {track_id} is not in the similarity index")
        query = {g: m[row] for g, m in self._matrices.items()}
        return self._search(query, groups, k, skip_key=self._keys[row])

    def similar_to_features(
        self, raw: Mapping[str, np.ndarray], groups: Iterable[str] = FEATURE_GROUPS, k: int = 10
    ) -> list[Neighbour]:
        """Songs most like raw features from `analyze_file` (an upload)."""
        return self._search(self.normalise(raw), groups, k, skip_key=None)

    def _search(
        self, query: dict[str, np.ndarray], groups: Iterable[str], k: int, skip_key: str | None
    ) -> list[Neighbour]:
        enabled = validate_groups(groups)
        if k < 1:
            raise ValueError(f"k must be at least 1, got {k}")
        if not self.size:
            return []

        # One matrix-vector product per enabled group: (n, d_g) @ (d_g,) -> n cosines.
        scores = sum(self._matrices[g] @ query[g] for g in enabled) / len(enabled)
        # Best first; equal scores by track id, so results are reproducible.
        order = np.lexsort((self._ids, -scores))

        seen = {skip_key} if skip_key else set()
        hits: list[Neighbour] = []
        for i in order:
            key = self._keys[i]
            if key in seen:  # the query song itself, or a worse copy of a song already listed
                continue
            seen.add(key)
            breakdown = {g: float(self._matrices[g][i] @ query[g]) for g in FEATURE_GROUPS}
            hits.append(Neighbour(int(self._ids[i]), float(scores[i]), breakdown))
            if len(hits) == k:
                break
        return hits


def build_index(
    sessions: sessionmaker[Session], feature_version: int = FEATURE_VERSION
) -> SimilarityIndex:
    """Load the catalog and the stored stats from Postgres and build the index.

    No stored stats yet (fresh database)? Compute them from the catalog and warn;
    `python -m app.worker stats` stores them.
    """
    with sessions() as session:
        catalog = load_catalog(session, feature_version)
        stats = load_stats(session, feature_version)
    if stats is None:
        logger.warning(
            "feature_stats_missing",
            extra={"tracks": catalog.size, "fix": "python -m app.worker stats"},
        )
        if catalog.size >= MIN_TRACKS:
            stats = compute_stats(catalog.groups)
        else:
            stats = {g: GroupStats.identity(d) for g, d in GROUP_DIMS.items()}
    index = SimilarityIndex(catalog, stats)
    logger.info("similarity_index_built", extra={"tracks": index.size})
    return index
