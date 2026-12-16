"""Task 9: admission gate, per-visitor limiter and analysis cache (no DB, no server)."""

import threading

import numpy as np
import pytest

from app.api.analysis_cache import AnalysisCache
from app.api.limits import AnalysisGate, BusyError, VisitorLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def hold_slots(gate: AnalysisGate, n: int):
    """n threads sit inside gate.slot() until `release` is set."""
    release = threading.Event()
    inside = threading.Barrier(n + 1)

    def worker():
        with gate.slot():
            inside.wait(timeout=5)
            release.wait(timeout=5)

    threads = [threading.Thread(target=worker) for _ in range(n)]
    for t in threads:
        t.start()
    inside.wait(timeout=5)
    return release, threads


def test_gate_admits_four_then_says_busy():
    """1 running + 3 waiting are admitted; the 5th is told "busy" at once."""
    gate = AnalysisGate(max_waiting=3)
    release, threads = hold_slots(gate, 4)
    try:
        with pytest.raises(BusyError), gate.slot():
            pass
    finally:
        release.set()
        for t in threads:
            t.join(timeout=5)
    with gate.slot():  # everyone left: room again
        pass


def test_gate_frees_slots_after_errors():
    gate = AnalysisGate(max_waiting=0)
    for _ in range(3):
        with pytest.raises(ValueError), gate.slot():
            raise ValueError("analysis failed")
    with gate.slot():
        pass


def test_limiter_allows_five_per_minute_per_visitor():
    clock = FakeClock()
    limiter = VisitorLimiter(per_minute=5, clock=clock)
    assert [limiter.allow("1.2.3.4") for _ in range(6)] == [True] * 5 + [False]
    assert limiter.allow("5.6.7.8")  # another visitor has their own allowance
    clock.now += 12  # 5 per minute = one back every 12 s
    assert limiter.allow("1.2.3.4")
    assert not limiter.allow("1.2.3.4")


def test_limiter_forgets_idle_visitors():
    clock = FakeClock()
    limiter = VisitorLimiter(per_minute=5, clock=clock)
    limiter.allow("1.2.3.4")
    clock.now += 11 * 60
    limiter.allow("5.6.7.8")  # any call sweeps visitors idle for over 10 min
    assert "1.2.3.4" not in limiter._buckets


def test_cache_expires_after_ttl():
    clock = FakeClock()
    cache = AnalysisCache(ttl_seconds=3600, max_entries=10, clock=clock)
    key = cache.put({"clap": np.ones(3)})
    assert len(key) == 32
    clock.now += 3599
    np.testing.assert_array_equal(cache.get(key)["clap"], np.ones(3))
    clock.now += 2
    assert cache.get(key) is None
    assert cache.get("not-a-key") is None


def test_cache_drops_the_oldest_over_max():
    cache = AnalysisCache(ttl_seconds=3600, max_entries=2, clock=FakeClock())
    first = cache.put({"clap": np.zeros(1)})
    second = cache.put({"clap": np.zeros(1)})
    third = cache.put({"clap": np.zeros(1)})
    assert cache.get(first) is None
    assert cache.get(second) is not None
    assert cache.get(third) is not None


def test_cache_finds_by_itunes_id():
    clock = FakeClock()
    cache = AnalysisCache(ttl_seconds=60, max_entries=10, clock=clock)
    key = cache.put({"clap": np.zeros(1)}, itunes_track_id=123)
    cache.put({"clap": np.zeros(1)})  # an upload: no iTunes id
    assert cache.find_itunes(123) == key
    assert cache.find_itunes(456) is None
    clock.now += 61
    assert cache.find_itunes(123) is None


def test_cache_keeps_what_the_page_shows():
    cache = AnalysisCache(ttl_seconds=60, max_entries=10, clock=FakeClock())
    key = cache.put({"clap": np.zeros(1)}, itunes_track_id=123, song={"title": "Hello"})
    assert cache.song(key) == {"title": "Hello"}
    assert cache.song(cache.put({"clap": np.zeros(1)})) is None
