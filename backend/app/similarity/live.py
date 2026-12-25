"""The API's similarity index, kept current while the server runs (Task 9).

- A song a visitor adds is stored by the Ingestor, then `add_tracks` puts it into the
  index at once (same stats), so it can be recommended from right away.
- A crawl stores songs in another process. A background thread calls
  `refresh_if_changed` every few minutes: it compares a cheap "catalog version" (feature
  row count, newest row time, newest stats time) and rebuilds the whole index only when
  it changed.

Readers never lock: `current` is swapped with one attribute assignment to a new
immutable `SimilarityIndex`. A lock only stops two rebuilds/additions racing.
"""

import logging
import threading
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.audio.features import FEATURE_VERSION
from app.db.models import FeatureStats, TrackFeatures
from app.similarity.catalog import load_catalog
from app.similarity.index import SimilarityIndex, build_index

logger = logging.getLogger(__name__)

CatalogVersion = tuple[int, datetime | None, datetime | None]


def catalog_version(session: Session, feature_version: int) -> CatalogVersion:
    """(feature rows, newest row time, newest stats time): changes when songs are stored or
    evicted, and when the stats that scale every song are recomputed (`worker stats`)."""
    count, newest = session.execute(
        select(func.count(), func.max(TrackFeatures.created_at)).where(
            TrackFeatures.feature_version == feature_version
        )
    ).one()
    stats_at = session.scalar(
        select(func.max(FeatureStats.computed_at)).where(
            FeatureStats.feature_version == feature_version
        )
    )
    return int(count), newest, stats_at


class LiveIndex:
    def __init__(
        self, sessions: sessionmaker[Session], feature_version: int = FEATURE_VERSION
    ) -> None:
        self._sessions = sessions
        self._feature_version = feature_version
        self._lock = threading.Lock()
        self._seen: CatalogVersion | None = None
        self.current: SimilarityIndex | None = None

    def _version(self) -> CatalogVersion:
        with self._sessions() as session:
            return catalog_version(session, self._feature_version)

    def load(self) -> None:
        """Build from the database (at startup); raises if it can't."""
        with self._lock:
            version = self._version()
            self.current = build_index(self._sessions, self._feature_version)
            self._seen = version

    def add_tracks(self, track_ids: Collection[int]) -> None:
        """Put freshly stored songs into the index now."""
        if not track_ids:
            return
        with self._lock:
            with self._sessions() as session:
                extra = load_catalog(session, self._feature_version, track_ids=track_ids)
            self.current = self.current.with_catalog(extra)
            # `_seen` stays as it was: the version read now would also count songs a
            # crawl stored meanwhile, and the next check would wrongly skip the rebuild.
            # The cost: one rebuild after each on-demand addition.

    def refresh_if_changed(self) -> bool:
        """Rebuild if the catalog changed since the last build. Never raises: on error
        the old index keeps serving and the next check tries again."""
        with self._lock:
            try:
                version = self._version()
                if version == self._seen:
                    return False
                self.current = build_index(self._sessions, self._feature_version)
                self._seen = version
            except Exception:
                logger.exception("index_refresh_failed")
                return False
        logger.info("index_refreshed", extra={"tracks": self.current.size})
        return True
