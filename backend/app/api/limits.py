"""Backpressure for the analysis endpoints (Task 9).

The server analyses one song at a time (`serialized()` inside the analyser). Two
guards keep that queue short and fair:

- `AnalysisGate`: admits 1 running + `max_waiting` waiting requests; anyone beyond is
  told "busy" at once instead of waiting minutes (load shedding).
- `VisitorLimiter`: a token bucket per visitor (client IP), so one visitor can't fill
  the queue for everyone else.
"""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

_IDLE_SECONDS = 600  # forget visitors idle for over 10 minutes


class BusyError(Exception):
    """The analysis queue is full; try again shortly."""


class AnalysisGate:
    def __init__(self, max_waiting: int) -> None:
        self._limit = 1 + max_waiting
        self._inside = 0
        self._lock = threading.Lock()

    @contextmanager
    def slot(self) -> Iterator[None]:
        """Admit the caller or raise `BusyError` without blocking. The admitted caller then
        queues on the `serialized()` analyser; the gate only counts."""
        with self._lock:
            if self._inside >= self._limit:
                raise BusyError
            self._inside += 1
        try:
            yield
        finally:
            with self._lock:
                self._inside -= 1


class VisitorLimiter:
    """`per_minute` analyses per visitor, refilled smoothly (one every 60/per_minute s)."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._capacity = float(per_minute)
        self._rate = per_minute / 60.0
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}  # visitor -> (tokens, updated)
        self._lock = threading.Lock()

    def allow(self, visitor: str) -> bool:
        now = self._clock()
        with self._lock:
            self._buckets = {v: b for v, b in self._buckets.items() if now - b[1] <= _IDLE_SECONDS}
            tokens, updated = self._buckets.get(visitor, (self._capacity, now))
            tokens = min(self._capacity, tokens + (now - updated) * self._rate)
            if tokens < 1:
                self._buckets[visitor] = (tokens, now)
                return False
            self._buckets[visitor] = (tokens - 1, now)
            return True
