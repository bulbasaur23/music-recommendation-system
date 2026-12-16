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

import numpy as np


@dataclass(frozen=True)
class _Entry:
    groups: dict[str, np.ndarray]
    itunes_track_id: int | None
    expires: float


class AnalysisCache:
    def __init__(
        self, ttl_seconds: float, max_entries: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, groups: dict[str, np.ndarray], itunes_track_id: int | None = None) -> str:
        key = uuid.uuid4().hex  # unguessable: one visitor can't read another's upload
        with self._lock:
            self._entries[key] = _Entry(groups, itunes_track_id, self._clock() + self._ttl)
            while len(self._entries) > self._max:
                self._entries.popitem(last=False)
        return key

    def get(self, analysis_id: str) -> dict[str, np.ndarray] | None:
        with self._lock:
            entry = self._entries.get(analysis_id)
            if entry is None or entry.expires <= self._clock():
                self._entries.pop(analysis_id, None)
                return None
            return entry.groups

    def find_itunes(self, itunes_track_id: int) -> str | None:
        """A live analysis of this iTunes song, so asking twice doesn't analyse twice."""
        now = self._clock()
        with self._lock:
            for key, entry in reversed(self._entries.items()):
                if entry.itunes_track_id == itunes_track_id and entry.expires > now:
                    return key
        return None
