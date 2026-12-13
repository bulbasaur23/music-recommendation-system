---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# Testing with Mocks (and why live tests still matter)

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 3 (`tests/test_itunes_*.py`)
> 📒 Learned in: [[Task 03 - iTunes client]]

## Mocked HTTP with respx
respx intercepts `httpx` and returns responses we define, with **no network**:
```python
respx.get(f"{API}/search").mock(side_effect=[
    httpx.Response(503),                 # 1st call: server error
    httpx.ConnectTimeout("timed out"),   # 2nd call: network failure
    httpx.Response(200, json={...}),     # 3rd call: success
])
```
You can simulate what's hard to trigger for real (outages, 429 + Retry-After, a lying Content-Length, a 50 MB stream) and assert exactly what was sent (`route.calls.last.request.url.params`).

Properties: **fast** (26 client tests in under 0.5 s), **deterministic**, **offline**, and they never use up Apple's quota.

## Fakes for time and randomness
- `FakeClock`: time only advances when code "sleeps".
- `RetryPolicy(rand=lambda lo, hi: hi)`: pins the jitter.
- `sleep=sleeps.append`: records delays instead of waiting.
Rule: **inject anything non-deterministic** (time, randomness, network, filesystem roots).

## The limit of mocks, shown by a real bug
Mocks encode *what we believe* the API does. The live smoke test (`tests/test_itunes_live.py`, `-m slow`) found something no mock would:
> `search("blinding lights the weeknd", limit=1)` returns **0 results**, while `limit=3` returns 2.

Apple applies `limit` before its own filtering. Fix: always fetch ≥ 10 and trim (`MIN_SEARCH_FETCH`). Then a mocked regression test (`test_small_limits_over_fetch_then_trim`) locks the behaviour in.

**Pattern:** live test discovers → fix → mocked test prevents regression.

## The test pyramid here
```
        live smoke (3, slow, real Apple)      ← catches API drift
     integration (13, real Postgres)          ← catches SQL/constraint bugs
  unit (48, mocks/fakes, milliseconds)        ← catches logic bugs fast
```

## Exercise
Write a mocked test for: Apple returns 200 with `{"results": [...]}` where one track has `trackId: null`. What should `search()` do? Does it?

## Connects to
- [[Rate Limiting]]
- [[HTTP and REST]]
- [[SQLAlchemy ORM]]
- [[CI with GitHub Actions]]
