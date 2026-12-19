"""Short-lived memory of analyses that aren't stored (Task 9).

Uploads and songs that break the catalog rules are analysed for one visitor and never
stored. Their raw feature groups stay here for `ttl_seconds`, so changing the filter
switches re-ranks without analysing again. Bounded: over `max_entries` the oldest goes.
"""

import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class _Entry:
    groups: dict[str, np.ndarray]
    itunes_track_id: int | None
    expires: float
    song: Any = None  # what the page shows about it (an iTunes song; None for an upload)
    raw: dict[str, Any] | None = None  # key, pitch profile, genres… for the comparison sheet


class AnalysisCache:
    def __init__(
        self, ttl_seconds: float, max_entries: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = threading.Lock()

    def put(
        self,
        groups: dict[str, np.ndarray],
        raw: dict[str, Any] | None = None,
        itunes_track_id: int | None = None,
        song: Any = None,
    ) -> str:
        key = uuid.uuid4().hex  # unguessable: one visitor can't read another's upload
        with self._lock:
            self._entries[key] = _Entry(
                groups, itunes_track_id, self._clock() + self._ttl, song, raw
            )
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)
        return key

    def _live(self, analysis_id: str) -> _Entry | None:
        with self._lock:
            entry = self._entries.get(analysis_id)
            if entry is None or entry.expires <= self._clock():
                self._entries.pop(analysis_id, None)
                return None
            return entry

    def entry(self, analysis_id: str) -> _Entry | None:
        """Groups, raw and song of one live analysis, read together (they can't expire
        between two reads)."""
        return self._live(analysis_id)

    def get(self, analysis_id: str) -> dict[str, np.ndarray] | None:
        entry = self._live(analysis_id)
        return entry.groups if entry else None

    def raw(self, analysis_id: str) -> dict[str, Any] | None:
        entry = self._live(analysis_id)
        return entry.raw if entry else None

    def song(self, analysis_id: str) -> Any:
        entry = self._live(analysis_id)
        return entry.song if entry else None

    def find_itunes(self, itunes_track_id: int) -> str | None:
        """A live analysis of this iTunes song, so asking twice doesn't analyse twice."""
        now = self._clock()
        with self._lock:
            for key, entry in reversed(self._entries.items()):
                if entry.itunes_track_id == itunes_track_id and entry.expires > now:
                    return key
        return None
