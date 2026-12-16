"""The catalog as numpy matrices: one (songs x dims) float32 matrix per feature group.

Also the "song key" that recognises other releases of the same song (single vs album,
"Long Version", "Remastered 2011"), so recommendations never repeat the query song or
list one song twice. Found in the real catalog: identical audio under two track ids.
"""

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from app.audio.analyze import GROUP_DIMS
from app.db.models import FEATURE_GROUPS, Track, TrackFeatures

logger = logging.getLogger(__name__)

# A bracket or " - " suffix is dropped only when ALL of it names another release of the
# same song. Anything else ("Part II", "Reprise", "X Remix", "Live Forever") is a
# different song and stays in the key.
_RELEASE_MARKER = re.compile(
    r"(?:feat\.?|ft\.?|featuring)\s.+"  # (feat. X)
    r"|(?:\d{4}\s)?remaster(?:ed)?(?:\s\d{4})?(?:\sversion)?"  # 2015 Remaster, Remastered 2011
    r"|(?:[\w'&.]+\s){0,3}(?:version|edit|mix)(?:\s\d{4})?"  # Long Version, Radio Edit, Mono Mix
    r"|live(?:\s(?:at|from|in|on)\s.+)?"  # Live, Live at Wembley
    r"|(?:mono|stereo|demo|acoustic)"
)
_BRACKET = re.compile(r"\s*(?:\(([^)]*)\)|\[([^\]]*)\])")
_FEATURING = re.compile(r"\s(?:feat\.?|ft\.?|featuring)\s.*$")  # "Song feat. X"
_NOT_WORD = re.compile(r"[\W_]+")
_DASHES = str.maketrans({"\u2013": "-", "\u2014": "-"})  # "Song \u2013 Live" == "Song - Live"


def _is_release_marker(text: str) -> bool:
    return _RELEASE_MARKER.fullmatch(text.strip()) is not None


def _drop_release_markers(title: str) -> str:
    title = _BRACKET.sub(
        lambda m: "" if _is_release_marker(m.group(1) or m.group(2) or "") else m.group(0), title
    )
    while True:  # "Song - Live at X - 2011 Remaster": peel markers off the end
        head, sep, tail = title.rpartition(" - ")
        if not sep or not _is_release_marker(tail):
            return _FEATURING.sub("", title)
        title = head


def _clean(text: str) -> str:
    folded = " ".join(text.casefold().translate(_DASHES).split())
    words = _NOT_WORD.sub(" ", _drop_release_markers(folded)).split()
    if words:
        return " ".join(words)
    # Nothing but markers or symbols ("(Live)", "!!!", "?"): keep the text itself, so
    # names made only of symbols stay distinct instead of collapsing to "".
    return folded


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


def load_catalog(
    session: Session, feature_version: int, track_ids: Collection[int] | None = None
) -> CatalogVectors:
    """Every song with features at `feature_version` (or only `track_ids`), by track id.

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
        .where(Track.id.in_(list(track_ids)) if track_ids is not None else true())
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
