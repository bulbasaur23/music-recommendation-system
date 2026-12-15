"""The catalog as numpy matrices: one (songs x dims) float32 matrix per feature group.

Also the "song key" that recognises other releases of the same song (single vs album,
"Long Version", "Remastered 2011"), so recommendations never repeat the query song or
list one song twice. Found in the real catalog: identical audio under two track ids.
"""

import logging
import re
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audio.analyze import GROUP_DIMS
from app.db.models import FEATURE_GROUPS, Track, TrackFeatures

logger = logging.getLogger(__name__)

_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")  # "(Long Version)", "[Live]", "(feat. X)"
_FEATURING = re.compile(r"\s(?:feat\.?|ft\.?|featuring)\s.*$")  # "Song feat. X"
_VERSION_SUFFIX = re.compile(  # "Song - Remastered 2011", "Song - Radio Edit"
    r"\s-\s.*\b(?:remaster\w*|version|edit|mix|live|mono|stereo|demo|acoustic)\b.*$"
)
_NOT_WORD = re.compile(r"[\W_]+")


def _clean(text: str) -> str:
    folded = text.casefold()
    stripped = _FEATURING.sub(" ", _VERSION_SUFFIX.sub(" ", _BRACKETS.sub(" ", folded)))
    words = _NOT_WORD.sub(" ", stripped).split() or _NOT_WORD.sub(" ", folded).split()
    return " ".join(words)  # if stripping left nothing ("(Intro)"), keep the whole title


def song_key(artist: str, title: str) -> str:
    """Same key = same song: case, punctuation, brackets, "feat." and version suffixes
    are ignored. Different artists never share a key."""
    return f"{_clean(artist)}|{_clean(title)}"


@dataclass(frozen=True)
class CatalogVectors:
    track_ids: np.ndarray  # int64, shape (n,): row i of every matrix belongs to track_ids[i]
    song_keys: list[str]
    groups: dict[str, np.ndarray]  # raw (not normalised) features, float32 (n, GROUP_DIMS[g])

    @property
    def size(self) -> int:
        return len(self.track_ids)


def load_catalog(session: Session, feature_version: int) -> CatalogVectors:
    """Every song with features at `feature_version`, ordered by track id.

    A row with a wrong-sized or non-finite vector is skipped and logged: one bad row
    must not stop the API from starting (ingestion validates, so this means corruption).
    """
    rows = session.execute(
        select(
            Track.id,
            Track.artist,
            Track.title,
            *(getattr(TrackFeatures, g) for g in FEATURE_GROUPS),
        )
        .join(TrackFeatures)
        .where(TrackFeatures.feature_version == feature_version)
        .order_by(Track.id)
    ).all()

    ids: list[int] = []
    keys: list[str] = []
    vectors: dict[str, list[np.ndarray]] = {g: [] for g in FEATURE_GROUPS}
    for track_id, artist, title, *values in rows:
        arrays = {
            g: np.asarray(v, dtype=np.float32) for g, v in zip(FEATURE_GROUPS, values, strict=True)
        }
        bad = [
            g for g, a in arrays.items() if a.shape != (GROUP_DIMS[g],) or not np.isfinite(a).all()
        ]
        if bad:
            logger.error("catalog_row_skipped", extra={"track_id": track_id, "groups": bad})
            continue
        ids.append(track_id)
        keys.append(song_key(artist, title))
        for g, a in arrays.items():
            vectors[g].append(a)

    return CatalogVectors(
        track_ids=np.asarray(ids, dtype=np.int64),
        song_keys=keys,
        groups={
            g: np.asarray(vectors[g], dtype=np.float32).reshape(len(ids), GROUP_DIMS[g])
            for g in FEATURE_GROUPS
        },
    )
