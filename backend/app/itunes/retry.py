"""Retry policy: exponential backoff with full jitter.

    delay(attempt) = uniform(0, min(cap, base * 2**attempt))

Exponential growth gives a struggling server time to recover; the random
jitter spreads clients out so they don't retry in lockstep (thundering herd).
A server-provided ``Retry-After`` header takes precedence (capped).
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field

# Worth retrying: rate limited (Apple uses 403 and 429), or server-side trouble
RETRYABLE_STATUS = frozenset({403, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 4  # total tries, including the first
    base_delay: float = 0.5
    max_delay: float = 30.0
    rand: Callable[[float, float], float] = field(default=random.uniform, repr=False)

    def backoff(self, attempt: int) -> float:
        """Delay before retry number ``attempt`` (0 = first retry)."""
        return self.rand(0.0, min(self.max_delay, self.base_delay * 2**attempt))

    def delay(self, attempt: int, retry_after: str | None = None) -> float:
        if retry_after is not None:
            try:
                return min(self.max_delay, max(0.0, float(retry_after)))
            except ValueError:
                pass  # HTTP-date form or garbage: fall back to backoff
        return self.backoff(attempt)
