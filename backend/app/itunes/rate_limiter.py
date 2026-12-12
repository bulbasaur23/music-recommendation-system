"""Thread-safe token bucket rate limiter.

    tokens(t) = min(capacity, tokens(t0) + rate * (t - t0))
    acquire(): take 1 token; if none, sleep (1 - tokens) / rate seconds.

Over any window T at most ``capacity + rate * T`` calls pass, so the long-run
rate never exceeds ``rate`` while short bursts up to ``capacity`` are allowed.
The clock and sleep functions are injectable so tests run instantly.
"""

import threading
import time
from collections.abc import Callable


class TokenBucket:
    def __init__(
        self,
        rate_per_second: float,
        capacity: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rate_per_second <= 0 or capacity < 1:
            raise ValueError("rate_per_second must be > 0 and capacity >= 1")
        self.rate = rate_per_second
        self.capacity = capacity
        self._clock = clock
        self._sleep = sleep
        self._tokens = capacity  # start full: allow an initial burst
        self._updated = clock()
        self._lock = threading.Lock()

    @classmethod
    def per_minute(cls, requests_per_minute: int, burst: int = 1, **kwargs) -> "TokenBucket":
        return cls(rate_per_second=requests_per_minute / 60.0, capacity=burst, **kwargs)

    def _refill(self) -> None:
        now = self._clock()
        self._tokens = min(self.capacity, self._tokens + (now - self._updated) * self.rate)
        self._updated = now

    def acquire(self) -> float:
        """Block until a token is available. Returns the seconds spent waiting."""
        waited = 0.0
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= 1:
                    self._tokens -= 1
                    return waited
                wait = (1 - self._tokens) / self.rate
            # Sleep OUTSIDE the lock so other threads can still check/refill
            self._sleep(wait)
            waited += wait
