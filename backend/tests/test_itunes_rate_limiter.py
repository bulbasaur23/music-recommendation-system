import threading

import pytest

from app.itunes.rate_limiter import TokenBucket


class FakeClock:
    """Time only moves when someone 'sleeps', so tests run instantly."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_bucket(rpm: int = 20, burst: int = 3) -> tuple[TokenBucket, FakeClock]:
    clock = FakeClock()
    return TokenBucket.per_minute(rpm, burst=burst, clock=clock, sleep=clock.sleep), clock


def test_initial_burst_passes_without_waiting():
    bucket, clock = make_bucket(burst=3)
    assert [bucket.acquire() for _ in range(3)] == [0, 0, 0]
    assert clock.sleeps == []


def test_call_after_burst_waits_one_refill_interval():
    bucket, clock = make_bucket(rpm=20, burst=3)  # 20/min = 1 token every 3 s
    for _ in range(3):
        bucket.acquire()
    waited = bucket.acquire()
    assert waited == pytest.approx(3.0)


def test_long_run_rate_never_exceeds_limit():
    bucket, clock = make_bucket(rpm=20, burst=3)
    for _ in range(100):
        bucket.acquire()
    # 3 free (burst) + 97 paid at 3 s each
    assert clock.now == pytest.approx(97 * 3.0)
    calls_per_minute = 100 / (clock.now / 60)
    assert calls_per_minute <= 20 + 3 * 60 / clock.now  # rate + burst allowance


def test_idle_time_refills_but_never_beyond_capacity():
    bucket, clock = make_bucket(rpm=20, burst=3)
    for _ in range(3):
        bucket.acquire()
    clock.now += 3600  # idle for an hour
    assert [bucket.acquire() for _ in range(3)] == [0, 0, 0]  # only 3 banked, not 1200
    assert bucket.acquire() == pytest.approx(3.0)


def test_concurrent_threads_cannot_overdraw_the_bucket():
    """With time frozen, exactly `capacity` of 20 racing threads get a token."""

    class StopWaitingError(Exception):
        pass

    def frozen_sleep(_seconds: float) -> None:
        raise StopWaitingError

    bucket = TokenBucket(rate_per_second=1.0, capacity=5, clock=lambda: 0.0, sleep=frozen_sleep)
    granted = []
    lock = threading.Lock()

    def worker() -> None:
        try:
            bucket.acquire()
            with lock:
                granted.append(1)
        except StopWaitingError:
            pass

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(granted) == 5


@pytest.mark.parametrize(("rate", "capacity"), [(0, 1), (-1, 1), (1, 0)])
def test_invalid_configuration_is_rejected(rate, capacity):
    with pytest.raises(ValueError):
        TokenBucket(rate_per_second=rate, capacity=capacity)


def test_acquire_with_max_wait_refuses_instead_of_waiting_long():
    """Final review I2: a web request must not queue for minutes behind the shared budget."""
    from app.itunes.rate_limiter import LimiterBusyError

    bucket, clock = make_bucket(rpm=20, burst=1)  # one token every 3 s
    assert bucket.acquire(max_wait=1.0) == 0
    with pytest.raises(LimiterBusyError):
        bucket.acquire(max_wait=1.0)  # needs 3 s
    assert clock.sleeps == []
    assert bucket.acquire(max_wait=5.0) == pytest.approx(3.0)  # the refused call took nothing
