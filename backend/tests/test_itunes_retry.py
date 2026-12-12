import pytest

from app.itunes.retry import RetryPolicy

UPPER = lambda low, high: high  # noqa: E731  (pick the top of the jitter range)
LOWER = lambda low, high: low  # noqa: E731


def test_backoff_doubles_each_attempt_until_the_cap():
    policy = RetryPolicy(base_delay=0.5, max_delay=4.0, rand=UPPER)
    assert [policy.backoff(a) for a in range(6)] == [0.5, 1.0, 2.0, 4.0, 4.0, 4.0]


def test_full_jitter_ranges_from_zero():
    seen = []

    def spy(low, high):
        seen.append((low, high))
        return low

    RetryPolicy(base_delay=0.5, rand=spy).backoff(3)
    assert seen == [(0.0, 4.0)]  # uniform(0, base * 2**3)


def test_retry_after_header_wins_and_is_capped():
    policy = RetryPolicy(max_delay=30.0, rand=LOWER)
    assert policy.delay(0, retry_after="7") == 7.0
    assert policy.delay(0, retry_after="3600") == 30.0


@pytest.mark.parametrize("header", ["soon", "Wed, 21 Oct 2026 07:28:00 GMT", ""])
def test_unparseable_retry_after_falls_back_to_backoff(header):
    policy = RetryPolicy(base_delay=0.5, rand=UPPER)
    assert policy.delay(2, retry_after=header) == 2.0
